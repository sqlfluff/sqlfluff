//! PyO3 bindings for the lock-free arena tree.
//!
//! Exposes two Python classes:
//!
//! * `RsTree` — owns an immutable-after-build `Arc<Arena>` (`Send + Sync`, no
//!   `Mutex`); built via `RsMatchResult.apply_as_tree` or `RsTree.from_segments`
//!   and attached to the root segment as `_rs_tree`.
//! * `RsLeafEditBatch` — a short-lived mutable transaction over a cloned arena
//!   for chaining consecutive same-length leaf text edits (`CP01`–`CP05`) with
//!   O(K) rollback and zero-clone finalization into an immutable `RsTree`.

use std::sync::Arc;

use pyo3::prelude::*;
use pyo3::types::PyDict;

use super::arena::{Arena, LeafEditUndo, NodeId};
use super::arena_to_python::materialize_arena_to_python;

type LeafAnchorTuple = (usize, usize, usize, usize, usize, usize, String);
type NoqaCommentLeafTuple = (String, String, usize, usize, usize, usize, usize, usize);
type NoqaPlaceholderLeafTuple = (usize, usize, usize, usize, usize, usize);
type TemplatedPatchTuple = (Option<(usize, usize)>, usize, usize, String, &'static str);

type LeafDebugTuple = (
    String,
    String,
    String,
    Vec<String>,
    bool,
    bool,
    bool,
    Option<(usize, usize, usize, usize, usize, usize)>,
);

/// Owner of an immutable, lock-free arena parse tree (`Arc<Arena>`).
#[derive(Clone)]
#[pyclass(name = "RsTree", module = "sqlfluffrs", skip_from_py_object)]
pub struct PyTree {
    inner: Arc<Arena>,
}

impl PyTree {
    pub(crate) fn new(arena: Arena) -> Self {
        PyTree {
            inner: Arc::new(arena),
        }
    }

    /// Borrow the underlying immutable arena without locking.
    #[inline]
    pub fn arena(&self) -> &Arena {
        &self.inner
    }

    /// Run a closure with lock-free read access to the underlying arena.
    #[inline]
    pub fn with_arena<R>(&self, f: impl FnOnce(&Arena) -> R) -> R {
        f(&self.inner)
    }
}

#[pymethods]
impl PyTree {
    /// Build an arena directly from a Python segment tree flattened in
    /// pre-order by `rust_parser.rebuild_rs_tree`.
    ///
    /// Used to give Rust-native rules an up-to-date arena after a fix has
    /// replaced the tree built by the parser. `RawSegmentKwargs` and
    /// `Meta::block_uuid` are defaulted since current Rust rules do not read
    /// them. Returns `None` if the flattened representation is malformed.
    #[staticmethod]
    #[allow(clippy::too_many_arguments)]
    fn from_segments(
        templated_file: sqlfluffrs_python::templater::templatefile::PySqlFluffTemplatedFile,
        kinds: Vec<u8>,
        class_or_flag: Vec<u32>,
        count_or_instance_idx: Vec<u32>,
        classes: Vec<(String, String, Vec<String>)>,
        instance_types: Vec<Vec<String>>,
        texts: Vec<String>,
        positions: Vec<i64>,
    ) -> Option<PyTree> {
        let templated_file: Arc<sqlfluffrs_types::TemplatedFile> = templated_file.into();
        Arena::from_flat_segments(
            &templated_file,
            &kinds,
            &class_or_flag,
            &count_or_instance_idx,
            &classes,
            instance_types,
            &texts,
            &positions,
        )
        .map(PyTree::new)
    }

    /// Joined raw text of the root segment.
    #[getter]
    fn raw(&self) -> String {
        self.inner.raw(self.inner.root())
    }

    /// True if any node in the arena is an unparsable segment.
    #[getter]
    fn has_unparsable(&self) -> bool {
        let root = self.inner.root();
        self.inner.is_type(root, "unparsable") || self.inner.has_descendant_type(root, "unparsable")
    }

    /// True if any node in the arena is a comment segment.
    #[getter]
    fn has_comments(&self) -> bool {
        self.inner.has_comments()
    }

    /// True if any comment leaf contains an ASCII case-insensitive `"noqa"`
    /// substring. O(1) when `!self.has_comments`.
    #[getter]
    fn has_noqa_comment(&self) -> bool {
        self.inner.has_noqa_comment()
    }

    /// True if `RawSegmentKwargs` and `Meta::block_uuid` were preserved on
    /// construction (so `to_python_segments` and `noqa_comment_leaves` are
    /// lossless).
    #[getter]
    fn has_full_metadata(&self) -> bool {
        self.inner.has_full_metadata()
    }

    /// Return `(raw_trimmed, raw, s_start, s_stop, t_start, t_stop, ln, lp)`
    /// for every `inline_comment` / `block_comment` leaf containing `"noqa"`.
    fn noqa_comment_leaves(&self) -> Vec<NoqaCommentLeafTuple> {
        self.inner.noqa_comment_leaves()
    }

    /// Return `(s_start, s_stop, t_start, t_stop, ln, lp)` for every
    /// `placeholder` meta leaf with `block_type in ("literal", "skipped_source")`.
    fn noqa_placeholder_leaves(&self) -> Vec<NoqaPlaceholderLeafTuple> {
        self.inner.noqa_placeholder_leaves()
    }

    /// `(total_segments, raw_segments)` counts matching `BaseSegment.count_segments`.
    #[getter]
    fn segment_counts(&self) -> (usize, usize) {
        self.inner.segment_counts()
    }

    /// Materialize a full Python `BaseSegment` tree directly from this arena
    /// in a single bottom-up pass (Model A on-demand interop).
    #[allow(clippy::too_many_arguments)]
    #[pyo3(signature = (
        py_template,
        pos_marker_cls,
        obj_new,
        class_cache,
        resolve_class,
        indent_cls,
        implicit_indent_cls,
        dedent_cls,
        end_of_file_cls,
        template_seg_cls,
        template_loop_cls,
        unparsable_cls,
        uuid_cls,
        str_upper,
        str_lower,
        fname=None,
    ))]
    fn to_python_segments<'py>(
        &self,
        py: Python<'py>,
        py_template: Option<&Bound<'py, PyAny>>,
        pos_marker_cls: &Bound<'py, PyAny>,
        obj_new: &Bound<'py, PyAny>,
        class_cache: &Bound<'py, PyDict>,
        resolve_class: &Bound<'py, PyAny>,
        indent_cls: &Bound<'py, PyAny>,
        implicit_indent_cls: &Bound<'py, PyAny>,
        dedent_cls: &Bound<'py, PyAny>,
        end_of_file_cls: &Bound<'py, PyAny>,
        template_seg_cls: &Bound<'py, PyAny>,
        template_loop_cls: &Bound<'py, PyAny>,
        unparsable_cls: &Bound<'py, PyAny>,
        uuid_cls: &Bound<'py, PyAny>,
        str_upper: &Bound<'py, PyAny>,
        str_lower: &Bound<'py, PyAny>,
        fname: Option<&str>,
    ) -> PyResult<Bound<'py, PyAny>> {
        materialize_arena_to_python(
            py,
            &self.inner,
            py_template,
            pos_marker_cls,
            obj_new,
            class_cache,
            resolve_class,
            indent_cls,
            implicit_indent_cls,
            dedent_cls,
            end_of_file_cls,
            template_seg_cls,
            template_loop_cls,
            unparsable_cls,
            uuid_cls,
            str_upper,
            str_lower,
            fname,
        )
    }

    /// Number of nodes in the arena.
    fn __len__(&self) -> usize {
        self.inner.len()
    }

    /// Return a lightweight tuple snapshot for every leaf in document order:
    /// `(raw, type, class_type, class_types, is_code, is_meta, is_templated, pos)`.
    ///
    /// Intended for Python-side parity tests without exposing per-node proxy
    /// handles.
    fn _debug_leaves(&self) -> Vec<LeafDebugTuple> {
        let arena = &self.inner;
        arena
            .raw_segments(arena.root())
            .into_iter()
            .map(|id| {
                let pos = arena.pos_marker_ref(id).map(|p| {
                    (
                        p.source_slice.start,
                        p.source_slice.stop,
                        p.templated_slice.start,
                        p.templated_slice.stop,
                        p.working_line_no,
                        p.working_line_pos,
                    )
                });
                (
                    arena.leaf_raw(id).to_owned(),
                    arena.get_type(id).to_owned(),
                    arena.class_type(id).to_owned(),
                    arena.class_types_slice(id).to_vec(),
                    arena.is_code(id),
                    arena.is_meta(id),
                    arena.is_templated(id),
                    pos,
                )
            })
            .collect()
    }

    /// Return `(source_start, source_stop, templated_start, templated_stop,
    /// working_line_no, working_line_pos, raw)` for each requested leaf index
    /// in document order (1:1 with `raw_segments`).
    ///
    /// Returns `None` if any index is out of bounds or lacks a `PositionMarker`.
    fn leaf_anchors_at(&self, indices: Vec<usize>) -> Option<Vec<LeafAnchorTuple>> {
        if indices.is_empty() {
            return Some(Vec::new());
        }
        let arena = &self.inner;
        let leaves = arena.raw_segments(arena.root());
        let mut out = Vec::with_capacity(indices.len());
        for leaf_idx in indices {
            let id = *leaves.get(leaf_idx)?;
            let pm = arena.pos_marker_ref(id)?;
            out.push((
                pm.source_slice.start,
                pm.source_slice.stop,
                pm.templated_slice.start,
                pm.templated_slice.stop,
                pm.working_line_no,
                pm.working_line_pos,
                arena.leaf_raw(id).to_owned(),
            ));
        }
        Some(out)
    }

    /// Return the raw string for each requested leaf index in document order.
    /// Returns `None` if any index is out of bounds.
    fn leaf_raws_at(&self, indices: Vec<usize>) -> Option<Vec<String>> {
        if indices.is_empty() {
            return Some(Vec::new());
        }
        let arena = &self.inner;
        let leaves = arena.raw_segments(arena.root());
        let mut out = Vec::with_capacity(indices.len());
        for leaf_idx in indices {
            let id = *leaves.get(leaf_idx)?;
            out.push(arena.leaf_raw(id).to_owned());
        }
        Some(out)
    }

    /// Generate templated-space source patches directly from this arena without
    /// materializing Python `BaseSegment`s.
    ///
    /// Returns `(source_start, source_stop, templated_start, templated_stop,
    /// fixed_raw, patch_category)` tuples mirroring
    /// `sqlfluff.core.linter.patch._iter_templated_patches`.
    fn iter_templated_patches(
        &self,
        templated_file: sqlfluffrs_python::templater::templatefile::PySqlFluffTemplatedFile,
    ) -> Vec<TemplatedPatchTuple> {
        let tf: Arc<sqlfluffrs_types::TemplatedFile> = templated_file.into();
        self.inner.iter_templated_patches(&tf)
    }

    /// Validate same-length, single-line leaf edits, then clone the arena once
    /// into a mutable [`PyLeafEditBatch`] transaction and apply them.
    ///
    /// Returns `(batch, new_raw)` or `None` (without cloning) if any edit is
    /// invalid. `RsTree` itself remains strictly immutable.
    fn start_leaf_edit_batch(
        &self,
        edits: Vec<(usize, String)>,
    ) -> Option<(PyLeafEditBatch, String)> {
        let init = self.inner.start_leaf_edit_batch(edits)?;
        Some((
            PyLeafEditBatch {
                inner: Some(Arc::new(init.arena)),
                leaves: init.leaves,
                last_undo: init.undo,
            },
            init.raw,
        ))
    }

    fn __repr__(&self) -> String {
        format!("RsTree(nodes={})", self.inner.len())
    }
}

/// Mutable transaction over a single cloned arena for chaining consecutive
/// same-length leaf text edits (e.g. `CP01` -> `CP03` -> `CP04` -> `CP05`)
/// with O(K) rollback and cached leaf indices.
///
/// Mutates in place via `Arc::make_mut` with zero cloning whenever no external
/// `RsTree` snapshot from `tree` is held across `apply` or `rollback`.
#[pyclass(name = "RsLeafEditBatch", module = "sqlfluffrs")]
pub struct PyLeafEditBatch {
    inner: Option<Arc<Arena>>,
    leaves: Vec<NodeId>,
    last_undo: LeafEditUndo,
}

#[pymethods]
impl PyLeafEditBatch {
    /// Immutable `RsTree` snapshot of this batch's current arena state.
    ///
    /// Drop the returned `RsTree` before calling [`Self::apply`] or
    /// [`Self::rollback`] to mutate in place without copy-on-write cloning.
    #[getter]
    fn tree(&self) -> PyResult<PyTree> {
        let inner = self.inner.as_ref().ok_or_else(|| {
            pyo3::exceptions::PyRuntimeError::new_err("RsLeafEditBatch has already been finished")
        })?;
        Ok(PyTree {
            inner: Arc::clone(inner),
        })
    }

    /// Validate and apply same-length leaf edits in place using the cached leaf
    /// index. Saves an undo log so [`Self::rollback`] can revert the step.
    fn apply(&mut self, edits: Vec<(usize, String)>) -> PyResult<Option<String>> {
        let inner = self.inner.as_mut().ok_or_else(|| {
            pyo3::exceptions::PyRuntimeError::new_err("RsLeafEditBatch has already been finished")
        })?;
        if !inner.validate_leaf_text_edits(&self.leaves, &edits) {
            return Ok(None);
        }
        let (new_raw, undo) =
            Arc::make_mut(inner).apply_leaf_text_edits_unchecked(&self.leaves, edits);
        self.last_undo = undo;
        Ok(Some(new_raw))
    }

    /// Revert the most recent [`Self::apply`] (or initial batch creation).
    fn rollback(&mut self) -> PyResult<()> {
        let inner = self.inner.as_mut().ok_or_else(|| {
            pyo3::exceptions::PyRuntimeError::new_err("RsLeafEditBatch has already been finished")
        })?;
        let undo = std::mem::take(&mut self.last_undo);
        if !undo.is_empty() {
            Arc::make_mut(inner).rollback_leaf_text_edits(undo);
        }
        Ok(())
    }

    /// Consume this transaction and return its finalized, immutable `RsTree`
    /// without cloning the arena a second time.
    fn finish(&mut self) -> PyResult<PyTree> {
        let inner = self.inner.take().ok_or_else(|| {
            pyo3::exceptions::PyRuntimeError::new_err("RsLeafEditBatch has already been finished")
        })?;
        self.leaves.clear();
        self.last_undo.clear();
        Ok(PyTree { inner })
    }
}
