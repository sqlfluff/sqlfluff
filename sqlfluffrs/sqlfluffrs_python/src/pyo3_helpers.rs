//! Small shared converters for building PyO3 containers from Rust collections.
//!
//! Centralised here so the string-list, string-set, and escape-pair
//! conversions used across `sqlfluffrs_python::token` and the
//! `sqlfluffrs_parser` PyO3 bindings stay in sync instead of being
//! copy-pasted at each call site.

use pyo3::ffi;
use pyo3::prelude::*;
use pyo3::types::{PyFrozenSet, PyList, PySlice, PyTuple};
use sqlfluffrs_types::regex::RegexModeGroup;

/// Build a `PyList` of Python strings from a slice of owned `String`s.
pub fn pylist_of_strs<'py>(py: Python<'py>, items: &[String]) -> PyResult<Bound<'py, PyList>> {
    PyList::new(py, items.iter().map(String::as_str))
}

/// Build a `PyList` of Python strings from any iterator of borrowed `&str`s.
pub fn pylist_of_strs_iter<'py, 'a>(
    py: Python<'py>,
    items: impl IntoIterator<Item = &'a str>,
) -> PyResult<Bound<'py, PyList>> {
    PyList::new(py, items)
}

/// Build a `PyFrozenSet` of Python strings from any iterator of borrowed `&str`s.
pub fn pyfrozenset_of_strs<'py, 'a>(
    py: Python<'py>,
    items: impl IntoIterator<Item = &'a str>,
) -> PyResult<Bound<'py, PyFrozenSet>> {
    PyFrozenSet::new(py, items)
}

/// Build a `PyTuple` of Python strings from a slice of owned `String`s.
pub fn pytuple_of_strs<'py>(py: Python<'py>, items: &[String]) -> PyResult<Bound<'py, PyTuple>> {
    PyTuple::new(py, items.iter().map(String::as_str))
}

/// Build a `PyList` of `(str, str)` tuples from a slice of string pairs.
pub fn pylist_of_str_pairs<'py>(
    py: Python<'py>,
    pairs: &[(String, String)],
) -> PyResult<Bound<'py, PyList>> {
    PyList::new(
        py,
        pairs
            .iter()
            .map(|(a, b)| PyTuple::new(py, [a.as_str(), b.as_str()]))
            .collect::<PyResult<Vec<_>>>()?,
    )
}

/// Build a 2-arg Python `slice(start, stop)` (with `step = None`) using `abi3`-safe FFI.
///
/// Uses `ffi::PySlice_New` directly instead of `PySlice::call1` because this runs twice
/// per token and multi-child `PositionMarker`, avoiding intermediate tuple allocation
/// and Python `tp_call` dispatch.
#[inline]
pub fn make_py_slice<'py>(
    py: Python<'py>,
    start: usize,
    stop: usize,
) -> PyResult<Bound<'py, PySlice>> {
    let py_start = start.into_pyobject(py)?;
    let py_stop = stop.into_pyobject(py)?;
    // SAFETY: `py` witnesses the GIL is held; `py_start` and `py_stop` are valid
    // borrowed `PyLong` pointers for the duration of the call; `null_mut()` sets
    // `step = None`; `PySlice_New` returns a new owned `PySlice` reference or
    // `NULL` with a Python exception set, which `from_owned_ptr_or_err` handles.
    let obj = unsafe {
        let ptr = ffi::PySlice_New(py_start.as_ptr(), py_stop.as_ptr(), std::ptr::null_mut());
        Bound::from_owned_ptr_or_err(py, ptr)?
    };
    obj.cast_into::<PySlice>().map_err(PyErr::from)
}

/// Convert a `(pattern, RegexModeGroup)` pair into a Python `(str, int | str)` tuple.
#[inline]
pub fn py_quoted_value<'py>(
    py: Python<'py>,
    pattern: &str,
    group: &RegexModeGroup,
) -> PyResult<Bound<'py, PyAny>> {
    let py_group: Py<PyAny> = match group {
        RegexModeGroup::Index(idx) => idx.into_pyobject(py)?.into(),
        RegexModeGroup::Name(name) => name.as_str().into_pyobject(py)?.into(),
    };
    Ok((pattern, py_group).into_pyobject(py)?.into_any())
}
