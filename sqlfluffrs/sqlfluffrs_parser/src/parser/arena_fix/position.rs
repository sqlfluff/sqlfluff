//! Position inference for newly inserted/edited leaves during arena fixing.
//!
//! Mirrors `BaseSegment._position_segments` and `inside_next_segment_flags` in
//! `src/sqlfluff/core/parser/segments/base.py`.

use hashbrown::HashMap;
use sqlfluffrs_types::{PositionMarker, Slice};

use super::{FallbackReason, Fixer, NewPos, WorkNode};
use crate::parser::arena::NodeId;

/// Advance `(line_no, line_pos)` past `raw` via `PositionMarker::infer_next_loc`.
#[inline]
pub(crate) fn advance_working_loc(loc: &mut (usize, usize), raw: &str) {
    *loc = PositionMarker::infer_next_loc(raw, loc.0, loc.1);
}

impl Fixer<'_> {
    #[inline]
    pub(crate) fn resolve_new_pos(&self, pos: NewPos) -> Option<(Slice, Slice)> {
        match pos {
            NewPos::Unset => None,
            NewPos::Anchor(anchor) => self
                .arena
                .pos_marker_ref(anchor)
                .map(|p| (p.source_slice, p.templated_slice)),
            NewPos::Assigned(source, templated) => Some((source, templated)),
        }
    }

    fn slices(&self, node: &WorkNode) -> Option<(Slice, Slice)> {
        match node {
            WorkNode::Old(id) | WorkNode::Container { from: id, .. } => self
                .arena
                .pos_marker_ref(*id)
                .map(|p| (p.source_slice, p.templated_slice)),
            WorkNode::New { pos, .. } | WorkNode::CopiedContainer { pos, .. } => {
                self.resolve_new_pos(*pos)
            }
        }
    }

    fn first_leaf(&self, mut id: NodeId) -> NodeId {
        while let Some(&c) = self.arena.children(id).first() {
            id = c;
        }
        id
    }

    /// Mirrors the empty templated placeholder guard in
    /// `BaseSegment._position_segments` (issue #6261): a `placeholder` meta
    /// with empty `raw`, zero-length `templated_slice`, non-zero
    /// `source_slice`, and `block_type == "templated"` must be skipped when
    /// scanning forward for an end-point marker.
    fn is_empty_templated_placeholder(&self, id: NodeId) -> bool {
        let Some(pos) = self.arena.pos_marker_ref(id) else {
            return false;
        };
        self.arena.is_type(id, "placeholder")
            && self.arena.leaf_raw(id).is_empty()
            && pos.templated_slice.start == pos.templated_slice.stop
            && pos.source_slice.start != pos.source_slice.stop
            && self.arena.block_type(id).as_deref() == Some("templated")
    }

    /// Assign `(source_slice, templated_slice)` to any unpositioned
    /// [`WorkNode::New`] or [`WorkNode::CopiedContainer`] siblings in `buf`,
    /// mirroring the slice-inference part of `BaseSegment._position_segments`.
    pub(crate) fn position_new(
        &self,
        parent: NodeId,
        parent_loc: (usize, usize),
        buf: &mut [WorkNode],
    ) -> Result<(), FallbackReason> {
        if !buf.iter().any(|w| {
            matches!(
                w,
                WorkNode::New {
                    pos: NewPos::Unset,
                    ..
                } | WorkNode::CopiedContainer {
                    pos: NewPos::Unset,
                    ..
                }
            )
        }) {
            return Ok(());
        }

        // Mirrors `fix.py:244-249`: if an ancestor fix shifted `parent`'s
        // working_loc before recursing, Python's intermediate `_position_segments`
        // already shifted every original child of `parent` starting from
        // `parent_loc`. Compute those shifted working_locs only when needed.
        let parent_pos = self
            .arena
            .pos_marker_ref(parent)
            .ok_or(FallbackReason::MissingPositionMarker)?;
        let shifted_child_locs: Option<HashMap<NodeId, (usize, usize)>> =
            if parent_pos.working_loc() != parent_loc {
                let children = self.arena.children(parent);
                let mut map = HashMap::with_capacity(children.len());
                let mut loc = parent_loc;
                for &c in children {
                    map.insert(c, loc);
                    self.arena
                        .for_each_leaf_raw(c, &mut |raw| advance_working_loc(&mut loc, raw));
                }
                Some(map)
            } else {
                None
            };
        let child_working_loc = |id: NodeId, fallback: (usize, usize)| {
            shifted_child_locs
                .as_ref()
                .and_then(|m| m.get(&id).copied())
                .unwrap_or(fallback)
        };

        // Mirrors `inside_next_segment_flags`.
        let mut flags = vec![false; buf.len()];
        let mut next_start: Option<usize> = None;
        for idx in (0..buf.len()).rev() {
            let Some((_, templated)) = self.slices(&buf[idx]) else {
                continue;
            };
            if templated.start != templated.stop {
                next_start = Some(templated.start);
            } else if let Some(next) = next_start {
                flags[idx] = next < templated.start;
            }
        }

        for idx in 0..buf.len() {
            if !matches!(
                buf[idx],
                WorkNode::New {
                    pos: NewPos::Unset,
                    ..
                } | WorkNode::CopiedContainer {
                    pos: NewPos::Unset,
                    ..
                }
            ) {
                continue;
            }
            // Points are `(source_idx, templated_idx, working_loc)`.
            let mut start = if idx > 0 {
                let (source, templated) = self
                    .slices(&buf[idx - 1])
                    .ok_or(FallbackReason::MissingPositionMarker)?;
                (
                    source.stop,
                    templated.stop,
                    self.templated_file
                        .get_line_pos_of_char_pos(templated.stop, false),
                )
            } else {
                (
                    parent_pos.source_slice.start,
                    parent_pos.templated_slice.start,
                    parent_loc,
                )
            };

            let mut end = None;
            for fwd in idx + 1..buf.len() {
                if flags[fwd] {
                    continue;
                }
                end = Some(match &buf[fwd] {
                    WorkNode::Old(id) => {
                        if self.is_empty_templated_placeholder(*id) {
                            continue;
                        }
                        let leaf_pos = self
                            .arena
                            .pos_marker_ref(self.first_leaf(*id))
                            .ok_or(FallbackReason::MissingPositionMarker)?;
                        // Mirrors `BaseSegment._position_segments`:
                        // `end_point = fwd_seg.raw_segments[0].pos_marker.start_point_marker()`,
                        // whose `working_loc` reflects any ancestor shift already
                        // applied before recursing into `parent`. If an earlier
                        // fix changed the start of the segment, use the position
                        // where it started before that fix.
                        let fwd_start = self
                            .arena
                            .pos_marker_ref(*id)
                            .ok_or(FallbackReason::MissingPositionMarker)?
                            .templated_slice
                            .start;
                        if leaf_pos.templated_slice.start != fwd_start {
                            (
                                self.templated_file.templated_pos_to_source_pos(fwd_start),
                                fwd_start,
                                self.templated_file
                                    .get_line_pos_of_char_pos(fwd_start, false),
                            )
                        } else {
                            (
                                leaf_pos.source_slice.start,
                                fwd_start,
                                child_working_loc(*id, leaf_pos.working_loc()),
                            )
                        }
                    }
                    WorkNode::CopiedContainer {
                        from: id,
                        pos: NewPos::Anchor(anchor),
                    } => {
                        let leaf_pos = self
                            .arena
                            .pos_marker_ref(self.first_leaf(*id))
                            .ok_or(FallbackReason::MissingPositionMarker)?;
                        let fwd_start = self
                            .arena
                            .pos_marker_ref(*anchor)
                            .ok_or(FallbackReason::MissingPositionMarker)?
                            .templated_slice
                            .start;
                        if leaf_pos.templated_slice.start != fwd_start {
                            (
                                self.templated_file.templated_pos_to_source_pos(fwd_start),
                                fwd_start,
                                self.templated_file
                                    .get_line_pos_of_char_pos(fwd_start, false),
                            )
                        } else {
                            (
                                leaf_pos.source_slice.start,
                                fwd_start,
                                leaf_pos.working_loc(),
                            )
                        }
                    }
                    WorkNode::New {
                        pos: NewPos::Anchor(anchor),
                        ..
                    } => {
                        let anchor_pos = self
                            .arena
                            .pos_marker_ref(*anchor)
                            .ok_or(FallbackReason::MissingPositionMarker)?;
                        (
                            anchor_pos.source_slice.start,
                            anchor_pos.templated_slice.start,
                            child_working_loc(*anchor, anchor_pos.working_loc()),
                        )
                    }
                    WorkNode::New {
                        pos: NewPos::Unset, ..
                    }
                    | WorkNode::CopiedContainer {
                        pos: NewPos::Unset, ..
                    } => continue,
                    _ => return Err(FallbackReason::UnpositionedForwardSibling),
                });
                break;
            }

            if let Some(e) = end {
                if idx > 0 && flags[idx - 1] {
                    start = e;
                }
            }

            let new_pos = match end {
                Some(e) if start.2 != e.2 => NewPos::Assigned(
                    Slice {
                        start: start.0,
                        stop: e.0,
                    },
                    Slice {
                        start: start.1,
                        stop: e.1,
                    },
                ),
                _ => NewPos::Assigned(
                    Slice {
                        start: start.0,
                        stop: start.0,
                    },
                    Slice {
                        start: start.1,
                        stop: start.1,
                    },
                ),
            };
            match &mut buf[idx] {
                WorkNode::New { pos, .. } | WorkNode::CopiedContainer { pos, .. } => {
                    *pos = new_pos;
                }
                _ => {}
            }
        }
        Ok(())
    }
}
