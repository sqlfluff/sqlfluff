//! Apply leaf-anchored [`EditOp`] fixes directly on a parse [`Arena`],
//! mirroring Python's `sqlfluff.core.linter.fix.apply_fixes`.
//!
//! The source arena is never mutated. On success, [`Fixer::run`] produces:
//! 1. A fresh [`Arena`] built directly from the old arena (reusing unchanged
//!    subtrees without an intermediate `Node` tree).
//! 2. A compact pre-order [`Plan`] that lets Python materialize the new
//!    `BaseSegment` tree while reusing unchanged Python subtrees by index.
//!
//! Anything outside the supported leaf-edit subset returns `None`, allowing
//! the caller to fall back transparently to Python's `apply_fixes`.

use std::sync::Arc;

use hashbrown::{HashMap, HashSet};
use sqlfluffrs_types::{PositionMarker, Slice, TemplatedFile, Token};

use super::arena::{Arena, NodeId};

/// `(class_name, class_type, class_types)` metadata for a freshly inserted
/// leaf class (e.g. `WhitespaceSegment`, `NewlineSegment`).
pub(crate) type LeafClass = (String, String, Vec<String>);

/// A single leaf to insert or substitute as part of an [`EditOp`].
#[derive(Clone, Debug)]
pub(crate) enum LeafSpec {
    /// Insert a new `WhitespaceSegment(raw)`.
    Whitespace(String),
    /// Insert a new `NewlineSegment("\n")`.
    Newline,
    /// Replace/edit an existing leaf (`anchor.edit(raw)`), keeping its class.
    EditAnchor { from: NodeId, raw: String },
    /// Insert a copy of an existing leaf (e.g. relocating a comment).
    CopyNode(NodeId),
}

/// General edit operation anchored on a single leaf node, mirroring
/// `LintFix.edit_type` (`delete`, `replace`, `create_before`, `create_after`).
#[derive(Clone, Debug)]
pub(crate) enum EditOp {
    Delete,
    Replace(Vec<LeafSpec>),
    CreateBefore(Vec<LeafSpec>),
    CreateAfter(Vec<LeafSpec>),
}

impl EditOp {
    fn is_create_before(&self) -> bool {
        matches!(self, Self::CreateBefore(_))
    }

    fn is_create_after(&self) -> bool {
        matches!(self, Self::CreateAfter(_))
    }

    fn specs(&self) -> &[LeafSpec] {
        match self {
            Self::Delete => &[],
            Self::Replace(s) | Self::CreateBefore(s) | Self::CreateAfter(s) => s,
        }
    }

    /// True when this is a like-for-like single-leaf text edit on `anchor`,
    /// which preserves segment class types and does not need reparse validation
    /// (mirrors `fix.py:223-228`).
    fn is_like_for_like_replace(&self, anchor: NodeId) -> bool {
        matches!(
            self,
            Self::Replace(specs)
                if specs.len() == 1
                    && matches!(specs[0], LeafSpec::EditAnchor { from, .. } if from == anchor)
        )
    }
}

/// Wire opcodes in [`Plan::ops`]. Each instruction occupies 5 `i64` entries:
/// `[op, node_idx, child_count, working_line_no, working_line_pos]`.
#[repr(i64)]
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(crate) enum PlanOp {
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
}

/// Pre-order materialization plan for Python's `BaseSegment` tree.
#[derive(Default, Debug)]
pub(crate) struct Plan {
    /// Flattened 5-tuples: `[PlanOp, node_idx, child_count, line_no, line_pos]`.
    pub ops: Vec<i64>,
    pub texts: Vec<String>,
    /// Flattened 4-tuples: `[source_start, source_stop, templated_start, templated_stop]`.
    pub slices: Vec<usize>,
    pub raw: String,
}

impl Plan {
    #[inline]
    fn push_op(&mut self, op: PlanOp, node_idx: usize, child_count: usize, at: (usize, usize)) {
        self.ops.extend([
            op as i64,
            node_idx as i64,
            child_count as i64,
            at.0 as i64,
            at.1 as i64,
        ]);
    }
}

#[derive(Clone, Copy)]
enum NewLeafKind {
    Whitespace,
    Newline,
    Edit(NodeId),
    Copy(NodeId),
}

/// Intermediate tree node produced by [`Fixer::apply`] before final
/// working-position assignment and arena/plan emission.
enum WorkNode {
    /// Unchanged subtree from the source arena.
    Old(NodeId),
    /// Newly created or edited leaf. Starts with `pos: None` until
    /// `position_new` assigns its `(source_slice, templated_slice)`.
    New {
        kind: NewLeafKind,
        text: String,
        pos: Option<(Slice, Slice)>,
    },
    /// Rebuilt container whose children changed.
    Container {
        from: NodeId,
        children: Vec<WorkNode>,
    },
}

enum LeafRef<'w> {
    Old(NodeId),
    New(&'w WorkNode),
}

/// Callback that validates a rebuilt container's trimmed non-meta tokens
/// against `segment_class`'s grammar (`Some(true)` = valid, `Some(false)` =
/// invalid, `None` = decline and fall back to Python).
pub(crate) type ValidateFn<'a> = &'a mut dyn FnMut(&str, Vec<Token>, bool) -> Option<bool>;

pub(crate) struct Fixer<'a> {
    pub arena: &'a Arena,
    pub fixes: HashMap<NodeId, Vec<EditOp>>,
    /// Containers with at least one fix in their subtree.
    pub marked: HashSet<NodeId>,
    /// Segment class names with `can_start_end_non_code = True`.
    pub loose_ends: &'a HashSet<String>,
    pub whitespace: &'a LeafClass,
    pub newline: &'a LeafClass,
    pub templated_file: Arc<TemplatedFile>,
    pub validate: ValidateFn<'a>,
}

/// Mirrors `PositionMarker.infer_next_position`: advance `(line_no, line_pos)`
/// past `raw`.
fn advance_working_loc(loc: &mut (usize, usize), raw: &str) {
    match raw.rfind('\n') {
        Some(i) => {
            loc.0 += raw.matches('\n').count();
            loc.1 = raw[i + 1..].chars().count() + 1;
        }
        None => loc.1 += raw.chars().count(),
    }
}

/// Build the set of container `NodeId`s that have at least one fix beneath
/// them, so [`Fixer::apply`] skips untouched subtrees in O(1).
pub(crate) fn mark_ancestors(
    arena: &Arena,
    anchors: impl IntoIterator<Item = NodeId>,
) -> HashSet<NodeId> {
    let mut marked = HashSet::new();
    for id in anchors {
        let mut cur = arena.parent(id);
        while let Some(pid) = cur {
            if !marked.insert(pid) {
                break;
            }
            cur = arena.parent(pid);
        }
    }
    marked
}

impl Fixer<'_> {
    fn slices(&self, node: &WorkNode) -> Option<(Slice, Slice)> {
        match node {
            WorkNode::Old(id) | WorkNode::Container { from: id, .. } => self
                .arena
                .pos_marker_ref(*id)
                .map(|p| (p.source_slice, p.templated_slice)),
            WorkNode::New { pos, .. } => *pos,
        }
    }

    fn first_leaf(&self, mut id: NodeId) -> NodeId {
        while let Some(&c) = self.arena.children(id).first() {
            id = c;
        }
        id
    }

    fn is_code(&self, node: &WorkNode) -> bool {
        match node {
            WorkNode::Old(id) => self.arena.is_code(*id),
            WorkNode::New {
                kind: NewLeafKind::Edit(id) | NewLeafKind::Copy(id),
                ..
            } => self.arena.is_code(*id),
            WorkNode::New { .. } => false,
            WorkNode::Container { children, .. } => children.iter().any(|c| self.is_code(c)),
        }
    }

    /// Mirrors `BaseSegment._is_code_or_meta`.
    fn is_code_or_meta(&self, node: &WorkNode) -> bool {
        self.is_code(node) || matches!(node, WorkNode::Old(id) if self.arena.is_meta(*id))
    }

    /// Assign `(source_slice, templated_slice)` to any unpositioned
    /// [`WorkNode::New`] siblings in `buf`, mirroring the slice-inference part
    /// of `BaseSegment._position_segments`.
    fn position_new(
        &self,
        parent: NodeId,
        parent_loc: (usize, usize),
        child_loc: &HashMap<NodeId, (usize, usize)>,
        buf: &mut [WorkNode],
    ) -> Option<()> {
        if !buf
            .iter()
            .any(|w| matches!(w, WorkNode::New { pos: None, .. }))
        {
            return Some(());
        }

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
            if !matches!(buf[idx], WorkNode::New { pos: None, .. }) {
                continue;
            }
            // Points are `(source_idx, templated_idx, working_loc)`.
            let mut start = if idx > 0 {
                let (source, templated) = self.slices(&buf[idx - 1])?;
                (
                    source.stop,
                    templated.stop,
                    self.templated_file
                        .get_line_pos_of_char_pos(templated.stop, false),
                )
            } else {
                let p = self.arena.pos_marker_ref(parent)?;
                (p.source_slice.start, p.templated_slice.start, parent_loc)
            };

            let mut end = None;
            for fwd in idx + 1..buf.len() {
                if flags[fwd] {
                    continue;
                }
                let (p, loc) = match &buf[fwd] {
                    WorkNode::Old(id) => (
                        self.arena.pos_marker_ref(self.first_leaf(*id))?,
                        *child_loc.get(id)?,
                    ),
                    WorkNode::New { pos: None, .. } => continue,
                    _ => return None,
                };
                end = Some((p.source_slice.start, p.templated_slice.start, loc));
                break;
            }

            if let Some(e) = end {
                if idx > 0 && flags[idx - 1] {
                    start = e;
                }
            }

            let new_pos = match end {
                Some(e) if start.2 != e.2 => (
                    Slice {
                        start: start.0,
                        stop: e.0,
                    },
                    Slice {
                        start: start.1,
                        stop: e.1,
                    },
                ),
                _ => (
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
            if let WorkNode::New { pos, .. } = &mut buf[idx] {
                *pos = Some(new_pos);
            }
        }
        Some(())
    }

    fn collect_leaves<'w>(&self, node: &'w WorkNode, out: &mut Vec<LeafRef<'w>>) {
        match node {
            WorkNode::Old(id) => {
                out.extend(self.arena.raw_segments(*id).into_iter().map(LeafRef::Old));
            }
            WorkNode::Container { children, .. } => {
                for c in children {
                    self.collect_leaves(c, out);
                }
            }
            new_leaf => out.push(LeafRef::New(new_leaf)),
        }
    }

    fn leaf_to_validation_token(&self, leaf: &LeafRef<'_>) -> Option<Token> {
        let from_old = |id: NodeId, raw: String| {
            let ct_set: Arc<HashSet<String>> =
                Arc::new(self.arena.class_types(id).iter().cloned().collect());
            Token::for_validation(
                raw,
                self.arena.class_type(id),
                ct_set,
                self.arena.instance_types_arc(id).as_ref().clone(),
                self.arena.is_code(id),
                self.arena.is_whitespace(id),
                self.arena.is_comment(id),
            )
        };

        match leaf {
            LeafRef::Old(id) => Some(from_old(*id, self.arena.raw(*id))),
            LeafRef::New(WorkNode::New { kind, text, .. }) => Some(match kind {
                NewLeafKind::Edit(id) | NewLeafKind::Copy(id) => from_old(*id, text.clone()),
                NewLeafKind::Whitespace | NewLeafKind::Newline => {
                    let class = if matches!(kind, NewLeafKind::Newline) {
                        self.newline
                    } else {
                        self.whitespace
                    };
                    let ct_set: Arc<HashSet<String>> = Arc::new(class.2.iter().cloned().collect());
                    Token::for_validation(
                        text.clone(),
                        class.1.clone(),
                        ct_set,
                        Vec::new(),
                        false,
                        true,
                        false,
                    )
                }
            }),
            LeafRef::New(_) => None,
        }
    }

    /// Mirrors `BaseSegment.validate_segment_with_reparse` for a rebuilt
    /// container.
    fn validate_container(&mut self, node: &WorkNode) -> Option<bool> {
        let WorkNode::Container { from, .. } = node else {
            return None;
        };
        let name = self.arena.segment_class(*from)?;
        let mut leaves = Vec::new();
        self.collect_leaves(node, &mut leaves);

        let is_meta = |l: &LeafRef<'_>| matches!(l, LeafRef::Old(id) if self.arena.is_meta(*id));
        let is_code = |l: &LeafRef<'_>| match l {
            LeafRef::Old(id) => self.arena.is_code(*id),
            LeafRef::New(w) => self.is_code(w),
        };

        let content: Vec<&LeafRef<'_>> = leaves.iter().filter(|l| !is_meta(l)).collect();
        let Some(first) = content.iter().position(|l| is_code(l)) else {
            // Only non-code left: valid only if the class allows empty/non-code ends.
            return self.loose_ends.contains(&name).then_some(true);
        };
        let last = content.iter().rposition(|l| is_code(l))?;
        let tokens: Vec<Token> = content[first..=last]
            .iter()
            .map(|l| self.leaf_to_validation_token(l))
            .collect::<Option<Vec<_>>>()?;

        let has_opening_unparsables = self.arena.descendant_type_set(*from).contains("unparsable");
        (self.validate)(&name, tokens, has_opening_unparsables)
    }

    fn push_leaf_spec(
        &self,
        spec: &LeafSpec,
        anchor: NodeId,
        is_replace: bool,
        consumed_pos: &mut bool,
        buf: &mut Vec<WorkNode>,
    ) {
        match spec {
            LeafSpec::Whitespace(text) => buf.push(WorkNode::New {
                kind: NewLeafKind::Whitespace,
                text: text.clone(),
                pos: None,
            }),
            LeafSpec::Newline => buf.push(WorkNode::New {
                kind: NewLeafKind::Newline,
                text: "\n".to_string(),
                pos: None,
            }),
            LeafSpec::EditAnchor { from, raw } => {
                // Mirror `fix.py:215-217`: if a replace keeps the anchor's
                // raw text, it keeps the original position marker.
                if is_replace
                    && !*consumed_pos
                    && *from == anchor
                    && raw == self.arena.leaf_raw(anchor)
                {
                    *consumed_pos = true;
                    buf.push(WorkNode::Old(anchor));
                } else {
                    buf.push(WorkNode::New {
                        kind: NewLeafKind::Edit(*from),
                        text: raw.clone(),
                        pos: None,
                    });
                }
            }
            LeafSpec::CopyNode(src) => {
                let raw = self.arena.leaf_raw(*src).to_string();
                if is_replace
                    && !*consumed_pos
                    && *src == anchor
                    && raw == self.arena.leaf_raw(anchor)
                {
                    *consumed_pos = true;
                    buf.push(WorkNode::Old(anchor));
                } else {
                    buf.push(WorkNode::New {
                        kind: NewLeafKind::Copy(*src),
                        text: raw,
                        pos: None,
                    });
                }
            }
        }
    }

    /// Recursively apply fixes inside container `id`. Returns `(rebuilt,
    /// ejected_before, ejected_after, validated)`.
    fn apply(
        &mut self,
        id: NodeId,
        at: (usize, usize),
    ) -> Option<(WorkNode, Vec<WorkNode>, Vec<WorkNode>, bool)> {
        let arena = self.arena;
        let mut buf: Vec<WorkNode> = Vec::with_capacity(arena.children(id).len() + 2);
        let mut requires_validate = false;
        let mut applied = false;

        for &child in arena.children(id) {
            let Some(mut ops) = self.fixes.remove(&child) else {
                buf.push(WorkNode::Old(child));
                continue;
            };
            applied = true;
            let single = ops.len() == 1;
            if ops.len() == 2 && ops[0].is_create_after() {
                // `create_before` + `create_after` pair: apply `create_before` first.
                ops.reverse();
            }
            for op in &ops {
                if !op.is_like_for_like_replace(child) {
                    requires_validate = true;
                }
                if op.is_create_after() && single {
                    buf.push(WorkNode::Old(child));
                }
                let is_replace = matches!(op, EditOp::Replace(_));
                let mut consumed_pos = false;
                for spec in op.specs() {
                    self.push_leaf_spec(spec, child, is_replace, &mut consumed_pos, &mut buf);
                }
                if op.is_create_before() {
                    buf.push(WorkNode::Old(child));
                }
            }
        }

        if applied {
            let mut child_loc = HashMap::new();
            let mut loc = at;
            for &child in arena.children(id) {
                child_loc.insert(child, loc);
                advance_working_loc(&mut loc, &arena.raw(child));
            }
            self.position_new(id, at, &child_loc, &mut buf)?;
        }

        // Recurse only into children marked as containing fixes.
        let queue = std::mem::take(&mut buf);
        let mut loc = at;
        for w in queue {
            match w {
                WorkNode::Old(child) => {
                    let child_at = loc;
                    advance_working_loc(&mut loc, &arena.raw(child));
                    if self.marked.contains(&child) {
                        let (new_child, before, after, validated) = self.apply(child, child_at)?;
                        buf.extend(before);
                        buf.push(new_child);
                        buf.extend(after);
                        requires_validate |= !validated;
                    } else {
                        buf.push(WorkNode::Old(child));
                    }
                }
                other => {
                    if let WorkNode::New { text, .. } = &other {
                        advance_working_loc(&mut loc, text);
                    }
                    buf.push(other);
                }
            }
        }

        // Trim non-code ejected to either end if this container disallows it.
        let (mut before, mut after) = (Vec::new(), Vec::new());
        let class = arena.segment_class(id)?;
        if !self.loose_ends.contains(&class) {
            let start = buf
                .iter()
                .position(|w| self.is_code_or_meta(w))
                .unwrap_or(buf.len());
            before = buf.drain(..start).collect();
            let end = buf
                .iter()
                .rposition(|w| self.is_code_or_meta(w))
                .map_or(0, |i| i + 1);
            after = buf.drain(end..).collect();
        }
        if buf.is_empty() {
            return None;
        }

        let rebuilt = WorkNode::Container {
            from: id,
            children: buf,
        };
        let mut validated = true;
        if requires_validate {
            if arena.descendant_type_set(id).contains("unparsable")
                || arena.is_type(id, "unparsable")
            {
                // Leave unparsable-section policy (`fix_even_unparsable`) to Python.
                return None;
            }
            validated = self.validate_container(&rebuilt)?;
        }
        Some((rebuilt, before, after, validated))
    }

    /// Emit the rebuilt tree directly into `dst` [`Arena`] while recording the
    /// pre-order Python materialization [`Plan`].
    fn emit_into(
        &self,
        node: &WorkNode,
        parent: Option<NodeId>,
        parent_idx: usize,
        loc: &mut (usize, usize),
        dst: &mut Arena,
        plan: &mut Plan,
    ) -> Option<NodeId> {
        let arena = self.arena;
        let at = *loc;

        match node {
            WorkNode::Old(id) => {
                let pos = arena.pos_marker_ref(*id)?;
                if pos.working_loc() == at {
                    plan.push_op(PlanOp::ReuseSubtree, id.index(), 0, at);
                    let raw = arena.raw(*id);
                    advance_working_loc(loc, &raw);
                    plan.raw.push_str(&raw);
                    Some(dst.copy_subtree_from(arena, *id, parent, parent_idx))
                } else if arena.children(*id).is_empty() {
                    plan.push_op(PlanOp::RepositionLeaf, id.index(), 0, at);
                    let raw = arena.leaf_raw(*id);
                    advance_working_loc(loc, raw);
                    plan.raw.push_str(raw);
                    let new_pos = pos.with_working_position(at.0, at.1);
                    Some(dst.alloc_from_existing(
                        arena,
                        *id,
                        Some(new_pos),
                        None,
                        parent,
                        parent_idx,
                    ))
                } else {
                    let kids = arena.children(*id);
                    plan.push_op(PlanOp::RebuildContainer, id.index(), kids.len(), at);
                    let new_pos = pos.with_working_position(at.0, at.1);
                    let new_id = dst.alloc_from_existing(
                        arena,
                        *id,
                        Some(new_pos),
                        None,
                        parent,
                        parent_idx,
                    );
                    let mut new_children = Vec::with_capacity(kids.len());
                    for (i, &c) in kids.iter().enumerate() {
                        new_children.push(self.emit_into(
                            &WorkNode::Old(c),
                            Some(new_id),
                            i,
                            loc,
                            dst,
                            plan,
                        )?);
                    }
                    dst.set_children(new_id, new_children);
                    Some(new_id)
                }
            }
            WorkNode::New { kind, text, pos } => {
                let (source, templated) = (*pos)?;
                let pos_marker = PositionMarker::new(
                    source,
                    templated,
                    &self.templated_file,
                    Some(at.0),
                    Some(at.1),
                );
                plan.slices
                    .extend([source.start, source.stop, templated.start, templated.stop]);
                advance_working_loc(loc, text);
                plan.raw.push_str(text);

                match kind {
                    NewLeafKind::Whitespace => {
                        plan.push_op(PlanOp::NewWhitespace, 0, 0, at);
                        plan.texts.push(text.clone());
                        Some(dst.alloc_raw_leaf(
                            self.whitespace.0.clone(),
                            self.whitespace.1.clone(),
                            self.whitespace.2.clone(),
                            text.clone(),
                            Some(pos_marker),
                            parent,
                            parent_idx,
                        ))
                    }
                    NewLeafKind::Newline => {
                        plan.push_op(PlanOp::NewNewline, 0, 0, at);
                        Some(dst.alloc_raw_leaf(
                            self.newline.0.clone(),
                            self.newline.1.clone(),
                            self.newline.2.clone(),
                            text.clone(),
                            Some(pos_marker),
                            parent,
                            parent_idx,
                        ))
                    }
                    NewLeafKind::Edit(from) => {
                        plan.push_op(PlanOp::EditLeaf, from.index(), 0, at);
                        plan.texts.push(text.clone());
                        Some(dst.alloc_from_existing(
                            arena,
                            *from,
                            Some(pos_marker),
                            Some(text.clone()),
                            parent,
                            parent_idx,
                        ))
                    }
                    NewLeafKind::Copy(from) => {
                        plan.push_op(PlanOp::CopyLeaf, from.index(), 0, at);
                        Some(dst.alloc_from_existing(
                            arena,
                            *from,
                            Some(pos_marker),
                            None,
                            parent,
                            parent_idx,
                        ))
                    }
                }
            }
            WorkNode::Container { from, children } => {
                plan.push_op(PlanOp::RebuildContainer, from.index(), children.len(), at);
                let new_pos = arena
                    .pos_marker_ref(*from)?
                    .with_working_position(at.0, at.1);
                let new_id =
                    dst.alloc_from_existing(arena, *from, Some(new_pos), None, parent, parent_idx);
                let mut new_children = Vec::with_capacity(children.len());
                for (i, c) in children.iter().enumerate() {
                    new_children.push(self.emit_into(c, Some(new_id), i, loc, dst, plan)?);
                }
                dst.set_children(new_id, new_children);
                Some(new_id)
            }
        }
    }

    /// Run all fixes and emit `(new_arena, plan)`. Returns `None` if any fix
    /// fails validation or falls outside the supported subset.
    pub(crate) fn run(mut self) -> Option<(Arena, Plan)> {
        let root = self.arena.root();
        let start_loc = self.arena.pos_marker_ref(root)?.working_loc();
        let (rebuilt, before, after, validated) = self.apply(root, start_loc)?;
        if !validated || !before.is_empty() || !after.is_empty() || !self.fixes.is_empty() {
            return None;
        }
        let mut loc = start_loc;
        let mut dst = Arena::with_capacity(self.arena.len());
        let mut plan = Plan::default();
        let new_root = self.emit_into(&rebuilt, None, 0, &mut loc, &mut dst, &mut plan)?;
        dst.set_root(new_root);
        Some((dst, plan))
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::parser::types::{Node, RawSegmentKwargs};

    fn make_raw(
        class: &str,
        seg_type: &str,
        raw: &str,
        start: usize,
        stop: usize,
        line: usize,
        col: usize,
        tf: &Arc<TemplatedFile>,
    ) -> Node {
        Node::new_raw(
            class.to_string(),
            seg_type.to_string(),
            raw.to_string(),
            Some(PositionMarker::new(
                Slice { start, stop },
                Slice { start, stop },
                tf,
                Some(line),
                Some(col),
            )),
            vec![seg_type.to_string()],
            RawSegmentKwargs::default(),
        )
    }

    fn sample_arena() -> (Arena, Arc<TemplatedFile>) {
        let sql = "select  a";
        let tf = Arc::new(TemplatedFile::new(
            sql.to_string(),
            "<test>".to_string(),
            None,
            None,
            None,
        ));
        let sel = make_raw("KeywordSegment", "keyword", "select", 0, 6, 1, 1, &tf);
        let ws = make_raw("WhitespaceSegment", "whitespace", "  ", 6, 8, 1, 7, &tf);
        let col = make_raw(
            "NakedIdentifierSegment",
            "naked_identifier",
            "a",
            8,
            9,
            1,
            9,
            &tf,
        );
        let file = Node::Segment {
            segment_class: "FileSegment".into(),
            segment_type: Some("file".into()),
            pos_marker: Some(PositionMarker::new(
                Slice { start: 0, stop: 9 },
                Slice { start: 0, stop: 9 },
                &tf,
                Some(1),
                Some(1),
            )),
            class_types: vec!["file".to_string()],
            children: vec![sel, ws, col],
        };
        (Arena::from_node(&file), tf)
    }

    #[test]
    fn like_for_like_replace_skips_validation_and_updates_positions() {
        let (arena, tf) = sample_arena();
        let leaves = arena.raw_segments(arena.root());
        let sel_id = leaves[0];
        let ws_id = leaves[1];

        let mut fixes = HashMap::new();
        fixes.insert(
            sel_id,
            vec![EditOp::Replace(vec![LeafSpec::EditAnchor {
                from: sel_id,
                raw: "SELECT".to_string(),
            }])],
        );
        fixes.insert(
            ws_id,
            vec![EditOp::Replace(vec![LeafSpec::EditAnchor {
                from: ws_id,
                raw: " ".to_string(),
            }])],
        );
        let marked = mark_ancestors(&arena, fixes.keys().copied());
        let loose_ends = HashSet::from(["FileSegment".to_string()]);
        let ws_cls = (
            "WhitespaceSegment".to_string(),
            "whitespace".to_string(),
            vec![
                "whitespace".to_string(),
                "raw".to_string(),
                "base".to_string(),
            ],
        );
        let nl_cls = (
            "NewlineSegment".to_string(),
            "newline".to_string(),
            vec!["newline".to_string(), "raw".to_string(), "base".to_string()],
        );
        let mut validated_called = false;
        let mut validate = |_: &str, _: Vec<Token>, _: bool| -> Option<bool> {
            validated_called = true;
            Some(true)
        };
        let (new_arena, plan) = Fixer {
            arena: &arena,
            fixes,
            marked,
            loose_ends: &loose_ends,
            whitespace: &ws_cls,
            newline: &nl_cls,
            templated_file: tf,
            validate: &mut validate,
        }
        .run()
        .expect("fixes should succeed");

        assert!(!validated_called);
        assert_eq!(plan.raw, "SELECT a");
        assert_eq!(new_arena.raw(new_arena.root()), "SELECT a");
        let new_leaves = new_arena.raw_segments(new_arena.root());
        assert_eq!(
            new_arena.pos_marker(new_leaves[2]).unwrap().working_loc(),
            (1, 8)
        );
    }

    #[test]
    fn delete_triggers_validation_and_rejects_on_false() {
        let (arena, tf) = sample_arena();
        let ws_id = arena.raw_segments(arena.root())[1];
        let mut fixes = HashMap::new();
        fixes.insert(ws_id, vec![EditOp::Delete]);
        let marked = mark_ancestors(&arena, fixes.keys().copied());
        let loose_ends = HashSet::from(["FileSegment".to_string()]);
        let ws_cls = (
            "WhitespaceSegment".into(),
            "whitespace".into(),
            vec!["whitespace".into()],
        );
        let nl_cls = (
            "NewlineSegment".into(),
            "newline".into(),
            vec!["newline".into()],
        );
        let mut validate = |_: &str, _: Vec<Token>, _: bool| -> Option<bool> { Some(false) };

        let result = Fixer {
            arena: &arena,
            fixes,
            marked,
            loose_ends: &loose_ends,
            whitespace: &ws_cls,
            newline: &nl_cls,
            templated_file: tf,
            validate: &mut validate,
        }
        .run();

        assert!(result.is_none());
    }

    #[test]
    fn create_before_and_after_with_copy_node_emit_expected_raw() {
        let (arena, tf) = sample_arena();
        let leaves = arena.raw_segments(arena.root());
        let sel_id = leaves[0];
        let col_id = leaves[2];

        let mut fixes = HashMap::new();
        fixes.insert(
            col_id,
            vec![
                EditOp::CreateAfter(vec![LeafSpec::Newline]),
                EditOp::CreateBefore(vec![
                    LeafSpec::CopyNode(sel_id),
                    LeafSpec::Whitespace(" ".to_string()),
                ]),
            ],
        );
        let marked = mark_ancestors(&arena, fixes.keys().copied());
        let loose_ends = HashSet::from(["FileSegment".to_string()]);
        let ws_cls = (
            "WhitespaceSegment".into(),
            "whitespace".into(),
            vec!["whitespace".into()],
        );
        let nl_cls = (
            "NewlineSegment".into(),
            "newline".into(),
            vec!["newline".into()],
        );
        let mut validate = |_: &str, _: Vec<Token>, _: bool| -> Option<bool> { Some(true) };

        let (new_arena, plan) = Fixer {
            arena: &arena,
            fixes,
            marked,
            loose_ends: &loose_ends,
            whitespace: &ws_cls,
            newline: &nl_cls,
            templated_file: tf,
            validate: &mut validate,
        }
        .run()
        .expect("create_before/create_after should succeed");

        assert_eq!(plan.raw, "select  select a\n");
        assert_eq!(new_arena.raw(new_arena.root()), "select  select a\n");
    }
}
