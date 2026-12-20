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

use super::arena::{Arena, LeafEditUndo, NodeId};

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

    /// Number of nodes in the arena.
    fn __len__(&self) -> usize {
        self.inner.len()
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
        let arena = Arc::make_mut(inner);
        let Some((new_raw, undo)) = arena.apply_leaf_text_edits_with_undo(&self.leaves, edits)
        else {
            return Ok(None);
        };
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
