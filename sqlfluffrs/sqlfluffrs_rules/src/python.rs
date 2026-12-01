//! PyO3 bindings for the Rust-native rules.
//!
//! Each rule's binding sits next to its detection logic; the root crate just
//! calls [`register`]. Bindings are read-only over the arena and return compact
//! results the Python side anchors fixes from.

use std::collections::{HashMap, HashSet};
use std::sync::Arc;

use pyo3::prelude::*;
use pyo3::types::PyDict;
use sqlfluffrs_parser::PyTree;

/// Reusable Rust representation of Python's expanded layout configuration.
#[pyclass(name = "RsReflowConfig", module = "sqlfluffrs", frozen)]
pub struct PyReflowConfig {
    config: Arc<crate::reflow::ReflowConfig>,
}

#[pymethods]
impl PyReflowConfig {
    #[new]
    fn new(reflow_config: &Bound<'_, PyAny>) -> PyResult<Self> {
        let layout = reflow_config.call_method0("get_layout_config")?;
        let layout = layout.cast::<PyDict>()?;
        let mut types = HashMap::new();
        for (segment_type, values) in layout {
            let segment_type: String = segment_type.extract()?;
            let values = values.cast::<PyDict>()?;
            let mut converted = HashMap::new();
            for (key, value) in values {
                if !value.is_none() {
                    converted.insert(key.extract::<String>()?, value.str()?.to_string());
                }
            }
            types.insert(segment_type, converted);
        }
        Ok(Self {
            config: Arc::new(crate::reflow::ReflowConfig::from_layout(types)),
        })
    }
}

/// Experimental: detect CP01 (keyword capitalisation) violations natively.
///
/// Runs CP01's detection loop entirely in Rust over the arena read API and
/// returns `(leaf_index, fixed_raw, concrete_policy)` for each keyword/operator
/// node needing a fix — `leaf_index` is the position in the depth-first leaf
/// order, 1:1 with Python's `raw_segments`; `concrete_policy` is the policy
/// `consistent` resolved to, or the configured policy otherwise. One FFI
/// crossing for the whole result; the caller anchors via
/// `raw_segments[leaf_index]`. Read-only (no arena mutation).
#[pyfunction]
#[pyo3(signature = (tree, policy, ignore_words=vec![], ignore_templated=false))]
fn cp01_violations(
    tree: &PyTree,
    policy: &str,
    ignore_words: Vec<String>,
    ignore_templated: bool,
) -> Vec<(usize, String, String)> {
    let ignore: HashSet<String> = ignore_words.into_iter().collect();
    tree.with_arena(|arena| crate::cp01::cp01_violations(arena, policy, &ignore, ignore_templated))
}

/// Experimental: detect CP03 (function-name capitalisation) violations
/// natively. Same contract as [`cp01_violations`]; `policy` additionally
/// accepts `pascal`/`camel`/`snake` (CP03 reads `extended_capitalisation_policy`).
#[pyfunction]
#[pyo3(signature = (tree, policy, ignore_words=vec![], ignore_templated=false))]
fn cp03_violations(
    tree: &PyTree,
    policy: &str,
    ignore_words: Vec<String>,
    ignore_templated: bool,
) -> Vec<(usize, String, String)> {
    let ignore: HashSet<String> = ignore_words.into_iter().collect();
    tree.with_arena(|arena| crate::cp03::cp03_violations(arena, policy, &ignore, ignore_templated))
}

/// Experimental: detect CP04 (boolean/null literal capitalisation) violations
/// natively. Same contract as [`cp01_violations`].
#[pyfunction]
#[pyo3(signature = (tree, policy, ignore_words=vec![], ignore_templated=false))]
fn cp04_violations(
    tree: &PyTree,
    policy: &str,
    ignore_words: Vec<String>,
    ignore_templated: bool,
) -> Vec<(usize, String, String)> {
    let ignore: HashSet<String> = ignore_words.into_iter().collect();
    tree.with_arena(|arena| crate::cp04::cp04_violations(arena, policy, &ignore, ignore_templated))
}

/// Build the reflow sequence natively and describe each element as a dict,
/// so tests can compare it with Python's `ReflowSequence.from_root`.
///
/// `layout` maps each layout type to string values. Align keys must already be
/// expanded. `None` values must be dropped and other values stringified before
/// calling because Python's `ReflowConfig._config_dict` can contain `None`.
/// Segments are leaf indices into `raw_segments`; ancestors are stack indices.
#[pyfunction]
fn reflow_sequence<'py>(
    py: Python<'py>,
    tree: &PyTree,
    config: &PyReflowConfig,
) -> PyResult<Vec<Bound<'py, PyDict>>> {
    use crate::reflow::{build, PositionType, ReflowElement};

    tree.with_arena(|arena| {
        let seq = build(arena, config.config.as_ref());
        let leaf_idx: HashMap<_, _> = seq
            .depth_map
            .iter()
            .map(|(id, _)| *id)
            .enumerate()
            .map(|(i, id)| (id, i))
            .collect();
        seq.elements
            .iter()
            .map(|e| {
                let d = PyDict::new(py);
                match e {
                    ReflowElement::Block(b) => {
                        let c = &b.config;
                        let di = &b.depth_info;
                        let positions: Vec<_> = di
                            .positions
                            .iter()
                            .map(|p| {
                                let ty = match p.ty {
                                    PositionType::None => "",
                                    PositionType::Solo => "solo",
                                    PositionType::Start => "start",
                                    PositionType::End => "end",
                                };
                                (p.idx, p.len, ty)
                            })
                            .collect();
                        let class_types: Vec<_> =
                            di.stack_class_types.iter().map(|t| t.to_vec()).collect();
                        d.set_item("block", true)?;
                        d.set_item("segment", leaf_idx[&b.segment])?;
                        d.set_item("spacing_before", &c.spacing_before)?;
                        d.set_item("spacing_after", &c.spacing_after)?;
                        d.set_item("line_position", &c.line_position)?;
                        d.set_item("keyword_line_position", &c.keyword_line_position)?;
                        d.set_item(
                            "keyword_line_position_exclusions",
                            &c.keyword_line_position_exclusions,
                        )?;
                        d.set_item("stack_depth", di.stack.len())?;
                        d.set_item("stack_positions", positions)?;
                        d.set_item("stack_class_types", class_types)?;
                        d.set_item("stack_spacing_configs", &b.stack_spacing_configs)?;
                        d.set_item("line_position_configs", &b.line_position_configs)?;
                        d.set_item(
                            "keyword_line_position_configs",
                            &b.keyword_line_position_configs,
                        )?;
                        d.set_item(
                            "keyword_line_position_exclusions_configs",
                            &b.keyword_line_position_exclusions_configs,
                        )?;
                    }
                    ReflowElement::Point(p) => {
                        let segs: Vec<_> = p.segments.iter().map(|s| leaf_idx[s]).collect();
                        d.set_item("block", false)?;
                        d.set_item("segments", segs)?;
                        d.set_item("impulse", p.impulse)?;
                        d.set_item("trough", p.trough)?;
                        d.set_item("implicit_indents", &p.implicit_indents)?;
                    }
                }
                Ok(d)
            })
            .collect()
    })
}

/// Run LT01 over the arena, returning leaf-indexed fixes, or decline cases
/// that require Python's full reflow implementation.
#[pyfunction]
#[allow(clippy::type_complexity)]
fn reflow_respace(
    tree: &PyTree,
    config: &PyReflowConfig,
    indent_unit: String,
    tab_space_size: usize,
) -> Option<Vec<(usize, String, &'static str, usize, String)>> {
    tree.with_arena(|arena| {
        let seq = crate::reflow::build(arena, config.config.as_ref());
        let results = crate::reflow::respace(arena, &seq, &indent_unit, tab_space_size)?;
        if results.is_empty() {
            return Some(Vec::new());
        }
        let leaf: HashMap<_, _> = seq
            .depth_map
            .iter()
            .enumerate()
            .map(|(i, (id, _))| (*id, i))
            .collect();
        Some(
            results
                .into_iter()
                .map(|r| {
                    (
                        leaf[&r.anchor],
                        r.description,
                        r.kind.as_str(),
                        leaf[&r.fix_anchor],
                        r.edit,
                    )
                })
                .collect(),
        )
    })
}

/// Register this crate's rule bindings on the extension module.
pub fn register(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_class::<PyReflowConfig>()?;
    m.add_function(wrap_pyfunction!(reflow_sequence, m)?)?;
    m.add_function(wrap_pyfunction!(reflow_respace, m)?)?;
    m.add_function(wrap_pyfunction!(cp01_violations, m)?)?;
    m.add_function(wrap_pyfunction!(cp03_violations, m)?)?;
    m.add_function(wrap_pyfunction!(cp04_violations, m)?)?;
    Ok(())
}
