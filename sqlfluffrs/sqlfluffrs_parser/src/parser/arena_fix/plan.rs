//! Pre-order materialization [`Plan`], shared Python↔Rust wire constants,
//! and iterative arena+plan emission.

use sqlfluffrs_types::PositionMarker;

use super::position::advance_working_loc;
use super::{FallbackReason, Fixer, NewLeafKind, WorkNode};
use crate::parser::arena::{Arena, NodeId};

/// Wire codes for inbound fix edit types (shared with Python via `RsFixPlan`).
#[repr(u8)]
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum WireEditType {
    Delete = 0,
    Replace = 1,
    CreateBefore = 2,
    CreateAfter = 3,
}

impl TryFrom<u8> for WireEditType {
    type Error = ();

    fn try_from(value: u8) -> Result<Self, Self::Error> {
        match value {
            0 => Ok(Self::Delete),
            1 => Ok(Self::Replace),
            2 => Ok(Self::CreateBefore),
            3 => Ok(Self::CreateAfter),
            _ => Err(()),
        }
    }
}

/// Wire codes for inbound leaf specs (shared with Python via `RsFixPlan`).
#[repr(u8)]
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum WireLeafSpec {
    Whitespace = 0,
    Newline = 1,
    EditAnchor = 2,
    CopyNode = 3,
    NewLeaf = 4,
}

impl TryFrom<u8> for WireLeafSpec {
    type Error = ();

    fn try_from(value: u8) -> Result<Self, Self::Error> {
        match value {
            0 => Ok(Self::Whitespace),
            1 => Ok(Self::Newline),
            2 => Ok(Self::EditAnchor),
            3 => Ok(Self::CopyNode),
            4 => Ok(Self::NewLeaf),
            _ => Err(()),
        }
    }
}

/// Wire opcodes in [`Plan::ops`]. Each instruction occupies 5 `i64` entries:
/// `[op, node_idx, child_count, working_line_no, working_line_pos]`.
#[repr(i64)]
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum PlanOp {
    /// Reuse unchanged old subtree `node_idx` (no descendant ops follow).
    ReuseSubtree = 0,
    /// Copy old leaf `node_idx` to the new working position.
    RepositionLeaf = 1,
    /// Copy old leaf `node_idx` edited to next `texts` entry at next 4 `slices`.
    EditLeaf = 2,
    /// Create new `WhitespaceSegment` with next `texts` entry at next 4 `slices`.
    NewWhitespace = 3,
    /// Create new `NewlineSegment` at next 4 `slices`.
    NewNewline = 4,
    /// Rebuild container `node_idx` with the next `child_count` nodes.
    RebuildContainer = 5,
    /// Copy old leaf `node_idx` at next 4 `slices`.
    CopyLeaf = 6,
    /// Copy freshly constructed Python leaf `new_leaves[node_idx]` at next 4 `slices`.
    NewLeaf = 7,
    /// Rebuild copied container `node_idx` with the next `child_count` nodes at next 4 `slices`.
    CopyContainer = 8,
}

/// Pre-order materialization plan for Python's `BaseSegment` tree.
#[derive(Default, Debug)]
pub struct Plan {
    /// Flattened 5-tuples: `[PlanOp, node_idx, child_count, line_no, line_pos]`.
    pub ops: Vec<i64>,
    pub texts: Vec<String>,
    /// Flattened 4-tuples: `[source_start, source_stop, templated_start, templated_stop]`.
    pub slices: Vec<usize>,
    pub raw: String,
}

impl Plan {
    #[inline]
    pub(crate) fn push_op(
        &mut self,
        op: PlanOp,
        node_idx: usize,
        child_count: usize,
        at: (usize, usize),
    ) {
        self.ops.extend([
            op as i64,
            node_idx as i64,
            child_count as i64,
            at.0 as i64,
            at.1 as i64,
        ]);
    }
}

enum EmitNode<'a> {
    Work(&'a WorkNode),
    Old(NodeId),
}

enum ChildSource<'a> {
    Work(&'a [WorkNode]),
    Old(&'a [NodeId]),
}

impl<'a> ChildSource<'a> {
    fn len(&self) -> usize {
        match self {
            Self::Work(slice) => slice.len(),
            Self::Old(slice) => slice.len(),
        }
    }

    fn get(&self, idx: usize) -> EmitNode<'a> {
        match self {
            Self::Work(slice) => EmitNode::Work(&slice[idx]),
            Self::Old(slice) => EmitNode::Old(slice[idx]),
        }
    }
}

struct ContainerFrame<'a> {
    new_id: NodeId,
    source: ChildSource<'a>,
    next_idx: usize,
    built_children: Vec<NodeId>,
}

impl<'a> Fixer<'a> {
    /// Emit a single node into `dst` and optionally `plan`, returning `(new_id, children_to_visit)`
    /// if the node is a rebuilt container whose children must be visited next.
    #[allow(clippy::too_many_arguments)]
    fn emit_one<'w>(
        &self,
        node: EmitNode<'w>,
        parent: Option<NodeId>,
        parent_idx: usize,
        loc: &mut (usize, usize),
        dst: &mut Arena,
        mut plan: Option<&mut Plan>,
        raw_out: &mut String,
    ) -> Result<(NodeId, Option<ChildSource<'w>>), FallbackReason>
    where
        'a: 'w,
    {
        let arena = self.arena;
        let at = *loc;

        match node {
            EmitNode::Old(id) | EmitNode::Work(&WorkNode::Old(id)) => {
                let pos = arena
                    .pos_marker_ref(id)
                    .ok_or(FallbackReason::MissingPositionMarker)?;
                if pos.working_loc() == at {
                    if let Some(p) = plan.as_deref_mut() {
                        p.push_op(PlanOp::ReuseSubtree, id.index(), 0, at);
                    }
                    arena.for_each_leaf_raw(id, &mut |raw| {
                        advance_working_loc(loc, raw);
                        raw_out.push_str(raw);
                    });
                    Ok((dst.copy_subtree_from(arena, id, parent, parent_idx), None))
                } else if arena.children(id).is_empty() {
                    if let Some(p) = plan.as_deref_mut() {
                        p.push_op(PlanOp::RepositionLeaf, id.index(), 0, at);
                    }
                    let raw = arena.leaf_raw(id);
                    advance_working_loc(loc, raw);
                    raw_out.push_str(raw);
                    let new_pos = pos.with_working_position(at.0, at.1);
                    Ok((
                        dst.alloc_from_existing(arena, id, Some(new_pos), None, parent, parent_idx),
                        None,
                    ))
                } else {
                    let kids = arena.children(id);
                    if let Some(p) = plan.as_deref_mut() {
                        p.push_op(PlanOp::RebuildContainer, id.index(), kids.len(), at);
                    }
                    let new_pos = pos.with_working_position(at.0, at.1);
                    let new_id =
                        dst.alloc_from_existing(arena, id, Some(new_pos), None, parent, parent_idx);
                    Ok((new_id, Some(ChildSource::Old(kids))))
                }
            }
            EmitNode::Work(WorkNode::New { kind, text, pos }) => {
                let (source, templated) = self
                    .resolve_new_pos(*pos)
                    .ok_or(FallbackReason::MissingPositionMarker)?;
                let pos_marker = PositionMarker::new(
                    source,
                    templated,
                    &self.templated_file,
                    Some(at.0),
                    Some(at.1),
                );
                if let Some(p) = plan.as_deref_mut() {
                    p.slices
                        .extend([source.start, source.stop, templated.start, templated.stop]);
                }
                advance_working_loc(loc, text);
                raw_out.push_str(text);

                let new_id = match kind {
                    NewLeafKind::Whitespace => {
                        if let Some(p) = plan.as_deref_mut() {
                            p.push_op(PlanOp::NewWhitespace, 0, 0, at);
                            p.texts.push(text.clone());
                        }
                        dst.alloc_raw_leaf(
                            self.whitespace.0.clone(),
                            self.whitespace.1.clone(),
                            self.whitespace.2.clone(),
                            text.clone(),
                            Some(pos_marker),
                            parent,
                            parent_idx,
                        )
                    }
                    NewLeafKind::Newline => {
                        if let Some(p) = plan.as_deref_mut() {
                            p.push_op(PlanOp::NewNewline, 0, 0, at);
                        }
                        dst.alloc_raw_leaf(
                            self.newline.0.clone(),
                            self.newline.1.clone(),
                            self.newline.2.clone(),
                            text.clone(),
                            Some(pos_marker),
                            parent,
                            parent_idx,
                        )
                    }
                    NewLeafKind::Edit(from) => {
                        if let Some(p) = plan.as_deref_mut() {
                            p.push_op(PlanOp::EditLeaf, from.index(), 0, at);
                            p.texts.push(text.clone());
                        }
                        dst.alloc_from_existing(
                            arena,
                            *from,
                            Some(pos_marker),
                            Some(text.clone()),
                            parent,
                            parent_idx,
                        )
                    }
                    NewLeafKind::Copy(from) => {
                        if let Some(p) = plan.as_deref_mut() {
                            p.push_op(PlanOp::CopyLeaf, from.index(), 0, at);
                        }
                        dst.alloc_from_existing(
                            arena,
                            *from,
                            Some(pos_marker),
                            None,
                            parent,
                            parent_idx,
                        )
                    }
                    NewLeafKind::Custom(idx) => {
                        let meta = &self.new_leaves[*idx];
                        if let Some(p) = plan.as_deref_mut() {
                            p.push_op(PlanOp::NewLeaf, *idx, 0, at);
                        }
                        dst.alloc_custom_raw_leaf(
                            meta.segment_class.clone(),
                            meta.segment_type.clone(),
                            meta.class_type.clone(),
                            meta.raw.clone(),
                            meta.instance_types.clone(),
                            meta.class_types.clone(),
                            meta.kwargs.clone(),
                            Some(pos_marker),
                            parent,
                            parent_idx,
                        )
                    }
                };
                Ok((new_id, None))
            }
            EmitNode::Work(WorkNode::Container { from, children }) => {
                if let Some(p) = plan.as_deref_mut() {
                    p.push_op(PlanOp::RebuildContainer, from.index(), children.len(), at);
                }
                let new_pos = arena
                    .pos_marker_ref(*from)
                    .ok_or(FallbackReason::MissingPositionMarker)?
                    .with_working_position(at.0, at.1);
                let new_id =
                    dst.alloc_from_existing(arena, *from, Some(new_pos), None, parent, parent_idx);
                Ok((new_id, Some(ChildSource::Work(children))))
            }
            EmitNode::Work(WorkNode::CopiedContainer { from, pos }) => {
                let (source, templated) = self
                    .resolve_new_pos(*pos)
                    .ok_or(FallbackReason::MissingPositionMarker)?;
                let pos_marker = PositionMarker::new(
                    source,
                    templated,
                    &self.templated_file,
                    Some(at.0),
                    Some(at.1),
                );
                let kids = arena.children(*from);
                if let Some(p) = plan {
                    p.slices
                        .extend([source.start, source.stop, templated.start, templated.stop]);
                    p.push_op(PlanOp::CopyContainer, from.index(), kids.len(), at);
                }
                let new_id = dst.alloc_from_existing(
                    arena,
                    *from,
                    Some(pos_marker),
                    None,
                    parent,
                    parent_idx,
                );
                Ok((new_id, Some(ChildSource::Old(kids))))
            }
        }
    }

    /// Iteratively emit the rebuilt tree directly into `dst` [`Arena`],
    /// optionally recording the pre-order Python materialization [`Plan`].
    pub(crate) fn emit_into(
        &self,
        root: &WorkNode,
        loc: &mut (usize, usize),
        dst: &mut Arena,
        mut plan: Option<&mut Plan>,
        raw_out: &mut String,
    ) -> Result<NodeId, FallbackReason> {
        let (root_id, root_children) = self.emit_one(
            EmitNode::Work(root),
            None,
            0,
            loc,
            dst,
            plan.as_deref_mut(),
            raw_out,
        )?;
        let mut stack: Vec<ContainerFrame<'_>> = Vec::new();
        if let Some(source) = root_children {
            let len = source.len();
            stack.push(ContainerFrame {
                new_id: root_id,
                source,
                next_idx: 0,
                built_children: Vec::with_capacity(len),
            });
        }

        while let Some(frame) = stack.last_mut() {
            if frame.next_idx >= frame.source.len() {
                let finished = stack.pop().expect("stack is non-empty");
                dst.set_children(finished.new_id, finished.built_children);
                continue;
            }
            let idx = frame.next_idx;
            frame.next_idx += 1;
            let parent_id = frame.new_id;
            let child_node = frame.source.get(idx);

            let (child_id, grandkids) = self.emit_one(
                child_node,
                Some(parent_id),
                idx,
                loc,
                dst,
                plan.as_deref_mut(),
                raw_out,
            )?;
            stack
                .last_mut()
                .expect("parent frame still on stack")
                .built_children
                .push(child_id);
            if let Some(source) = grandkids {
                let len = source.len();
                stack.push(ContainerFrame {
                    new_id: child_id,
                    source,
                    next_idx: 0,
                    built_children: Vec::with_capacity(len),
                });
            }
        }

        Ok(root_id)
    }
}
