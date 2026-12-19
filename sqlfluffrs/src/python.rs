use pyo3::prelude::*;
use sqlfluffrs_lexer::{PyLexer, PySQLLexError};
use sqlfluffrs_parser::{
    PyFixPlan, PyHandle, PyLeafEditBatch, PyMatchResult, PyNode, PyParser, PyTree, RsParseError,
    MISSING_REF_PREFIX,
};
use sqlfluffrs_python::marker::PyPositionMarker;
use sqlfluffrs_python::templater::{
    fileslice::{PyRawFileSlice, PyTemplatedFileSlice},
    templatefile::PyTemplatedFile,
};
use sqlfluffrs_python::token::{PyCaseFold, PyToken};

/// A Python module implemented in Rust.
#[pymodule(name = "sqlfluffrs", module = "sqlfluffrs")]
fn sqlfluffrs(m: &Bound<'_, PyModule>) -> PyResult<()> {
    let env = env_logger::Env::default().filter_or("RUST_LOG", "warn");
    let _ = env_logger::Builder::from_env(env).try_init();
    m.add_class::<PyCaseFold>()?;
    m.add_class::<PyToken>()?;
    m.add_class::<PyTemplatedFile>()?;
    m.add_class::<PyTemplatedFileSlice>()?;
    m.add_class::<PyRawFileSlice>()?;
    m.add_class::<PySQLLexError>()?;
    m.add_class::<PyLexer>()?;
    m.add_class::<PyPositionMarker>()?;
    // Parser classes
    m.add_class::<PyNode>()?;
    m.add_class::<PyMatchResult>()?;
    m.add_class::<PyParser>()?;
    // Arena tree (Rust-backed segment façade)
    m.add_class::<PyTree>()?;
    m.add_class::<PyHandle>()?;
    m.add_class::<PyLeafEditBatch>()?;
    m.add_class::<PyFixPlan>()?;
    // Experimental Rust-native lint rule bindings (owned by sqlfluffrs_rules)
    sqlfluffrs_rules::python::register(m)?;
    // Add custom exception
    m.add("RsParseError", m.py().get_type::<RsParseError>())?;
    // Rust-driven orchestration entrypoints (discover → render → lex → parse).
    m.add_function(wrap_pyfunction!(
        crate::engine_entry::engine_parse_paths,
        m
    )?)?;
    m.add_function(wrap_pyfunction!(
        crate::engine_entry::engine_render_string,
        m
    )?)?;
    // Sentinel prefix for missing-ref errors, shared with rust_parser.py so
    // the two sides of the pyo3 boundary can't drift on the literal.
    m.add("MISSING_REF_PREFIX", MISSING_REF_PREFIX)?;
    // TemplatedFile conversion-cache internals (weakref eviction + test
    // introspection).
    m.add_function(wrap_pyfunction!(
        sqlfluffrs_python::templater::templatefile::evict_templated_file_cache_entry,
        m
    )?)?;
    m.add_function(wrap_pyfunction!(
        sqlfluffrs_python::templater::templatefile::templated_file_cache_len,
        m
    )?)?;
    Ok(())
}
