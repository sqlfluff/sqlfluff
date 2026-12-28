//! Apply leaf-anchored [`EditOp`] fixes directly on a parse [`Arena`],
//! mirroring Python's `sqlfluff.core.linter.fix.apply_fixes`.
//!
//! The source arena is never mutated. On success, [`Fixer::run`] produces:
//! 1. A fresh [`Arena`] built directly from the old arena (reusing unchanged
//!    subtrees without an intermediate `Node` tree).
//! 2. A compact pre-order [`Plan`] that lets Python materialize the new
//!    `BaseSegment` tree while reusing unchanged Python subtrees by index.
//!
//! Anything outside the supported leaf-edit subset returns a diagnosable
//! [`FallbackReason`], allowing the caller to fall back transparently to
//! Python's `apply_fixes` (or propagate parse-limit errors).

pub(crate) mod plan;
mod position;

use std::sync::Arc;

use hashbrown::{HashMap, HashSet};
use sqlfluffrs_types::{Slice, TemplatedFile, Token};

pub use plan::{Plan, PlanOp, WireEditType, WireLeafSpec};
use position::advance_working_loc;

use super::arena::{Arena, NodeId};
use super::types::{ParseError, RawSegmentKwargs};

/// `(class_name, class_type, class_types)` metadata for a freshly inserted
/// leaf class (e.g. `WhitespaceSegment`, `NewlineSegment`).
pub type LeafClass = (String, String, Vec<String>);

/// Metadata describing an arbitrary freshly constructed Python `RawSegment`
/// passed in `fix.edit` (e.g. `KeywordSegment`, `IdentifierSegment`,
/// `LiteralSegment`, `SymbolSegment`).
#[derive(Clone, Debug)]
pub struct NewLeafMeta {
    pub segment_class: String,
    pub segment_type: String,
    pub class_type: String,
    pub raw: String,
    pub instance_types: Vec<String>,
    pub class_types: Vec<String>,
    pub is_code: bool,
    pub is_whitespace: bool,
    pub is_comment: bool,
    pub kwargs: RawSegmentKwargs,
}

/// Why [`Fixer::run`] declined to apply fixes on the Rust arena.
#[derive(Debug)]
pub enum FallbackReason {
    /// A node lacked a `PositionMarker` needed for slice/working-loc inference.
    MissingPositionMarker,
    /// A node lacked a `segment_class` name.
    MissingSegmentClass,
    /// Forward sibling during slice inference was an unexpected positioned node.
    UnpositionedForwardSibling,
    /// A container had no children left after trimming non-code ends.
    EmptyContainerAfterTrim,
    /// A container (or its descendants) is already unparsable; leave
    /// `fix_even_unparsable` policy to Python.
    UnparsableRegion,
    /// Reparse validation declined (e.g. grammar not found in Rust tables).
    ValidationDeclined,
    /// Reparse validation rejected the rebuilt tree as invalid.
    ValidationFailed,
    /// Root container ejected leading/trailing non-code segments.
    RootEjectedNonCode,
    /// One or more requested fixes were never matched during traversal.
    UnconsumedFixes,
    /// Reparse validation hit a hard parse error (e.g. `max_parse_nodes`).
    ParseLimitExceeded(ParseError),
}

/// A single leaf to insert or substitute as part of an [`EditOp`].
#[derive(Clone, Debug, PartialEq, Eq)]
pub enum LeafSpec {
    /// Insert a new `WhitespaceSegment(raw)`.
    Whitespace(String),
    /// Insert a new `NewlineSegment("\n")`.
    Newline,
    /// Replace/edit an existing leaf (`anchor.edit(raw)`), keeping its class.
    EditAnchor { from: NodeId, raw: String },
    /// Insert a copy of an existing leaf (e.g. relocating a comment).
    CopyNode(NodeId),
    /// Insert a freshly constructed Python `RawSegment` at `new_leaves[idx]`.
    NewLeaf(usize),
}

/// General edit operation anchored on a single leaf node, mirroring
/// `LintFix.edit_type` (`delete`, `replace`, `create_before`, `create_after`).
#[derive(Clone, Debug, PartialEq, Eq)]
pub enum EditOp {
    Delete,
    Replace(Vec<LeafSpec>),
    CreateBefore(Vec<LeafSpec>),
    CreateAfter(Vec<LeafSpec>),
}

impl EditOp {
    pub(crate) fn is_create_before(&self) -> bool {
        matches!(self, Self::CreateBefore(_))
    }

    pub(crate) fn is_create_after(&self) -> bool {
        matches!(self, Self::CreateAfter(_))
    }

    fn specs(&self) -> &[LeafSpec] {
        match self {
            Self::Delete => &[],
            Self::Replace(s) | Self::CreateBefore(s) | Self::CreateAfter(s) => s,
        }
    }
}

/// Mirror `BaseRule._choose_anchor_segment(..., filter_meta=False)` on the
/// arena: for `CreateBefore` / `CreateAfter`, walk up ancestors while the
/// parent does not allow non-code ends (`!loose_ends.contains(class)`) and
/// `cur` is its first (resp. last) child.
pub fn hoist_anchor(
    arena: &Arena,
    anchor: NodeId,
    edit_type: WireEditType,
    loose_ends: &HashSet<String>,
) -> NodeId {
    let is_before = match edit_type {
        WireEditType::CreateBefore => true,
        WireEditType::CreateAfter => false,
        WireEditType::Delete | WireEditType::Replace => return anchor,
    };
    let mut cur = anchor;
    while let Some(parent) = arena.parent(cur) {
        if let Some(cls) = arena.segment_class(parent) {
            if loose_ends.contains(cls) {
                break;
            }
        }
        let children = arena.children(parent);
        let matches_edge = if is_before {
            children.first() == Some(&cur)
        } else {
            children.last() == Some(&cur)
        };
        if matches_edge {
            cur = parent;
        } else {
            break;
        }
    }
    cur
}

#[derive(Default)]
struct ValidationCache {
    by_class_types: HashMap<Arc<Vec<String>>, Arc<HashSet<String>>>,
    ws: Option<Arc<HashSet<String>>>,
    nl: Option<Arc<HashSet<String>>>,
}

#[derive(Clone, Copy)]
pub(crate) enum NewLeafKind {
    Whitespace,
    Newline,
    Edit(NodeId),
    Copy(NodeId),
    Custom(usize),
}

/// Position state of a newly created leaf or copied container before and after
/// [`Fixer::position_new`].
#[derive(Clone, Copy)]
pub(crate) enum NewPos {
    /// Needs slice inference in `position_new`.
    Unset,
    /// Inherited `anchor.pos_marker` via a raw-matching `replace` (`fix.py:215-217`).
    Anchor(NodeId),
    /// Slices assigned by `position_new`.
    Assigned(Slice, Slice),
}

/// Intermediate tree node produced by [`Fixer::apply`] before final
/// working-position assignment and arena/plan emission.
pub(crate) enum WorkNode {
    /// Unchanged subtree from the source arena.
    Old(NodeId),
    /// Newly created or edited leaf. Starts with `NewPos::Unset` (or
    /// `NewPos::Anchor` on a raw-matching replace) until `position_new` assigns
    /// its `(source_slice, templated_slice)`.
    New {
        kind: NewLeafKind,
        text: String,
        pos: NewPos,
    },
    /// Rebuilt container whose children changed.
    Container {
        from: NodeId,
        children: Vec<WorkNode>,
    },
    /// Relocated existing container subtree (e.g. `LintFix.replace` copying an
    /// existing container). Mirrors `LintFix.__init__` clearing `pos_marker` on
    /// top-level edit segments while leaving descendant positions intact: starts
    /// with `NewPos::Unset` (or `NewPos::Anchor` on a raw-matching replace)
    /// until `position_new` assigns its `(source_slice, templated_slice)`.
    CopiedContainer { from: NodeId, pos: NewPos },
}

enum LeafRef<'w> {
    Old(NodeId),
    New(&'w WorkNode),
}

/// Callback that validates a rebuilt container's trimmed non-meta tokens
/// against `segment_class`'s grammar:
/// - `Ok(Some(true))` = valid
/// - `Ok(Some(false))` = invalid
/// - `Ok(None)` = decline and fall back to Python
/// - `Err(ParseError)` = hard parse limit exceeded
pub type ValidateFn<'a> =
    &'a mut dyn FnMut(&str, Vec<Token>, bool) -> Result<Option<bool>, ParseError>;

pub struct Fixer<'a> {
    pub arena: &'a Arena,
    pub fixes: HashMap<NodeId, Vec<EditOp>>,
    /// Containers with at least one fix in their subtree.
    pub marked: HashSet<NodeId>,
    /// Segment class names with `can_start_end_non_code = True`.
    pub loose_ends: &'a HashSet<String>,
    /// Segment class names without a `match_grammar` attribute (e.g.
    /// `BracketedSegment`), mirroring `hasattr(new_seg, "match_grammar")` in
    /// `fix.py`.
    pub no_match_grammar: &'a HashSet<String>,
    pub whitespace: &'a LeafClass,
    pub newline: &'a LeafClass,
    /// Freshly constructed `RawSegment` metadata referenced by `LeafSpec::NewLeaf`.
    pub new_leaves: &'a [NewLeafMeta],
    pub templated_file: Arc<TemplatedFile>,
    pub validate: ValidateFn<'a>,
}

/// Build the set of container `NodeId`s that have at least one fix beneath
/// them, so [`Fixer::run`] skips untouched subtrees in O(1).
pub fn mark_ancestors(arena: &Arena, anchors: impl IntoIterator<Item = NodeId>) -> HashSet<NodeId> {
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
    /// True when `op` is a like-for-like single-leaf text edit on `anchor`,
    /// which preserves segment class types and does not need reparse validation
    /// (mirrors `fix.py:223-228`).
    fn is_like_for_like_replace(&self, op: &EditOp, anchor: NodeId) -> bool {
        let EditOp::Replace(specs) = op else {
            return false;
        };
        let [spec] = specs.as_slice() else {
            return false;
        };
        let same_class_types = |expected: &[String]| {
            let anchor_types = self.arena.class_types(anchor);
            expected.len() == anchor_types.len()
                && expected.iter().all(|t| anchor_types.contains(t))
        };
        match spec {
            LeafSpec::EditAnchor { from, .. } => *from == anchor,
            LeafSpec::CopyNode(src) => same_class_types(self.arena.class_types(*src).as_ref()),
            LeafSpec::NewLeaf(idx) => self
                .new_leaves
                .get(*idx)
                .is_some_and(|meta| same_class_types(&meta.class_types)),
            LeafSpec::Whitespace(_) => {
                self.arena.children(anchor).is_empty() && same_class_types(&self.whitespace.2)
            }
            LeafSpec::Newline => {
                self.arena.children(anchor).is_empty() && same_class_types(&self.newline.2)
            }
        }
    }

    fn is_code(&self, node: &WorkNode) -> bool {
        match node {
            WorkNode::Old(id) | WorkNode::CopiedContainer { from: id, .. } => {
                self.arena.is_code(*id)
            }
            WorkNode::New {
                kind: NewLeafKind::Edit(id) | NewLeafKind::Copy(id),
                ..
            } => self.arena.is_code(*id),
            WorkNode::New {
                kind: NewLeafKind::Custom(idx),
                ..
            } => self.new_leaves[*idx].is_code,
            WorkNode::New { .. } => false,
            WorkNode::Container { children, .. } => children.iter().any(|c| self.is_code(c)),
        }
    }

    fn is_meta_node(&self, node: &WorkNode) -> bool {
        matches!(
            node,
            WorkNode::Old(id)
                | WorkNode::CopiedContainer { from: id, .. }
                | WorkNode::New {
                    kind: NewLeafKind::Edit(id) | NewLeafKind::Copy(id),
                    ..
                } if self.arena.is_meta(*id)
        )
    }

    /// Mirrors `BaseSegment._is_code_or_meta`.
    fn is_code_or_meta(&self, node: &WorkNode) -> bool {
        self.is_code(node) || self.is_meta_node(node)
    }

    fn advance_work_loc(&self, loc: &mut (usize, usize), root: &WorkNode) {
        let mut stack = vec![root];
        while let Some(node) = stack.pop() {
            match node {
                WorkNode::Old(id) | WorkNode::CopiedContainer { from: id, .. } => self
                    .arena
                    .for_each_leaf_raw(*id, &mut |raw| advance_working_loc(loc, raw)),
                WorkNode::New { text, .. } => advance_working_loc(loc, text),
                WorkNode::Container { children, .. } => stack.extend(children.iter().rev()),
            }
        }
    }

    fn collect_leaves<'w>(&self, root: &'w WorkNode, out: &mut Vec<LeafRef<'w>>) {
        let mut stack = vec![root];
        while let Some(node) = stack.pop() {
            match node {
                WorkNode::Old(id) | WorkNode::CopiedContainer { from: id, .. } => {
                    out.extend(self.arena.raw_segments(*id).into_iter().map(LeafRef::Old));
                }
                WorkNode::Container { children, .. } => {
                    stack.extend(children.iter().rev());
                }
                new_leaf => out.push(LeafRef::New(new_leaf)),
            }
        }
    }

    fn leaf_to_validation_token(
        &self,
        leaf: &LeafRef<'_>,
        cache: &mut ValidationCache,
    ) -> Option<Token> {
        let from_old = |id: NodeId, raw: String, cache: &mut ValidationCache| {
            let ct_arc = self.arena.class_types(id);
            let ct_set = if let Some(cached) = cache.by_class_types.get(&ct_arc) {
                cached.clone()
            } else {
                let set: Arc<HashSet<String>> = Arc::new(ct_arc.iter().cloned().collect());
                cache.by_class_types.insert(ct_arc, set.clone());
                set
            };
            Token::for_validation(
                raw,
                self.arena.class_type(id).to_string(),
                ct_set,
                self.arena.instance_types_arc(id).as_ref().clone(),
                self.arena.is_code(id),
                self.arena.is_whitespace(id),
                self.arena.is_comment(id),
            )
        };

        match leaf {
            LeafRef::Old(id) => Some(from_old(*id, self.arena.leaf_raw(*id).to_string(), cache)),
            LeafRef::New(WorkNode::New { kind, text, .. }) => Some(match kind {
                NewLeafKind::Edit(id) | NewLeafKind::Copy(id) => from_old(*id, text.clone(), cache),
                NewLeafKind::Whitespace => {
                    let ct_set = cache
                        .ws
                        .get_or_insert_with(|| {
                            Arc::new(self.whitespace.2.iter().cloned().collect())
                        })
                        .clone();
                    Token::for_validation(
                        text.clone(),
                        self.whitespace.1.clone(),
                        ct_set,
                        Vec::new(),
                        false,
                        true,
                        false,
                    )
                }
                NewLeafKind::Newline => {
                    let ct_set = cache
                        .nl
                        .get_or_insert_with(|| Arc::new(self.newline.2.iter().cloned().collect()))
                        .clone();
                    Token::for_validation(
                        text.clone(),
                        self.newline.1.clone(),
                        ct_set,
                        Vec::new(),
                        false,
                        true,
                        false,
                    )
                }
                NewLeafKind::Custom(idx) => {
                    let meta = &self.new_leaves[*idx];
                    let ct_set: Arc<HashSet<String>> =
                        Arc::new(meta.class_types.iter().cloned().collect());
                    Token::for_validation(
                        meta.raw.clone(),
                        meta.class_type.clone(),
                        ct_set,
                        meta.instance_types.clone(),
                        meta.is_code,
                        meta.is_whitespace,
                        meta.is_comment,
                    )
                }
            }),
            LeafRef::New(_) => None,
        }
    }

    /// Mirrors `BaseSegment.validate_segment_with_reparse` for a rebuilt
    /// container. Caller guarantees the container is not already unparsable.
    fn validate_container(
        &mut self,
        node: &WorkNode,
        cache: &mut ValidationCache,
    ) -> Result<bool, FallbackReason> {
        let WorkNode::Container { from, .. } = node else {
            return Err(FallbackReason::MissingSegmentClass);
        };
        let name = self
            .arena
            .segment_class(*from)
            .ok_or(FallbackReason::MissingSegmentClass)?;
        let mut leaves = Vec::new();
        self.collect_leaves(node, &mut leaves);

        let is_meta = |l: &LeafRef<'_>| match l {
            LeafRef::Old(id) => self.arena.is_meta(*id),
            LeafRef::New(w) => self.is_meta_node(w),
        };
        let is_code = |l: &LeafRef<'_>| match l {
            LeafRef::Old(id) => self.arena.is_code(*id),
            LeafRef::New(w) => self.is_code(w),
        };

        let content: Vec<&LeafRef<'_>> = leaves.iter().filter(|l| !is_meta(l)).collect();
        let Some(first) = content.iter().position(|l| is_code(l)) else {
            // Only non-code left: valid only if the class allows empty/non-code ends.
            return if self.loose_ends.contains(name) {
                Ok(true)
            } else {
                Err(FallbackReason::ValidationDeclined)
            };
        };
        let last = content
            .iter()
            .rposition(|l| is_code(l))
            .ok_or(FallbackReason::ValidationDeclined)?;
        let mut tokens = Vec::with_capacity(last - first + 1);
        for l in &content[first..=last] {
            tokens.push(
                self.leaf_to_validation_token(l, cache)
                    .ok_or(FallbackReason::ValidationDeclined)?,
            );
        }

        // `apply()` already bails out with `UnparsableRegion` if the container
        // or its descendants contain any unparsable segment, so
        // `has_opening_unparsables` is always false here.
        match (self.validate)(name, tokens, false) {
            Ok(Some(valid)) => Ok(valid),
            Ok(None) => Err(FallbackReason::ValidationDeclined),
            Err(err) => {
                if err.message.contains("Maximum parse node count exceeded") {
                    Err(FallbackReason::ParseLimitExceeded(err))
                } else {
                    Err(FallbackReason::ValidationDeclined)
                }
            }
        }
    }

    fn push_leaf_spec(
        &self,
        spec: &LeafSpec,
        anchor: NodeId,
        is_replace: bool,
        consumed_pos: &mut bool,
        buf: &mut Vec<WorkNode>,
    ) {
        let anchor_is_leaf = self.arena.children(anchor).is_empty();
        // Mirror `fix.py:215-217`: if a replace keeps the anchor's raw text,
        // the first matching segment inherits the anchor's original position marker.
        let mut take_anchor_match = |raw: &str| -> bool {
            if !is_replace || *consumed_pos {
                return false;
            }
            let matches = if anchor_is_leaf {
                raw == self.arena.leaf_raw(anchor)
            } else {
                raw == self.arena.raw(anchor)
            };
            if matches {
                *consumed_pos = true;
            }
            matches
        };
        let anchor_pos = |matched: bool| {
            if matched && self.arena.pos_marker_ref(anchor).is_some() {
                NewPos::Anchor(anchor)
            } else {
                NewPos::Unset
            }
        };

        match spec {
            LeafSpec::Whitespace(text) => {
                let matched = take_anchor_match(text);
                if matched && anchor_is_leaf && self.arena.is_type(anchor, "whitespace") {
                    buf.push(WorkNode::Old(anchor));
                } else {
                    buf.push(WorkNode::New {
                        kind: NewLeafKind::Whitespace,
                        text: text.clone(),
                        pos: anchor_pos(matched),
                    });
                }
            }
            LeafSpec::Newline => {
                let matched = take_anchor_match("\n");
                if matched && anchor_is_leaf && self.arena.is_type(anchor, "newline") {
                    buf.push(WorkNode::Old(anchor));
                } else {
                    buf.push(WorkNode::New {
                        kind: NewLeafKind::Newline,
                        text: "\n".to_string(),
                        pos: anchor_pos(matched),
                    });
                }
            }
            LeafSpec::EditAnchor { from, raw } => {
                if *from == anchor && take_anchor_match(raw) {
                    buf.push(WorkNode::Old(anchor));
                } else {
                    buf.push(WorkNode::New {
                        kind: NewLeafKind::Edit(*from),
                        text: raw.clone(),
                        pos: NewPos::Unset,
                    });
                }
            }
            LeafSpec::CopyNode(src) => {
                if !self.arena.children(*src).is_empty() {
                    // `LintFix.__init__` clears `pos_marker` on every top-level
                    // edit segment (leaving descendants' markers untouched), and
                    // `apply_fixes` only restores `anchor.pos_marker` on the
                    // first raw-matching segment in a `replace`.
                    let matched = take_anchor_match(&self.arena.raw(*src));
                    if matched && *src == anchor {
                        buf.push(WorkNode::Old(anchor));
                    } else {
                        buf.push(WorkNode::CopiedContainer {
                            from: *src,
                            pos: anchor_pos(matched),
                        });
                    }
                } else {
                    let raw = self.arena.leaf_raw(*src).to_string();
                    let matched = take_anchor_match(&raw);
                    if matched && *src == anchor {
                        buf.push(WorkNode::Old(anchor));
                    } else {
                        buf.push(WorkNode::New {
                            kind: NewLeafKind::Copy(*src),
                            text: raw,
                            pos: anchor_pos(matched),
                        });
                    }
                }
            }
            LeafSpec::NewLeaf(idx) => {
                let meta = &self.new_leaves[*idx];
                let pos = anchor_pos(take_anchor_match(&meta.raw));
                buf.push(WorkNode::New {
                    kind: NewLeafKind::Custom(*idx),
                    text: meta.raw.clone(),
                    pos,
                });
            }
        }
    }

    /// Recursively apply fixes inside container `id`. Returns `(rebuilt,
    /// ejected_before, ejected_after, validated)`.
    fn apply(
        &mut self,
        id: NodeId,
        at: (usize, usize),
        cache: &mut ValidationCache,
    ) -> Result<(WorkNode, Vec<WorkNode>, Vec<WorkNode>, bool), FallbackReason> {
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
                if !self.is_like_for_like_replace(op, child) {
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
            self.position_new(id, at, &mut buf)?;
        }

        // Recurse only into children marked as containing fixes.
        let queue = std::mem::take(&mut buf);
        let mut loc = at;
        for w in queue {
            match w {
                WorkNode::Old(child) => {
                    let child_at = loc;
                    if self.marked.contains(&child) {
                        let (new_child, before, after, validated) =
                            self.apply(child, child_at, cache)?;
                        for b in &before {
                            self.advance_work_loc(&mut loc, b);
                        }
                        self.advance_work_loc(&mut loc, &new_child);
                        for a in &after {
                            self.advance_work_loc(&mut loc, a);
                        }
                        buf.extend(before);
                        buf.push(new_child);
                        buf.extend(after);
                        requires_validate |= !validated;
                    } else {
                        arena.for_each_leaf_raw(child, &mut |raw| {
                            advance_working_loc(&mut loc, raw)
                        });
                        buf.push(WorkNode::Old(child));
                    }
                }
                other => {
                    self.advance_work_loc(&mut loc, &other);
                    buf.push(other);
                }
            }
        }

        // Trim non-code ejected to either end if this container disallows it.
        let (mut before, mut after) = (Vec::new(), Vec::new());
        let class = arena
            .segment_class(id)
            .ok_or(FallbackReason::MissingSegmentClass)?;
        if !self.loose_ends.contains(class) {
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
            return Err(FallbackReason::EmptyContainerAfterTrim);
        }

        let rebuilt = WorkNode::Container {
            from: id,
            children: buf,
        };
        let mut validated = true;
        if requires_validate {
            if arena.is_type(id, "unparsable") || arena.has_descendant_type(id, "unparsable") {
                // Leave unparsable-section policy (`fix_even_unparsable`) to Python.
                return Err(FallbackReason::UnparsableRegion);
            }
            // Mirror `fix.py:333`: only validate if the segment class defines
            // `match_grammar` (skip e.g. `BracketedSegment`).
            if !self.no_match_grammar.contains(class) {
                validated = self.validate_container(&rebuilt, cache)?;
            }
        }
        Ok((rebuilt, before, after, validated))
    }

    /// Run all fixes and emit `(new_arena, plan)`. Returns a [`FallbackReason`]
    /// if any fix fails validation, falls outside the supported subset, or hits
    /// a parse limit.
    pub fn run(mut self) -> Result<(Arena, Plan), FallbackReason> {
        let root = self.arena.root();
        let start_loc = self
            .arena
            .pos_marker_ref(root)
            .ok_or(FallbackReason::MissingPositionMarker)?
            .working_loc();
        let mut cache = ValidationCache::default();
        let (rebuilt, before, after, validated) = self.apply(root, start_loc, &mut cache)?;
        if !validated {
            return Err(FallbackReason::ValidationFailed);
        }
        if !before.is_empty() || !after.is_empty() {
            return Err(FallbackReason::RootEjectedNonCode);
        }
        if !self.fixes.is_empty() {
            return Err(FallbackReason::UnconsumedFixes);
        }
        let mut loc = start_loc;
        let mut dst = Arena::with_capacity_from(self.arena, self.arena.len());
        let mut plan = Plan::default();
        let mut raw_out = String::new();
        let new_root =
            self.emit_into(&rebuilt, &mut loc, &mut dst, Some(&mut plan), &mut raw_out)?;
        plan.raw = raw_out;
        dst.set_root(new_root);
        Ok((dst, plan))
    }

    /// Run all fixes and emit only `(new_arena, new_raw)`, skipping Python
    /// [`Plan`] recording for unmaterialized arena-native fix loops.
    pub fn run_arena_only(mut self) -> Result<(Arena, String), FallbackReason> {
        let root = self.arena.root();
        let start_loc = self
            .arena
            .pos_marker_ref(root)
            .ok_or(FallbackReason::MissingPositionMarker)?
            .working_loc();
        let mut cache = ValidationCache::default();
        let (rebuilt, before, after, validated) = self.apply(root, start_loc, &mut cache)?;
        if !validated {
            return Err(FallbackReason::ValidationFailed);
        }
        if !before.is_empty() || !after.is_empty() {
            return Err(FallbackReason::RootEjectedNonCode);
        }
        if !self.fixes.is_empty() {
            return Err(FallbackReason::UnconsumedFixes);
        }
        let mut loc = start_loc;
        let mut dst = Arena::with_capacity_from(self.arena, self.arena.len());
        let mut raw_out = String::new();
        let new_root = self.emit_into(&rebuilt, &mut loc, &mut dst, None, &mut raw_out)?;
        dst.set_root(new_root);
        Ok((dst, raw_out))
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::parser::arena::assert_pre_order_invariant;
    use crate::parser::types::{MetaType, Node, RawSegmentKwargs};
    use sqlfluffrs_types::PositionMarker;

    fn ws_cls() -> LeafClass {
        (
            "WhitespaceSegment".to_string(),
            "whitespace".to_string(),
            vec![
                "whitespace".to_string(),
                "raw".to_string(),
                "base".to_string(),
            ],
        )
    }

    fn nl_cls() -> LeafClass {
        (
            "NewlineSegment".to_string(),
            "newline".to_string(),
            vec!["newline".to_string(), "raw".to_string(), "base".to_string()],
        )
    }

    #[allow(clippy::too_many_arguments)]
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
        let no_match_grammar = HashSet::new();
        let ws_c = ws_cls();
        let nl_c = nl_cls();
        let mut validated_called = false;
        let mut validate = |_: &str, _: Vec<Token>, _: bool| -> Result<Option<bool>, ParseError> {
            validated_called = true;
            Ok(Some(true))
        };
        let (new_arena, plan) = Fixer {
            arena: &arena,
            fixes,
            marked,
            loose_ends: &loose_ends,
            no_match_grammar: &no_match_grammar,
            whitespace: &ws_c,
            newline: &nl_c,
            new_leaves: &[],
            templated_file: tf,
            validate: &mut validate,
        }
        .run()
        .expect("fixes should succeed");

        assert!(!validated_called);
        assert_eq!(plan.raw, "SELECT a");
        assert_eq!(new_arena.raw(new_arena.root()), "SELECT a");
        assert_pre_order_invariant(&new_arena);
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
        let no_match_grammar = HashSet::new();
        let ws_c = ws_cls();
        let nl_c = nl_cls();
        let mut validate = |_: &str, _: Vec<Token>, _: bool| -> Result<Option<bool>, ParseError> {
            Ok(Some(false))
        };

        let result = Fixer {
            arena: &arena,
            fixes,
            marked,
            loose_ends: &loose_ends,
            no_match_grammar: &no_match_grammar,
            whitespace: &ws_c,
            newline: &nl_c,
            new_leaves: &[],
            templated_file: tf,
            validate: &mut validate,
        }
        .run();

        assert!(matches!(result, Err(FallbackReason::ValidationFailed)));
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
        let no_match_grammar = HashSet::new();
        let ws_c = ws_cls();
        let nl_c = nl_cls();
        let mut validate = |_: &str, _: Vec<Token>, _: bool| -> Result<Option<bool>, ParseError> {
            Ok(Some(true))
        };

        let (new_arena, plan) = Fixer {
            arena: &arena,
            fixes,
            marked,
            loose_ends: &loose_ends,
            no_match_grammar: &no_match_grammar,
            whitespace: &ws_c,
            newline: &nl_c,
            new_leaves: &[],
            templated_file: tf,
            validate: &mut validate,
        }
        .run()
        .expect("create_before/create_after should succeed");

        assert_eq!(plan.raw, "select  select a\n");
        assert_eq!(new_arena.raw(new_arena.root()), "select  select a\n");
        assert_pre_order_invariant(&new_arena);
    }

    #[test]
    fn nested_container_ejects_leading_and_trailing_whitespace_to_parent() {
        let sql = "select a";
        let tf = Arc::new(TemplatedFile::new(
            sql.to_string(),
            "<test>".to_string(),
            None,
            None,
            None,
        ));
        let sel = make_raw("KeywordSegment", "keyword", "select", 0, 6, 1, 1, &tf);
        let ws = make_raw("WhitespaceSegment", "whitespace", " ", 6, 7, 1, 7, &tf);
        let col = make_raw(
            "NakedIdentifierSegment",
            "naked_identifier",
            "a",
            7,
            8,
            1,
            8,
            &tf,
        );
        let inner = Node::Segment {
            segment_class: "ColumnReferenceSegment".into(),
            segment_type: Some("column_reference".into()),
            pos_marker: Some(PositionMarker::new(
                Slice { start: 7, stop: 8 },
                Slice { start: 7, stop: 8 },
                &tf,
                Some(1),
                Some(8),
            )),
            class_types: vec!["column_reference".to_string()],
            children: vec![col],
        };
        let file = Node::Segment {
            segment_class: "FileSegment".into(),
            segment_type: Some("file".into()),
            pos_marker: Some(PositionMarker::new(
                Slice { start: 0, stop: 8 },
                Slice { start: 0, stop: 8 },
                &tf,
                Some(1),
                Some(1),
            )),
            class_types: vec!["file".to_string()],
            children: vec![sel, ws, inner],
        };
        let arena = Arena::from_node(&file);
        let col_id = arena.raw_segments(arena.root())[2];

        // Insert whitespace before & after `a` inside `ColumnReferenceSegment`
        // (which is NOT in `loose_ends`), so both should bubble up to `FileSegment`.
        let mut fixes = HashMap::new();
        fixes.insert(
            col_id,
            vec![
                EditOp::CreateBefore(vec![LeafSpec::Whitespace(" ".to_string())]),
                EditOp::CreateAfter(vec![LeafSpec::Newline]),
            ],
        );
        let marked = mark_ancestors(&arena, fixes.keys().copied());
        let loose_ends = HashSet::from(["FileSegment".to_string()]);
        let no_match_grammar = HashSet::new();
        let ws_c = ws_cls();
        let nl_c = nl_cls();
        let mut validate = |_: &str, _: Vec<Token>, _: bool| -> Result<Option<bool>, ParseError> {
            Ok(Some(true))
        };

        let (new_arena, plan) = Fixer {
            arena: &arena,
            fixes,
            marked,
            loose_ends: &loose_ends,
            no_match_grammar: &no_match_grammar,
            whitespace: &ws_c,
            newline: &nl_c,
            new_leaves: &[],
            templated_file: tf,
            validate: &mut validate,
        }
        .run()
        .expect("ejected whitespace should bubble to FileSegment");

        assert_eq!(plan.raw, "select  a\n");
        assert_pre_order_invariant(&new_arena);
        let root_children = new_arena.children(new_arena.root());
        // FileSegment should now have: select, " ", ejected " ", ColumnReference(a), ejected "\n"
        assert_eq!(root_children.len(), 5);
        assert_eq!(new_arena.children(root_children[3]).len(), 1);
    }

    #[test]
    fn no_match_grammar_container_skips_validation() {
        let sql = "( a)";
        let tf = Arc::new(TemplatedFile::new(
            sql.to_string(),
            "<test>".to_string(),
            None,
            None,
            None,
        ));
        let open = make_raw("SymbolSegment", "start_bracket", "(", 0, 1, 1, 1, &tf);
        let ws = make_raw("WhitespaceSegment", "whitespace", " ", 1, 2, 1, 2, &tf);
        let col = make_raw(
            "NakedIdentifierSegment",
            "naked_identifier",
            "a",
            2,
            3,
            1,
            3,
            &tf,
        );
        let close = make_raw("SymbolSegment", "end_bracket", ")", 3, 4, 1, 4, &tf);
        let bracketed = Node::Segment {
            segment_class: "BracketedSegment".into(),
            segment_type: Some("bracketed".into()),
            pos_marker: Some(PositionMarker::new(
                Slice { start: 0, stop: 4 },
                Slice { start: 0, stop: 4 },
                &tf,
                Some(1),
                Some(1),
            )),
            class_types: vec!["bracketed".to_string()],
            children: vec![open, ws, col, close],
        };
        let file = Node::Segment {
            segment_class: "FileSegment".into(),
            segment_type: Some("file".into()),
            pos_marker: Some(PositionMarker::new(
                Slice { start: 0, stop: 4 },
                Slice { start: 0, stop: 4 },
                &tf,
                Some(1),
                Some(1),
            )),
            class_types: vec!["file".to_string()],
            children: vec![bracketed],
        };
        let arena = Arena::from_node(&file);
        let ws_id = arena.raw_segments(arena.root())[1];

        let mut fixes = HashMap::new();
        fixes.insert(ws_id, vec![EditOp::Delete]);
        let marked = mark_ancestors(&arena, fixes.keys().copied());
        let loose_ends = HashSet::from(["FileSegment".to_string()]);
        let no_match_grammar = HashSet::from(["BracketedSegment".to_string()]);
        let ws_c = ws_cls();
        let nl_c = nl_cls();
        let mut validated_classes = Vec::new();
        let mut validate =
            |cls: &str, _: Vec<Token>, _: bool| -> Result<Option<bool>, ParseError> {
                validated_classes.push(cls.to_string());
                Ok(Some(true))
            };

        let (new_arena, plan) = Fixer {
            arena: &arena,
            fixes,
            marked,
            loose_ends: &loose_ends,
            no_match_grammar: &no_match_grammar,
            whitespace: &ws_c,
            newline: &nl_c,
            new_leaves: &[],
            templated_file: tf,
            validate: &mut validate,
        }
        .run()
        .expect("BracketedSegment should skip validation");

        assert!(validated_classes.is_empty());
        assert_eq!(plan.raw, "(a)");
        assert_eq!(new_arena.raw(new_arena.root()), "(a)");
    }

    #[test]
    fn position_new_skips_empty_templated_placeholder() {
        use sqlfluffrs_types::{RawFileSlice, TemplatedFileSlice};

        // Source: "select {{ x }} a", templated: "select  a"
        // Placeholder has source_slice 7..14 and templated_slice 7..7.
        let sliced_file = vec![
            TemplatedFileSlice::new("literal".to_string(), Slice::from(0..7), Slice::from(0..7)),
            TemplatedFileSlice::new(
                "templated".to_string(),
                Slice::from(7..14),
                Slice::from(7..7),
            ),
            TemplatedFileSlice::new(
                "literal".to_string(),
                Slice::from(14..16),
                Slice::from(7..9),
            ),
        ];
        let raw_sliced = vec![
            RawFileSlice::new("select ".to_string(), "literal".to_string(), 0, None, None),
            RawFileSlice::new(
                "{{ x }}".to_string(),
                "templated".to_string(),
                7,
                None,
                None,
            ),
            RawFileSlice::new(" a".to_string(), "literal".to_string(), 14, None, None),
        ];
        let tf = Arc::new(TemplatedFile::new(
            "select {{ x }} a".to_string(),
            "<test>".to_string(),
            Some("select  a".to_string()),
            Some(sliced_file),
            Some(raw_sliced),
        ));
        let sel = make_raw("KeywordSegment", "keyword", "select", 0, 6, 1, 1, &tf);
        let ws = make_raw("WhitespaceSegment", "whitespace", " ", 6, 7, 1, 7, &tf);
        let placeholder = Node::Meta {
            meta_type: MetaType::Template {
                source_str: "{{ x }}".to_string(),
                block_type: "templated".to_string(),
            },
            pos_marker: Some(PositionMarker::new(
                Slice { start: 7, stop: 14 },
                Slice { start: 7, stop: 7 },
                &tf,
                Some(1),
                Some(8),
            )),
            block_uuid: None,
        };
        let ws2 = Node::new_raw(
            "WhitespaceSegment".to_string(),
            "whitespace".to_string(),
            " ".to_string(),
            Some(PositionMarker::new(
                Slice {
                    start: 14,
                    stop: 15,
                },
                Slice { start: 7, stop: 8 },
                &tf,
                Some(1),
                Some(8),
            )),
            vec!["whitespace".to_string()],
            RawSegmentKwargs::default(),
        );
        let col = Node::new_raw(
            "NakedIdentifierSegment".to_string(),
            "naked_identifier".to_string(),
            "a".to_string(),
            Some(PositionMarker::new(
                Slice {
                    start: 15,
                    stop: 16,
                },
                Slice { start: 8, stop: 9 },
                &tf,
                Some(1),
                Some(9),
            )),
            vec!["naked_identifier".to_string()],
            RawSegmentKwargs::default(),
        );
        let file = Node::Segment {
            segment_class: "FileSegment".into(),
            segment_type: Some("file".into()),
            pos_marker: Some(PositionMarker::new(
                Slice { start: 0, stop: 16 },
                Slice { start: 0, stop: 9 },
                &tf,
                Some(1),
                Some(1),
            )),
            class_types: vec!["file".to_string()],
            children: vec![sel, ws, placeholder, ws2, col],
        };
        let arena = Arena::from_node(&file);
        let ws_id = arena.children(arena.root())[1];

        let mut fixes = HashMap::new();
        fixes.insert(
            ws_id,
            vec![EditOp::Replace(vec![LeafSpec::Whitespace(
                "  ".to_string(),
            )])],
        );
        let marked = mark_ancestors(&arena, fixes.keys().copied());
        let loose_ends = HashSet::from(["FileSegment".to_string()]);
        let no_match_grammar = HashSet::new();
        let ws_c = ws_cls();
        let nl_c = nl_cls();
        let mut validate = |_: &str, _: Vec<Token>, _: bool| -> Result<Option<bool>, ParseError> {
            Ok(Some(true))
        };

        let (new_arena, _plan) = Fixer {
            arena: &arena,
            fixes,
            marked,
            loose_ends: &loose_ends,
            no_match_grammar: &no_match_grammar,
            whitespace: &ws_c,
            newline: &nl_c,
            new_leaves: &[],
            templated_file: tf,
            validate: &mut validate,
        }
        .run()
        .expect("fix next to empty templated placeholder should succeed");

        let new_ws = new_arena.children(new_arena.root())[1];
        let pos = new_arena.pos_marker(new_ws).unwrap();
        // Start is end of `select` (6, 6); forward scan skips the empty
        // templated placeholder (7..14 / 7..7) and picks `ws2` (14, 7),
        // matching Python's `_position_segments`.
        assert_eq!(pos.source_slice, Slice { start: 6, stop: 14 });
        assert_eq!(pos.templated_slice, Slice { start: 6, stop: 7 });
    }

    #[test]
    fn parse_limit_error_propagates_instead_of_swallowing() {
        let (arena, tf) = sample_arena();
        let ws_id = arena.raw_segments(arena.root())[1];
        let mut fixes = HashMap::new();
        fixes.insert(ws_id, vec![EditOp::Delete]);
        let marked = mark_ancestors(&arena, fixes.keys().copied());
        let loose_ends = HashSet::from(["FileSegment".to_string()]);
        let no_match_grammar = HashSet::new();
        let ws_c = ws_cls();
        let nl_c = nl_cls();
        let mut validate = |_: &str, _: Vec<Token>, _: bool| -> Result<Option<bool>, ParseError> {
            Err(ParseError::with_context(
                "Maximum parse node count exceeded".to_string(),
                Some(0),
                None,
            ))
        };

        let result = Fixer {
            arena: &arena,
            fixes,
            marked,
            loose_ends: &loose_ends,
            no_match_grammar: &no_match_grammar,
            whitespace: &ws_c,
            newline: &nl_c,
            new_leaves: &[],
            templated_file: tf,
            validate: &mut validate,
        }
        .run();

        match result {
            Err(FallbackReason::ParseLimitExceeded(err)) => {
                assert!(err.message.contains("Maximum parse node count exceeded"));
            }
            Err(other) => panic!("expected ParseLimitExceeded, got {other:?}"),
            Ok(_) => panic!("expected ParseLimitExceeded, got Ok"),
        }
    }

    #[test]
    fn custom_new_leaf_inserts_with_metadata_and_validates() {
        let (arena, tf) = sample_arena();
        let leaves = arena.raw_segments(arena.root());
        let col_id = leaves[2];

        let new_leaves = vec![
            NewLeafMeta {
                segment_class: "IdentifierSegment".to_string(),
                segment_type: "naked_identifier".to_string(),
                class_type: "identifier".to_string(),
                raw: "tbl".to_string(),
                instance_types: vec!["naked_identifier".to_string()],
                class_types: vec![
                    "base".to_string(),
                    "raw".to_string(),
                    "identifier".to_string(),
                    "naked_identifier".to_string(),
                ],
                is_code: true,
                is_whitespace: false,
                is_comment: false,
                kwargs: RawSegmentKwargs::default(),
            },
            NewLeafMeta {
                segment_class: "SymbolSegment".to_string(),
                segment_type: "symbol".to_string(),
                class_type: "symbol".to_string(),
                raw: ".".to_string(),
                instance_types: vec!["symbol".to_string()],
                class_types: vec!["base".to_string(), "raw".to_string(), "symbol".to_string()],
                is_code: true,
                is_whitespace: false,
                is_comment: false,
                kwargs: RawSegmentKwargs::default(),
            },
        ];

        let mut fixes = HashMap::new();
        fixes.insert(
            col_id,
            vec![EditOp::CreateBefore(vec![
                LeafSpec::NewLeaf(0),
                LeafSpec::NewLeaf(1),
            ])],
        );
        let marked = mark_ancestors(&arena, fixes.keys().copied());
        let loose_ends = HashSet::from(["FileSegment".to_string()]);
        let no_match_grammar = HashSet::new();
        let ws_c = ws_cls();
        let nl_c = nl_cls();
        let mut saw_tokens = Vec::new();
        let mut validate =
            |_: &str, tokens: Vec<Token>, _: bool| -> Result<Option<bool>, ParseError> {
                saw_tokens = tokens.iter().map(|t| t.raw().to_string()).collect();
                Ok(Some(true))
            };

        let (new_arena, plan) = Fixer {
            arena: &arena,
            fixes,
            marked,
            loose_ends: &loose_ends,
            no_match_grammar: &no_match_grammar,
            whitespace: &ws_c,
            newline: &nl_c,
            new_leaves: &new_leaves,
            templated_file: tf,
            validate: &mut validate,
        }
        .run()
        .expect("NewLeaf insertion should succeed");

        assert_eq!(plan.raw, "select  tbl.a");
        assert_eq!(new_arena.raw(new_arena.root()), "select  tbl.a");
        assert_eq!(saw_tokens, vec!["select", "  ", "tbl", ".", "a"]);
        let new_root_leaves = new_arena.raw_segments(new_arena.root());
        assert!(new_arena.is_type(new_root_leaves[2], "naked_identifier"));
        assert!(new_arena.is_type(new_root_leaves[3], "symbol"));
    }

    #[test]
    fn same_class_new_leaf_replace_skips_validation() {
        let (arena, tf) = sample_arena();
        let leaves = arena.raw_segments(arena.root());
        let sel_id = leaves[0];

        let new_leaves = vec![NewLeafMeta {
            segment_class: "KeywordSegment".to_string(),
            segment_type: "keyword".to_string(),
            class_type: "keyword".to_string(),
            raw: "SELECT".to_string(),
            instance_types: vec![],
            class_types: arena.class_types(sel_id).as_ref().clone(),
            is_code: true,
            is_whitespace: false,
            is_comment: false,
            kwargs: RawSegmentKwargs::default(),
        }];

        let mut fixes = HashMap::new();
        fixes.insert(sel_id, vec![EditOp::Replace(vec![LeafSpec::NewLeaf(0)])]);
        let marked = mark_ancestors(&arena, fixes.keys().copied());
        let loose_ends = HashSet::from(["FileSegment".to_string()]);
        let no_match_grammar = HashSet::new();
        let ws_c = ws_cls();
        let nl_c = nl_cls();
        let mut validated_called = false;
        let mut validate = |_: &str, _: Vec<Token>, _: bool| -> Result<Option<bool>, ParseError> {
            validated_called = true;
            Ok(Some(true))
        };

        let (new_arena, plan) = Fixer {
            arena: &arena,
            fixes,
            marked,
            loose_ends: &loose_ends,
            no_match_grammar: &no_match_grammar,
            whitespace: &ws_c,
            newline: &nl_c,
            new_leaves: &new_leaves,
            templated_file: tf,
            validate: &mut validate,
        }
        .run()
        .expect("same-class NewLeaf replace should succeed");

        assert!(!validated_called);
        assert_eq!(plan.raw, "SELECT  a");
        assert_eq!(new_arena.raw(new_arena.root()), "SELECT  a");
    }

    #[test]
    fn container_swap_via_copy_node_updates_working_positions() {
        let sql = "aa, b";
        let tf = Arc::new(TemplatedFile::new(
            sql.to_string(),
            "<test>".to_string(),
            None,
            None,
            None,
        ));
        let aa = make_raw(
            "NakedIdentifierSegment",
            "naked_identifier",
            "aa",
            0,
            2,
            1,
            1,
            &tf,
        );
        let comma = make_raw("SymbolSegment", "comma", ",", 2, 3, 1, 3, &tf);
        let ws = make_raw("WhitespaceSegment", "whitespace", " ", 3, 4, 1, 4, &tf);
        let b = make_raw(
            "NakedIdentifierSegment",
            "naked_identifier",
            "b",
            4,
            5,
            1,
            5,
            &tf,
        );
        let c1 = Node::Segment {
            segment_class: "ColumnReferenceSegment".into(),
            segment_type: Some("column_reference".into()),
            pos_marker: Some(PositionMarker::new(
                Slice { start: 0, stop: 2 },
                Slice { start: 0, stop: 2 },
                &tf,
                Some(1),
                Some(1),
            )),
            class_types: vec!["column_reference".to_string()],
            children: vec![aa],
        };
        let c2 = Node::Segment {
            segment_class: "ColumnReferenceSegment".into(),
            segment_type: Some("column_reference".into()),
            pos_marker: Some(PositionMarker::new(
                Slice { start: 4, stop: 5 },
                Slice { start: 4, stop: 5 },
                &tf,
                Some(1),
                Some(5),
            )),
            class_types: vec!["column_reference".to_string()],
            children: vec![b],
        };
        let file = Node::Segment {
            segment_class: "FileSegment".into(),
            segment_type: Some("file".into()),
            pos_marker: Some(PositionMarker::new(
                Slice { start: 0, stop: 5 },
                Slice { start: 0, stop: 5 },
                &tf,
                Some(1),
                Some(1),
            )),
            class_types: vec!["file".to_string()],
            children: vec![c1, comma, ws, c2],
        };
        let arena = Arena::from_node(&file);
        let kids = arena.children(arena.root());
        let c1_id = kids[0];
        let c2_id = kids[3];

        let mut fixes = HashMap::new();
        fixes.insert(
            c1_id,
            vec![EditOp::Replace(vec![LeafSpec::CopyNode(c2_id)])],
        );
        fixes.insert(
            c2_id,
            vec![EditOp::Replace(vec![LeafSpec::CopyNode(c1_id)])],
        );
        let marked = mark_ancestors(&arena, fixes.keys().copied());
        let loose_ends = HashSet::from(["FileSegment".to_string()]);
        let no_match_grammar = HashSet::new();
        let ws_c = ws_cls();
        let nl_c = nl_cls();
        let mut validate = |_: &str, _: Vec<Token>, _: bool| -> Result<Option<bool>, ParseError> {
            Ok(Some(true))
        };

        let (new_arena, plan) = Fixer {
            arena: &arena,
            fixes,
            marked,
            loose_ends: &loose_ends,
            no_match_grammar: &no_match_grammar,
            whitespace: &ws_c,
            newline: &nl_c,
            new_leaves: &[],
            templated_file: tf,
            validate: &mut validate,
        }
        .run()
        .expect("container swap should succeed");

        assert_eq!(plan.raw, "b, aa");
        assert_eq!(new_arena.raw(new_arena.root()), "b, aa");
        let new_leaves = new_arena.raw_segments(new_arena.root());
        assert_eq!(
            new_arena.pos_marker(new_leaves[0]).unwrap().working_loc(),
            (1, 1)
        );
        assert_eq!(
            new_arena.pos_marker(new_leaves[3]).unwrap().working_loc(),
            (1, 4)
        );
    }

    #[test]
    fn copied_container_recomputes_top_level_slices_like_python() {
        // Mirrors CV11 replacing `CAST(c AS INT)` (0..14) with
        // `[CopyNode(Expr(c)), NewLeaf("::"), CopyNode(DataType(INT))]`
        // followed by ` + 1` (14..18). Python clears pos_marker on top-level
        // edit segments so `Expr(c)` takes 0..14, `::` takes 14..14, and
        // `DataType(INT)` takes 14..14 while descendant leaves keep their
        // original 5..6 and 10..13 slices.
        let sql = "CAST(c AS INT) + 1";
        let tf = Arc::new(TemplatedFile::new(
            sql.to_string(),
            "<test>".to_string(),
            None,
            None,
            None,
        ));
        let cast_kw = make_raw("KeywordSegment", "keyword", "CAST", 0, 4, 1, 1, &tf);
        let lparen = make_raw("SymbolSegment", "start_bracket", "(", 4, 5, 1, 5, &tf);
        let c_leaf = make_raw(
            "NakedIdentifierSegment",
            "naked_identifier",
            "c",
            5,
            6,
            1,
            6,
            &tf,
        );
        let expr_c = Node::Segment {
            segment_class: "ExpressionSegment".into(),
            segment_type: Some("expression".into()),
            pos_marker: Some(PositionMarker::new(
                Slice { start: 5, stop: 6 },
                Slice { start: 5, stop: 6 },
                &tf,
                Some(1),
                Some(6),
            )),
            class_types: vec!["expression".to_string()],
            children: vec![c_leaf],
        };
        let sp1 = make_raw("WhitespaceSegment", "whitespace", " ", 6, 7, 1, 7, &tf);
        let as_kw = make_raw("KeywordSegment", "keyword", "AS", 7, 9, 1, 8, &tf);
        let sp2 = make_raw("WhitespaceSegment", "whitespace", " ", 9, 10, 1, 10, &tf);
        let int_leaf = make_raw("KeywordSegment", "keyword", "INT", 10, 13, 1, 11, &tf);
        let dt_int = Node::Segment {
            segment_class: "DatatypeSegment".into(),
            segment_type: Some("data_type".into()),
            pos_marker: Some(PositionMarker::new(
                Slice {
                    start: 10,
                    stop: 13,
                },
                Slice {
                    start: 10,
                    stop: 13,
                },
                &tf,
                Some(1),
                Some(11),
            )),
            class_types: vec!["data_type".to_string()],
            children: vec![int_leaf],
        };
        let rparen = make_raw("SymbolSegment", "end_bracket", ")", 13, 14, 1, 14, &tf);
        let func = Node::Segment {
            segment_class: "FunctionSegment".into(),
            segment_type: Some("function".into()),
            pos_marker: Some(PositionMarker::new(
                Slice { start: 0, stop: 14 },
                Slice { start: 0, stop: 14 },
                &tf,
                Some(1),
                Some(1),
            )),
            class_types: vec!["function".to_string()],
            children: vec![cast_kw, lparen, expr_c, sp1, as_kw, sp2, dt_int, rparen],
        };
        let sp3 = make_raw("WhitespaceSegment", "whitespace", " ", 14, 15, 1, 15, &tf);
        let plus = make_raw("SymbolSegment", "binary_operator", "+", 15, 16, 1, 16, &tf);
        let sp4 = make_raw("WhitespaceSegment", "whitespace", " ", 16, 17, 1, 17, &tf);
        let one = make_raw("LiteralSegment", "numeric_literal", "1", 17, 18, 1, 18, &tf);
        let file = Node::Segment {
            segment_class: "FileSegment".into(),
            segment_type: Some("file".into()),
            pos_marker: Some(PositionMarker::new(
                Slice { start: 0, stop: 18 },
                Slice { start: 0, stop: 18 },
                &tf,
                Some(1),
                Some(1),
            )),
            class_types: vec!["file".to_string()],
            children: vec![func, sp3, plus, sp4, one],
        };

        let arena = Arena::from_node(&file);
        let func_id = arena.children(arena.root())[0];
        let func_kids = arena.children(func_id);
        let expr_c_id = func_kids[2];
        let dt_int_id = func_kids[6];

        let colon_leaf = NewLeafMeta {
            segment_class: "SymbolSegment".to_string(),
            segment_type: "casting_operator".to_string(),
            class_type: "casting_operator".to_string(),
            raw: "::".to_string(),
            instance_types: vec!["casting_operator".to_string()],
            class_types: vec![
                "casting_operator".to_string(),
                "symbol".to_string(),
                "raw".to_string(),
            ],
            kwargs: RawSegmentKwargs::default(),
            is_code: true,
            is_comment: false,
            is_whitespace: false,
        };

        let mut fixes = HashMap::new();
        fixes.insert(
            func_id,
            vec![EditOp::Replace(vec![
                LeafSpec::CopyNode(expr_c_id),
                LeafSpec::NewLeaf(0),
                LeafSpec::CopyNode(dt_int_id),
            ])],
        );
        let marked = mark_ancestors(&arena, fixes.keys().copied());
        let loose_ends = HashSet::from(["FileSegment".to_string()]);
        let no_match_grammar = HashSet::new();
        let ws_c = ws_cls();
        let nl_c = nl_cls();
        let mut validate = |_: &str, _: Vec<Token>, _: bool| -> Result<Option<bool>, ParseError> {
            Ok(Some(true))
        };

        let (new_arena, plan) = Fixer {
            arena: &arena,
            fixes,
            marked,
            loose_ends: &loose_ends,
            no_match_grammar: &no_match_grammar,
            whitespace: &ws_c,
            newline: &nl_c,
            new_leaves: &[colon_leaf],
            templated_file: tf,
            validate: &mut validate,
        }
        .run()
        .expect("CV11-style replace with copied containers should succeed");

        assert_eq!(plan.raw, "c::INT + 1");
        let root_kids = new_arena.children(new_arena.root());
        // Copied containers got recomputed top-level slices matching Python.
        assert_eq!(
            new_arena.pos_marker(root_kids[0]).unwrap().source_slice,
            Slice { start: 0, stop: 14 }
        );
        assert_eq!(
            new_arena.pos_marker(root_kids[1]).unwrap().source_slice,
            Slice {
                start: 14,
                stop: 14
            }
        );
        assert_eq!(
            new_arena.pos_marker(root_kids[2]).unwrap().source_slice,
            Slice {
                start: 14,
                stop: 14
            }
        );
        // Inner leaves preserved their original source slices.
        let leaves = new_arena.raw_segments(new_arena.root());
        assert_eq!(
            new_arena.pos_marker(leaves[0]).unwrap().source_slice,
            Slice { start: 5, stop: 6 }
        );
        assert_eq!(
            new_arena.pos_marker(leaves[1]).unwrap().source_slice,
            Slice {
                start: 14,
                stop: 14
            }
        );
        assert_eq!(
            new_arena.pos_marker(leaves[2]).unwrap().source_slice,
            Slice {
                start: 10,
                stop: 13
            }
        );
        // Plan emitted CopyContainer ops for the two copied containers.
        let copy_cont_ops = plan
            .ops
            .chunks_exact(5)
            .filter(|c| c[0] == PlanOp::CopyContainer as i64)
            .count();
        assert_eq!(copy_cont_ops, 2);
    }

    #[test]
    fn ancestor_shift_updates_forward_sibling_working_loc() {
        // Original templated SQL has a newline at 1..2 and indent at 4..8 that
        // were already deleted by an earlier pass, so `c` currently sits at
        // working_loc (2, 1) while its original templated start at 4 is (3, 1).
        let sql = "a\nb\n    c";
        let tf = Arc::new(TemplatedFile::new(
            sql.to_string(),
            "<test>".to_string(),
            None,
            None,
            None,
        ));
        let a = make_raw(
            "NakedIdentifierSegment",
            "naked_identifier",
            "a",
            0,
            1,
            1,
            1,
            &tf,
        );
        let b = make_raw(
            "NakedIdentifierSegment",
            "naked_identifier",
            "b",
            2,
            3,
            1,
            2,
            &tf,
        );
        let nl = make_raw("NewlineSegment", "newline", "\n", 3, 4, 1, 3, &tf);
        let c = make_raw(
            "NakedIdentifierSegment",
            "naked_identifier",
            "c",
            8,
            9,
            2,
            1,
            &tf,
        );
        let inner = Node::Segment {
            segment_class: "SelectStatementSegment".into(),
            segment_type: Some("select_statement".into()),
            pos_marker: Some(PositionMarker::new(
                Slice { start: 2, stop: 9 },
                Slice { start: 2, stop: 9 },
                &tf,
                Some(1),
                Some(2),
            )),
            class_types: vec!["select_statement".to_string()],
            children: vec![b, nl, c],
        };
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
            children: vec![a, inner],
        };

        let arena = Arena::from_node(&file);
        let inner_id = arena.children(arena.root())[1];
        let nl_id = arena.children(inner_id)[1];

        // Ancestor inserts `\n` before `inner` (shifting `inner` to (2, 1) and
        // its child `c` to (3, 1)), while `inner` replaces `\n` with `\n    `.
        let mut fixes = HashMap::new();
        fixes.insert(
            inner_id,
            vec![EditOp::CreateBefore(vec![LeafSpec::Newline])],
        );
        fixes.insert(
            nl_id,
            vec![EditOp::Replace(vec![
                LeafSpec::Newline,
                LeafSpec::Whitespace("    ".to_string()),
            ])],
        );
        let marked = mark_ancestors(&arena, fixes.keys().copied());
        let loose_ends = HashSet::from([
            "FileSegment".to_string(),
            "SelectStatementSegment".to_string(),
        ]);
        let no_match_grammar = HashSet::new();
        let ws_c = ws_cls();
        let nl_c = nl_cls();
        let mut validate = |_: &str, _: Vec<Token>, _: bool| -> Result<Option<bool>, ParseError> {
            Ok(Some(true))
        };

        let (new_arena, plan) = Fixer {
            arena: &arena,
            fixes,
            marked,
            loose_ends: &loose_ends,
            no_match_grammar: &no_match_grammar,
            whitespace: &ws_c,
            newline: &nl_c,
            new_leaves: &[],
            templated_file: tf,
            validate: &mut validate,
        }
        .run()
        .expect("ancestor-shifted fix should succeed");

        assert_eq!(plan.raw, "a\nb\n    c");
        // The inserted whitespace sits between `\n` (end at (3, 1)) and `c`
        // (shifted to (3, 1)), so it must get zero-length slice 4..4, not 4..8.
        let leaves = new_arena.raw_segments(new_arena.root());
        let ws_leaf = leaves[4];
        assert_eq!(new_arena.leaf_raw(ws_leaf), "    ");
        assert_eq!(
            new_arena.pos_marker(ws_leaf).unwrap().source_slice,
            Slice { start: 4, stop: 4 }
        );
    }

    #[test]
    fn new_leaf_with_anchor_pos_works_as_forward_sibling() {
        let (arena, tf) = sample_arena();
        let col_id = arena.children(arena.root())[2]; // "a" at 8..9

        let make_meta = |raw: &str, seg_type: &str| NewLeafMeta {
            segment_class: "SymbolSegment".to_string(),
            segment_type: seg_type.to_string(),
            class_type: seg_type.to_string(),
            raw: raw.to_string(),
            instance_types: vec![seg_type.to_string()],
            class_types: vec![seg_type.to_string(), "raw".to_string()],
            kwargs: RawSegmentKwargs::default(),
            is_code: true,
            is_comment: false,
            is_whitespace: false,
        };
        let new_leaves = vec![
            make_meta("(", "start_bracket"),
            make_meta("a", "symbol"),
            make_meta(")", "end_bracket"),
        ];

        let mut fixes = HashMap::new();
        fixes.insert(
            col_id,
            vec![EditOp::Replace(vec![
                LeafSpec::NewLeaf(0),
                LeafSpec::NewLeaf(1),
                LeafSpec::NewLeaf(2),
            ])],
        );
        let marked = mark_ancestors(&arena, fixes.keys().copied());
        let loose_ends = HashSet::from(["FileSegment".to_string()]);
        let no_match_grammar = HashSet::new();
        let ws_c = ws_cls();
        let nl_c = nl_cls();
        let mut validate = |_: &str, _: Vec<Token>, _: bool| -> Result<Option<bool>, ParseError> {
            Ok(Some(true))
        };

        let (new_arena, plan) = Fixer {
            arena: &arena,
            fixes,
            marked,
            loose_ends: &loose_ends,
            no_match_grammar: &no_match_grammar,
            whitespace: &ws_c,
            newline: &nl_c,
            new_leaves: &new_leaves,
            templated_file: tf,
            validate: &mut validate,
        }
        .run()
        .expect("NewLeaf inheriting anchor pos should work as forward sibling");

        assert_eq!(plan.raw, "select  (a)");
        let leaves = new_arena.raw_segments(new_arena.root());
        assert_eq!(
            new_arena.pos_marker(leaves[2]).unwrap().source_slice,
            Slice { start: 8, stop: 8 }
        );
        assert_eq!(
            new_arena.pos_marker(leaves[3]).unwrap().source_slice,
            Slice { start: 8, stop: 9 }
        );
        assert_eq!(
            new_arena.pos_marker(leaves[4]).unwrap().source_slice,
            Slice { start: 9, stop: 9 }
        );
    }

    #[test]
    fn copy_node_like_for_like_replace_skips_validation() {
        let sql = "a, b";
        let tf = Arc::new(TemplatedFile::new(
            sql.to_string(),
            "<test>".to_string(),
            None,
            None,
            None,
        ));
        let a = Node::Segment {
            segment_class: "SelectClauseElementSegment".into(),
            segment_type: Some("select_clause_element".into()),
            pos_marker: Some(PositionMarker::new(
                Slice { start: 0, stop: 1 },
                Slice { start: 0, stop: 1 },
                &tf,
                Some(1),
                Some(1),
            )),
            class_types: vec!["select_clause_element".to_string()],
            children: vec![make_raw(
                "NakedIdentifierSegment",
                "naked_identifier",
                "a",
                0,
                1,
                1,
                1,
                &tf,
            )],
        };
        let comma = make_raw("SymbolSegment", "comma", ",", 1, 2, 1, 2, &tf);
        let ws = make_raw("WhitespaceSegment", "whitespace", " ", 2, 3, 1, 3, &tf);
        let b = Node::Segment {
            segment_class: "SelectClauseElementSegment".into(),
            segment_type: Some("select_clause_element".into()),
            pos_marker: Some(PositionMarker::new(
                Slice { start: 3, stop: 4 },
                Slice { start: 3, stop: 4 },
                &tf,
                Some(1),
                Some(4),
            )),
            class_types: vec!["select_clause_element".to_string()],
            children: vec![make_raw(
                "NakedIdentifierSegment",
                "naked_identifier",
                "b",
                3,
                4,
                1,
                4,
                &tf,
            )],
        };
        let file = Node::Segment {
            segment_class: "FileSegment".into(),
            segment_type: Some("file".into()),
            pos_marker: Some(PositionMarker::new(
                Slice { start: 0, stop: 4 },
                Slice { start: 0, stop: 4 },
                &tf,
                Some(1),
                Some(1),
            )),
            class_types: vec!["file".to_string()],
            children: vec![a, comma, ws, b],
        };

        let arena = Arena::from_node(&file);
        let kids = arena.children(arena.root());
        let (a_id, b_id) = (kids[0], kids[3]);

        let mut fixes = HashMap::new();
        fixes.insert(a_id, vec![EditOp::Replace(vec![LeafSpec::CopyNode(b_id)])]);
        fixes.insert(b_id, vec![EditOp::Replace(vec![LeafSpec::CopyNode(a_id)])]);
        let marked = mark_ancestors(&arena, fixes.keys().copied());
        let loose_ends = HashSet::from(["FileSegment".to_string()]);
        let no_match_grammar = HashSet::new();
        let ws_c = ws_cls();
        let nl_c = nl_cls();
        let mut validate_calls = 0usize;
        let mut validate = |_: &str, _: Vec<Token>, _: bool| -> Result<Option<bool>, ParseError> {
            validate_calls += 1;
            Ok(Some(true))
        };

        let (_, plan) = Fixer {
            arena: &arena,
            fixes,
            marked,
            loose_ends: &loose_ends,
            no_match_grammar: &no_match_grammar,
            whitespace: &ws_c,
            newline: &nl_c,
            new_leaves: &[],
            templated_file: tf,
            validate: &mut validate,
        }
        .run()
        .expect("like-for-like container CopyNode swap should succeed");

        assert_eq!(plan.raw, "b, a");
        assert_eq!(validate_calls, 0);
    }
}
