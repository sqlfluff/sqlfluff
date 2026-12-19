//! Mutable, id-addressable arena tree for Rust-side linting & fixing.
//!
//! Today the Rust parser produces an immutable [`Node`] tree (see
//! [`super::types`]) which Python materialises into a pure-Python
//! `BaseSegment` tree where all linting and fixing happens.  The arena here is
//! the foundation for moving that work onto the Rust side: it is a flattened,
//! parent-linked tree addressed by stable [`NodeId`]s, so navigation
//! (`recursive_crawl`, `path_to`, ancestor walks) and — in later milestones —
//! edits become cheap, and Python only ever holds lightweight handles
//! (`(tree, node_id)`) rather than cloned subtrees.
//!
//! ## Milestone 1 scope (read-only navigation)
//!
//! This module currently implements direct ingest from [`MatchResult`] (and
//! [`Node`] for tests) plus the read-only navigation/accessor surface that the
//! Python rule API depends on.  uuids are minted lazily on first access
//! (sufficient for read-only linting); threading a stable uuid through
//! `apply_as_root` is deferred to the fixing milestone where cross-reingest
//! identity matters for `LintFix` anchoring.

// Milestone 1 scaffolding: `ArenaKind`, `PathStep`, `Arena::from_node`, `Arena::path_to`,
// and their construction helpers aren't wired up outside this module's own tests yet
// (see module docs above).
#![allow(dead_code)]

use std::borrow::{Borrow, Cow};
use std::cell::{Cell, RefCell};
use std::sync::Arc;

use hashbrown::{HashMap, HashSet};
use sqlfluffrs_types::token::CaseFold;
use sqlfluffrs_types::{PositionMarker, Token};

use super::match_result::{quoted_value_str, MatchResult, MatchedClass, MetaSegment};
use super::types::{MetaType, Node, RawSegmentKwargs};

/// Stable, arena-local identity for a node.  A plain index for milestone 1
/// (read-only); generational keys will be introduced alongside deletion in the
/// fixing milestone so that stale ids fail loudly instead of aliasing.
#[derive(Copy, Clone, PartialEq, Eq, Hash, Debug)]
pub struct NodeId(u32);

impl NodeId {
    #[inline]
    fn idx(self) -> usize {
        self.0 as usize
    }

    /// Pre-order index of this node in the arena.
    #[inline]
    pub fn index(self) -> usize {
        self.0 as usize
    }

    #[inline]
    pub fn try_from_index(idx: usize) -> Option<Self> {
        u32::try_from(idx).ok().map(Self)
    }
}

/// The payload of an arena node, mirroring the variants of [`Node`] but without
/// owned children (children live in [`ArenaNode::children`] as ids).
#[derive(Debug, Clone, PartialEq)]
enum ArenaKind {
    Raw {
        segment_class: Cow<'static, str>,
        segment_type: Cow<'static, str>,
        /// Class-level type (Python `.type`); see `Node::Raw::class_type`.
        class_type: Cow<'static, str>,
        raw: String,
        /// `Arc`-wrapped so `instance_types_arc`'s PyO3 caller
        /// (`PyHandle::instance_types`) can clone the handle under the arena
        /// lock, drop the guard, and only then build the Python list —
        /// never holding the lock across a Python allocation.
        instance_types: Arc<Vec<String>>,
        class_types: Vec<String>,
        kwargs: RawSegmentKwargs,
    },
    Segment {
        segment_class: Cow<'static, str>,
        segment_type: Option<Cow<'static, str>>,
        class_types: Vec<String>,
    },
    Meta {
        meta_type: MetaType,
        /// Template block identity; see `Node::Meta::block_uuid`.
        block_uuid: Option<u128>,
    },
    Unparsable {
        expected: String,
    },
    Empty,
}

/// Precomputed per-node classification flags, packed into a single byte.
///
/// Computed bottom-up whenever a node is allocated or its children change
/// (leaves at allocation; containers when their children are attached), so
/// [`Arena::is_code`], [`Arena::is_whitespace`], [`Arena::is_comment`],
/// [`Arena::is_meta`] and [`Arena::is_raw`] are O(1) bit checks instead of
/// recursive walks over the tree.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Default)]
pub(crate) struct NodeFlags(u8);

impl NodeFlags {
    /// Carries code (mirrors `BaseSegment.is_code`).
    pub const IS_CODE: Self = Self(1 << 0);
    /// Whitespace or a newline (mirrors `BaseSegment.is_whitespace`).
    pub const IS_WHITESPACE: Self = Self(1 << 1);
    /// A comment (mirrors `BaseSegment.is_comment`).
    pub const IS_COMMENT: Self = Self(1 << 2);
    /// An indentation/meta segment (mirrors `BaseSegment.is_meta`).
    pub const IS_META: Self = Self(1 << 3);
    /// A leaf with no children (mirrors `BaseSegment.is_raw`).
    pub const IS_RAW: Self = Self(1 << 4);

    pub const fn contains(self, other: Self) -> bool {
        (self.0 & other.0) != 0
    }

    pub const fn empty() -> Self {
        Self(0)
    }
}

impl std::ops::BitOr for NodeFlags {
    type Output = Self;

    fn bitor(self, other: Self) -> Self {
        Self(self.0 | other.0)
    }
}

impl std::ops::BitOrAssign for NodeFlags {
    fn bitor_assign(&mut self, other: Self) {
        self.0 |= other.0;
    }
}

/// A single node in the arena: payload, structural links, position, and lazily
/// computed caches.
#[derive(Clone)]
struct ArenaNode {
    /// Lazily minted process-unique id (`0` until first requested via [`Arena::uuid`]).
    uuid: Cell<u128>,
    parent: Option<NodeId>,
    parent_idx: usize,
    children: Vec<NodeId>,
    pos_marker: Option<PositionMarker>,
    kind: ArenaKind,
    /// [`NodeFlags`] classification, kept current by [`Arena::refresh_flags`]
    /// at every structural change.
    flags: NodeFlags,
    /// Cached joined raw for containers (mirrors `BaseSegment.raw`).  Reset on
    /// any structural mutation of this node or its descendants.
    cached_raw: RefCell<Option<String>>,
    /// Cached `descendant_type_set` (mirrors `BaseSegment.descendant_type_set`),
    /// used by the crawler to prune subtrees.
    descendant_types: RefCell<Option<Arc<HashSet<String>>>>,
    /// Cached `class_types` (mirrors `BaseSegment.class_types`) — computed
    /// once per node, then handed out as a cheap `Arc` clone.
    class_types_cache: RefCell<Option<Arc<Vec<String>>>>,
}

/// A flattened, parent-linked, id-addressable parse tree.
#[derive(Clone)]
pub struct Arena {
    nodes: Vec<ArenaNode>,
    root: NodeId,
    /// Lazily populated whenever [`Arena::uuid`] mints an id for a node.
    by_uuid: RefCell<HashMap<u128, NodeId>>,
}

/// A single step on a path between two nodes — mirrors Python's `PathStep`
/// dataclass (`segment`, `idx`, `len`, `code_idxs`).
#[derive(Debug, Clone, PartialEq)]
pub(crate) struct PathStep {
    pub(crate) node: NodeId,
    pub(crate) idx: usize,
    pub(crate) len: usize,
    pub(crate) code_idxs: Vec<usize>,
}

/// Saved `(NodeId, old_raw)` entries for rollback of a leaf-text edit step;
/// rollback also invalidates cached ancestors.
pub(crate) type LeafEditUndo = Vec<(NodeId, String)>;

/// Result of starting a same-length leaf-edit batch on an immutable [`Arena`].
pub(crate) struct LeafEditBatchInit {
    pub(crate) arena: Arena,
    pub(crate) leaves: Vec<NodeId>,
    pub(crate) raw: String,
    pub(crate) undo: LeafEditUndo,
}

impl Arena {
    // -- construction --------------------------------------------------------

    /// Build an arena from an existing [`Node`] tree.
    pub fn from_node(node: &Node) -> Self {
        let mut arena = Arena {
            nodes: Vec::new(),
            root: NodeId(0),
            by_uuid: RefCell::new(HashMap::new()),
        };
        let root = arena.ingest(node, None, 0);
        arena.root = root;
        arena
    }

    /// Build an arena directly from a [`MatchResult`] and borrowed tokens,
    /// avoiding `MatchResult::clone()` and the intermediate [`Node`] tree.
    ///
    /// Produces the exact same arena structure and node metadata as
    /// `Arena::from_node(&mr.clone().apply_as_root(tokens, leading, trailing))`.
    pub fn from_match_result<T: Borrow<Token>>(
        mr: &MatchResult,
        tokens: &[T],
        leading: &[T],
        trailing: &[T],
    ) -> Self {
        let est_nodes = tokens.len().saturating_mul(2) + leading.len() + trailing.len() + 1;
        let mut arena = Arena {
            nodes: Vec::with_capacity(est_nodes),
            root: NodeId(0),
            by_uuid: RefCell::new(HashMap::new()),
        };

        let root_class = MatchedClass::root();
        let root_id = arena.alloc(
            ArenaKind::Segment {
                segment_class: root_class.class_name,
                segment_type: root_class.segment_type,
                class_types: root_class.segment_kwargs.class_types.unwrap_or_default(),
            },
            None,
            None,
            0,
        );

        let mut root_children = Vec::with_capacity(leading.len() + trailing.len() + 4);

        for tok in leading {
            let cid = arena.alloc_token(tok.borrow(), Some(root_id), 0);
            root_children.push(cid);
        }

        // Mirror `file_mr = MatchResult { matched_slice: 0..tokens.len(),
        // matched_class: Some(MatchedClass::root()), child_matches: [mr] }`.
        let mr_start = mr.matched_slice.start.min(tokens.len());
        for tok in &tokens[..mr_start] {
            let cid = arena.alloc_token(tok.borrow(), Some(root_id), 0);
            root_children.push(cid);
        }

        arena.ingest_match_result(mr, tokens, Some(root_id), &mut root_children);

        let mr_end = mr.matched_slice.end.min(tokens.len());
        for tok in &tokens[mr_end..] {
            let cid = arena.alloc_token(tok.borrow(), Some(root_id), 0);
            root_children.push(cid);
        }

        for tok in trailing {
            let cid = arena.alloc_token(tok.borrow(), Some(root_id), 0);
            root_children.push(cid);
        }

        for (i, &cid) in root_children.iter().enumerate() {
            arena.nodes[cid.idx()].parent = Some(root_id);
            arena.nodes[cid.idx()].parent_idx = i;
        }
        let root_pm = arena.span_marker(&root_children);
        arena.nodes[root_id.idx()].pos_marker = root_pm;
        arena.nodes[root_id.idx()].children = root_children;
        arena.refresh_flags(root_id);
        arena.root = root_id;
        arena
    }

    /// Build an arena directly and iteratively from a pre-order flattened
    /// Python segment tree (produced by `rust_parser.rebuild_rs_tree`).
    ///
    /// Wire kind codes:
    /// - `0`: container segment
    /// - `1`: raw segment
    /// - `2`: indent meta
    /// - `3`: dedent meta
    /// - `4`: template placeholder meta
    /// - `5`: template loop meta
    /// - `6`: end-of-file meta
    /// - `7`: unparsable container segment
    ///
    /// NOTE: `RawSegmentKwargs` (trim/quote/casefold metadata) and
    /// `Meta::block_uuid` are defaulted on rebuilt arenas; current Rust-native
    /// rules do not read them.
    ///
    /// Returns `None` if the flattened representation is malformed.
    #[allow(clippy::too_many_arguments)]
    pub fn from_flat_segments(
        templated_file: &Arc<sqlfluffrs_types::TemplatedFile>,
        kinds: &[u8],
        class_or_flag: &[u32],
        count_or_instance_idx: &[u32],
        classes: &[(String, String, Vec<String>)],
        instance_types: Vec<Vec<String>>,
        texts: &[String],
        positions: &[i64],
    ) -> Option<Self> {
        #[repr(u8)]
        enum FlatKind {
            Segment = 0,
            Raw = 1,
            Indent = 2,
            Dedent = 3,
            Template = 4,
            TemplateLoop = 5,
            EndOfFile = 6,
            Unparsable = 7,
        }

        impl FlatKind {
            fn from_u8(v: u8) -> Option<Self> {
                match v {
                    0 => Some(Self::Segment),
                    1 => Some(Self::Raw),
                    2 => Some(Self::Indent),
                    3 => Some(Self::Dedent),
                    4 => Some(Self::Template),
                    5 => Some(Self::TemplateLoop),
                    6 => Some(Self::EndOfFile),
                    7 => Some(Self::Unparsable),
                    _ => None,
                }
            }
        }

        let n = kinds.len();
        if n == 0
            || class_or_flag.len() != n
            || count_or_instance_idx.len() != n
            || positions.len() != n.checked_mul(6)?
        {
            return None;
        }

        let inst_arcs: Vec<Arc<Vec<String>>> = instance_types.into_iter().map(Arc::new).collect();
        let mut arena = Arena {
            nodes: Vec::with_capacity(n),
            root: NodeId(0),
            by_uuid: RefCell::new(HashMap::new()),
        };

        // Stack of open container frames: (container NodeId, remaining expected children).
        let mut stack: Vec<(NodeId, usize)> = Vec::new();
        let mut text_cursor = 0usize;

        for i in 0..n {
            let kind = FlatKind::from_u8(kinds[i])?;
            let primary = class_or_flag[i];
            let secondary = count_or_instance_idx[i];

            let (parent, parent_idx) = if i == 0 {
                (None, 0)
            } else {
                let (pid, rem) = stack.last_mut()?;
                *rem -= 1;
                let pid = *pid;
                let idx = arena.nodes[pid.idx()].children.len();
                (Some(pid), idx)
            };

            let p = &positions[i * 6..i * 6 + 6];
            let pos_marker =
                if p[0] >= 0 && p[1] >= 0 && p[2] >= 0 && p[3] >= 0 && p[4] >= 0 && p[5] >= 0 {
                    Some(PositionMarker::new(
                        sqlfluffrs_types::Slice {
                            start: p[0] as usize,
                            stop: p[1] as usize,
                        },
                        sqlfluffrs_types::Slice {
                            start: p[2] as usize,
                            stop: p[3] as usize,
                        },
                        templated_file,
                        Some(p[4] as usize),
                        Some(p[5] as usize),
                    ))
                } else {
                    None
                };

            let mut next_text = || {
                let t = texts.get(text_cursor).cloned();
                text_cursor += 1;
                t
            };

            let (arena_kind, child_count) = match kind {
                FlatKind::Segment => {
                    let (name, class_type, class_types) = classes.get(primary as usize)?;
                    (
                        ArenaKind::Segment {
                            segment_class: Cow::Owned(name.clone()),
                            segment_type: Some(Cow::Owned(class_type.clone())),
                            class_types: class_types.clone(),
                        },
                        secondary as usize,
                    )
                }
                FlatKind::Raw => {
                    let (name, class_type, class_types) = classes.get(primary as usize)?;
                    let inst = inst_arcs.get(secondary as usize)?.clone();
                    let segment_type = inst.first().cloned().unwrap_or_else(|| class_type.clone());
                    // Mirror `Node::new_raw_with_class_types`: merge instance_types
                    // into class_types so `is_type` / `class_types()` include both.
                    let mut merged_class_types = class_types.clone();
                    for t in inst.iter() {
                        if !merged_class_types.contains(t) {
                            merged_class_types.push(t.clone());
                        }
                    }
                    (
                        ArenaKind::Raw {
                            segment_class: Cow::Owned(name.clone()),
                            segment_type: Cow::Owned(segment_type),
                            class_type: Cow::Owned(class_type.clone()),
                            raw: next_text()?,
                            instance_types: inst,
                            class_types: merged_class_types,
                            kwargs: RawSegmentKwargs::default(),
                        },
                        0,
                    )
                }
                FlatKind::Indent => (
                    ArenaKind::Meta {
                        meta_type: MetaType::Indent {
                            is_implicit: primary != 0,
                        },
                        block_uuid: None,
                    },
                    0,
                ),
                FlatKind::Dedent => (
                    ArenaKind::Meta {
                        meta_type: MetaType::Dedent {
                            is_implicit: primary != 0,
                        },
                        block_uuid: None,
                    },
                    0,
                ),
                FlatKind::Template => (
                    ArenaKind::Meta {
                        meta_type: MetaType::Template {
                            source_str: next_text()?,
                            block_type: next_text()?,
                        },
                        block_uuid: None,
                    },
                    0,
                ),
                FlatKind::TemplateLoop => (
                    ArenaKind::Meta {
                        meta_type: MetaType::TemplateLoop,
                        block_uuid: None,
                    },
                    0,
                ),
                FlatKind::EndOfFile => (
                    ArenaKind::Meta {
                        meta_type: MetaType::EndOfFile,
                        block_uuid: None,
                    },
                    0,
                ),
                FlatKind::Unparsable => (
                    ArenaKind::Unparsable {
                        expected: next_text()?,
                    },
                    secondary as usize,
                ),
            };

            let id = arena.alloc(arena_kind, pos_marker, parent, parent_idx);
            if let Some(pid) = parent {
                arena.nodes[pid.idx()].children.push(id);
            }

            // Push a new container onto the stack before popping completed
            // ancestors, so an ancestor whose last child is itself a container
            // is only refreshed after that child's entire subtree is finalized
            // (true bottom-up order).
            if child_count > 0 {
                if child_count > n - i - 1 {
                    return None;
                }
                arena.nodes[id.idx()].children.reserve_exact(child_count);
                stack.push((id, child_count));
            } else {
                while let Some(&(pid, 0)) = stack.last() {
                    stack.pop();
                    arena.refresh_flags(pid);
                }
            }
        }

        if !stack.is_empty() || text_cursor != texts.len() {
            return None;
        }
        arena.root = NodeId(0);
        Some(arena)
    }

    fn span_marker(&self, children: &[NodeId]) -> Option<PositionMarker> {
        PositionMarker::from_child_markers_iter(
            children
                .iter()
                .filter_map(|&cid| self.nodes[cid.idx()].pos_marker.as_ref()),
        )
    }

    fn point_pos_at_token_idx<T: Borrow<Token>>(
        tokens: &[T],
        idx: usize,
    ) -> Option<PositionMarker> {
        if idx < tokens.len() {
            tokens[idx]
                .borrow()
                .pos_marker
                .as_ref()
                .map(|pm| pm.start_point_marker())
        } else if idx > 0 {
            tokens[idx - 1]
                .borrow()
                .pos_marker
                .as_ref()
                .map(|pm| pm.end_point_marker())
        } else {
            None
        }
    }

    fn alloc_meta(
        &mut self,
        meta_type: MetaSegment,
        pos_marker: Option<PositionMarker>,
        parent: Option<NodeId>,
        parent_idx: usize,
    ) -> NodeId {
        let mt = match meta_type {
            MetaSegment::Indent { is_implicit } => MetaType::Indent { is_implicit },
            MetaSegment::Dedent { is_implicit } => MetaType::Dedent { is_implicit },
        };
        self.alloc(
            ArenaKind::Meta {
                meta_type: mt,
                block_uuid: None,
            },
            pos_marker,
            parent,
            parent_idx,
        )
    }

    fn alloc_token(&mut self, tok: &Token, parent: Option<NodeId>, parent_idx: usize) -> NodeId {
        if tok.is_meta {
            let meta_type = match tok.token_type.as_ref() {
                "end_of_file" => MetaType::EndOfFile,
                "indent" => MetaType::Indent { is_implicit: false },
                "dedent" => MetaType::Dedent { is_implicit: false },
                "template_loop" => MetaType::TemplateLoop,
                _ => MetaType::Template {
                    source_str: tok
                        .source_str
                        .clone()
                        .unwrap_or_else(|| tok.raw().to_owned()),
                    block_type: tok.block_type().expect("block_type for template"),
                },
            };
            self.alloc(
                ArenaKind::Meta {
                    meta_type,
                    block_uuid: tok.block_uuid.map(|u| u.as_u128()),
                },
                tok.pos_marker.clone(),
                parent,
                parent_idx,
            )
        } else {
            let segment_type: Cow<'static, str> = tok
                .instance_types
                .first()
                .map(|s| Cow::Owned(s.clone()))
                .unwrap_or_else(|| tok.token_type.clone());
            let mut class_types =
                Vec::with_capacity(tok.instance_types.len() + tok.class_types.len() + 1);
            for t in &tok.instance_types {
                if !class_types.iter().any(|s| s == t) {
                    class_types.push(t.clone());
                }
            }
            if !class_types.iter().any(|s| s == segment_type.as_ref()) {
                class_types.push(segment_type.to_string());
            }
            for t in tok.class_types.iter() {
                if !class_types.iter().any(|s| s == t) {
                    class_types.push(t.clone());
                }
            }
            self.alloc(
                ArenaKind::Raw {
                    segment_class: tok.class_name.clone(),
                    segment_type,
                    class_type: tok.token_type.clone(),
                    raw: tok.raw().to_owned(),
                    instance_types: Arc::new(tok.instance_types.clone()),
                    class_types,
                    kwargs: RawSegmentKwargs {
                        trim_chars: tok.trim_chars.clone().map(Arc::new),
                        trim_start: tok.trim_start.clone().map(Arc::new),
                        quoted_value: quoted_value_str(tok.quoted_value().cloned()),
                        escape_replacements: tok.escape_replacements_arc(),
                        casefold: tok.casefold(),
                    },
                },
                tok.pos_marker.clone(),
                parent,
                parent_idx,
            )
        }
    }

    fn ingest_mr_children<T: Borrow<Token>>(
        &mut self,
        mr: &MatchResult,
        tokens: &[T],
        parent: Option<NodeId>,
        out: &mut Vec<NodeId>,
    ) {
        let mut current_idx = mr.matched_slice.start;

        if mr.insert_segments.is_empty() {
            if mr.child_matches.is_empty() {
                let end = mr.matched_slice.end.min(tokens.len());
                for tok in &tokens[current_idx.min(end)..end] {
                    let cid = self.alloc_token(tok.borrow(), parent, 0);
                    out.push(cid);
                }
                return;
            }
            let is_sorted = mr
                .child_matches
                .windows(2)
                .all(|w| w[0].matched_slice.start <= w[1].matched_slice.start);
            if is_sorted {
                for child_rc in &mr.child_matches {
                    let pos = child_rc.matched_slice.start;
                    if pos > current_idx {
                        let end = pos.min(tokens.len());
                        for tok in &tokens[current_idx.min(end)..end] {
                            let cid = self.alloc_token(tok.borrow(), parent, 0);
                            out.push(cid);
                        }
                    } else if pos < current_idx {
                        panic!(
                            "Trigger position {} is before current_idx {}",
                            pos, current_idx
                        );
                    }
                    self.ingest_match_result(child_rc, tokens, parent, out);
                    current_idx = child_rc.matched_slice.end;
                }
            } else {
                let mut sorted: Vec<&MatchResult> =
                    mr.child_matches.iter().map(|c| c.as_ref()).collect();
                sorted.sort_by_key(|c| c.matched_slice.start);
                for child in sorted {
                    let pos = child.matched_slice.start;
                    if pos > current_idx {
                        let end = pos.min(tokens.len());
                        for tok in &tokens[current_idx.min(end)..end] {
                            let cid = self.alloc_token(tok.borrow(), parent, 0);
                            out.push(cid);
                        }
                    } else if pos < current_idx {
                        panic!(
                            "Trigger position {} is before current_idx {}",
                            pos, current_idx
                        );
                    }
                    self.ingest_match_result(child, tokens, parent, out);
                    current_idx = child.matched_slice.end;
                }
            }
        } else {
            enum Trigger<'a> {
                Meta(MetaSegment),
                Child(&'a MatchResult),
            }
            let mut triggers: Vec<(usize, u8, Trigger<'_>)> =
                Vec::with_capacity(mr.insert_segments.len() + mr.child_matches.len());
            for &(idx, meta) in &mr.insert_segments {
                triggers.push((idx, 0, Trigger::Meta(meta)));
            }
            for child_rc in &mr.child_matches {
                triggers.push((child_rc.matched_slice.start, 1, Trigger::Child(child_rc)));
            }
            triggers.sort_by_key(|&(pos, rank, _)| (pos, rank));

            for (pos, _, trigger) in triggers {
                if pos > current_idx {
                    let end = pos.min(tokens.len());
                    for tok in &tokens[current_idx.min(end)..end] {
                        let cid = self.alloc_token(tok.borrow(), parent, 0);
                        out.push(cid);
                    }
                    current_idx = pos;
                } else if pos < current_idx {
                    panic!(
                        "Trigger position {} is before current_idx {}",
                        pos, current_idx
                    );
                }
                match trigger {
                    Trigger::Meta(meta_type) => {
                        let pm = Self::point_pos_at_token_idx(tokens, pos);
                        let cid = self.alloc_meta(meta_type, pm, parent, 0);
                        out.push(cid);
                    }
                    Trigger::Child(child) => {
                        self.ingest_match_result(child, tokens, parent, out);
                        current_idx = child.matched_slice.end;
                    }
                }
            }
        }

        if current_idx < mr.matched_slice.end {
            let end = mr.matched_slice.end.min(tokens.len());
            for tok in &tokens[current_idx.min(end)..end] {
                let cid = self.alloc_token(tok.borrow(), parent, 0);
                out.push(cid);
            }
        }
    }

    fn ingest_match_result<T: Borrow<Token>>(
        &mut self,
        mr: &MatchResult,
        tokens: &[T],
        parent: Option<NodeId>,
        out: &mut Vec<NodeId>,
    ) {
        if mr.matched_slice.is_empty() {
            if let Some(ref matched_class) = mr.matched_class {
                panic!(
                    "Tried to apply zero-length MatchResult with matched_class. This MatchResult is invalid. {:?} @{:?}",
                    matched_class, mr.matched_slice
                );
            }
            if !mr.child_matches.is_empty() {
                panic!(
                    "Tried to apply zero-length MatchResult with child_matches. This MatchResult is invalid. Result: @{:?}",
                    mr
                );
            }
            for &(idx, meta_type) in &mr.insert_segments {
                let pm = Self::point_pos_at_token_idx(tokens, idx);
                let cid = self.alloc_meta(meta_type, pm, parent, 0);
                out.push(cid);
            }
            return;
        }

        let Some(ref match_class) = mr.matched_class else {
            self.ingest_mr_children(mr, tokens, parent, out);
            return;
        };

        // Fast path: single-token base-parser match (String/Typed/MultiString).
        // Mirrors `match_result.rs` single-token raw retagging directly without
        // allocating a child Vec or intermediate token node.
        if mr.child_matches.is_empty()
            && mr.insert_segments.is_empty()
            && mr.matched_slice.end == mr.matched_slice.start + 1
            && mr.matched_slice.start < tokens.len()
            && !match_class.is_unparsable()
            && match_class.segment_type.is_some()
        {
            let tok = tokens[mr.matched_slice.start].borrow();
            if !tok.is_meta {
                let mut instance_types = match_class
                    .segment_kwargs
                    .instance_types
                    .clone()
                    .unwrap_or_default();
                if instance_types.is_empty() {
                    if let Some(ref seg_type) = match_class.segment_type {
                        instance_types.push(seg_type.to_string());
                    }
                }
                let effective_segment_type: Cow<'static, str> = match_class
                    .segment_type
                    .clone()
                    .or_else(|| instance_types.first().map(|s| Cow::Owned(s.clone())))
                    .unwrap_or(Cow::Borrowed("raw"));
                let class_type = match_class
                    .class_type
                    .clone()
                    .unwrap_or_else(|| effective_segment_type.clone());
                let raw_class_ct = match_class
                    .segment_kwargs
                    .class_types
                    .as_deref()
                    .unwrap_or(&[]);
                let class_types =
                    Node::build_class_types(&effective_segment_type, &instance_types, raw_class_ct);
                let id = self.alloc(
                    ArenaKind::Raw {
                        segment_class: match_class.class_name.clone(),
                        segment_type: effective_segment_type,
                        class_type,
                        raw: tok.raw().to_owned(),
                        instance_types: Arc::new(instance_types),
                        class_types,
                        kwargs: RawSegmentKwargs {
                            trim_chars: match_class.segment_kwargs.trim_chars.clone().map(Arc::new),
                            trim_start: None,
                            quoted_value: quoted_value_str(
                                match_class.segment_kwargs.quoted_value.clone(),
                            ),
                            escape_replacements: match_class
                                .segment_kwargs
                                .escape_replacements
                                .clone(),
                            casefold: match_class.segment_kwargs.casefold,
                        },
                    },
                    tok.pos_marker.clone(),
                    parent,
                    0,
                );
                out.push(id);
                return;
            }
        }

        // Rare path: a raw class with its own grammar (e.g. sparksql `DIV`
        // binary_operator) retypes its single raw child in place instead of
        // wrapping it in a container.
        let may_retype_single_raw = !match_class.is_unparsable()
            && match_class
                .segment_kwargs
                .class_types
                .as_ref()
                .is_some_and(|ct| ct.iter().any(|t| t == "raw"));

        if may_retype_single_raw {
            // Pre-order: allocate the container before ingesting its children
            // so the NodeId invariant (a parent's index precedes its
            // children's) holds on the fallback path below, where the
            // container wraps children that were already allocated.
            let container_id = self.alloc(
                ArenaKind::Segment {
                    segment_class: match_class.class_name.clone(),
                    segment_type: match_class.segment_type.clone(),
                    class_types: match_class
                        .segment_kwargs
                        .class_types
                        .clone()
                        .unwrap_or_default(),
                },
                None,
                parent,
                0,
            );
            let mut child_ids = Vec::new();
            self.ingest_mr_children(mr, tokens, Some(container_id), &mut child_ids);
            if child_ids.len() == 1 {
                let cid = child_ids[0];
                let mut retyped = false;
                if let ArenaKind::Raw {
                    ref mut segment_class,
                    ref mut segment_type,
                    ref mut class_type,
                    ref mut instance_types,
                    ref mut class_types,
                    ref mut kwargs,
                    ..
                } = self.nodes[cid.idx()].kind
                {
                    let new_seg_type = match_class
                        .segment_type
                        .clone()
                        .unwrap_or(Cow::Borrowed("raw"));
                    let new_class_type = match_class
                        .class_type
                        .clone()
                        .unwrap_or_else(|| new_seg_type.clone());
                    let new_inst = match_class
                        .segment_kwargs
                        .instance_types
                        .clone()
                        .unwrap_or_default();
                    let raw_class_ct = match_class
                        .segment_kwargs
                        .class_types
                        .as_deref()
                        .unwrap_or(&[]);
                    let new_ct = Node::build_class_types(&new_seg_type, &new_inst, raw_class_ct);
                    *segment_class = match_class.class_name.clone();
                    *segment_type = new_seg_type;
                    *class_type = new_class_type;
                    *instance_types = Arc::new(new_inst);
                    *class_types = new_ct;
                    kwargs.trim_chars = None;
                    kwargs.trim_start = None;
                    retyped = true;
                }
                if retyped {
                    // The container turned out to be unneeded: `cid` is the
                    // only node allocated after it, so swap the two slots and
                    // pop the container off the end. `cid` takes over
                    // `container_id`'s index; nothing has recorded either id
                    // yet (`out` is unpushed and no ancestor has attached
                    // `children`).
                    debug_assert_eq!(cid.idx(), container_id.idx() + 1);
                    debug_assert_eq!(cid.idx() + 1, self.nodes.len());
                    self.nodes.swap(container_id.idx(), cid.idx());
                    self.nodes.pop();
                    self.nodes[container_id.idx()].parent = parent;
                    // The retype rewrote the node's classification metadata in
                    // place, so recompute its flags.
                    self.refresh_flags(container_id);
                    out.push(container_id);
                    return;
                }
            }
            // Fallback: keep the container and adopt the already-allocated
            // children (their parent was already set at ingestion).
            let pm = self.span_marker(&child_ids);
            self.nodes[container_id.idx()].pos_marker = pm;
            for (i, &cid) in child_ids.iter().enumerate() {
                self.nodes[cid.idx()].parent_idx = i;
            }
            self.nodes[container_id.idx()].children = child_ids;
            self.refresh_flags(container_id);
            out.push(container_id);
            return;
        }

        // Standard container: allocate pre-order so children already know their parent.
        let container_id = self.alloc(
            ArenaKind::Segment {
                segment_class: match_class.class_name.clone(),
                segment_type: match_class.segment_type.clone(),
                class_types: match_class
                    .segment_kwargs
                    .class_types
                    .clone()
                    .unwrap_or_default(),
            },
            None,
            parent,
            0,
        );
        let mut child_ids = Vec::with_capacity(mr.child_matches.len() + mr.insert_segments.len());
        self.ingest_mr_children(mr, tokens, Some(container_id), &mut child_ids);
        for (i, &cid) in child_ids.iter().enumerate() {
            self.nodes[cid.idx()].parent_idx = i;
        }
        let pm = self.span_marker(&child_ids);
        self.nodes[container_id.idx()].pos_marker = pm;
        self.nodes[container_id.idx()].children = child_ids;
        self.refresh_flags(container_id);
        out.push(container_id);
    }

    fn alloc(
        &mut self,
        kind: ArenaKind,
        pos_marker: Option<PositionMarker>,
        parent: Option<NodeId>,
        parent_idx: usize,
    ) -> NodeId {
        let id = NodeId(self.nodes.len() as u32);
        self.nodes.push(ArenaNode {
            uuid: Cell::new(0),
            parent,
            parent_idx,
            children: Vec::new(),
            pos_marker,
            kind,
            flags: NodeFlags::default(),
            cached_raw: RefCell::new(None),
            descendant_types: RefCell::new(None),
            class_types_cache: RefCell::new(None),
        });
        self.refresh_flags(id);
        id
    }

    /// Classification flags for a raw leaf, derived from its type metadata.
    /// Mirrors the `ArenaKind::Raw` arms of the (now O(1)) `is_code`,
    /// `is_whitespace` and `is_comment` predicates.
    fn raw_flags(
        segment_type: &str,
        instance_types: &[String],
        class_types: &[String],
    ) -> NodeFlags {
        let mut flags = NodeFlags::IS_RAW;
        let non_code_by_instance = instance_types.iter().any(|t| {
            matches!(
                t.as_str(),
                "whitespace"
                    | "newline"
                    | "comment"
                    | "inline_comment"
                    | "block_comment"
                    | "trailing_newline"
            )
        });
        let non_code_by_type =
            segment_type.contains("comment") || matches!(segment_type, "whitespace" | "newline");
        let non_code_by_class = class_types
            .iter()
            .any(|t| matches!(t.as_str(), "comment" | "whitespace" | "newline"));
        if !(non_code_by_instance || non_code_by_type || non_code_by_class) {
            flags |= NodeFlags::IS_CODE;
        }
        let ws_by_instance = instance_types
            .iter()
            .any(|t| matches!(t.as_str(), "whitespace" | "newline"));
        let ws_by_type = matches!(segment_type, "whitespace" | "newline");
        let ws_by_class = class_types
            .iter()
            .any(|t| matches!(t.as_str(), "whitespace" | "newline"));
        if ws_by_instance || ws_by_type || ws_by_class {
            flags |= NodeFlags::IS_WHITESPACE;
        }
        if segment_type.contains("comment") || class_types.iter().any(|t| t == "comment") {
            flags |= NodeFlags::IS_COMMENT;
        }
        flags
    }

    /// Compute [`NodeFlags`] for `id` from its kind and children. Callers must
    /// have finalized the children's flags first (bottom-up order).
    fn compute_flags(&self, id: NodeId) -> NodeFlags {
        match &self.node(id).kind {
            ArenaKind::Raw {
                segment_type,
                instance_types,
                class_types,
                ..
            } => Self::raw_flags(segment_type, instance_types, class_types),
            ArenaKind::Meta { .. } => NodeFlags::IS_META | NodeFlags::IS_RAW,
            ArenaKind::Empty => NodeFlags::IS_RAW,
            ArenaKind::Segment { .. } | ArenaKind::Unparsable { .. } => {
                // An unparsable segment counts as code regardless of children.
                let unparsable = matches!(self.node(id).kind, ArenaKind::Unparsable { .. });
                let kids = self.children(id);
                if kids.is_empty() {
                    let mut flags = NodeFlags::IS_RAW;
                    if unparsable {
                        flags |= NodeFlags::IS_CODE;
                    }
                    flags
                } else {
                    let mut flags = NodeFlags::empty();
                    if unparsable
                        || kids
                            .iter()
                            .any(|&c| self.node(c).flags.contains(NodeFlags::IS_CODE))
                    {
                        flags |= NodeFlags::IS_CODE;
                    }
                    if kids
                        .iter()
                        .all(|&c| self.node(c).flags.contains(NodeFlags::IS_WHITESPACE))
                    {
                        flags |= NodeFlags::IS_WHITESPACE;
                    }
                    if kids
                        .iter()
                        .all(|&c| self.node(c).flags.contains(NodeFlags::IS_COMMENT))
                    {
                        flags |= NodeFlags::IS_COMMENT;
                    }
                    flags
                }
            }
        }
    }

    /// Recompute and store `id`'s [`NodeFlags`]. Must be called after any
    /// structural change to `id` (children attached/replaced) or to its
    /// kind's classification metadata (raw retyping), and only once `id`'s
    /// children's flags are themselves final.
    fn refresh_flags(&mut self, id: NodeId) {
        self.nodes[id.idx()].flags = self.compute_flags(id);
    }

    fn ingest(&mut self, node: &Node, parent: Option<NodeId>, parent_idx: usize) -> NodeId {
        match node {
            Node::Raw {
                segment_class,
                segment_type,
                class_type,
                raw,
                pos_marker,
                instance_types,
                class_types,
                segment_kwargs,
            } => self.alloc(
                ArenaKind::Raw {
                    segment_class: segment_class.clone(),
                    segment_type: segment_type.clone(),
                    class_type: class_type.clone(),
                    raw: raw.clone(),
                    instance_types: Arc::new(instance_types.clone()),
                    class_types: class_types.clone(),
                    kwargs: segment_kwargs.clone(),
                },
                pos_marker.clone(),
                parent,
                parent_idx,
            ),
            Node::Segment {
                segment_class,
                segment_type,
                pos_marker,
                class_types,
                children,
            } => {
                let id = self.alloc(
                    ArenaKind::Segment {
                        segment_class: segment_class.clone(),
                        segment_type: segment_type.clone(),
                        class_types: class_types.clone(),
                    },
                    pos_marker.clone(),
                    parent,
                    parent_idx,
                );
                let child_ids: Vec<NodeId> = children
                    .iter()
                    .enumerate()
                    .map(|(i, c)| self.ingest(c, Some(id), i))
                    .collect();
                self.nodes[id.idx()].children = child_ids;
                self.refresh_flags(id);
                id
            }
            Node::Unparsable {
                expected,
                pos_marker,
                children,
            } => {
                let id = self.alloc(
                    ArenaKind::Unparsable {
                        expected: expected.clone(),
                    },
                    pos_marker.clone(),
                    parent,
                    parent_idx,
                );
                let child_ids: Vec<NodeId> = children
                    .iter()
                    .enumerate()
                    .map(|(i, c)| self.ingest(c, Some(id), i))
                    .collect();
                self.nodes[id.idx()].children = child_ids;
                self.refresh_flags(id);
                id
            }
            Node::Meta {
                meta_type,
                pos_marker,
                block_uuid,
            } => self.alloc(
                ArenaKind::Meta {
                    meta_type: meta_type.clone(),
                    block_uuid: *block_uuid,
                },
                pos_marker.clone(),
                parent,
                parent_idx,
            ),
            Node::Empty => self.alloc(ArenaKind::Empty, None, parent, parent_idx),
        }
    }

    // -- basic access --------------------------------------------------------

    #[inline]
    pub fn root(&self) -> NodeId {
        self.root
    }

    #[inline]
    fn node(&self, id: NodeId) -> &ArenaNode {
        &self.nodes[id.idx()]
    }

    #[inline]
    pub fn len(&self) -> usize {
        self.nodes.len()
    }

    // Companion to `len()` for the accessor surface; not yet wired up on the
    // Python side (the façade will use it), so allow it to be unused for now.
    #[inline]
    #[allow(dead_code)]
    pub fn is_empty(&self) -> bool {
        self.nodes.is_empty()
    }

    pub fn node_by_uuid(&self, uuid: u128) -> Option<NodeId> {
        self.by_uuid.borrow().get(&uuid).copied()
    }

    #[inline]
    pub fn children(&self, id: NodeId) -> &[NodeId] {
        &self.nodes[id.idx()].children
    }

    #[inline]
    pub fn parent(&self, id: NodeId) -> Option<NodeId> {
        self.nodes[id.idx()].parent
    }

    #[inline]
    pub fn uuid(&self, id: NodeId) -> u128 {
        let cell = &self.nodes[id.idx()].uuid;
        let existing = cell.get();
        if existing != 0 {
            return existing;
        }
        let minted = sqlfluffrs_types::identity::next_id();
        cell.set(minted);
        // Invariant: once node detachment/tombstoning lands, `uuid()` must
        // still mint into `cell` but skip inserting into `by_uuid` for
        // detached nodes so `node_by_uuid()` never resolves a tombstone.
        self.by_uuid.borrow_mut().insert(minted, id);
        minted
    }

    #[inline]
    pub fn pos_marker(&self, id: NodeId) -> Option<PositionMarker> {
        self.nodes[id.idx()].pos_marker.clone()
    }

    #[inline]
    pub fn pos_marker_ref(&self, id: NodeId) -> Option<&PositionMarker> {
        self.nodes[id.idx()].pos_marker.as_ref()
    }

    /// Zero-copy raw text for a leaf node (empty string for metas/containers).
    #[inline]
    pub fn leaf_raw(&self, id: NodeId) -> &str {
        match &self.node(id).kind {
            ArenaKind::Raw { raw, .. } => raw.as_str(),
            _ => "",
        }
    }

    // -- payload accessors (mirror Node / BaseSegment) -----------------------

    /// Joined raw text (cached for containers).
    pub fn raw(&self, id: NodeId) -> String {
        let n = self.node(id);
        match &n.kind {
            ArenaKind::Raw { raw, .. } => raw.clone(),
            ArenaKind::Meta { .. } | ArenaKind::Empty => String::new(),
            ArenaKind::Segment { .. } | ArenaKind::Unparsable { .. } => {
                if let Some(cached) = n.cached_raw.borrow().as_ref() {
                    return cached.clone();
                }
                let mut s = String::new();
                for &c in &n.children {
                    s.push_str(&self.raw(c));
                }
                *n.cached_raw.borrow_mut() = Some(s.clone());
                s
            }
        }
    }

    pub fn raw_upper(&self, id: NodeId) -> String {
        self.raw(id).to_uppercase()
    }

    /// Semantic type string (mirrors [`Node::get_type`]).
    pub fn get_type(&self, id: NodeId) -> String {
        match &self.node(id).kind {
            ArenaKind::Raw { segment_type, .. } => segment_type.to_string(),
            ArenaKind::Segment { segment_type, .. } => {
                segment_type.as_deref().unwrap_or_default().to_string()
            }
            ArenaKind::Meta { meta_type, .. } => meta_type_str(meta_type).to_string(),
            ArenaKind::Unparsable { .. } => "unparsable".to_string(),
            ArenaKind::Empty => "empty".to_string(),
        }
    }

    /// Class-level type (Python `.type`). Only raws can carry an instance
    /// override, so every other node's class type is its `get_type`.
    pub fn class_type(&self, id: NodeId) -> String {
        match &self.node(id).kind {
            ArenaKind::Raw { class_type, .. } => class_type.to_string(),
            _ => self.get_type(id),
        }
    }

    /// The structural class types every node of a given kind carries, mirroring
    /// the Python `RawSegment`/`MetaSegment`/`BaseSegment` class hierarchy
    /// (which always contributes `raw`/`base`/`meta` to `_class_types`).  These
    /// are deterministic by node kind, unlike the dialect-specific raw-class
    /// ancestors (e.g. `word` for `KeywordSegment`) which come from the parser's
    /// codegen data.
    fn structural_types(&self, id: NodeId) -> &'static [&'static str] {
        match &self.node(id).kind {
            ArenaKind::Raw { .. } => &["raw", "base"],
            ArenaKind::Segment { .. } => &["base"],
            // Python's `Dedent` subclasses `Indent`, so a dedent node carries
            // `indent` in its `_class_types` in addition to `dedent`.  Metas are
            // parser-inserted (not token-matched), so this core hierarchy isn't
            // in the grammar tables and must be encoded here.
            ArenaKind::Meta {
                meta_type: MetaType::Dedent { .. },
                ..
            } => &["dedent", "indent", "meta", "raw", "base"],
            ArenaKind::Meta { .. } => &["meta", "raw", "base"],
            ArenaKind::Unparsable { .. } => &["unparsable", "base"],
            ArenaKind::Empty => &[],
        }
    }

    /// Mirrors [`Node::is_type`], plus the structural hierarchy types.
    pub fn is_type(&self, id: NodeId, target: &str) -> bool {
        if self.structural_types(id).contains(&target) {
            return true;
        }
        match &self.node(id).kind {
            ArenaKind::Raw {
                segment_type,
                class_types,
                ..
            } => segment_type.as_ref() == target || class_types.iter().any(|t| t == target),
            ArenaKind::Segment {
                segment_type,
                class_types,
                ..
            } => segment_type.as_deref() == Some(target) || class_types.iter().any(|t| t == target),
            _ => self.get_type(id) == target,
        }
    }

    pub fn is_any_type(&self, id: NodeId, targets: &[String]) -> bool {
        targets.iter().any(|t| self.is_type(id, t))
    }

    /// The set of types this node "is" — `class_types`, the semantic type, and
    /// the structural hierarchy types.
    fn node_type_set(&self, id: NodeId) -> Vec<String> {
        let mut out: Vec<String> = match &self.node(id).kind {
            ArenaKind::Raw { class_types, .. } => class_types.clone(),
            ArenaKind::Segment { class_types, .. } => class_types.clone(),
            _ => Vec::new(),
        };
        let push_unique = |out: &mut Vec<String>, t: String| {
            if !out.iter().any(|x| x == &t) {
                out.push(t);
            }
        };
        push_unique(&mut out, self.get_type(id));
        for t in self.structural_types(id) {
            push_unique(&mut out, t.to_string());
        }
        out
    }

    /// This node's `class_types`, cached and handed out as a cheap `Arc`
    /// clone (mirrors `descendant_type_set`'s caching below) so callers can
    /// drop the arena lock before building a Python object from it.
    pub fn class_types(&self, id: NodeId) -> Arc<Vec<String>> {
        if let Some(cached) = self.node(id).class_types_cache.borrow().as_ref() {
            return cached.clone();
        }
        let rc = Arc::new(self.node_type_set(id));
        *self.node(id).class_types_cache.borrow_mut() = Some(rc.clone());
        rc
    }

    /// Instance types for a raw token: a cheap `Arc` clone (a refcount bump,
    /// not a deep copy) so callers can drop the arena lock before building a
    /// Python object from it.
    pub fn instance_types_arc(&self, id: NodeId) -> Arc<Vec<String>> {
        match &self.node(id).kind {
            ArenaKind::Raw { instance_types, .. } => instance_types.clone(),
            _ => Arc::new(Vec::new()),
        }
    }

    pub fn segment_class(&self, id: NodeId) -> Option<String> {
        match &self.node(id).kind {
            ArenaKind::Raw { segment_class, .. } | ArenaKind::Segment { segment_class, .. } => {
                Some(segment_class.to_string())
            }
            _ => None,
        }
    }

    /// `is_implicit` flag for Indent/Dedent meta nodes (`None` for non-metas).
    pub fn is_implicit(&self, id: NodeId) -> Option<bool> {
        match &self.node(id).kind {
            ArenaKind::Meta {
                meta_type: MetaType::Indent { is_implicit } | MetaType::Dedent { is_implicit },
                ..
            } => Some(*is_implicit),
            _ => None,
        }
    }

    /// Characters to trim from both ends of a raw token (if set on the
    /// token): a cheap `Arc` clone so callers can drop the arena lock before
    /// building a Python object from it.
    pub fn trim_chars_arc(&self, id: NodeId) -> Option<Arc<Vec<String>>> {
        match &self.node(id).kind {
            ArenaKind::Raw { kwargs, .. } => kwargs.trim_chars.clone(),
            _ => None,
        }
    }

    /// Prefixes `raw_trimmed` strips before `trim_chars` (e.g. `--`), as a
    /// cheap `Arc` clone like `trim_chars_arc`.
    pub fn trim_start_arc(&self, id: NodeId) -> Option<Arc<Vec<String>>> {
        match &self.node(id).kind {
            ArenaKind::Raw { kwargs, .. } => kwargs.trim_start.clone(),
            _ => None,
        }
    }

    /// The fold `raw_normalized` applies (`"upper"`/`"lower"`), if any.
    pub fn casefold(&self, id: NodeId) -> Option<&'static str> {
        match &self.node(id).kind {
            ArenaKind::Raw { kwargs, .. } => match kwargs.casefold {
                CaseFold::Upper => Some("upper"),
                CaseFold::Lower => Some("lower"),
                CaseFold::None => None,
            },
            _ => None,
        }
    }

    /// `block_type` of a template placeholder meta (e.g. `"block_start"`).
    pub fn block_type(&self, id: NodeId) -> Option<String> {
        match &self.node(id).kind {
            ArenaKind::Meta {
                meta_type: MetaType::Template { block_type, .. },
                ..
            } => Some(block_type.clone()),
            _ => None,
        }
    }

    /// `source_str` of a template placeholder meta; `None` for anything else.
    pub fn source_str(&self, id: NodeId) -> Option<&str> {
        match &self.node(id).kind {
            ArenaKind::Meta {
                meta_type: MetaType::Template { source_str, .. },
                ..
            } => Some(source_str.as_str()),
            _ => None,
        }
    }

    /// Template block identity (`Uuid::as_u128`) of a meta; `None` for
    /// parser-inserted metas and non-metas.
    pub fn block_uuid(&self, id: NodeId) -> Option<u128> {
        match &self.node(id).kind {
            ArenaKind::Meta { block_uuid, .. } => *block_uuid,
            _ => None,
        }
    }

    /// The `(pattern, group)` quote-extraction spec for a quoted raw token.
    pub fn quoted_value(&self, id: NodeId) -> Option<(String, String)> {
        match &self.node(id).kind {
            ArenaKind::Raw { kwargs, .. } => kwargs.quoted_value.clone(),
            _ => None,
        }
    }

    /// The escape `(pattern, replacement)` pairs for a raw token: a cheap
    /// `Arc` clone so callers can drop the arena lock before building a
    /// Python object from it.
    pub fn escape_replacements_arc(&self, id: NodeId) -> Option<Arc<Vec<(String, String)>>> {
        match &self.node(id).kind {
            ArenaKind::Raw { kwargs, .. } => kwargs.escape_replacements.clone(),
            _ => None,
        }
    }

    pub fn is_raw(&self, id: NodeId) -> bool {
        // Mirrors `BaseSegment.is_raw` (`len(self.segments) == 0`): any leaf,
        // including meta segments (which are RawSegment subclasses in Python).
        self.node(id).flags.contains(NodeFlags::IS_RAW)
    }

    pub fn is_meta(&self, id: NodeId) -> bool {
        self.node(id).flags.contains(NodeFlags::IS_META)
    }

    /// Mirrors [`Node::is_code`]: O(1) check of the precomputed [`NodeFlags`].
    pub fn is_code(&self, id: NodeId) -> bool {
        self.node(id).flags.contains(NodeFlags::IS_CODE)
    }

    /// Mirrors `BaseSegment.is_whitespace`: O(1) check of the precomputed
    /// [`NodeFlags`]. Whitespace-ness of a raw is derived from its type
    /// metadata — including `segment_type`/`class_types`, because arenas
    /// rebuilt from Python via `from_flat_segments` can have empty
    /// `instance_types` (e.g. a `WhitespaceSegment` whose `.type` is
    /// "whitespace").
    pub fn is_whitespace(&self, id: NodeId) -> bool {
        self.node(id).flags.contains(NodeFlags::IS_WHITESPACE)
    }

    /// Mirrors `BaseSegment.is_comment`: O(1) check of the precomputed
    /// [`NodeFlags`].
    pub fn is_comment(&self, id: NodeId) -> bool {
        self.node(id).flags.contains(NodeFlags::IS_COMMENT)
    }

    /// Whether any descendant raw carries templated source (best-effort mirror
    /// of `BaseSegment.is_templated`: a non-literal, non-point source slice).
    pub fn is_templated(&self, id: NodeId) -> bool {
        match self.node(id).pos_marker.as_ref() {
            Some(pm) => !pm.is_literal() && !pm.is_point(),
            None => false,
        }
    }

    // -- navigation ----------------------------------------------------------

    /// First child matching any of `seg_type` (mirrors `get_child`).
    pub fn get_child(&self, id: NodeId, seg_type: &[String]) -> Option<NodeId> {
        self.children(id)
            .iter()
            .copied()
            .find(|&c| self.is_any_type(c, seg_type))
    }

    /// All children matching any of `seg_type` (mirrors `get_children`).
    pub fn get_children(&self, id: NodeId, seg_type: &[String]) -> Vec<NodeId> {
        self.children(id)
            .iter()
            .copied()
            .filter(|&c| self.is_any_type(c, seg_type))
            .collect()
    }

    /// Depth-first leaf nodes (mirrors `raw_segments` / `get_raw_segments`).
    pub fn raw_segments(&self, id: NodeId) -> Vec<NodeId> {
        let mut out = Vec::new();
        self.collect_raw_segments(id, &mut out);
        out
    }

    fn collect_raw_segments(&self, id: NodeId, out: &mut Vec<NodeId>) {
        let kids = self.children(id);
        if kids.is_empty() {
            // Leaf: Raw, Meta, Empty, or empty container all count as a "raw".
            out.push(id);
        } else {
            for &c in kids {
                self.collect_raw_segments(c, out);
            }
        }
    }

    /// Mirrors `BaseSegment.recursive_crawl`.  `no_recursive_seg_type` stops
    /// recursion (but the stopping node is still yielded if it matches).
    pub fn recursive_crawl(
        &self,
        id: NodeId,
        seg_type: &[String],
        recurse_into: bool,
        no_recursive_seg_type: &[String],
        allow_self: bool,
    ) -> Vec<NodeId> {
        let mut out = Vec::new();
        self.recursive_crawl_into(
            id,
            seg_type,
            recurse_into,
            no_recursive_seg_type,
            allow_self,
            &mut out,
        );
        out
    }

    fn recursive_crawl_into(
        &self,
        id: NodeId,
        seg_type: &[String],
        recurse_into: bool,
        no_recursive_seg_type: &[String],
        allow_self: bool,
        out: &mut Vec<NodeId>,
    ) {
        let matches = allow_self && self.is_any_type(id, seg_type);
        if matches {
            out.push(id);
        }
        // Early-exit if no target type is reachable below here (mirrors Python's
        // `descendant_type_set.intersection(seg_type)` check on *self*).
        let dts = self.descendant_type_set(id);
        if !seg_type.iter().any(|t| dts.contains(t)) {
            return;
        }
        if recurse_into || !matches {
            for &c in self.children(id) {
                // `no_recursive_seg_type` is applied to each CHILD before
                // recursing into it — never to `self` — so that crawling *from*
                // a node of a no_recursive type (e.g. a `with_compound_statement`
                // when excluding nested ones) still inspects its children.
                if no_recursive_seg_type.is_empty() || !self.is_any_type(c, no_recursive_seg_type) {
                    self.recursive_crawl_into(
                        c,
                        seg_type,
                        recurse_into,
                        no_recursive_seg_type,
                        true,
                        out,
                    );
                }
            }
        }
    }

    /// All descendants in document order (mirrors `recursive_crawl_all`).
    pub fn recursive_crawl_all(&self, id: NodeId) -> Vec<NodeId> {
        let mut out = Vec::new();
        self.crawl_all_into(id, &mut out);
        out
    }

    fn crawl_all_into(&self, id: NodeId, out: &mut Vec<NodeId>) {
        out.push(id);
        for &c in self.children(id) {
            self.crawl_all_into(c, out);
        }
    }

    /// Mirrors `BaseSegment.descendant_type_set` — the union over direct
    /// children of `(child.class_types ∪ child.descendant_type_set)`.
    pub fn descendant_type_set(&self, id: NodeId) -> Arc<HashSet<String>> {
        if let Some(cached) = self.node(id).descendant_types.borrow().as_ref() {
            return cached.clone();
        }
        let mut set: HashSet<String> = HashSet::new();
        for &c in self.children(id) {
            for t in self.node_type_set(c) {
                set.insert(t);
            }
            for t in self.descendant_type_set(c).iter() {
                set.insert(t.clone());
            }
        }
        let rc = Arc::new(set);
        *self.node(id).descendant_types.borrow_mut() = Some(rc.clone());
        rc
    }

    /// Parent and the index of `id` within it (mirrors `get_parent`).
    pub fn get_parent(&self, id: NodeId) -> Option<(NodeId, usize)> {
        self.parent(id).map(|p| (p, self.node(id).parent_idx))
    }

    /// Path from `self` (an ancestor) down to `other`.  Returns the steps from
    /// `self` toward `other` (mirroring the common ancestor->descendant use of
    /// `BaseSegment.path_to`).  Empty if `self` is not an ancestor of `other`.
    pub(crate) fn path_to(&self, from: NodeId, to: NodeId) -> Vec<PathStep> {
        // Walk up from `to` collecting ancestors until we reach `from`.
        let mut chain: Vec<NodeId> = Vec::new();
        let mut cur = to;
        while cur != from {
            chain.push(cur);
            match self.parent(cur) {
                Some(p) => cur = p,
                None => return Vec::new(), // `from` is not an ancestor of `to`
            }
        }
        // chain is [to, ..., child_of_from]; reverse to top-down order.
        chain.reverse();
        let mut steps = Vec::with_capacity(chain.len());
        let mut parent = from;
        for node in chain {
            let idx = self.node(node).parent_idx;
            let siblings = self.children(parent);
            let code_idxs: Vec<usize> = siblings
                .iter()
                .enumerate()
                .filter(|(_, &s)| self.is_code(s))
                .map(|(i, _)| i)
                .collect();
            steps.push(PathStep {
                node: parent,
                idx,
                len: siblings.len(),
                code_idxs,
            });
            parent = node;
        }
        steps
    }

    // -- direct arena-to-arena construction (used by arena_fix) --------------

    pub(crate) fn with_capacity(cap: usize) -> Self {
        Arena {
            nodes: Vec::with_capacity(cap),
            root: NodeId(0),
            by_uuid: RefCell::new(HashMap::new()),
        }
    }

    pub(crate) fn set_root(&mut self, root: NodeId) {
        self.root = root;
    }

    pub(crate) fn set_children(&mut self, id: NodeId, children: Vec<NodeId>) {
        self.nodes[id.idx()].children = children;
        self.refresh_flags(id);
    }

    /// Allocate a single node copied from `src[id]` with an updated position
    /// marker and optional replacement raw text (leaves only). Children are
    /// left empty for the caller to populate.
    pub(crate) fn alloc_from_existing(
        &mut self,
        src: &Arena,
        id: NodeId,
        pos_marker: Option<PositionMarker>,
        new_raw: Option<String>,
        parent: Option<NodeId>,
        parent_idx: usize,
    ) -> NodeId {
        let kind = match &src.node(id).kind {
            ArenaKind::Raw {
                segment_class,
                segment_type,
                class_type,
                raw,
                instance_types,
                class_types,
                kwargs,
            } => ArenaKind::Raw {
                segment_class: segment_class.clone(),
                segment_type: segment_type.clone(),
                class_type: class_type.clone(),
                raw: new_raw.unwrap_or_else(|| raw.clone()),
                instance_types: instance_types.clone(),
                class_types: class_types.clone(),
                kwargs: kwargs.clone(),
            },
            ArenaKind::Segment {
                segment_class,
                segment_type,
                class_types,
            } => ArenaKind::Segment {
                segment_class: segment_class.clone(),
                segment_type: segment_type.clone(),
                class_types: class_types.clone(),
            },
            ArenaKind::Meta {
                meta_type,
                block_uuid,
            } => ArenaKind::Meta {
                meta_type: meta_type.clone(),
                block_uuid: *block_uuid,
            },
            ArenaKind::Unparsable { expected } => ArenaKind::Unparsable {
                expected: expected.clone(),
            },
            ArenaKind::Empty => ArenaKind::Empty,
        };
        self.alloc(kind, pos_marker, parent, parent_idx)
    }

    /// Allocate a freshly created raw leaf (e.g. inserted whitespace or
    /// newline).
    #[allow(clippy::too_many_arguments)]
    pub(crate) fn alloc_raw_leaf(
        &mut self,
        segment_class: String,
        class_type: String,
        class_types: Vec<String>,
        raw: String,
        pos_marker: Option<PositionMarker>,
        parent: Option<NodeId>,
        parent_idx: usize,
    ) -> NodeId {
        self.alloc_custom_raw_leaf(
            segment_class,
            class_type.clone(),
            class_type.clone(),
            raw,
            vec![class_type],
            class_types,
            RawSegmentKwargs::default(),
            pos_marker,
            parent,
            parent_idx,
        )
    }

    /// Allocate a freshly created raw leaf with full metadata (e.g. inserted
    /// `KeywordSegment`, `IdentifierSegment`, `LiteralSegment`, `SymbolSegment`).
    #[allow(clippy::too_many_arguments)]
    pub(crate) fn alloc_custom_raw_leaf(
        &mut self,
        segment_class: String,
        segment_type: String,
        class_type: String,
        raw: String,
        instance_types: Vec<String>,
        class_types: Vec<String>,
        kwargs: RawSegmentKwargs,
        pos_marker: Option<PositionMarker>,
        parent: Option<NodeId>,
        parent_idx: usize,
    ) -> NodeId {
        self.alloc(
            ArenaKind::Raw {
                segment_class: Cow::Owned(segment_class),
                segment_type: Cow::Owned(segment_type),
                class_type: Cow::Owned(class_type),
                raw,
                instance_types: Arc::new(instance_types),
                class_types,
                kwargs,
            },
            pos_marker,
            parent,
            parent_idx,
        )
    }

    fn copy_minted_uuid(&self, src: &Arena, old_id: NodeId, new_id: NodeId) {
        let u = src.node(old_id).uuid.get();
        if u != 0 {
            self.nodes[new_id.idx()].uuid.set(u);
            self.by_uuid.borrow_mut().insert(u, new_id);
        }
    }

    /// Iteratively copy an unchanged subtree from `src[root_id]` into `self`
    /// in pre-order (preserving the invariant that `NodeId` indices match
    /// pre-order traversal).
    pub(crate) fn copy_subtree_from(
        &mut self,
        src: &Arena,
        root_id: NodeId,
        parent: Option<NodeId>,
        parent_idx: usize,
    ) -> NodeId {
        let new_root = self.alloc_from_existing(
            src,
            root_id,
            src.node(root_id).pos_marker.clone(),
            None,
            parent,
            parent_idx,
        );
        self.nodes[new_root.idx()].flags = src.node(root_id).flags;
        self.copy_minted_uuid(src, root_id, new_root);
        // Stack of (old_container, new_container, next_child_idx).
        let mut stack: Vec<(NodeId, NodeId, usize)> = Vec::new();
        let root_kids = src.children(root_id);
        if !root_kids.is_empty() {
            self.nodes[new_root.idx()]
                .children
                .reserve_exact(root_kids.len());
            stack.push((root_id, new_root, 0));
        }
        while let Some((old_id, new_id, next_idx)) = stack.last_mut() {
            let old_children = src.children(*old_id);
            if *next_idx >= old_children.len() {
                stack.pop();
                continue;
            }
            let idx = *next_idx;
            *next_idx += 1;
            let old_child = old_children[idx];
            let parent_new = *new_id;
            let new_child = self.alloc_from_existing(
                src,
                old_child,
                src.node(old_child).pos_marker.clone(),
                None,
                Some(parent_new),
                idx,
            );
            self.nodes[new_child.idx()].flags = src.node(old_child).flags;
            self.copy_minted_uuid(src, old_child, new_child);
            self.nodes[parent_new.idx()].children.push(new_child);
            let grandkids = src.children(old_child);
            if !grandkids.is_empty() {
                self.nodes[new_child.idx()]
                    .children
                    .reserve_exact(grandkids.len());
                stack.push((old_child, new_child, 0));
            }
        }
        new_root
    }

    fn invalidate_cached_raw(&self, id: NodeId) {
        let mut cur = Some(id);
        while let Some(cid) = cur {
            let mut slot = self.nodes[cid.idx()].cached_raw.borrow_mut();
            if slot.is_none() && cid != id {
                break;
            }
            *slot = None;
            drop(slot);
            cur = self.nodes[cid.idx()].parent;
        }
    }

    /// Validate that every `(leaf_idx, new_raw)` edit targets an in-bounds raw
    /// leaf, preserves character length, and contains no newlines.
    pub(crate) fn validate_leaf_text_edits(
        &self,
        leaves: &[NodeId],
        edits: &[(usize, String)],
    ) -> bool {
        let mut seen: HashMap<usize, &str> = HashMap::with_capacity(edits.len());
        for (leaf_idx, new_raw) in edits {
            let Some(&id) = leaves.get(*leaf_idx) else {
                return false;
            };
            let ArenaKind::Raw { raw: old_raw, .. } = &self.node(id).kind else {
                return false;
            };
            let current_raw = seen.get(leaf_idx).copied().unwrap_or(old_raw.as_str());
            if current_raw.chars().count() != new_raw.chars().count()
                || current_raw.contains('\n')
                || new_raw.contains('\n')
            {
                return false;
            }
            seen.insert(*leaf_idx, new_raw.as_str());
        }
        true
    }

    fn apply_leaf_text_edits_unchecked(
        &mut self,
        leaves: &[NodeId],
        edits: Vec<(usize, String)>,
    ) -> (String, LeafEditUndo) {
        let mut undo = Vec::with_capacity(edits.len());
        for (leaf_idx, new_raw) in edits {
            let id = leaves[leaf_idx];
            if let ArenaKind::Raw { raw, .. } = &mut self.nodes[id.idx()].kind {
                let old_raw = std::mem::replace(raw, new_raw);
                undo.push((id, old_raw));
            }
            self.invalidate_cached_raw(id);
        }
        (self.raw(self.root), undo)
    }

    /// Apply same-length, single-line raw text edits in place on a transaction
    /// arena using a precomputed `leaves` index.
    ///
    /// Returns `(new_raw, undo)` where `undo` can be passed to
    /// [`Self::rollback_leaf_text_edits`] to restore the pre-edit state and
    /// invalidate cached ancestors without cloning the arena. Returns `None`
    /// without mutating the arena if any edit fails validation.
    pub(crate) fn apply_leaf_text_edits_with_undo(
        &mut self,
        leaves: &[NodeId],
        edits: Vec<(usize, String)>,
    ) -> Option<(String, LeafEditUndo)> {
        if !self.validate_leaf_text_edits(leaves, &edits) {
            return None;
        }
        Some(self.apply_leaf_text_edits_unchecked(leaves, edits))
    }

    /// Restore leaf raw text and invalidate cached ancestors from an undo log
    /// returned by [`Self::apply_leaf_text_edits_with_undo`].
    pub(crate) fn rollback_leaf_text_edits(&mut self, undo: LeafEditUndo) {
        for (id, old_raw) in undo.into_iter().rev() {
            if let ArenaKind::Raw { raw, .. } = &mut self.nodes[id.idx()].kind {
                *raw = old_raw;
            }
            self.invalidate_cached_raw(id);
        }
    }

    /// Validate edits first, then clone this arena once and apply them.
    ///
    /// Returns a [`LeafEditBatchInit`] so subsequent edits in the same
    /// transaction reuse `leaves` and mutate `arena` in place.
    pub(crate) fn start_leaf_edit_batch(
        &self,
        edits: Vec<(usize, String)>,
    ) -> Option<LeafEditBatchInit> {
        let leaves = self.raw_segments(self.root);
        if !self.validate_leaf_text_edits(&leaves, &edits) {
            return None;
        }
        let mut arena = self.clone();
        let (raw, undo) = arena.apply_leaf_text_edits_unchecked(&leaves, edits);
        Some(LeafEditBatchInit {
            arena,
            leaves,
            raw,
            undo,
        })
    }
}

fn meta_type_str(meta_type: &MetaType) -> &'static str {
    match meta_type {
        MetaType::Indent { .. } => "indent",
        MetaType::Dedent { .. } => "dedent",
        MetaType::Template { .. } => "placeholder",
        MetaType::TemplateLoop => "template_loop",
        MetaType::EndOfFile => "end_of_file",
    }
}

/// Assert the pre-order `NodeId` invariant: every node's index precedes all
/// of its children's, i.e. `parent.index() < child.index()` for every
/// parent/child pair in the arena. All arena constructors (`from_node`,
/// `from_match_result`, `from_flat_segments`, and the `arena_fix` emitter)
/// must maintain this, since `NodeId` is a bare index into `nodes` and
/// consumers rely on index order matching tree order.
#[cfg(test)]
pub(crate) fn assert_pre_order_invariant(arena: &Arena) {
    for i in 0..arena.len() {
        let id = NodeId(i as u32);
        for &kid in arena.children(id) {
            assert!(
                id.index() < kid.index(),
                "pre-order invariant violated: parent idx {} has child idx {}",
                id.index(),
                kid.index()
            );
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::parser::types::RawSegmentKwargs;

    fn raw(class: &str, ty: &str, text: &str, instance: &[&str]) -> Node {
        Node::new_raw(
            class.to_string(),
            ty.to_string(),
            text.to_string(),
            None,
            instance.iter().map(|s| s.to_string()).collect(),
            RawSegmentKwargs::default(),
        )
    }

    fn select_tree() -> Node {
        // statement( select_statement( keyword "SELECT", ws " ", column_reference( naked_identifier "a" ) ) )
        let kw = raw("KeywordSegment", "keyword", "SELECT", &["keyword"]);
        let ws = raw("WhitespaceSegment", "whitespace", " ", &["whitespace"]);
        let ident = raw(
            "IdentifierSegment",
            "naked_identifier",
            "a",
            &["identifier"],
        );
        let col = Node::Segment {
            segment_class: "ColumnReferenceSegment".into(),
            segment_type: Some("column_reference".into()),
            pos_marker: None,
            class_types: vec!["column_reference".to_string()],
            children: vec![ident],
        };
        let select = Node::Segment {
            segment_class: "SelectStatementSegment".into(),
            segment_type: Some("select_statement".into()),
            pos_marker: None,
            class_types: vec!["select_statement".to_string(), "statement".to_string()],
            children: vec![kw, ws, col],
        };
        Node::Segment {
            segment_class: "StatementSegment".into(),
            segment_type: Some("statement".into()),
            pos_marker: None,
            class_types: vec!["statement".to_string()],
            children: vec![select],
        }
    }

    #[test]
    fn raw_matches_node() {
        let node = select_tree();
        let arena = Arena::from_node(&node);
        assert_eq!(arena.raw(arena.root()), node.raw());
        assert_eq!(arena.raw(arena.root()), "SELECT a");
    }

    #[test]
    fn is_type_uses_class_types() {
        let arena = Arena::from_node(&select_tree());
        let root = arena.root();
        // statement node
        assert!(arena.is_type(root, "statement"));
        // select_statement child is also a "statement" via class_types
        let select = arena.children(root)[0];
        assert!(arena.is_type(select, "select_statement"));
        assert!(arena.is_type(select, "statement"));
        assert!(!arena.is_type(select, "keyword"));
    }

    #[test]
    fn recursive_crawl_finds_descendants() {
        let arena = Arena::from_node(&select_tree());
        let kws = arena.recursive_crawl(arena.root(), &["keyword".to_string()], true, &[], true);
        assert_eq!(kws.len(), 1);
        assert_eq!(arena.raw(kws[0]), "SELECT");

        let idents = arena.recursive_crawl(
            arena.root(),
            &["naked_identifier".to_string()],
            true,
            &[],
            true,
        );
        assert_eq!(idents.len(), 1);
        assert_eq!(arena.raw(idents[0]), "a");
    }

    #[test]
    fn raw_segments_in_order() {
        let arena = Arena::from_node(&select_tree());
        let raws = arena.raw_segments(arena.root());
        let texts: Vec<String> = raws.iter().map(|&r| arena.raw(r)).collect();
        assert_eq!(texts, vec!["SELECT", " ", "a"]);
    }

    #[test]
    fn parent_links_and_path() {
        let arena = Arena::from_node(&select_tree());
        let root = arena.root();
        let raws = arena.raw_segments(root);
        let ident = *raws.last().unwrap();
        // path from root down to the identifier
        let steps = arena.path_to(root, ident);
        assert!(!steps.is_empty());
        // first step is at the root, last step's parent is the column_reference
        assert_eq!(steps[0].node, root);
        // get_parent of identifier should be the column_reference
        let (p, idx) = arena.get_parent(ident).unwrap();
        assert_eq!(arena.get_type(p), "column_reference");
        assert_eq!(idx, 0);
    }

    #[test]
    fn descendant_type_set_includes_nested() {
        let arena = Arena::from_node(&select_tree());
        let dts = arena.descendant_type_set(arena.root());
        assert!(dts.contains("keyword"));
        assert!(dts.contains("naked_identifier"));
        assert!(dts.contains("select_statement"));
    }

    #[test]
    fn is_code_and_whitespace() {
        let arena = Arena::from_node(&select_tree());
        let raws = arena.raw_segments(arena.root());
        // SELECT is code, " " is whitespace
        assert!(arena.is_code(raws[0]));
        assert!(!arena.is_code(raws[1]));
        assert!(arena.is_whitespace(raws[1]));
    }

    #[test]
    fn node_flags_raw_kinds() {
        let tree = Node::Segment {
            segment_class: "FileSegment".into(),
            segment_type: Some("file".into()),
            pos_marker: None,
            class_types: vec!["file".to_string()],
            children: vec![
                raw("KeywordSegment", "keyword", "SELECT", &["keyword"]),
                raw("WhitespaceSegment", "whitespace", " ", &["whitespace"]),
                raw("NewlineSegment", "newline", "\n", &["newline"]),
                raw(
                    "CommentSegment",
                    "inline_comment",
                    "-- x",
                    &["inline_comment"],
                ),
            ],
        };
        let arena = Arena::from_node(&tree);
        let root = arena.root();
        let raws = arena.raw_segments(root);
        // keyword: code only.
        assert!(arena.is_code(raws[0]));
        assert!(!arena.is_whitespace(raws[0]));
        assert!(!arena.is_comment(raws[0]));
        // whitespace and newline: whitespace only.
        for &r in &raws[1..3] {
            assert!(arena.is_whitespace(r));
            assert!(!arena.is_code(r));
        }
        // comment: comment only, not code.
        assert!(arena.is_comment(raws[3]));
        assert!(!arena.is_code(raws[3]));
        // every raw is a non-meta leaf.
        for &r in &raws {
            assert!(arena.is_raw(r));
            assert!(!arena.is_meta(r));
        }
        // the container is code (has a code child) but not whitespace.
        assert!(arena.is_code(root));
        assert!(!arena.is_whitespace(root));
        assert!(!arena.is_raw(root));
    }

    #[test]
    fn node_flags_container_aggregation_and_set_children() {
        let container = Node::Segment {
            segment_class: "ColumnReferenceSegment".into(),
            segment_type: Some("column_reference".into()),
            pos_marker: None,
            class_types: vec!["column_reference".to_string()],
            children: vec![
                raw("KeywordSegment", "keyword", "a", &["keyword"]),
                raw("WhitespaceSegment", "whitespace", " ", &["whitespace"]),
            ],
        };
        let mut arena = Arena::from_node(&container);
        let root = arena.root();
        // Mixed children: code, but not whitespace.
        assert!(arena.is_code(root));
        assert!(!arena.is_whitespace(root));
        // Replace the children with only whitespace: flags must follow.
        let ws_id = arena.raw_segments(root)[1];
        arena.set_children(root, vec![ws_id]);
        assert!(arena.is_whitespace(root));
        assert!(!arena.is_code(root));
        assert!(!arena.is_raw(root));
        // No children at all: a leaf-like container.
        arena.set_children(root, vec![]);
        assert!(arena.is_raw(root));
        assert!(!arena.is_code(root));
        assert!(!arena.is_whitespace(root));
        assert!(!arena.is_comment(root));
    }

    #[test]
    fn node_flags_meta_and_unparsable() {
        let indent = Node::Meta {
            meta_type: MetaType::Indent { is_implicit: false },
            pos_marker: None,
            block_uuid: None,
        };
        let kw = raw("KeywordSegment", "keyword", "a", &["keyword"]);
        let ws = raw("WhitespaceSegment", "whitespace", " ", &["whitespace"]);
        let tree = Node::Segment {
            segment_class: "FileSegment".into(),
            segment_type: Some("file".into()),
            pos_marker: None,
            class_types: vec!["file".to_string()],
            children: vec![
                indent,
                Node::Unparsable {
                    expected: "something".to_string(),
                    pos_marker: None,
                    children: vec![kw, ws],
                },
            ],
        };
        let arena = Arena::from_node(&tree);
        let root = arena.root();
        let kids = arena.children(root);
        let meta = kids[0];
        let unparsable = kids[1];
        assert!(arena.is_meta(meta));
        assert!(arena.is_raw(meta));
        assert!(!arena.is_code(meta));
        // Unparsable counts as code regardless of children...
        assert!(arena.is_code(unparsable));
        // ...and its whitespace/comment-ness still comes from its children:
        // here the children are a keyword and whitespace, so neither holds.
        assert!(!arena.is_whitespace(unparsable));
        assert!(!arena.is_comment(unparsable));
        // An unparsable that is all-whitespace is still code.
        let ws_only = Node::Unparsable {
            expected: "x".to_string(),
            pos_marker: None,
            children: vec![raw("WhitespaceSegment", "whitespace", " ", &["whitespace"])],
        };
        let arena2 = Arena::from_node(&ws_only);
        let u = arena2.root();
        assert!(arena2.is_code(u));
        assert!(arena2.is_whitespace(u));
        assert!(!arena2.is_raw(u));
    }

    #[test]
    fn retype_updates_flags() {
        // Single raw child + a raw parent class => in-place retype. The
        // retyped node's flags must reflect its *new* classification: an
        // `inline_comment` is a comment and not code.
        use crate::parser::match_result::SegmentKwargs;
        use sqlfluffrs_dialects::Dialect;
        use sqlfluffrs_lexer::{LexInput, Lexer};
        use std::str::FromStr;
        use std::sync::Arc;

        let dialect = Dialect::from_str("ansi").unwrap();
        let lexer = Lexer::new(None, dialect.get_lexers().to_vec());
        let (tokens, _) = lexer.lex(LexInput::String(String::from("a")), false);

        let child = Arc::new(MatchResult {
            matched_slice: 0..1,
            matched_class: Some(MatchedClass {
                class_name: Cow::Borrowed("NakedIdentifierSegment"),
                segment_type: Some(Cow::Borrowed("naked_identifier")),
                class_type: None,
                segment_kwargs: SegmentKwargs {
                    class_types: Some(vec![
                        "base".to_string(),
                        "raw".to_string(),
                        "naked_identifier".to_string(),
                    ]),
                    ..Default::default()
                },
            }),
            ..Default::default()
        });
        let mr = MatchResult {
            matched_slice: 0..1,
            matched_class: Some(MatchedClass {
                class_name: Cow::Borrowed("CommentSegment"),
                segment_type: Some(Cow::Borrowed("inline_comment")),
                class_type: None,
                segment_kwargs: SegmentKwargs {
                    class_types: Some(vec!["base".to_string(), "raw".to_string()]),
                    ..Default::default()
                },
            }),
            child_matches: vec![child],
            ..Default::default()
        };

        // Only the matched token: no trailing tokens under the root.
        let arena = Arena::from_match_result(&mr, &tokens[..1], &[], &[]);
        let root = arena.root();
        let root_kids = arena.children(root);
        assert_eq!(root_kids.len(), 1);
        let retyped = root_kids[0];
        assert_eq!(arena.get_type(retyped), "inline_comment");
        assert!(arena.is_comment(retyped));
        assert!(!arena.is_code(retyped));
        assert!(arena.is_raw(retyped));
    }

    #[test]
    fn is_whitespace_from_flat_segments_without_instance_types() {
        // Mirrors a tree rebuilt by Python via `rebuild_rs_tree`/
        // `from_flat_segments`: raws whose `instance_types` is empty must
        // still be classified via `segment_type`/`class_types`, the way a
        // WhitespaceSegment (.type = "whitespace") is.
        let tf = Arc::new(sqlfluffrs_types::TemplatedFile::from(String::from(" \n")));
        let arena = Arena::from_flat_segments(
            &tf,
            // statement( whitespace " ", newline "\n" )
            &[0, 1, 1],
            // class table indices: statement, whitespace, newline
            &[0, 1, 2],
            // statement has 2 children; raws reference instance_types index 0
            &[2, 0, 0],
            &[
                (
                    "StatementSegment".to_string(),
                    "statement".to_string(),
                    vec![],
                ),
                (
                    "WhitespaceSegment".to_string(),
                    "whitespace".to_string(),
                    vec![
                        "base".to_string(),
                        "raw".to_string(),
                        "whitespace".to_string(),
                    ],
                ),
                (
                    "NewlineSegment".to_string(),
                    "newline".to_string(),
                    vec!["base".to_string(), "raw".to_string(), "newline".to_string()],
                ),
            ],
            vec![Vec::new()],
            &[" ".to_string(), "\n".to_string()],
            &[
                -1, -1, -1, -1, -1, -1, // statement
                -1, -1, -1, -1, -1, -1, // whitespace " "
                -1, -1, -1, -1, -1, -1, // newline "\n"
            ],
        )
        .expect("flat segments arena built");
        assert_pre_order_invariant(&arena);
        let root = arena.root();
        let raws = arena.raw_segments(root);
        assert_eq!(raws.len(), 2);
        assert!(arena.is_whitespace(raws[0]));
        assert!(arena.is_whitespace(raws[1]));
        // A whitespace-only statement is entirely whitespace.
        assert!(arena.is_whitespace(root));
        // And it is not code.
        assert!(!arena.is_code(raws[0]));
    }

    #[test]
    fn from_flat_segments_propagates_flags_through_nested_containers() {
        // 3-level tree where the parent's last child is itself a container:
        // file( statement( keyword "SELECT" ) ).
        // Flags must propagate bottom-up after the inner container finishes.
        let tf = Arc::new(sqlfluffrs_types::TemplatedFile::from(String::from(
            "SELECT",
        )));
        let arena = Arena::from_flat_segments(
            &tf,
            &[0, 0, 1],
            &[0, 1, 2],
            &[1, 1, 0],
            &[
                ("FileSegment".to_string(), "file".to_string(), vec![]),
                (
                    "StatementSegment".to_string(),
                    "statement".to_string(),
                    vec![],
                ),
                (
                    "KeywordSegment".to_string(),
                    "keyword".to_string(),
                    vec!["base".to_string(), "raw".to_string(), "keyword".to_string()],
                ),
            ],
            vec![Vec::new()],
            &["SELECT".to_string()],
            &[-1; 18],
        )
        .expect("flat segments arena built");
        assert_pre_order_invariant(&arena);
        let root = arena.root();
        let stmt = arena.children(root)[0];
        let kw = arena.children(stmt)[0];
        assert!(arena.is_code(kw));
        assert!(arena.is_code(stmt));
        assert!(arena.is_code(root));
        assert!(!arena.is_raw(root));
        assert!(!arena.is_raw(stmt));
        assert!(arena.is_raw(kw));
    }

    #[test]
    fn may_retype_single_raw_fallback_keeps_pre_order() {
        // A raw class (class_types contains "raw") whose match spans more than
        // one child: the in-place retype fails, so the container is kept and
        // must be allocated *before* its children (pre-order NodeId invariant).
        use crate::parser::match_result::SegmentKwargs;
        use sqlfluffrs_dialects::Dialect;
        use sqlfluffrs_lexer::{LexInput, Lexer};
        use std::str::FromStr;
        use std::sync::Arc;

        let dialect = Dialect::from_str("ansi").unwrap();
        let lexer = Lexer::new(None, dialect.get_lexers().to_vec());
        let (tokens, _) = lexer.lex(LexInput::String(String::from("a b")), false);

        let kw_class = MatchedClass {
            class_name: Cow::Borrowed("NakedIdentifierSegment"),
            segment_type: Some(Cow::Borrowed("naked_identifier")),
            class_type: None,
            segment_kwargs: SegmentKwargs {
                class_types: Some(vec![
                    "base".to_string(),
                    "raw".to_string(),
                    "naked_identifier".to_string(),
                ]),
                ..Default::default()
            },
        };
        // Two single-token children: the retype path can't fire, so the
        // fallback container path runs.
        let child = |start: usize| {
            Arc::new(MatchResult {
                matched_slice: start..start + 1,
                matched_class: Some(kw_class.clone()),
                ..Default::default()
            })
        };
        let mr = MatchResult {
            matched_slice: 0..2,
            matched_class: Some(MatchedClass {
                class_name: Cow::Borrowed("DivBinaryOperatorSegment"),
                segment_type: Some(Cow::Borrowed("binary_operator")),
                class_type: None,
                segment_kwargs: SegmentKwargs {
                    class_types: Some(vec![
                        "base".to_string(),
                        "raw".to_string(),
                        "binary_operator".to_string(),
                    ]),
                    ..Default::default()
                },
            }),
            child_matches: vec![child(0), child(1)],
            ..Default::default()
        };

        let arena = Arena::from_match_result(&mr, &tokens, &[], &[]);
        assert_pre_order_invariant(&arena);

        // root(file) -> [container(binary_operator), identifier "b", eof]
        // (`a b` lexes to `a`, ` `, `b`, `end_of_file`; the match covers the
        // first two, so `b` and the eof meta land directly under the root.)
        let root = arena.root();
        let root_kids = arena.children(root);
        assert_eq!(root_kids.len(), 3);
        let container_id = root_kids[0];
        assert_eq!(arena.get_type(container_id), "binary_operator");

        // The container is allocated before its children.
        let kids = arena.children(container_id);
        assert_eq!(kids.len(), 2);
        for &kid in kids {
            assert!(container_id.index() < kid.index());
            assert_eq!(arena.parent(kid), Some(container_id));
        }
    }

    #[test]
    fn get_child_includes_meta() {
        // Mirror `BaseSegment.get_child`/`get_children`, which consider *all*
        // children including metas: a query for `indent` must return the meta.
        let tree = Node::Segment {
            segment_class: "SelectStatementSegment".into(),
            segment_type: Some("select_statement".into()),
            pos_marker: None,
            class_types: vec!["select_statement".to_string()],
            children: vec![
                raw("KeywordSegment", "keyword", "SELECT", &["keyword"]),
                Node::Meta {
                    meta_type: MetaType::Indent { is_implicit: false },
                    pos_marker: None,
                    block_uuid: None,
                },
                raw("WhitespaceSegment", "whitespace", " ", &["whitespace"]),
            ],
        };
        let arena = Arena::from_node(&tree);
        let root = arena.root();
        let indent = vec!["indent".to_string()];
        let child = arena.get_child(root, &indent).expect("indent meta found");
        assert!(arena.is_meta(child));
        assert_eq!(arena.get_type(child), "indent");
        assert_eq!(arena.get_children(root, &indent).len(), 1);
        // A non-meta query still works alongside metas.
        assert!(arena.get_child(root, &["keyword".to_string()]).is_some());
    }

    /// literal "1" (class `literal`), comment "-- x" (trim_start), identifier
    /// "a" (upper fold), a `block_start` placeholder (uuid 42), an indent.
    fn metadata_arena() -> (Arena, Vec<NodeId>) {
        let leaf = |class: &str, ty: &str, class_type: &str, text: &str, kw| {
            Node::new_raw_with_class_types(
                class.to_string(),
                ty.to_string(),
                class_type.to_string(),
                text.to_string(),
                None,
                vec![ty.to_string()],
                &[],
                kw,
            )
        };
        let tree = Node::Segment {
            segment_class: "FileSegment".into(),
            segment_type: Some("file".into()),
            pos_marker: None,
            class_types: vec!["file".to_string()],
            children: vec![
                leaf(
                    "LiteralSegment",
                    "numeric_literal",
                    "literal",
                    "1",
                    Default::default(),
                ),
                leaf(
                    "CommentSegment",
                    "inline_comment",
                    "comment",
                    "-- x",
                    RawSegmentKwargs {
                        trim_start: Some(Arc::new(vec!["--".to_string()])),
                        ..Default::default()
                    },
                ),
                leaf(
                    "IdentifierSegment",
                    "naked_identifier",
                    "identifier",
                    "a",
                    RawSegmentKwargs {
                        casefold: CaseFold::Upper,
                        ..Default::default()
                    },
                ),
                Node::Meta {
                    meta_type: MetaType::Template {
                        source_str: "{% if x %}".to_string(),
                        block_type: "block_start".to_string(),
                    },
                    pos_marker: None,
                    block_uuid: Some(42),
                },
                Node::Meta {
                    meta_type: MetaType::Indent { is_implicit: false },
                    pos_marker: None,
                    block_uuid: None,
                },
            ],
        };
        let arena = Arena::from_node(&tree);
        let ids = arena.children(arena.root()).to_vec();
        (arena, ids)
    }

    #[test]
    fn class_type_accessor() {
        let (arena, ids) = metadata_arena();
        assert_eq!(arena.class_type(ids[0]), "literal");
        assert_eq!(arena.get_type(ids[0]), "numeric_literal");
        // Non-raws have no instance override.
        assert_eq!(arena.class_type(arena.root()), "file");
        assert_eq!(arena.class_type(ids[3]), "placeholder");
    }

    #[test]
    fn trim_start_accessor() {
        let (arena, ids) = metadata_arena();
        assert_eq!(
            arena.trim_start_arc(ids[1]).as_deref(),
            Some(&vec!["--".to_string()])
        );
        assert_eq!(arena.trim_start_arc(ids[0]), None);
    }

    #[test]
    fn casefold_accessor() {
        let (arena, ids) = metadata_arena();
        assert_eq!(arena.casefold(ids[2]), Some("upper"));
        assert_eq!(arena.casefold(ids[0]), None);
        assert_eq!(arena.casefold(ids[3]), None);
    }

    #[test]
    fn block_type_accessor() {
        let (arena, ids) = metadata_arena();
        assert_eq!(arena.block_type(ids[3]).as_deref(), Some("block_start"));
        assert_eq!(arena.block_type(ids[4]), None);
        assert_eq!(arena.block_type(ids[0]), None);
    }

    #[test]
    fn block_uuid_accessor() {
        let (arena, ids) = metadata_arena();
        assert_eq!(arena.block_uuid(ids[3]), Some(42));
        assert_eq!(arena.block_uuid(ids[4]), None);
        assert_eq!(arena.block_uuid(ids[0]), None);
    }

    #[test]
    fn lazy_uuid_minting_and_lookup() {
        let (arena, ids) = metadata_arena();
        // No uuids minted until requested.
        assert!(arena.by_uuid.borrow().is_empty());
        assert_eq!(arena.node_by_uuid(0), None);
        assert_eq!(arena.node_by_uuid(999_999), None);

        let u0 = arena.uuid(ids[0]);
        let u1 = arena.uuid(ids[1]);
        assert_ne!(u0, 0);
        assert_ne!(u1, 0);
        assert_ne!(u0, u1);
        // Repeated calls return the exact same uuid.
        assert_eq!(arena.uuid(ids[0]), u0);
        assert_eq!(arena.uuid(ids[1]), u1);
        // Lookup resolves minted uuids only.
        assert_eq!(arena.node_by_uuid(u0), Some(ids[0]));
        assert_eq!(arena.node_by_uuid(u1), Some(ids[1]));
        assert_eq!(arena.by_uuid.borrow().len(), 2);
    }

    #[test]
    fn from_match_result_matches_from_node_apply_as_root() {
        use sqlfluffrs_dialects::Dialect;
        use sqlfluffrs_lexer::{LexInput, Lexer};
        use std::str::FromStr;

        fn assert_trees_eq(a: &Arena, a_id: NodeId, b: &Arena, b_id: NodeId) {
            assert_eq!(a.get_type(a_id), b.get_type(b_id));
            assert_eq!(a.class_type(a_id), b.class_type(b_id));
            assert_eq!(a.raw(a_id), b.raw(b_id));
            assert_eq!(a.class_types(a_id), b.class_types(b_id));
            assert_eq!(a.instance_types_arc(a_id), b.instance_types_arc(b_id));
            assert_eq!(a.trim_chars_arc(a_id), b.trim_chars_arc(b_id));
            assert_eq!(a.trim_start_arc(a_id), b.trim_start_arc(b_id));
            assert_eq!(a.casefold(a_id), b.casefold(b_id));
            assert_eq!(a.block_type(a_id), b.block_type(b_id));
            assert_eq!(a.block_uuid(a_id), b.block_uuid(b_id));
            assert_eq!(a.is_templated(a_id), b.is_templated(b_id));
            assert_eq!(a.pos_marker(a_id), b.pos_marker(b_id));
            assert_eq!(
                a.nodes[a_id.idx()].parent_idx,
                b.nodes[b_id.idx()].parent_idx
            );
            let a_kids = a.children(a_id);
            let b_kids = b.children(b_id);
            assert_eq!(a_kids.len(), b_kids.len());
            for (&ac, &bc) in a_kids.iter().zip(b_kids.iter()) {
                assert_eq!(a.parent(ac), Some(a_id));
                assert_eq!(b.parent(bc), Some(b_id));
                assert_trees_eq(a, ac, b, bc);
            }
        }

        let cases = [
            (
                "ansi",
                "  -- leading\nWITH cte AS (SELECT 1 AS a, 'x' AS b) SELECT a, b FROM cte; -- trailing\n",
            ),
            ("sparksql", "SELECT 10 DIV 2 AS q;\n"),
            ("ansi", "SELECT FROM WHERE ???;\n"),
        ];

        for (dialect_name, sql) in cases {
            let dialect = Dialect::from_str(dialect_name).unwrap();
            let lexer = Lexer::new(None, dialect.get_lexers().to_vec());
            let (tokens, _) = lexer.lex(LexInput::String(sql.to_string()), false);
            let first_code = tokens
                .iter()
                .position(|t| t.is_code())
                .unwrap_or(tokens.len());
            let last_code = tokens
                .iter()
                .rposition(|t| t.is_code())
                .map(|i| i + 1)
                .unwrap_or(first_code);
            let mut code_vec = tokens[first_code..last_code].to_vec();
            dialect
                .get_bracket_pairs()
                .compute_matching_indices(&mut code_vec);
            let leading = &tokens[..first_code];
            let trailing = &tokens[last_code..];

            let mut parser = crate::parser::Parser::new(&code_vec, dialect, HashMap::new());
            let mr = parser.call_rule_as_root().unwrap();

            let expected =
                Arena::from_node(&mr.clone().apply_as_root(&code_vec, leading, trailing));
            let actual = Arena::from_match_result(&mr, &code_vec, leading, trailing);

            assert_eq!(
                actual.len(),
                expected.len(),
                "node count mismatch for {sql}"
            );
            assert_pre_order_invariant(&actual);
            assert_pre_order_invariant(&expected);
            assert_trees_eq(&actual, actual.root(), &expected, expected.root());
        }
    }

    #[test]
    fn leaf_edit_batch_clones_once_mutates_in_place_and_rolls_back() {
        let (arena, _ids) = metadata_arena();
        // Prime cached_raw on root before editing.
        assert_eq!(arena.raw(arena.root()), "1-- xa");

        // Invalid edits decline before cloning.
        assert!(arena
            .start_leaf_edit_batch(vec![(2, "AA".to_string())])
            .is_none());
        assert!(arena
            .start_leaf_edit_batch(vec![(2, "\n".to_string())])
            .is_none());
        assert!(arena
            .start_leaf_edit_batch(vec![(99, "x".to_string())])
            .is_none());

        // Start a batch (1 clone) with first edit.
        let mut init = arena
            .start_leaf_edit_batch(vec![(2, "A".to_string())])
            .expect("same-length edit should succeed");
        assert_eq!(init.raw, "1-- xA");
        assert_eq!(init.arena.raw(init.arena.root()), "1-- xA");
        // Original arena is untouched.
        assert_eq!(arena.raw(arena.root()), "1-- xa");

        // Second edit mutates in place using cached leaves, and rollback undoes it.
        let (raw2, undo2) = init
            .arena
            .apply_leaf_text_edits_with_undo(&init.leaves, vec![(0, "2".to_string())])
            .expect("in-place batch edit should succeed");
        assert_eq!(raw2, "2-- xA");
        assert_eq!(init.arena.raw(init.arena.root()), "2-- xA");

        init.arena.rollback_leaf_text_edits(undo2);
        assert_eq!(init.arena.raw(init.arena.root()), "1-- xA");
        // Original arena is still untouched.
        assert_eq!(arena.raw(arena.root()), "1-- xa");
    }
}
