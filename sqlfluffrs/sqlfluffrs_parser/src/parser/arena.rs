//! Immutable-after-build, lock-free arena tree for Rust-side linting & fixing.
//!
//! The Rust parser produces a [`MatchResult`] (or [`Node`] in tests) which this
//! module ingests into a flat, parent-linked arena addressed by pre-order
//! [`NodeId`]s.  Because the arena carries no per-node interior mutability,
//! `Arena` is `Send + Sync` and can be shared lock-free behind `Arc<Arena>`
//! across Rust rules and FFI calls without per-node Python proxy handles.
//!
//! Structural edits produce a fresh [`Arena`] via [`super::arena_fix`], while
//! consecutive same-length leaf text edits (`CP01`–`CP05`) mutate a single
//! cloned transaction arena in place via `RsLeafEditBatch` with O(K) rollback.

// Milestone 1 scaffolding: `ArenaKind`, `PathStep`, `Arena::from_node`, `Arena::path_to`,
// and their construction helpers aren't wired up outside this module's own tests yet
// (see module docs above).
#![allow(dead_code)]

use std::borrow::{Borrow, Cow};
use std::sync::{Arc, OnceLock};

use hashbrown::{HashMap, HashSet, HashTable};
use sqlfluffrs_types::token::CaseFold;
use sqlfluffrs_types::{PositionMarker, Slice, TemplatedFile, Token};

use super::match_result::{quoted_value_str, MatchResult, MatchedClass, MetaSegment};
use super::types::{MetaType, Node, RawSegmentKwargs};

/// Stable, arena-local pre-order index for a node within an immutable [`Arena`].
#[derive(Copy, Clone, PartialEq, Eq, Hash, Debug)]
pub struct NodeId(pub(crate) u32);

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

const NO_PARENT: u32 = u32::MAX;

/// Arena-local index into [`ClassTable`].
#[derive(Copy, Clone, PartialEq, Eq, Hash, Debug)]
pub(crate) struct ClassId(u32);

/// Deduplicated segment class metadata stored once per unique class shape in
/// an [`Arena`]'s [`ClassTable`].
#[derive(Debug, Clone, PartialEq, Eq)]
struct ClassDesc {
    is_raw: bool,
    segment_class: Cow<'static, str>,
    segment_type: Option<Cow<'static, str>>,
    class_type: Cow<'static, str>,
    instance_types: Arc<Vec<String>>,
    /// Input `class_types` before merging semantic/structural types; kept on
    /// the ~30 unique descriptors per file so cache-hit lookup is 100% exact
    /// with zero allocations.
    source_class_types: Vec<String>,
    /// Full `class_types` including semantic type and structural hierarchy
    /// (`"raw"`, `"base"`), precomputed once per unique class.
    class_types: Arc<Vec<String>>,
    /// Precomputed raw leaf flags (only meaningful when `is_raw == true`).
    raw_flags: NodeFlags,
}

#[inline]
fn fnv_bytes(mut h: u64, bytes: &[u8]) -> u64 {
    for &b in bytes {
        h ^= b as u64;
        h = h.wrapping_mul(0x100000001b3);
    }
    h ^ 0xff
}

#[inline]
fn fnv_str_slice(mut h: u64, items: &[String]) -> u64 {
    h ^= items.len() as u64;
    h = h.wrapping_mul(0x100000001b3);
    for s in items {
        h = fnv_bytes(h, s.as_bytes());
    }
    h
}

#[inline]
fn fnv_str_unordered<'a>(h: u64, len: usize, items: impl Iterator<Item = &'a str>) -> u64 {
    let mut sum: u64 = 0;
    for s in items {
        sum = sum.wrapping_add(fnv_bytes(0xcbf29ce484222325, s.as_bytes()));
    }
    let h = (h ^ (len as u64)).wrapping_mul(0x100000001b3);
    (h ^ sum).wrapping_mul(0x100000001b3)
}

fn hash_class_key<'a>(
    is_raw: bool,
    segment_class: &str,
    segment_type: Option<&str>,
    class_type: &str,
    instance_types: &[String],
    source_ct_len: usize,
    source_class_types: impl Iterator<Item = &'a str>,
) -> u64 {
    let mut h: u64 = 0xcbf29ce484222325 ^ (is_raw as u64);
    h = fnv_bytes(h, segment_class.as_bytes());
    if let Some(st) = segment_type {
        h = fnv_bytes(h, st.as_bytes());
    }
    h = fnv_bytes(h, class_type.as_bytes());
    h = fnv_str_slice(h, instance_types);
    fnv_str_unordered(h, source_ct_len, source_class_types)
}

#[inline]
fn str_slices_eq_unordered(a: &[String], b: &[String]) -> bool {
    a.len() == b.len()
        && a.iter().all(|x| b.iter().any(|y| x == y))
        && b.iter().all(|x| a.iter().any(|y| x == y))
}

fn build_full_class_types(
    base: &[String],
    segment_type: Option<&str>,
    structural: &[&str],
) -> Arc<Vec<String>> {
    let mut out = Vec::with_capacity(base.len() + structural.len() + 1);
    for t in base {
        if !out.iter().any(|x: &String| x == t) {
            out.push(t.clone());
        }
    }
    let st = segment_type.unwrap_or_default();
    if !out.iter().any(|x| x == st) {
        out.push(st.to_string());
    }
    for &t in structural {
        if !out.iter().any(|x| x == t) {
            out.push(t.to_string());
        }
    }
    Arc::new(out)
}

/// Arena-level table of deduplicated [`ClassDesc`] entries.
#[derive(Debug, Clone, Default)]
struct ClassTable {
    entries: Vec<ClassDesc>,
    index: HashTable<ClassId>,
}

impl ClassTable {
    #[inline]
    fn get(&self, id: ClassId) -> &ClassDesc {
        &self.entries[id.0 as usize]
    }

    fn intern_segment(
        &mut self,
        segment_class: Cow<'static, str>,
        segment_type: Option<Cow<'static, str>>,
        source_class_types: &[String],
    ) -> ClassId {
        let ct_str = segment_type.as_deref().unwrap_or_default();
        let hash = hash_class_key(
            false,
            segment_class.as_ref(),
            segment_type.as_deref(),
            ct_str,
            &[],
            source_class_types.len(),
            source_class_types.iter().map(String::as_str),
        );
        if let Some(&id) = self.index.find(hash, |&id| {
            let d = &self.entries[id.0 as usize];
            !d.is_raw
                && d.segment_class.as_ref() == segment_class.as_ref()
                && d.segment_type.as_deref() == segment_type.as_deref()
                && d.source_class_types.as_slice() == source_class_types
        }) {
            return id;
        }
        let class_types =
            build_full_class_types(source_class_types, segment_type.as_deref(), &["base"]);
        let class_type = segment_type.clone().unwrap_or(Cow::Borrowed(""));
        let id = ClassId(self.entries.len() as u32);
        self.entries.push(ClassDesc {
            is_raw: false,
            segment_class,
            segment_type,
            class_type,
            instance_types: empty_str_vec_arc(),
            source_class_types: source_class_types.to_vec(),
            class_types,
            raw_flags: NodeFlags::empty(),
        });
        let entries = &self.entries;
        self.index.insert_unique(hash, id, |&existing| {
            let d = &entries[existing.0 as usize];
            hash_class_key(
                d.is_raw,
                d.segment_class.as_ref(),
                d.segment_type.as_deref(),
                d.class_type.as_ref(),
                &d.instance_types,
                d.source_class_types.len(),
                d.source_class_types.iter().map(String::as_str),
            )
        });
        id
    }

    fn intern_raw(
        &mut self,
        segment_class: Cow<'static, str>,
        segment_type: Cow<'static, str>,
        class_type: Cow<'static, str>,
        instance_types: &[String],
        raw_class_types: &[String],
        existing_inst_arc: Option<Arc<Vec<String>>>,
    ) -> ClassId {
        let hash = hash_class_key(
            true,
            segment_class.as_ref(),
            Some(segment_type.as_ref()),
            class_type.as_ref(),
            instance_types,
            raw_class_types.len(),
            raw_class_types.iter().map(String::as_str),
        );
        if let Some(&id) = self.index.find(hash, |&id| {
            let d = &self.entries[id.0 as usize];
            d.is_raw
                && d.segment_class.as_ref() == segment_class.as_ref()
                && d.segment_type.as_deref() == Some(segment_type.as_ref())
                && d.class_type.as_ref() == class_type.as_ref()
                && d.instance_types.as_slice() == instance_types
                && str_slices_eq_unordered(d.source_class_types.as_slice(), raw_class_types)
        }) {
            return id;
        }
        let mut canonical_source = raw_class_types.to_vec();
        canonical_source.sort();
        let merged =
            Node::build_class_types(segment_type.as_ref(), instance_types, &canonical_source);
        let raw_flags = Arena::raw_flags(segment_type.as_ref(), instance_types, &merged);
        let class_types =
            build_full_class_types(&merged, Some(segment_type.as_ref()), &["raw", "base"]);
        let inst_arc = existing_inst_arc.unwrap_or_else(|| {
            if instance_types.is_empty() {
                empty_str_vec_arc()
            } else {
                Arc::new(instance_types.to_vec())
            }
        });
        let id = ClassId(self.entries.len() as u32);
        self.entries.push(ClassDesc {
            is_raw: true,
            segment_class,
            segment_type: Some(segment_type),
            class_type,
            instance_types: inst_arc,
            source_class_types: canonical_source,
            class_types,
            raw_flags,
        });
        let entries = &self.entries;
        self.index.insert_unique(hash, id, |&existing| {
            let d = &entries[existing.0 as usize];
            hash_class_key(
                d.is_raw,
                d.segment_class.as_ref(),
                d.segment_type.as_deref(),
                d.class_type.as_ref(),
                &d.instance_types,
                d.source_class_types.len(),
                d.source_class_types.iter().map(String::as_str),
            )
        });
        id
    }

    fn intern_raw_from_set(
        &mut self,
        segment_class: Cow<'static, str>,
        segment_type: Cow<'static, str>,
        class_type: Cow<'static, str>,
        instance_types: &[String],
        raw_class_types: &HashSet<String>,
    ) -> ClassId {
        let hash = hash_class_key(
            true,
            segment_class.as_ref(),
            Some(segment_type.as_ref()),
            class_type.as_ref(),
            instance_types,
            raw_class_types.len(),
            raw_class_types.iter().map(String::as_str),
        );
        if let Some(&id) = self.index.find(hash, |&id| {
            let d = &self.entries[id.0 as usize];
            d.is_raw
                && d.segment_class.as_ref() == segment_class.as_ref()
                && d.segment_type.as_deref() == Some(segment_type.as_ref())
                && d.class_type.as_ref() == class_type.as_ref()
                && d.instance_types.as_slice() == instance_types
                && d.source_class_types.len() == raw_class_types.len()
                && d.source_class_types
                    .iter()
                    .all(|s| raw_class_types.contains(s))
        }) {
            return id;
        }
        let ct_vec: Vec<String> = raw_class_types.iter().cloned().collect();
        self.intern_raw(
            segment_class,
            segment_type,
            class_type,
            instance_types,
            &ct_vec,
            None,
        )
    }
}

fn empty_str_vec_arc() -> Arc<Vec<String>> {
    static EMPTY: OnceLock<Arc<Vec<String>>> = OnceLock::new();
    EMPTY.get_or_init(|| Arc::new(Vec::new())).clone()
}

fn static_class_types_arc(
    cell: &'static OnceLock<Arc<Vec<String>>>,
    items: &'static [&'static str],
) -> &'static Arc<Vec<String>> {
    cell.get_or_init(|| Arc::new(items.iter().map(|s| (*s).to_string()).collect()))
}

#[inline]
fn box_kwargs_if_nonempty(kw: RawSegmentKwargs) -> Option<Box<RawSegmentKwargs>> {
    if kw.trim_chars.is_none()
        && kw.trim_start.is_none()
        && kw.quoted_value.is_none()
        && kw.escape_replacements.is_none()
        && matches!(kw.casefold, CaseFold::None)
    {
        None
    } else {
        Some(Box::new(kw))
    }
}

/// Compact meta payload (boxes the rare `Template` strings so `ArenaKind`
/// stays small).
#[derive(Debug, Clone, PartialEq)]
pub(crate) enum ArenaMeta {
    Indent { is_implicit: bool },
    Dedent { is_implicit: bool },
    Template(Box<(String, String)>),
    TemplateLoop,
    EndOfFile,
}

impl From<&MetaType> for ArenaMeta {
    fn from(mt: &MetaType) -> Self {
        match mt {
            MetaType::Indent { is_implicit } => Self::Indent {
                is_implicit: *is_implicit,
            },
            MetaType::Dedent { is_implicit } => Self::Dedent {
                is_implicit: *is_implicit,
            },
            MetaType::Template {
                source_str,
                block_type,
            } => Self::Template(Box::new((source_str.clone(), block_type.clone()))),
            MetaType::TemplateLoop => Self::TemplateLoop,
            MetaType::EndOfFile => Self::EndOfFile,
        }
    }
}

/// The payload of an arena node, mirroring the variants of [`Node`] with
/// class metadata deduplicated into [`Arena::classes`] and cold leaf kwargs
/// boxed out of line.
#[derive(Debug, Clone, PartialEq)]
pub(crate) enum ArenaKind {
    Raw {
        class_id: ClassId,
        raw: String,
        kwargs: Option<Box<RawSegmentKwargs>>,
    },
    Segment {
        class_id: ClassId,
    },
    Meta {
        meta_type: ArenaMeta,
        /// Template block identity; boxed so non-template nodes pay 8 B not 32 B.
        block_uuid: Option<Box<u128>>,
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

/// A single node in the arena: payload, structural links, position, and
/// precomputed classification flags.
#[derive(Clone)]
struct ArenaNode {
    /// Parent `NodeId` index, or [`NO_PARENT`] for the root.
    parent: u32,
    parent_idx: u32,
    /// Slice bounds `(start, len)` into [`Arena::children_pool`].
    children_start: u32,
    children_len: u32,
    pos_marker: Option<PositionMarker>,
    kind: ArenaKind,
    /// `NodeFlags` classification, kept current by `Arena::refresh_flags`
    /// at every structural change.
    flags: NodeFlags,
}

/// A flattened, parent-linked, id-addressable, immutable-after-build parse tree.
///
/// Contains no interior mutability (`Send + Sync`), so `Arc<Arena>` can be
/// shared freely across threads and FFI calls without locking.
#[derive(Clone)]
pub struct Arena {
    nodes: Vec<ArenaNode>,
    /// Contiguous pool of child [`NodeId`]s; shared via `Arc` so cloning an
    /// arena for same-length leaf edits is O(1) for tree structure.
    children_pool: Arc<Vec<NodeId>>,
    /// Deduplicated class descriptors; shared via `Arc` across arena clones
    /// and `arena_fix` rebuilds.
    classes: Arc<ClassTable>,
    root: NodeId,
    /// True when `RawSegmentKwargs` (trim/quote/casefold) and `Meta::block_uuid`
    /// were preserved during construction (`from_match_result` / `from_node`),
    /// false when built via the lossy `from_flat_segments` rebuild path.
    has_full_metadata: bool,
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

/// Saved `(NodeId, old_raw, old_pos_marker)` entries for rollback of a leaf-text edit step.
pub(crate) type LeafEditUndo = Vec<(NodeId, String, Option<PositionMarker>)>;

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
            children_pool: Arc::new(Vec::new()),
            classes: Arc::new(ClassTable::default()),
            root: NodeId(0),
            has_full_metadata: true,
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
            children_pool: Arc::new(Vec::with_capacity(est_nodes)),
            classes: Arc::new(ClassTable::default()),
            root: NodeId(0),
            has_full_metadata: true,
        };

        let root_class = MatchedClass::root();
        let root_class_id = arena.intern_segment_class(
            root_class.class_name,
            root_class.segment_type,
            root_class
                .segment_kwargs
                .class_types
                .as_deref()
                .unwrap_or(&[]),
        );
        let root_id = arena.alloc(
            ArenaKind::Segment {
                class_id: root_class_id,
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
            arena.nodes[cid.idx()].parent = root_id.0;
            arena.nodes[cid.idx()].parent_idx = i as u32;
        }
        let root_pm = arena.span_marker(&root_children);
        arena.nodes[root_id.idx()].pos_marker = root_pm;
        arena.attach_children(root_id, &root_children);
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
            children_pool: Arc::new(Vec::with_capacity(n)),
            classes: Arc::new(ClassTable::default()),
            root: NodeId(0),
            has_full_metadata: false,
        };
        let mut seg_class_cache: Vec<Option<ClassId>> = vec![None; classes.len()];

        // Stack of open container frames: (container NodeId, remaining expected children, collected children).
        let mut stack: Vec<(NodeId, usize, Vec<NodeId>)> = Vec::new();
        let mut text_cursor = 0usize;

        for i in 0..n {
            let kind = FlatKind::from_u8(kinds[i])?;
            let primary = class_or_flag[i];
            let secondary = count_or_instance_idx[i];

            let (parent, parent_idx) = if i == 0 {
                (None, 0)
            } else {
                let (pid, rem, kids) = stack.last_mut()?;
                *rem -= 1;
                let pid = *pid;
                let idx = kids.len();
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
                    let cls_idx = primary as usize;
                    let class_id =
                        if let Some(cid) = seg_class_cache.get(cls_idx).copied().flatten() {
                            cid
                        } else {
                            let (name, class_type, class_types) = classes.get(cls_idx)?;
                            let cid = arena.intern_segment_class(
                                Cow::Owned(name.clone()),
                                Some(Cow::Owned(class_type.clone())),
                                class_types,
                            );
                            seg_class_cache[cls_idx] = Some(cid);
                            cid
                        };
                    (ArenaKind::Segment { class_id }, secondary as usize)
                }
                FlatKind::Raw => {
                    let (name, class_type, class_types) = classes.get(primary as usize)?;
                    let inst = inst_arcs.get(secondary as usize)?;
                    let segment_type = inst
                        .first()
                        .map(|s| Cow::Owned(s.clone()))
                        .unwrap_or_else(|| Cow::Owned(class_type.clone()));
                    let class_id = arena.intern_raw_class(
                        Cow::Owned(name.clone()),
                        segment_type,
                        Cow::Owned(class_type.clone()),
                        inst.as_slice(),
                        class_types,
                        Some(inst.clone()),
                    );
                    (
                        ArenaKind::Raw {
                            class_id,
                            raw: next_text()?,
                            kwargs: None,
                        },
                        0,
                    )
                }
                FlatKind::Indent => (
                    ArenaKind::Meta {
                        meta_type: ArenaMeta::Indent {
                            is_implicit: primary != 0,
                        },
                        block_uuid: None,
                    },
                    0,
                ),
                FlatKind::Dedent => (
                    ArenaKind::Meta {
                        meta_type: ArenaMeta::Dedent {
                            is_implicit: primary != 0,
                        },
                        block_uuid: None,
                    },
                    0,
                ),
                FlatKind::Template => (
                    ArenaKind::Meta {
                        meta_type: ArenaMeta::Template(Box::new((next_text()?, next_text()?))),
                        block_uuid: None,
                    },
                    0,
                ),
                FlatKind::TemplateLoop => (
                    ArenaKind::Meta {
                        meta_type: ArenaMeta::TemplateLoop,
                        block_uuid: None,
                    },
                    0,
                ),
                FlatKind::EndOfFile => (
                    ArenaKind::Meta {
                        meta_type: ArenaMeta::EndOfFile,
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
            if let Some((_, _, parent_kids)) = stack.last_mut() {
                parent_kids.push(id);
            }

            // Push a new container onto the stack before popping completed
            // ancestors, so an ancestor whose last child is itself a container
            // is only refreshed after that child's entire subtree is finalized
            // (true bottom-up order).
            if child_count > 0 {
                if child_count > n - i - 1 {
                    return None;
                }
                stack.push((id, child_count, Vec::with_capacity(child_count)));
            } else {
                while stack.last().is_some_and(|(_, rem, _)| *rem == 0) {
                    let (pid, _, kids) = stack.pop().unwrap();
                    arena.attach_children(pid, &kids);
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

    #[inline]
    fn intern_segment_class(
        &mut self,
        segment_class: Cow<'static, str>,
        segment_type: Option<Cow<'static, str>>,
        source_class_types: &[String],
    ) -> ClassId {
        Arc::make_mut(&mut self.classes).intern_segment(
            segment_class,
            segment_type,
            source_class_types,
        )
    }

    #[inline]
    fn intern_raw_class(
        &mut self,
        segment_class: Cow<'static, str>,
        segment_type: Cow<'static, str>,
        class_type: Cow<'static, str>,
        instance_types: &[String],
        raw_class_types: &[String],
        existing_inst_arc: Option<Arc<Vec<String>>>,
    ) -> ClassId {
        Arc::make_mut(&mut self.classes).intern_raw(
            segment_class,
            segment_type,
            class_type,
            instance_types,
            raw_class_types,
            existing_inst_arc,
        )
    }

    #[inline]
    fn attach_children(&mut self, id: NodeId, children: &[NodeId]) {
        debug_assert_eq!(
            self.nodes[id.idx()].children_len,
            0,
            "attach_children is write-once during arena construction"
        );
        if children.is_empty() {
            let n = &mut self.nodes[id.idx()];
            n.children_start = 0;
            n.children_len = 0;
            return;
        }
        let pool = Arc::make_mut(&mut self.children_pool);
        let start = pool.len() as u32;
        pool.extend_from_slice(children);
        let n = &mut self.nodes[id.idx()];
        n.children_start = start;
        n.children_len = children.len() as u32;
    }

    fn alloc_meta(
        &mut self,
        meta_type: MetaSegment,
        pos_marker: Option<PositionMarker>,
        parent: Option<NodeId>,
        parent_idx: usize,
    ) -> NodeId {
        let mt = match meta_type {
            MetaSegment::Indent { is_implicit } => ArenaMeta::Indent { is_implicit },
            MetaSegment::Dedent { is_implicit } => ArenaMeta::Dedent { is_implicit },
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
                "end_of_file" => ArenaMeta::EndOfFile,
                "indent" => ArenaMeta::Indent { is_implicit: false },
                "dedent" => ArenaMeta::Dedent { is_implicit: false },
                "template_loop" => ArenaMeta::TemplateLoop,
                _ => ArenaMeta::Template(Box::new((
                    tok.source_str
                        .clone()
                        .unwrap_or_else(|| tok.raw().to_owned()),
                    tok.block_type().expect("block_type for template"),
                ))),
            };
            self.alloc(
                ArenaKind::Meta {
                    meta_type,
                    block_uuid: tok.block_uuid.map(|u| Box::new(u.as_u128())),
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
            let class_id = Arc::make_mut(&mut self.classes).intern_raw_from_set(
                tok.class_name.clone(),
                segment_type,
                tok.token_type.clone(),
                &tok.instance_types,
                tok.class_types.as_ref(),
            );
            let kwargs = box_kwargs_if_nonempty(RawSegmentKwargs {
                trim_chars: tok.trim_chars.clone().map(Arc::new),
                trim_start: tok.trim_start.clone().map(Arc::new),
                quoted_value: quoted_value_str(tok.quoted_value().cloned()),
                escape_replacements: tok.escape_replacements_arc(),
                casefold: tok.casefold(),
            });
            self.alloc(
                ArenaKind::Raw {
                    class_id,
                    raw: tok.raw().to_owned(),
                    kwargs,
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
                let single_fallback: [String; 1];
                let inst_slice: &[String] =
                    match match_class.segment_kwargs.instance_types.as_deref() {
                        Some(v) if !v.is_empty() => v,
                        _ => {
                            if let Some(ref seg_type) = match_class.segment_type {
                                single_fallback = [seg_type.to_string()];
                                &single_fallback
                            } else {
                                &[]
                            }
                        }
                    };
                let effective_segment_type: Cow<'static, str> = match_class
                    .segment_type
                    .clone()
                    .or_else(|| inst_slice.first().map(|s| Cow::Owned(s.clone())))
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
                let class_id = self.intern_raw_class(
                    match_class.class_name.clone(),
                    effective_segment_type,
                    class_type,
                    inst_slice,
                    raw_class_ct,
                    None,
                );
                let kwargs = box_kwargs_if_nonempty(RawSegmentKwargs {
                    trim_chars: match_class.segment_kwargs.trim_chars.clone().map(Arc::new),
                    trim_start: None,
                    quoted_value: quoted_value_str(match_class.segment_kwargs.quoted_value.clone()),
                    escape_replacements: match_class.segment_kwargs.escape_replacements.clone(),
                    casefold: match_class.segment_kwargs.casefold,
                });
                let id = self.alloc(
                    ArenaKind::Raw {
                        class_id,
                        raw: tok.raw().to_owned(),
                        kwargs,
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
            let container_class_id = self.intern_segment_class(
                match_class.class_name.clone(),
                match_class.segment_type.clone(),
                match_class
                    .segment_kwargs
                    .class_types
                    .as_deref()
                    .unwrap_or(&[]),
            );
            let container_id = self.alloc(
                ArenaKind::Segment {
                    class_id: container_class_id,
                },
                None,
                parent,
                0,
            );
            let mut child_ids = Vec::new();
            self.ingest_mr_children(mr, tokens, Some(container_id), &mut child_ids);
            if child_ids.len() == 1 {
                let cid = child_ids[0];
                if matches!(self.nodes[cid.idx()].kind, ArenaKind::Raw { .. }) {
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
                        .as_deref()
                        .unwrap_or(&[]);
                    let raw_class_ct = match_class
                        .segment_kwargs
                        .class_types
                        .as_deref()
                        .unwrap_or(&[]);
                    let new_class_id = self.intern_raw_class(
                        match_class.class_name.clone(),
                        new_seg_type,
                        new_class_type,
                        new_inst,
                        raw_class_ct,
                        None,
                    );
                    if let ArenaKind::Raw {
                        ref mut class_id,
                        ref mut kwargs,
                        ..
                    } = self.nodes[cid.idx()].kind
                    {
                        *class_id = new_class_id;
                        if let Some(kw) = kwargs.as_mut() {
                            kw.trim_chars = None;
                            kw.trim_start = None;
                            if kw.quoted_value.is_none()
                                && kw.escape_replacements.is_none()
                                && matches!(kw.casefold, CaseFold::None)
                            {
                                *kwargs = None;
                            }
                        }
                    }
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
                    self.nodes[container_id.idx()].parent = parent.map_or(NO_PARENT, |p| p.0);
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
                self.nodes[cid.idx()].parent_idx = i as u32;
            }
            self.attach_children(container_id, &child_ids);
            self.refresh_flags(container_id);
            out.push(container_id);
            return;
        }

        // Standard container: allocate pre-order so children already know their parent.
        let container_class_id = self.intern_segment_class(
            match_class.class_name.clone(),
            match_class.segment_type.clone(),
            match_class
                .segment_kwargs
                .class_types
                .as_deref()
                .unwrap_or(&[]),
        );
        let container_id = self.alloc(
            ArenaKind::Segment {
                class_id: container_class_id,
            },
            None,
            parent,
            0,
        );
        let mut child_ids = Vec::with_capacity(mr.child_matches.len() + mr.insert_segments.len());
        self.ingest_mr_children(mr, tokens, Some(container_id), &mut child_ids);
        for (i, &cid) in child_ids.iter().enumerate() {
            self.nodes[cid.idx()].parent_idx = i as u32;
        }
        let pm = self.span_marker(&child_ids);
        self.nodes[container_id.idx()].pos_marker = pm;
        self.attach_children(container_id, &child_ids);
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
        let flags = match &kind {
            ArenaKind::Raw { class_id, .. } => self.classes.get(*class_id).raw_flags,
            ArenaKind::Meta { .. } => NodeFlags::IS_META | NodeFlags::IS_RAW,
            ArenaKind::Empty | ArenaKind::Segment { .. } | ArenaKind::Unparsable { .. } => {
                NodeFlags::IS_RAW
            }
        };
        self.nodes.push(ArenaNode {
            parent: parent.map_or(NO_PARENT, |p| p.0),
            parent_idx: parent_idx as u32,
            children_start: 0,
            children_len: 0,
            pos_marker,
            kind,
            flags,
        });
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
            ArenaKind::Raw { class_id, .. } => self.classes.get(*class_id).raw_flags,
            ArenaKind::Meta { .. } => NodeFlags::IS_META | NodeFlags::IS_RAW,
            ArenaKind::Empty => NodeFlags::IS_RAW,
            ArenaKind::Segment { .. } | ArenaKind::Unparsable { .. } => {
                // Mirror Python's `BaseSegment.is_code` (which `UnparsableSegment`
                // inherits without overriding): a container is code iff any child
                // is code, whitespace iff all children are whitespace, etc.
                let kids = self.children(id);
                if kids.is_empty() {
                    NodeFlags::IS_RAW
                } else {
                    let mut flags = NodeFlags::empty();
                    if kids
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
            } => {
                let class_id = self.intern_raw_class(
                    segment_class.clone(),
                    segment_type.clone(),
                    class_type.clone(),
                    instance_types,
                    class_types,
                    None,
                );
                let kwargs = box_kwargs_if_nonempty(segment_kwargs.clone());
                self.alloc(
                    ArenaKind::Raw {
                        class_id,
                        raw: raw.clone(),
                        kwargs,
                    },
                    pos_marker.clone(),
                    parent,
                    parent_idx,
                )
            }
            Node::Segment {
                segment_class,
                segment_type,
                pos_marker,
                class_types,
                children,
            } => {
                let class_id = self.intern_segment_class(
                    segment_class.clone(),
                    segment_type.clone(),
                    class_types,
                );
                let id = self.alloc(
                    ArenaKind::Segment { class_id },
                    pos_marker.clone(),
                    parent,
                    parent_idx,
                );
                let child_ids: Vec<NodeId> = children
                    .iter()
                    .enumerate()
                    .map(|(i, c)| self.ingest(c, Some(id), i))
                    .collect();
                self.attach_children(id, &child_ids);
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
                self.attach_children(id, &child_ids);
                self.refresh_flags(id);
                id
            }
            Node::Meta {
                meta_type,
                pos_marker,
                block_uuid,
            } => self.alloc(
                ArenaKind::Meta {
                    meta_type: ArenaMeta::from(meta_type),
                    block_uuid: block_uuid.map(Box::new),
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
    pub(crate) fn kind(&self, id: NodeId) -> &ArenaKind {
        &self.nodes[id.idx()].kind
    }

    /// True if any node in the arena is a comment (O(N) bit-flag scan).
    pub fn has_comments(&self) -> bool {
        self.nodes
            .iter()
            .any(|n| n.flags.contains(NodeFlags::IS_COMMENT))
    }

    /// True when `RawSegmentKwargs` (trim/quote/casefold) and `Meta::block_uuid`
    /// were faithfully preserved on construction (so `materialize_arena_to_python`
    /// and `raw_trimmed` are 100% lossless).
    #[inline]
    pub fn has_full_metadata(&self) -> bool {
        self.has_full_metadata
    }

    /// Total segment count and raw-leaf count (mirrors
    /// `(tree.count_segments(raw_only=False), tree.count_segments(raw_only=True))`).
    pub fn segment_counts(&self) -> (usize, usize) {
        let mut total = 0usize;
        let mut raws = 0usize;
        for n in &self.nodes {
            if matches!(n.kind, ArenaKind::Empty) {
                continue;
            }
            total += 1;
            if n.children_len == 0 {
                raws += 1;
            }
        }
        (total, raws)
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

    #[inline]
    pub fn children(&self, id: NodeId) -> &[NodeId] {
        let n = &self.nodes[id.idx()];
        let start = n.children_start as usize;
        &self.children_pool[start..start + n.children_len as usize]
    }

    #[inline]
    pub fn parent(&self, id: NodeId) -> Option<NodeId> {
        let p = self.nodes[id.idx()].parent;
        (p != NO_PARENT).then_some(NodeId(p))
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

    /// Joined raw text for any node (single allocation for containers).
    pub fn raw(&self, id: NodeId) -> String {
        match &self.node(id).kind {
            ArenaKind::Raw { raw, .. } => raw.clone(),
            ArenaKind::Meta { .. } | ArenaKind::Empty => String::new(),
            ArenaKind::Segment { .. } | ArenaKind::Unparsable { .. } => {
                let mut out = String::new();
                self.append_raw(id, &mut out);
                out
            }
        }
    }

    /// Visit the raw text of every leaf in subtree `id` in document order
    /// without allocating a joined container `String`.
    pub(crate) fn for_each_leaf_raw(&self, id: NodeId, f: &mut impl FnMut(&str)) {
        let mut stack: Vec<NodeId> = match &self.node(id).kind {
            ArenaKind::Raw { raw, .. } => {
                f(raw.as_str());
                return;
            }
            ArenaKind::Meta { .. } | ArenaKind::Empty => return,
            ArenaKind::Segment { .. } | ArenaKind::Unparsable { .. } => {
                self.children(id).iter().rev().copied().collect()
            }
        };
        while let Some(cur) = stack.pop() {
            match &self.node(cur).kind {
                ArenaKind::Raw { raw, .. } => f(raw.as_str()),
                ArenaKind::Meta { .. } | ArenaKind::Empty => {}
                ArenaKind::Segment { .. } | ArenaKind::Unparsable { .. } => {
                    stack.extend(self.children(cur).iter().rev().copied());
                }
            }
        }
    }

    fn append_raw(&self, id: NodeId, out: &mut String) {
        self.for_each_leaf_raw(id, &mut |raw| out.push_str(raw));
    }

    /// Zero-copy raw text for leaves/metas; owned joined string for containers.
    #[inline]
    pub fn raw_cow(&self, id: NodeId) -> Cow<'_, str> {
        match &self.node(id).kind {
            ArenaKind::Raw { raw, .. } => Cow::Borrowed(raw.as_str()),
            ArenaKind::Meta { .. } | ArenaKind::Empty => Cow::Borrowed(""),
            ArenaKind::Segment { .. } | ArenaKind::Unparsable { .. } => Cow::Owned(self.raw(id)),
        }
    }

    pub fn raw_upper(&self, id: NodeId) -> String {
        self.raw_cow(id).to_uppercase()
    }

    /// Return the trimmed raw text of a leaf node, mirroring Python's
    /// `RawSegment.raw_trimmed()`.
    pub fn raw_trimmed(&self, id: NodeId) -> Cow<'_, str> {
        let ArenaKind::Raw { raw, kwargs, .. } = &self.node(id).kind else {
            return Cow::Borrowed("");
        };
        let Some(kw) = kwargs.as_deref() else {
            return Cow::Borrowed(raw.as_str());
        };
        let mut s = raw.as_str();
        if let Some(ref trim_start) = kw.trim_start {
            for seq in trim_start.iter() {
                if !seq.is_empty() {
                    if let Some(rest) = s.strip_prefix(seq.as_str()) {
                        s = rest;
                    }
                }
            }
        }
        if let Some(ref trim_chars) = kw.trim_chars {
            // Mirrors `RawSegment.raw_trimmed()`: when `trim_chars` is truthy,
            // Python resets `raw_buff = self.raw` before stripping `trim_chars`.
            if !trim_chars.is_empty() {
                s = raw.as_str();
                for seq in trim_chars.iter() {
                    if !seq.is_empty() {
                        while let Some(rest) = s.strip_prefix(seq.as_str()) {
                            s = rest;
                        }
                        while let Some(rest) = s.strip_suffix(seq.as_str()) {
                            s = rest;
                        }
                    }
                }
            }
        }
        Cow::Borrowed(s)
    }

    /// Semantic type string (mirrors [`Node::get_type`]).
    #[inline]
    pub fn get_type(&self, id: NodeId) -> &str {
        match &self.node(id).kind {
            ArenaKind::Raw { class_id, .. } => self
                .classes
                .get(*class_id)
                .segment_type
                .as_deref()
                .unwrap_or_default(),
            ArenaKind::Segment { class_id } => self
                .classes
                .get(*class_id)
                .segment_type
                .as_deref()
                .unwrap_or_default(),
            ArenaKind::Meta { meta_type, .. } => meta_type_str(meta_type),
            ArenaKind::Unparsable { .. } => "unparsable",
            ArenaKind::Empty => "empty",
        }
    }

    /// Class-level type (Python `.type`). Only raws can carry an instance
    /// override, so every other node's class type is its `get_type`.
    #[inline]
    pub fn class_type(&self, id: NodeId) -> &str {
        match &self.node(id).kind {
            ArenaKind::Raw { class_id, .. } => self.classes.get(*class_id).class_type.as_ref(),
            _ => self.get_type(id),
        }
    }

    /// Borrowed `class_types` slice for this node (zero allocation and zero
    /// `Arc` refcount bump).
    #[inline]
    pub fn class_types_slice(&self, id: NodeId) -> &[String] {
        self.class_types_ref(id).as_slice()
    }

    #[inline]
    fn class_types_ref(&self, id: NodeId) -> &Arc<Vec<String>> {
        static INDENT_CT: OnceLock<Arc<Vec<String>>> = OnceLock::new();
        static DEDENT_CT: OnceLock<Arc<Vec<String>>> = OnceLock::new();
        static TEMPLATE_CT: OnceLock<Arc<Vec<String>>> = OnceLock::new();
        static TEMPLATE_LOOP_CT: OnceLock<Arc<Vec<String>>> = OnceLock::new();
        static EOF_CT: OnceLock<Arc<Vec<String>>> = OnceLock::new();
        static UNPARSABLE_CT: OnceLock<Arc<Vec<String>>> = OnceLock::new();
        static EMPTY_CT: OnceLock<Arc<Vec<String>>> = OnceLock::new();

        match &self.node(id).kind {
            ArenaKind::Raw { class_id, .. } | ArenaKind::Segment { class_id } => {
                &self.classes.get(*class_id).class_types
            }
            ArenaKind::Meta { meta_type, .. } => match meta_type {
                ArenaMeta::Indent { .. } => {
                    static_class_types_arc(&INDENT_CT, &["indent", "meta", "raw", "base"])
                }
                ArenaMeta::Dedent { .. } => {
                    static_class_types_arc(&DEDENT_CT, &["dedent", "indent", "meta", "raw", "base"])
                }
                ArenaMeta::Template(_) => {
                    static_class_types_arc(&TEMPLATE_CT, &["placeholder", "meta", "raw", "base"])
                }
                ArenaMeta::TemplateLoop => static_class_types_arc(
                    &TEMPLATE_LOOP_CT,
                    &["template_loop", "meta", "raw", "base"],
                ),
                ArenaMeta::EndOfFile => {
                    static_class_types_arc(&EOF_CT, &["end_of_file", "meta", "raw", "base"])
                }
            },
            ArenaKind::Unparsable { .. } => {
                static_class_types_arc(&UNPARSABLE_CT, &["unparsable", "base"])
            }
            ArenaKind::Empty => static_class_types_arc(&EMPTY_CT, &["empty"]),
        }
    }

    /// Mirrors [`Node::is_type`], plus the structural hierarchy types.
    #[inline]
    pub fn is_type(&self, id: NodeId, target: &str) -> bool {
        self.class_types_slice(id).iter().any(|t| t == target)
    }

    pub fn is_any_type(&self, id: NodeId, targets: &[String]) -> bool {
        targets.iter().any(|t| self.is_type(id, t))
    }

    /// This node's `class_types`, handed out as a cheap `Arc` clone from
    /// `Arena::classes` (or a static `OnceLock` for metas/unparsables).
    #[inline]
    pub fn class_types(&self, id: NodeId) -> Arc<Vec<String>> {
        self.class_types_ref(id).clone()
    }

    /// Instance types for a raw token: a cheap `Arc` clone (a refcount bump,
    /// not a deep copy) so callers can drop the arena lock before building a
    /// Python object from it.
    pub fn instance_types_arc(&self, id: NodeId) -> Arc<Vec<String>> {
        match &self.node(id).kind {
            ArenaKind::Raw { class_id, .. } => self.classes.get(*class_id).instance_types.clone(),
            _ => empty_str_vec_arc(),
        }
    }

    pub fn segment_class(&self, id: NodeId) -> Option<&str> {
        match &self.node(id).kind {
            ArenaKind::Raw { class_id, .. } | ArenaKind::Segment { class_id } => {
                Some(self.classes.get(*class_id).segment_class.as_ref())
            }
            _ => None,
        }
    }

    /// `is_implicit` flag for Indent/Dedent meta nodes (`None` for non-metas).
    pub fn is_implicit(&self, id: NodeId) -> Option<bool> {
        match &self.node(id).kind {
            ArenaKind::Meta {
                meta_type: ArenaMeta::Indent { is_implicit } | ArenaMeta::Dedent { is_implicit },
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
            ArenaKind::Raw {
                kwargs: Some(kw), ..
            } => kw.trim_chars.clone(),
            _ => None,
        }
    }

    /// Prefixes `raw_trimmed` strips before `trim_chars` (e.g. `--`), as a
    /// cheap `Arc` clone like `trim_chars_arc`.
    pub fn trim_start_arc(&self, id: NodeId) -> Option<Arc<Vec<String>>> {
        match &self.node(id).kind {
            ArenaKind::Raw {
                kwargs: Some(kw), ..
            } => kw.trim_start.clone(),
            _ => None,
        }
    }

    /// The fold `raw_normalized` applies (`"upper"`/`"lower"`), if any.
    pub fn casefold(&self, id: NodeId) -> Option<&'static str> {
        match &self.node(id).kind {
            ArenaKind::Raw {
                kwargs: Some(kw), ..
            } => match kw.casefold {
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
                meta_type: ArenaMeta::Template(tpl),
                ..
            } => Some(tpl.1.clone()),
            _ => None,
        }
    }

    /// `source_str` of a template placeholder meta; `None` for anything else.
    pub fn source_str(&self, id: NodeId) -> Option<&str> {
        match &self.node(id).kind {
            ArenaKind::Meta {
                meta_type: ArenaMeta::Template(tpl),
                ..
            } => Some(tpl.0.as_str()),
            _ => None,
        }
    }

    /// Template block identity (`Uuid::as_u128`) of a meta; `None` for
    /// parser-inserted metas and non-metas.
    pub fn block_uuid(&self, id: NodeId) -> Option<u128> {
        match &self.node(id).kind {
            ArenaKind::Meta { block_uuid, .. } => block_uuid.as_deref().copied(),
            _ => None,
        }
    }

    /// The `(pattern, group)` quote-extraction spec for a quoted raw token.
    pub fn quoted_value(&self, id: NodeId) -> Option<(String, String)> {
        match &self.node(id).kind {
            ArenaKind::Raw {
                kwargs: Some(kw), ..
            } => kw.quoted_value.clone(),
            _ => None,
        }
    }

    /// The escape `(pattern, replacement)` pairs for a raw token: a cheap
    /// `Arc` clone so callers can drop the arena lock before building a
    /// Python object from it.
    pub fn escape_replacements_arc(&self, id: NodeId) -> Option<Arc<Vec<(String, String)>>> {
        match &self.node(id).kind {
            ArenaKind::Raw {
                kwargs: Some(kw), ..
            } => kw.escape_replacements.clone(),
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

    /// Mirrors [`Node::is_code`]: O(1) check of the precomputed `NodeFlags`.
    pub fn is_code(&self, id: NodeId) -> bool {
        self.node(id).flags.contains(NodeFlags::IS_CODE)
    }

    /// Mirrors `BaseSegment.is_whitespace`: O(1) check of the precomputed
    /// `NodeFlags`. Whitespace-ness of a raw is derived from its type
    /// metadata — including `segment_type`/`class_types`, because arenas
    /// rebuilt from Python via `from_flat_segments` can have empty
    /// `instance_types` (e.g. a `WhitespaceSegment` whose `.type` is
    /// "whitespace").
    pub fn is_whitespace(&self, id: NodeId) -> bool {
        self.node(id).flags.contains(NodeFlags::IS_WHITESPACE)
    }

    /// Mirrors `BaseSegment.is_comment`: O(1) check of the precomputed
    /// `NodeFlags`.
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

    /// Zero-allocation check for whether any strict descendant of `id` has
    /// type `seg_type`, short-circuiting on the first match.
    pub fn has_descendant_type(&self, id: NodeId, seg_type: &str) -> bool {
        for &c in self.children(id) {
            if self.is_type(c, seg_type) || self.has_descendant_type(c, seg_type) {
                return true;
            }
        }
        false
    }

    /// Mirrors `BaseSegment.descendant_type_set` — the union over direct
    /// children of `(child.class_types ∪ child.descendant_type_set)`.
    pub fn descendant_type_set(&self, id: NodeId) -> HashSet<String> {
        let mut set: HashSet<String> = HashSet::new();
        self.collect_descendant_types(id, &mut set);
        set
    }

    fn collect_descendant_types(&self, id: NodeId, out: &mut HashSet<String>) {
        for &c in self.children(id) {
            for t in self.class_types_slice(c) {
                if !out.contains(t) {
                    out.insert(t.clone());
                }
            }
            self.collect_descendant_types(c, out);
        }
    }

    /// Parent and the index of `id` within it (mirrors `get_parent`).
    pub fn get_parent(&self, id: NodeId) -> Option<(NodeId, usize)> {
        self.parent(id)
            .map(|p| (p, self.node(id).parent_idx as usize))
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
            let idx = self.node(node).parent_idx as usize;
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
            children_pool: Arc::new(Vec::with_capacity(cap)),
            classes: Arc::new(ClassTable::default()),
            root: NodeId(0),
            has_full_metadata: true,
        }
    }

    /// Pre-allocate a destination arena that shares `src`'s `ClassTable`,
    /// so [`Self::alloc_from_existing`] copies `ClassId` in O(1) without
    /// re-interning.
    pub(crate) fn with_capacity_from(src: &Arena, cap: usize) -> Self {
        Arena {
            nodes: Vec::with_capacity(cap),
            children_pool: Arc::new(Vec::with_capacity(cap)),
            classes: Arc::clone(&src.classes),
            root: NodeId(0),
            has_full_metadata: src.has_full_metadata,
        }
    }

    pub(crate) fn set_root(&mut self, root: NodeId) {
        self.root = root;
    }

    /// Attach children to a newly allocated (empty) container node and refresh
    /// its cached flags. Intended for single-pass arena construction.
    pub(crate) fn set_children(&mut self, id: NodeId, children: Vec<NodeId>) {
        self.attach_children(id, &children);
        self.refresh_flags(id);
    }

    /// Copy or re-intern a `ClassId` from `src` into `self`. O(1) when `self`
    /// was created via [`Self::with_capacity_from`].
    #[inline]
    fn import_class_id(&mut self, src: &Arena, cid: ClassId) -> ClassId {
        if Arc::ptr_eq(&self.classes, &src.classes)
            || self
                .classes
                .entries
                .get(cid.0 as usize)
                .is_some_and(|d| d == src.classes.get(cid))
        {
            return cid;
        }
        let d = src.classes.get(cid);
        if d.is_raw {
            self.intern_raw_class(
                d.segment_class.clone(),
                d.segment_type.clone().unwrap_or(Cow::Borrowed("raw")),
                d.class_type.clone(),
                &d.instance_types,
                &d.source_class_types,
                Some(d.instance_types.clone()),
            )
        } else {
            self.intern_segment_class(
                d.segment_class.clone(),
                d.segment_type.clone(),
                &d.source_class_types,
            )
        }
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
                class_id,
                raw,
                kwargs,
            } => {
                let class_id = self.import_class_id(src, *class_id);
                ArenaKind::Raw {
                    class_id,
                    raw: new_raw.unwrap_or_else(|| raw.clone()),
                    kwargs: kwargs.clone(),
                }
            }
            ArenaKind::Segment { class_id } => {
                let class_id = self.import_class_id(src, *class_id);
                ArenaKind::Segment { class_id }
            }
            ArenaKind::Meta {
                meta_type,
                block_uuid,
            } => ArenaKind::Meta {
                meta_type: meta_type.clone(),
                block_uuid: block_uuid.clone(),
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
        let class_id = self.intern_raw_class(
            Cow::Owned(segment_class),
            Cow::Owned(segment_type),
            Cow::Owned(class_type),
            &instance_types,
            &class_types,
            None,
        );
        self.alloc(
            ArenaKind::Raw {
                class_id,
                raw,
                kwargs: box_kwargs_if_nonempty(kwargs),
            },
            pos_marker,
            parent,
            parent_idx,
        )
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
        // Stack of (old_container, new_container, next_child_idx, new_children).
        let mut stack: Vec<(NodeId, NodeId, usize, Vec<NodeId>)> = Vec::new();
        let root_kids = src.children(root_id);
        if !root_kids.is_empty() {
            stack.push((root_id, new_root, 0, Vec::with_capacity(root_kids.len())));
        }
        while let Some((old_id, new_id, next_idx, _)) = stack.last_mut() {
            let old_children = src.children(*old_id);
            if *next_idx >= old_children.len() {
                let (_, new_id, _, built_kids) = stack.pop().unwrap();
                self.attach_children(new_id, &built_kids);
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
            stack.last_mut().unwrap().3.push(new_child);
            let grandkids = src.children(old_child);
            if !grandkids.is_empty() {
                stack.push((old_child, new_child, 0, Vec::with_capacity(grandkids.len())));
            }
        }
        new_root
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

    pub(crate) fn apply_leaf_text_edits_unchecked(
        &mut self,
        leaves: &[NodeId],
        edits: Vec<(usize, String)>,
    ) -> (String, LeafEditUndo) {
        let mut undo = Vec::with_capacity(edits.len());
        let mut edited_ids: HashSet<NodeId> = HashSet::with_capacity(edits.len());
        let mut touched_parents: Vec<NodeId> = Vec::new();
        let mut seen_parents: HashSet<NodeId> = HashSet::new();
        for (leaf_idx, new_raw) in edits {
            let id = leaves[leaf_idx];
            if let ArenaKind::Raw { raw, .. } = &mut self.nodes[id.idx()].kind {
                if *raw == new_raw {
                    continue;
                }
                let old_raw = std::mem::replace(raw, new_raw);
                let old_pm = self.nodes[id.idx()].pos_marker.clone();
                undo.push((id, old_raw, old_pm));
                edited_ids.insert(id);
                if let Some(pid) = self.parent(id) {
                    if seen_parents.insert(pid) {
                        touched_parents.push(pid);
                    }
                }
            }
        }
        // Mirror `BaseSegment._position_segments` / `arena_fix::position_new`
        // for edited leaves on untemplated literal files so that lazy
        // `to_python_segments` materialization matches Python's `apply_fixes`
        // leaf `pos_marker` slices exactly.
        for pid in touched_parents {
            let children: Vec<NodeId> = self.children(pid).to_vec();
            let n_children = children.len();
            for (idx, &cid) in children.iter().enumerate() {
                if !edited_ids.contains(&cid) {
                    continue;
                }
                let Some(orig_pm) = self.nodes[cid.idx()].pos_marker.clone() else {
                    continue;
                };
                let (start_src, start_tmpl, start_loc) = if idx > 0 {
                    let Some(prev_pm) = self.pos_marker_ref(children[idx - 1]) else {
                        continue;
                    };
                    (
                        prev_pm.source_slice.stop,
                        prev_pm.templated_slice.stop,
                        prev_pm
                            .templated_file
                            .get_line_pos_of_char_pos(prev_pm.templated_slice.stop, false),
                    )
                } else {
                    let Some(parent_pm) = self.pos_marker_ref(pid) else {
                        continue;
                    };
                    (
                        parent_pm.source_slice.start,
                        parent_pm.templated_slice.start,
                        parent_pm.working_loc(),
                    )
                };

                let mut end_info: Option<(usize, usize, (usize, usize))> = None;
                for &fwd_id in &children[idx + 1..n_children] {
                    if edited_ids.contains(&fwd_id) {
                        continue;
                    }
                    let mut first_leaf = fwd_id;
                    while let Some(&c) = self.children(first_leaf).first() {
                        first_leaf = c;
                    }
                    if let Some(fwd_pm) = self.pos_marker_ref(first_leaf) {
                        end_info = Some((
                            fwd_pm.source_slice.start,
                            fwd_pm.templated_slice.start,
                            fwd_pm.working_loc(),
                        ));
                    }
                    break;
                }

                let (src_slice, tmpl_slice) = match end_info {
                    Some((end_src, end_tmpl, end_loc)) if start_loc != end_loc => (
                        Slice {
                            start: start_src,
                            stop: end_src,
                        },
                        Slice {
                            start: start_tmpl,
                            stop: end_tmpl,
                        },
                    ),
                    _ => (
                        Slice {
                            start: start_src,
                            stop: start_src,
                        },
                        Slice {
                            start: start_tmpl,
                            stop: start_tmpl,
                        },
                    ),
                };
                self.nodes[cid.idx()].pos_marker = Some(PositionMarker::new(
                    src_slice,
                    tmpl_slice,
                    &orig_pm.templated_file,
                    Some(orig_pm.working_line_no),
                    Some(orig_pm.working_line_pos),
                ));
            }
        }
        (self.raw(self.root), undo)
    }

    /// Apply same-length, single-line raw text edits in place on a transaction
    /// arena using a precomputed `leaves` index.
    ///
    /// Returns `(new_raw, undo)` where `undo` can be passed to
    /// [`Self::rollback_leaf_text_edits`] to restore the pre-edit state
    /// without cloning the arena. Returns `None` without mutating the arena if
    /// any edit fails validation.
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

    /// Restore leaf raw text and position markers from an undo log returned by
    /// [`Self::apply_leaf_text_edits_with_undo`].
    pub(crate) fn rollback_leaf_text_edits(&mut self, undo: LeafEditUndo) {
        for (id, old_raw, old_pm) in undo.into_iter().rev() {
            if let ArenaKind::Raw { raw, .. } = &mut self.nodes[id.idx()].kind {
                *raw = old_raw;
            }
            self.nodes[id.idx()].pos_marker = old_pm;
        }
    }

    /// True if any comment leaf contains an ASCII case-insensitive `"noqa"`
    /// substring. O(1) when `!self.has_comments()`.
    pub fn has_noqa_comment(&self) -> bool {
        if !self.has_comments() {
            return false;
        }
        self.nodes.iter().enumerate().any(|(idx, node)| {
            if !matches!(node.kind, ArenaKind::Raw { .. }) {
                return false;
            }
            let id = NodeId(idx as u32);
            self.is_comment(id)
                && self
                    .leaf_raw(id)
                    .as_bytes()
                    .windows(4)
                    .any(|w| w.eq_ignore_ascii_case(b"noqa"))
        })
    }

    /// Return `(raw_trimmed, raw, source_start, source_stop, templated_start,
    /// templated_stop, working_line_no, working_line_pos)` for every
    /// `inline_comment` / `block_comment` leaf in pre-order containing an ASCII
    /// case-insensitive `"noqa"` substring, mirroring the comment pass of
    /// `IgnoreMask.from_tree`.
    #[allow(clippy::type_complexity)]
    pub fn noqa_comment_leaves(
        &self,
    ) -> Vec<(String, String, usize, usize, usize, usize, usize, usize)> {
        let mut out = Vec::new();
        for (idx, node) in self.nodes.iter().enumerate() {
            if !node.flags.contains(NodeFlags::IS_COMMENT) {
                continue;
            }
            let ArenaKind::Raw { raw, .. } = &node.kind else {
                continue;
            };
            if !raw
                .as_bytes()
                .windows(4)
                .any(|w| w.eq_ignore_ascii_case(b"noqa"))
            {
                continue;
            }
            let id = NodeId(idx as u32);
            if !self.is_type(id, "comment")
                || !(self.is_type(id, "inline_comment") || self.is_type(id, "block_comment"))
            {
                continue;
            }
            let Some(pm) = node.pos_marker.as_ref() else {
                continue;
            };
            out.push((
                self.raw_trimmed(id).into_owned(),
                raw.clone(),
                pm.source_slice.start,
                pm.source_slice.stop,
                pm.templated_slice.start,
                pm.templated_slice.stop,
                pm.working_line_no,
                pm.working_line_pos,
            ));
        }
        out
    }

    /// Return `(source_start, source_stop, templated_start, templated_stop,
    /// working_line_no, working_line_pos)` for every template `placeholder`
    /// leaf in pre-order whose `block_type` is `"literal"` or
    /// `"skipped_source"`, mirroring the placeholder pass of
    /// `IgnoreMask.from_tree`.
    pub fn noqa_placeholder_leaves(&self) -> Vec<(usize, usize, usize, usize, usize, usize)> {
        let mut out = Vec::new();
        for node in &self.nodes {
            let ArenaKind::Meta {
                meta_type: ArenaMeta::Template(tpl),
                ..
            } = &node.kind
            else {
                continue;
            };
            if tpl.1 != "literal" && tpl.1 != "skipped_source" {
                continue;
            }
            let Some(pm) = node.pos_marker.as_ref() else {
                continue;
            };
            out.push((
                pm.source_slice.start,
                pm.source_slice.stop,
                pm.templated_slice.start,
                pm.templated_slice.stop,
                pm.working_line_no,
                pm.working_line_pos,
            ));
        }
        out
    }

    /// Return true if the joined raw text of `id` equals `expected`, without
    /// allocating an intermediate `String`.
    pub(crate) fn raw_matches_str(&self, id: NodeId, expected: &str) -> bool {
        let mut rem = expected.as_bytes();
        let mut stack = vec![id];
        while let Some(cur) = stack.pop() {
            let kids = self.children(cur);
            if kids.is_empty() {
                let leaf = self.leaf_raw(cur).as_bytes();
                let Some(rest) = rem.strip_prefix(leaf) else {
                    return false;
                };
                rem = rest;
            } else {
                stack.extend(kids.iter().rev());
            }
        }
        rem.is_empty()
    }

    /// Generate templated-space source edit patches directly from this arena,
    /// mirroring `sqlfluff.core.linter.patch._iter_templated_patches`.
    ///
    /// Returns `(source_slice_opt, templated_start, templated_stop, fixed_raw,
    /// patch_category)` tuples. `source_slice_opt` is `None` for `"mid_point"`
    /// deletions (`start_diff > 0`) so the Python caller maps the templated
    /// slice via `TemplatedFile.templated_slice_to_source_slice` without
    /// risking a Rust panic on boundary slices.
    #[allow(clippy::type_complexity)]
    pub(crate) fn iter_templated_patches(
        &self,
        tf: &TemplatedFile,
    ) -> Vec<(Option<(usize, usize)>, usize, usize, String, &'static str)> {
        let tmpl_c2b: Option<Vec<usize>> = if tf.templated_str.is_ascii() {
            None
        } else {
            let mut map: Vec<usize> = tf
                .templated_str
                .char_indices()
                .map(|(byte_idx, _)| byte_idx)
                .collect();
            map.push(tf.templated_str.len());
            Some(map)
        };
        let mut out = Vec::new();
        self.iter_templated_patches_rec(self.root, tf, tmpl_c2b.as_deref(), &mut out);
        out
    }

    #[allow(clippy::type_complexity)]
    fn iter_templated_patches_rec(
        &self,
        id: NodeId,
        tf: &TemplatedFile,
        tmpl_c2b: Option<&[usize]>,
        out: &mut Vec<(Option<(usize, usize)>, usize, usize, String, &'static str)>,
    ) {
        let Some(pm) = self.pos_marker_ref(id) else {
            return;
        };
        let templated_raw = match tmpl_c2b {
            None => &tf.templated_str[pm.templated_slice.start..pm.templated_slice.stop],
            Some(map) => {
                &tf.templated_str[map[pm.templated_slice.start]..map[pm.templated_slice.stop]]
            }
        };
        if self.raw_matches_str(id, templated_raw) {
            return;
        }
        if tf.is_source_slice_literal(&pm.source_slice) {
            out.push((
                Some((pm.source_slice.start, pm.source_slice.stop)),
                pm.templated_slice.start,
                pm.templated_slice.stop,
                self.raw(id),
                "literal",
            ));
            return;
        }
        let all_children = self.children(id);
        if all_children.is_empty() {
            return;
        }
        let mut end = all_children.len();
        while end > 0
            && (self.is_type(all_children[end - 1], "end_of_file")
                || self.is_type(all_children[end - 1], "indent"))
        {
            end -= 1;
        }
        let segments = &all_children[..end];

        let mut inside_next = vec![false; segments.len()];
        let mut next_start: Option<usize> = None;
        for idx in (0..segments.len()).rev() {
            let Some(c_pm) = self.pos_marker_ref(segments[idx]) else {
                continue;
            };
            if c_pm.templated_slice.start != c_pm.templated_slice.stop {
                next_start = Some(c_pm.templated_slice.start);
            } else if let Some(ns) = next_start {
                inside_next[idx] = ns < c_pm.templated_slice.start;
            }
        }

        let mut source_idx = pm.source_slice.start;
        let mut templated_idx = pm.templated_slice.start;
        let mut insert_buff = String::new();
        let mut first_segment_pos: Option<&PositionMarker> = None;

        for (idx, &seg) in segments.iter().enumerate() {
            let Some(c_pm) = self.pos_marker_ref(seg) else {
                continue;
            };
            if c_pm.is_point() {
                let c_raw = self.raw(seg);
                if !c_raw.is_empty() {
                    insert_buff.push_str(&c_raw);
                    if first_segment_pos.is_none() {
                        first_segment_pos = Some(c_pm);
                    }
                    continue;
                }
            }
            let is_empty_templated_placeholder = self.is_type(seg, "placeholder")
                && self.leaf_raw(seg).is_empty()
                && c_pm.templated_slice.start == c_pm.templated_slice.stop
                && c_pm.source_slice.start != c_pm.source_slice.stop
                && self.block_type(seg).as_deref() == Some("templated");
            if is_empty_templated_placeholder || inside_next[idx] {
                continue;
            }

            let start_diff = c_pm.templated_slice.start as isize - templated_idx as isize;
            if start_diff > 0 || !insert_buff.is_empty() {
                let fsp = first_segment_pos.unwrap_or(c_pm);
                let ts_stop = fsp
                    .templated_slice
                    .start
                    .max(templated_idx)
                    .max(c_pm.templated_slice.start);
                let source_slice_opt = if start_diff > 0 {
                    None
                } else {
                    Some((source_idx, fsp.source_slice.start.max(source_idx)))
                };
                out.push((
                    source_slice_opt,
                    templated_idx,
                    ts_stop,
                    std::mem::take(&mut insert_buff),
                    "mid_point",
                ));
                first_segment_pos = None;
            }

            self.iter_templated_patches_rec(seg, tf, tmpl_c2b, out);
            source_idx = c_pm.source_slice.stop;
            templated_idx = c_pm.templated_slice.stop;
        }

        let end_diff = pm.templated_slice.stop as isize - templated_idx as isize;
        if end_diff != 0 || !insert_buff.is_empty() {
            out.push((
                Some((source_idx, pm.source_slice.stop)),
                templated_idx,
                pm.templated_slice.stop,
                insert_buff,
                "end_point",
            ));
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

fn meta_type_str(meta_type: &ArenaMeta) -> &'static str {
    match meta_type {
        ArenaMeta::Indent { .. } => "indent",
        ArenaMeta::Dedent { .. } => "dedent",
        ArenaMeta::Template(_) => "placeholder",
        ArenaMeta::TemplateLoop => "template_loop",
        ArenaMeta::EndOfFile => "end_of_file",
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
        let src = Arena::from_node(&container);
        let src_root = src.root();
        // Mixed children: code, but not whitespace.
        assert!(src.is_code(src_root));
        assert!(!src.is_whitespace(src_root));

        // Build a fresh destination arena with only whitespace: flags must follow.
        let mut ws_arena = Arena::with_capacity_from(&src, 2);
        let ws_root = ws_arena.alloc_from_existing(&src, src_root, None, None, None, 0);
        let src_ws = src.raw_segments(src_root)[1];
        let ws_id = ws_arena.alloc_from_existing(&src, src_ws, None, None, Some(ws_root), 0);
        ws_arena.set_children(ws_root, vec![ws_id]);
        assert!(ws_arena.is_whitespace(ws_root));
        assert!(!ws_arena.is_code(ws_root));
        assert!(!ws_arena.is_raw(ws_root));

        // Build a fresh destination arena with no children: a leaf-like container.
        let mut empty_arena = Arena::with_capacity_from(&src, 1);
        let empty_root = empty_arena.alloc_from_existing(&src, src_root, None, None, None, 0);
        empty_arena.set_children(empty_root, vec![]);
        assert!(empty_arena.is_raw(empty_root));
        assert!(!empty_arena.is_code(empty_root));
        assert!(!empty_arena.is_whitespace(empty_root));
        assert!(!empty_arena.is_comment(empty_root));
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
        // Unparsable aggregates `is_code` from its children, matching Python's
        // `UnparsableSegment` (which inherits `BaseSegment.is_code`): here it
        // contains a keyword so it is code, and neither whitespace nor comment.
        assert!(arena.is_code(unparsable));
        assert!(!arena.is_whitespace(unparsable));
        assert!(!arena.is_comment(unparsable));
        // A whitespace-only unparsable has no code children, so `is_code` is false.
        let ws_only = Node::Unparsable {
            expected: "x".to_string(),
            pos_marker: None,
            children: vec![raw("WhitespaceSegment", "whitespace", " ", &["whitespace"])],
        };
        let arena2 = Arena::from_node(&ws_only);
        let u = arena2.root();
        assert!(!arena2.is_code(u));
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
    fn arena_is_send_and_sync() {
        fn assert_send_sync<T: Send + Sync>() {}
        assert_send_sync::<Arena>();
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

    #[test]
    fn class_table_deduplicates_and_zero_alloc_accessors_match() {
        let arena = Arena::from_node(&select_tree());
        let root = arena.root();
        let raws = arena.raw_segments(root);

        // `raw_cow` borrows leaf text without allocating, and joins containers.
        assert!(matches!(arena.raw_cow(raws[0]), Cow::Borrowed("SELECT")));
        assert!(matches!(arena.raw_cow(root), Cow::Owned(ref s) if s == "SELECT a"));

        // `class_types_slice` matches `class_types()` on every node.
        for i in 0..arena.len() {
            let id = NodeId(i as u32);
            assert_eq!(
                arena.class_types_slice(id),
                arena.class_types(id).as_slice()
            );
        }

        // Cloning an arena shares both `classes` and `children_pool` via Arc.
        let cloned = arena.clone();
        assert!(Arc::ptr_eq(&arena.classes, &cloned.classes));
        assert!(Arc::ptr_eq(&arena.children_pool, &cloned.children_pool));

        // Guard against accidental ArenaNode bloat (400 B -> 192 B -> 120 B).
        let node_size = std::mem::size_of::<ArenaNode>();
        assert!(
            node_size <= 128,
            "ArenaNode grew unexpectedly to {node_size} bytes"
        );
    }

    #[test]
    fn class_table_intern_raw_set_and_slice_order_independent() {
        let mut table = ClassTable::default();
        let set: HashSet<String> = ["code", "keyword", "word"]
            .into_iter()
            .map(String::from)
            .collect();
        let id_from_set = table.intern_raw_from_set(
            Cow::Borrowed("KeywordSegment"),
            Cow::Borrowed("keyword"),
            Cow::Borrowed("keyword"),
            &[],
            &set,
        );
        let slice_fwd = vec![
            "code".to_string(),
            "keyword".to_string(),
            "word".to_string(),
        ];
        let slice_rev = vec![
            "word".to_string(),
            "keyword".to_string(),
            "code".to_string(),
        ];
        let id_from_fwd = table.intern_raw(
            Cow::Borrowed("KeywordSegment"),
            Cow::Borrowed("keyword"),
            Cow::Borrowed("keyword"),
            &[],
            &slice_fwd,
            None,
        );
        let id_from_rev = table.intern_raw(
            Cow::Borrowed("KeywordSegment"),
            Cow::Borrowed("keyword"),
            Cow::Borrowed("keyword"),
            &[],
            &slice_rev,
            None,
        );
        let id_from_set_again = table.intern_raw_from_set(
            Cow::Borrowed("KeywordSegment"),
            Cow::Borrowed("keyword"),
            Cow::Borrowed("keyword"),
            &[],
            &set,
        );
        assert_eq!(id_from_set, id_from_fwd);
        assert_eq!(id_from_set, id_from_rev);
        assert_eq!(id_from_set, id_from_set_again);
        assert_eq!(table.entries.len(), 1);
    }

    #[test]
    fn dialect_leaf_class_types_regressions() {
        use sqlfluffrs_dialects::Dialect;
        use sqlfluffrs_lexer::{LexInput, Lexer};
        use std::str::FromStr;

        let parse_arena = |dialect_name: &str, sql: &str| {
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
            let mut parser = crate::parser::Parser::new(&code_vec, dialect, HashMap::new());
            let mr = parser.call_rule_as_root().unwrap();
            Arena::from_match_result(&mr, &code_vec, &tokens[..first_code], &tokens[last_code..])
        };

        // Snowflake quoted compression value ('GZIP') retains its class hierarchy.
        let sf = parse_arena(
            "snowflake",
            "alter file format if exists my_avro_format set type = AVRO compression = 'GZIP'",
        );
        let gzip = sf
            .raw_segments(sf.root())
            .into_iter()
            .find(|&id| sf.leaf_raw(id).eq_ignore_ascii_case("'GZIP'"))
            .expect("expected 'GZIP' leaf");
        assert!(sf.is_type(gzip, "compression_type"));
        assert!(sf.is_type(gzip, "raw"));

        // Doris closing bracket retains `symbol` in class_types.
        let doris = parse_arena("doris", "SELECT (1)\n");
        let close_paren = doris
            .raw_segments(doris.root())
            .into_iter()
            .find(|&id| doris.leaf_raw(id) == ")")
            .expect("expected ')' leaf");
        assert!(doris.is_type(close_paren, "symbol"));
    }

    #[test]
    fn raw_trimmed_and_noqa_leaves_and_full_metadata() {
        let tf = Arc::new(TemplatedFile::from(
            "SELECT 1 -- noqa: CP01\n/* noqa: disable=all */\n-- plain comment\n".to_string(),
        ));
        let pm = |s0, s1, ln, lp| {
            Some(PositionMarker::new(
                Slice {
                    start: s0,
                    stop: s1,
                },
                Slice {
                    start: s0,
                    stop: s1,
                },
                &tf,
                Some(ln),
                Some(lp),
            ))
        };
        let tree = Node::Segment {
            segment_class: "FileSegment".into(),
            segment_type: Some("file".into()),
            pos_marker: pm(0, 64, 1, 1),
            class_types: vec!["file".to_string()],
            children: vec![
                Node::new_raw_with_class_types(
                    "CommentSegment".to_string(),
                    "inline_comment".to_string(),
                    "comment".to_string(),
                    "-- noqa: CP01".to_string(),
                    pm(9, 22, 1, 10),
                    vec!["inline_comment".to_string()],
                    &["comment".to_string()],
                    RawSegmentKwargs {
                        trim_start: Some(Arc::new(vec!["--".to_string(), "#".to_string()])),
                        ..Default::default()
                    },
                ),
                Node::new_raw_with_class_types(
                    "CommentSegment".to_string(),
                    "block_comment".to_string(),
                    "comment".to_string(),
                    "/* noqa: disable=all */".to_string(),
                    pm(23, 46, 2, 1),
                    vec!["block_comment".to_string()],
                    &["comment".to_string()],
                    RawSegmentKwargs::default(),
                ),
                Node::new_raw_with_class_types(
                    "CommentSegment".to_string(),
                    "inline_comment".to_string(),
                    "comment".to_string(),
                    "-- plain comment".to_string(),
                    pm(47, 63, 3, 1),
                    vec!["inline_comment".to_string()],
                    &["comment".to_string()],
                    RawSegmentKwargs {
                        trim_start: Some(Arc::new(vec!["--".to_string()])),
                        ..Default::default()
                    },
                ),
                // Both trim_start and trim_chars set: trim_chars resets to raw.
                Node::new_raw_with_class_types(
                    "RawSegment".to_string(),
                    "quoted_literal".to_string(),
                    "literal".to_string(),
                    "--'hello'--".to_string(),
                    pm(0, 11, 1, 1),
                    vec!["quoted_literal".to_string()],
                    &["literal".to_string()],
                    RawSegmentKwargs {
                        trim_start: Some(Arc::new(vec!["--".to_string()])),
                        trim_chars: Some(Arc::new(vec!["-".to_string(), "'".to_string()])),
                        ..Default::default()
                    },
                ),
                Node::Meta {
                    meta_type: MetaType::Template {
                        source_str: "-- noqa: LT05".to_string(),
                        block_type: "skipped_source".to_string(),
                    },
                    pos_marker: pm(9, 22, 1, 10),
                    block_uuid: None,
                },
                Node::Meta {
                    meta_type: MetaType::Template {
                        source_str: "{% if x %}".to_string(),
                        block_type: "block_start".to_string(),
                    },
                    pos_marker: pm(0, 10, 1, 1),
                    block_uuid: None,
                },
            ],
        };
        let arena = Arena::from_node(&tree);
        assert!(arena.has_full_metadata());
        let cloned = arena.clone();
        assert!(cloned.has_full_metadata());
        let derived = Arena::with_capacity_from(&arena, 1);
        assert!(derived.has_full_metadata());

        let kids = arena.children(arena.root());
        assert_eq!(arena.raw_trimmed(kids[0]), " noqa: CP01");
        assert_eq!(arena.raw_trimmed(kids[1]), "/* noqa: disable=all */");
        assert_eq!(arena.raw_trimmed(kids[3]), "hello");
        assert_eq!(arena.raw_trimmed(kids[4]), "");

        let comment_leaves = arena.noqa_comment_leaves();
        assert_eq!(comment_leaves.len(), 2);
        assert_eq!(comment_leaves[0].0, " noqa: CP01");
        assert_eq!(comment_leaves[0].1, "-- noqa: CP01");
        assert_eq!(comment_leaves[1].0, "/* noqa: disable=all */");

        let placeholder_leaves = arena.noqa_placeholder_leaves();
        assert_eq!(placeholder_leaves, vec![(9, 22, 9, 22, 1, 10)]);

        // Rebuilt arena from flat segments reports has_full_metadata() == false.
        let flat = Arena::from_flat_segments(
            &tf,
            &[0, 1],
            &[0, 1],
            &[1, 0],
            &[
                ("FileSegment".to_string(), "file".to_string(), vec![]),
                (
                    "KeywordSegment".to_string(),
                    "keyword".to_string(),
                    vec!["base".to_string(), "raw".to_string(), "keyword".to_string()],
                ),
            ],
            vec![Vec::new()],
            &["SELECT".to_string()],
            &[-1; 12],
        )
        .unwrap();
        assert!(!flat.has_full_metadata());
        assert!(!Arena::with_capacity_from(&flat, 1).has_full_metadata());
    }
}
