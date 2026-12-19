//! PyO3 bindings for the arena tree.
//!
//! Exposes two Python classes:
//!
//! * `RsTree` — owns the arena (`Arc<Mutex<Arena>>`) for the lifetime of a
//!   parse; built via `RsMatchResult.apply_as_tree` and attached to the root
//!   segment as `_rs_tree`.
//! * `RsHandle` — a lightweight cursor `(arena, NodeId)` (a shared `Arc` plus an
//!   index, no subtree clone) that the Python `RsSegment` façade wraps.  Every
//!   accessor runs Rust-side; only thin handles and scalars cross FFI.
//!
//! The arena is shared behind `Arc<Mutex<…>>` so both classes are `Send` (the
//! linter moves the parse tree across worker threads).  Access is GIL-bound and
//! single-threaded in practice, so the mutex is uncontended; no lock is ever
//! held across a call back into Python.

use std::sync::{Arc, Mutex};

use pyo3::prelude::*;
use pyo3::types::{PyList, PyTuple};

use sqlfluffrs_python::marker::PyPositionMarker;
use sqlfluffrs_python::pyo3_helpers::{
    pylist_of_str_pairs, pylist_of_strs, pylist_of_strs_iter, pytuple_of_strs,
};

use super::arena::{Arena, LeafEditUndo, NodeId};

/// The arena is shared behind `Arc<Mutex<…>>` rather than `Rc<RefCell<…>>` so
/// that `RsTree`/`RsHandle` are `Send` — the linter moves the parse tree (which
/// carries the tree on its root) across worker threads, and an `unsendable`
/// pyclass would panic when dropped off its origin thread.  All access is
/// GIL-bound and single-threaded in practice, so the mutex is uncontended; no
/// lock is ever held across a call back into Python.
type ArenaRef = Arc<Mutex<Arena>>;

/// Owner of an arena tree.  Dropping the last `RsTree`/`RsHandle` frees it.
#[derive(Clone)]
#[pyclass(name = "RsTree", module = "sqlfluffrs", skip_from_py_object)]
pub struct PyTree {
    inner: ArenaRef,
}

impl PyTree {
    pub(crate) fn new(arena: Arena) -> Self {
        PyTree {
            inner: Arc::new(Mutex::new(arena)),
        }
    }

    fn handle(&self, node: NodeId) -> PyHandle {
        PyHandle {
            inner: self.inner.clone(),
            node,
        }
    }

    /// Run a closure with read access to the underlying arena.
    ///
    /// This is the bridge for out-of-crate consumers (e.g. the rules crate's
    /// PyO3 bindings): it locks the arena once and hands a `&Arena` to `f`,
    /// keeping the `Arc<Mutex<…>>` encapsulated here.
    pub fn with_arena<R>(&self, f: impl FnOnce(&Arena) -> R) -> R {
        let guard = self.inner.lock().unwrap();
        f(&guard)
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

    /// The root node handle.
    #[getter]
    fn root(&self) -> PyHandle {
        let root = self.inner.lock().unwrap().root();
        self.handle(root)
    }

    /// Number of nodes in the arena.
    fn __len__(&self) -> usize {
        self.inner.lock().unwrap().len()
    }

    /// Resolve a handle from a node uuid (used by fix anchoring in later
    /// milestones; available now for parity tests).
    fn node_by_uuid(&self, uuid: u128) -> Option<PyHandle> {
        let id = self.inner.lock().unwrap().node_by_uuid(uuid);
        id.map(|n| self.handle(n))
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
        let guard = self.inner.lock().unwrap();
        let init = guard.start_leaf_edit_batch(edits)?;
        Some((
            PyLeafEditBatch {
                inner: Some(Arc::new(Mutex::new(init.arena))),
                leaves: init.leaves,
                last_undo: init.undo,
            },
            init.raw,
        ))
    }

    fn __repr__(&self) -> String {
        format!("RsTree(nodes={})", self.inner.lock().unwrap().len())
    }
}

/// Mutable transaction over a single cloned arena for chaining
/// consecutive same-length leaf text edits (e.g. `CP01` -> `CP03` -> `CP04` ->
/// `CP05`) with rollback (including cached-ancestor invalidation) and cached
/// leaf indices.
#[pyclass(name = "RsLeafEditBatch", module = "sqlfluffrs")]
pub struct PyLeafEditBatch {
    inner: Option<ArenaRef>,
    leaves: Vec<NodeId>,
    last_undo: LeafEditUndo,
}

#[pymethods]
impl PyLeafEditBatch {
    /// Live read-only `RsTree` view of this batch's arena; reflects subsequent
    /// [`Self::apply`] and [`Self::rollback`] calls until [`Self::finish`].
    #[getter]
    fn tree(&self) -> PyResult<PyTree> {
        let inner = self.inner.as_ref().ok_or_else(|| {
            pyo3::exceptions::PyRuntimeError::new_err("RsLeafEditBatch has already been finished")
        })?;
        Ok(PyTree {
            inner: inner.clone(),
        })
    }

    /// Validate and apply same-length leaf edits in place using the cached leaf
    /// index. Saves an undo log so [`Self::rollback`] can revert the step.
    fn apply(&mut self, edits: Vec<(usize, String)>) -> PyResult<Option<String>> {
        let inner = self.inner.as_ref().ok_or_else(|| {
            pyo3::exceptions::PyRuntimeError::new_err("RsLeafEditBatch has already been finished")
        })?;
        let mut guard = inner.lock().unwrap();
        let Some((new_raw, undo)) = guard.apply_leaf_text_edits_with_undo(&self.leaves, edits)
        else {
            return Ok(None);
        };
        self.last_undo = undo;
        Ok(Some(new_raw))
    }

    /// Revert the most recent [`Self::apply`] (or initial batch creation) and
    /// invalidate affected cached ancestors.
    fn rollback(&mut self) -> PyResult<()> {
        let inner = self.inner.as_ref().ok_or_else(|| {
            pyo3::exceptions::PyRuntimeError::new_err("RsLeafEditBatch has already been finished")
        })?;
        let undo = std::mem::take(&mut self.last_undo);
        if !undo.is_empty() {
            inner.lock().unwrap().rollback_leaf_text_edits(undo);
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

/// A cursor into an arena tree.
#[pyclass(name = "RsHandle", module = "sqlfluffrs", skip_from_py_object)]
#[derive(Clone)]
pub struct PyHandle {
    inner: ArenaRef,
    node: NodeId,
}

impl PyHandle {
    fn wrap(&self, node: NodeId) -> PyHandle {
        PyHandle {
            inner: self.inner.clone(),
            node,
        }
    }

    fn wrap_many(&self, ids: Vec<NodeId>) -> Vec<PyHandle> {
        ids.into_iter().map(|n| self.wrap(n)).collect()
    }
}

#[pymethods]
impl PyHandle {
    // -- identity ------------------------------------------------------------

    #[getter]
    fn uuid(&self) -> u128 {
        self.inner.lock().unwrap().uuid(self.node)
    }

    fn __eq__(&self, other: &PyHandle) -> bool {
        // Same arena + same uuid.  (Handles into different arenas are never
        // equal even if uuids collided, which they don't in practice.)
        // Lock once: `Mutex` is not re-entrant, so comparing two handles into
        // the same arena must not take the lock twice.
        if !Arc::ptr_eq(&self.inner, &other.inner) {
            return false;
        }
        let arena = self.inner.lock().unwrap();
        arena.uuid(self.node) == arena.uuid(other.node)
    }

    fn __hash__(&self) -> u64 {
        // Lower 64 bits of the uuid; matches the façade's `__hash__`.
        self.inner.lock().unwrap().uuid(self.node) as u64
    }

    // -- payload -------------------------------------------------------------

    #[getter]
    fn raw(&self) -> String {
        self.inner.lock().unwrap().raw(self.node)
    }

    #[getter]
    fn raw_upper(&self) -> String {
        self.inner.lock().unwrap().raw_upper(self.node)
    }

    #[getter]
    #[pyo3(name = "type")]
    fn get_type(&self) -> String {
        self.inner.lock().unwrap().get_type(self.node).to_string()
    }

    /// Class-level type (Python `.type`); `type` above is `get_type()`.
    fn class_type(&self) -> String {
        self.inner.lock().unwrap().class_type(self.node).to_string()
    }

    fn is_type(&self, seg_type: Vec<String>) -> bool {
        let a = self.inner.lock().unwrap();
        seg_type.iter().any(|t| a.is_type(self.node, t))
    }

    fn class_types<'py>(&self, py: Python<'py>) -> PyResult<Bound<'py, PyList>> {
        // Clone the cached `Arc` under the lock, then drop the guard before
        // building the Python list.
        let arc = self.inner.lock().unwrap().class_types(self.node);
        pylist_of_strs(py, &arc)
    }

    fn instance_types<'py>(&self, py: Python<'py>) -> PyResult<Bound<'py, PyList>> {
        // Clone the `Arc` under the lock (a refcount bump), then drop the
        // guard before building the Python list — the arena lock is never
        // held across a Python allocation.
        let arc = self.inner.lock().unwrap().instance_types_arc(self.node);
        pylist_of_strs(py, &arc)
    }

    /// `is_implicit` flag for Indent/Dedent metas (`None` for non-metas).
    fn is_implicit(&self) -> Option<bool> {
        self.inner.lock().unwrap().is_implicit(self.node)
    }

    fn trim_chars<'py>(&self, py: Python<'py>) -> PyResult<Option<Bound<'py, PyTuple>>> {
        // Clone the `Arc` under the lock, then drop the guard before
        // building the Python tuple.
        let arc = self.inner.lock().unwrap().trim_chars_arc(self.node);
        arc.map(|v| pytuple_of_strs(py, &v)).transpose()
    }

    fn trim_start<'py>(&self, py: Python<'py>) -> PyResult<Option<Bound<'py, PyTuple>>> {
        // As `trim_chars`: build the tuple after dropping the guard.
        let arc = self.inner.lock().unwrap().trim_start_arc(self.node);
        arc.map(|v| pytuple_of_strs(py, &v)).transpose()
    }

    fn casefold(&self) -> Option<&'static str> {
        self.inner.lock().unwrap().casefold(self.node)
    }

    fn block_type(&self) -> Option<String> {
        self.inner.lock().unwrap().block_type(self.node)
    }

    /// Template block uuid as an int (Python `UUID.int`).
    fn block_uuid(&self) -> Option<u128> {
        self.inner.lock().unwrap().block_uuid(self.node)
    }

    fn quoted_value(&self) -> Option<(String, String)> {
        self.inner.lock().unwrap().quoted_value(self.node)
    }

    fn escape_replacements<'py>(&self, py: Python<'py>) -> PyResult<Option<Bound<'py, PyList>>> {
        // Clone the `Arc` under the lock, then drop the guard before
        // building the Python list.
        let arc = self
            .inner
            .lock()
            .unwrap()
            .escape_replacements_arc(self.node);
        arc.map(|pairs| pylist_of_str_pairs(py, &pairs)).transpose()
    }

    #[getter]
    fn segment_class(&self) -> Option<String> {
        self.inner
            .lock()
            .unwrap()
            .segment_class(self.node)
            .map(str::to_owned)
    }

    fn descendant_type_set<'py>(&self, py: Python<'py>) -> PyResult<Bound<'py, PyList>> {
        let set = self.inner.lock().unwrap().descendant_type_set(self.node);
        pylist_of_strs_iter(py, set.iter().map(String::as_str))
    }

    #[getter]
    fn is_code(&self) -> bool {
        self.inner.lock().unwrap().is_code(self.node)
    }

    #[getter]
    fn is_whitespace(&self) -> bool {
        self.inner.lock().unwrap().is_whitespace(self.node)
    }

    #[getter]
    fn is_comment(&self) -> bool {
        self.inner.lock().unwrap().is_comment(self.node)
    }

    #[getter]
    fn is_meta(&self) -> bool {
        self.inner.lock().unwrap().is_meta(self.node)
    }

    fn is_raw(&self) -> bool {
        self.inner.lock().unwrap().is_raw(self.node)
    }

    #[getter]
    fn is_templated(&self) -> bool {
        self.inner.lock().unwrap().is_templated(self.node)
    }

    #[getter]
    fn pos_marker(&self) -> Option<PyPositionMarker> {
        self.inner
            .lock()
            .unwrap()
            .pos_marker(self.node)
            .map(PyPositionMarker)
    }

    // -- navigation ----------------------------------------------------------

    #[getter]
    #[pyo3(name = "children")]
    fn py_children(&self) -> Vec<PyHandle> {
        let ids = self.inner.lock().unwrap().children(self.node).to_vec();
        self.wrap_many(ids)
    }

    #[getter]
    #[pyo3(name = "parent")]
    fn py_parent(&self) -> Option<PyHandle> {
        let p = self.inner.lock().unwrap().parent(self.node);
        p.map(|n| self.wrap(n))
    }

    /// `(parent_handle, idx)` — mirrors `BaseSegment.get_parent`.
    fn get_parent(&self) -> Option<(PyHandle, usize)> {
        let gp = self.inner.lock().unwrap().get_parent(self.node);
        gp.map(|(n, idx)| (self.wrap(n), idx))
    }

    fn get_child(&self, seg_type: Vec<String>) -> Option<PyHandle> {
        let c = self.inner.lock().unwrap().get_child(self.node, &seg_type);
        c.map(|n| self.wrap(n))
    }

    fn get_children(&self, seg_type: Vec<String>) -> Vec<PyHandle> {
        let ids = self
            .inner
            .lock()
            .unwrap()
            .get_children(self.node, &seg_type);
        self.wrap_many(ids)
    }

    fn raw_segments(&self) -> Vec<PyHandle> {
        let ids = self.inner.lock().unwrap().raw_segments(self.node);
        self.wrap_many(ids)
    }

    #[pyo3(signature = (seg_type, recurse_into=true, no_recursive_seg_type=vec![], allow_self=true))]
    fn recursive_crawl(
        &self,
        seg_type: Vec<String>,
        recurse_into: bool,
        no_recursive_seg_type: Vec<String>,
        allow_self: bool,
    ) -> Vec<PyHandle> {
        let ids = self.inner.lock().unwrap().recursive_crawl(
            self.node,
            &seg_type,
            recurse_into,
            &no_recursive_seg_type,
            allow_self,
        );
        self.wrap_many(ids)
    }

    fn recursive_crawl_all(&self) -> Vec<PyHandle> {
        let ids = self.inner.lock().unwrap().recursive_crawl_all(self.node);
        self.wrap_many(ids)
    }

    /// Path from this node (an ancestor) down to `other`, as a list of
    /// `(parent_handle, idx, len, code_idxs)` tuples for building `PathStep`s.
    fn path_to(&self, other: &PyHandle) -> Vec<(PyHandle, usize, usize, Vec<usize>)> {
        // Handles into a different arena share no path (mirrors the Python façade
        // returning an empty path). Guard before indexing *this* arena with the
        // other handle's NodeId, which could otherwise alias or panic.
        if !Arc::ptr_eq(&self.inner, &other.inner) {
            return Vec::new();
        }
        let steps = self.inner.lock().unwrap().path_to(self.node, other.node);
        steps
            .into_iter()
            .map(|s| (self.wrap(s.node), s.idx, s.len, s.code_idxs))
            .collect()
    }

    fn __repr__(&self) -> String {
        let a = self.inner.lock().unwrap();
        format!(
            "RsHandle(type={:?}, raw={:?})",
            a.get_type(self.node),
            a.raw(self.node)
        )
    }
}
