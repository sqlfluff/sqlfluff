//! PyO3 bindings for the Rust-native rules.
//!
//! Each rule's binding sits next to its detection logic; the root crate just
//! calls [`register`]. Bindings are read-only over the arena and return compact
//! results the Python side anchors fixes from.

use std::collections::{HashMap, HashSet};
use std::sync::Arc;

use pyo3::prelude::*;
use pyo3::types::{PyDict, PyList};
use sqlfluffrs_parser::{NodeId, PyTree};

/// Reusable Rust representation of Python's reflow configuration.
#[pyclass(name = "RsReflowConfig", module = "sqlfluffrs", frozen)]
pub struct PyReflowConfig {
    config: Arc<crate::reflow::ReflowConfig>,
}

fn extract_str(value: &Bound<'_, PyAny>) -> PyResult<Option<String>> {
    if value.is_none() {
        return Ok(None);
    }
    let s = value.str()?.to_string();
    Ok((!s.is_empty()).then_some(s))
}

fn extract_exclusions(value: &Bound<'_, PyAny>) -> PyResult<Option<Vec<String>>> {
    if value.is_none() {
        return Ok(None);
    }
    if let Ok(list) = value.cast::<PyList>() {
        return list
            .iter()
            .map(|item| Ok(item.str()?.to_string()))
            .collect::<PyResult<Vec<_>>>()
            .map(Some);
    }
    let s = value.str()?.to_string();
    Ok((!s.is_empty()).then(|| {
        s.split(',')
            .map(|part| part.trim().to_string())
            .filter(|part| !part.is_empty())
            .collect()
    }))
}

#[pymethods]
impl PyReflowConfig {
    #[new]
    fn new(reflow_config: &Bound<'_, PyAny>) -> PyResult<Self> {
        let layout = reflow_config.getattr("_config_dict")?;
        let layout = layout.cast::<PyDict>()?;
        let mut types = HashMap::with_capacity(layout.len());
        for (segment_type, values) in layout {
            let segment_type: String = segment_type.extract()?;
            let values = values.cast::<PyDict>()?;
            let mut tc = crate::reflow::ReflowTypeConfig::default();
            for (key, value) in values {
                match key.extract::<&str>()? {
                    "spacing_before" => tc.spacing_before = extract_str(&value)?,
                    "spacing_after" => tc.spacing_after = extract_str(&value)?,
                    "spacing_within" => tc.spacing_within = extract_str(&value)?,
                    "line_position" => tc.line_position = extract_str(&value)?,
                    "keyword_line_position" => tc.keyword_line_position = extract_str(&value)?,
                    "keyword_line_position_exclusions" => {
                        tc.keyword_line_position_exclusions = extract_exclusions(&value)?;
                    }
                    _ => {}
                }
            }
            types.insert(segment_type, tc);
        }
        Ok(Self {
            config: Arc::new(crate::reflow::ReflowConfig {
                types,
                tab_space_size: reflow_config.getattr("tab_space_size")?.extract()?,
                indent_unit: reflow_config.getattr("indent_unit")?.extract()?,
                max_line_length: reflow_config.getattr("max_line_length")?.extract()?,
                implicit_indents: reflow_config.getattr("implicit_indents")?.extract()?,
                trailing_comments: reflow_config.getattr("trailing_comments")?.extract()?,
                list_wrapping: reflow_config.getattr("list_wrapping")?.extract()?,
                ignore_comment_lines: reflow_config.getattr("ignore_comment_lines")?.extract()?,
                skip_indentation_in: reflow_config.getattr("skip_indentation_in")?.extract()?,
                skip_implicit_indents_in: reflow_config
                    .getattr("skip_implicit_indents_in")?
                    .extract()?,
            }),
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

/// Experimental: detect CP02 (unquoted identifier capitalisation) violations
/// natively.
///
/// Same `(leaf_index, fixed_raw, concrete_policy)` contract as
/// [`cp01_violations`]; `policy` additionally accepts `pascal`/`camel`/`snake`
/// (CP02 reads `extended_capitalisation_policy`). Skips entirely templated
/// identifiers in Rust and returns `None` only if an applicable target
/// identifier is partly templated so the Python rule handles `_literal_spans` /
/// `SourceFix`.
#[pyfunction]
#[pyo3(signature = (tree, policy, unquoted_identifiers_policy="all", dialect="ansi", ignore_words=vec![]))]
fn cp02_violations(
    tree: &PyTree,
    policy: &str,
    unquoted_identifiers_policy: &str,
    dialect: &str,
    ignore_words: Vec<String>,
) -> Option<Vec<(usize, String, String)>> {
    let ignore: HashSet<String> = ignore_words.into_iter().collect();
    tree.with_arena(|arena| {
        crate::cp02::cp02_violations(arena, policy, unquoted_identifiers_policy, dialect, &ignore)
    })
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

/// Experimental: detect CP05 (datatype capitalisation) violations natively.
/// Same contract as [`cp01_violations`]; `policy` additionally accepts
/// `pascal`/`camel`/`snake` (CP05 reads `extended_capitalisation_policy`).
#[pyfunction]
#[pyo3(signature = (tree, policy, ignore_words=vec![], ignore_templated=false))]
fn cp05_violations(
    tree: &PyTree,
    policy: &str,
    ignore_words: Vec<String>,
    ignore_templated: bool,
) -> Vec<(usize, String, String)> {
    let ignore: HashSet<String> = ignore_words.into_iter().collect();
    tree.with_arena(|arena| crate::cp05::cp05_violations(arena, policy, &ignore, ignore_templated))
}

/// Experimental: detect CV02 (`convention.coalesce`) violations natively.
///
/// Runs CV02's detection loop entirely in Rust over the arena read API and
/// returns the leaf indices (1:1 with Python's `raw_segments`) of `IFNULL` and
/// `NVL` `function_name_identifier` segments in unqualified `function` calls,
/// or `None` if a matching identifier is not a raw leaf segment.
#[pyfunction]
fn cv02_violations(tree: &PyTree) -> Option<Vec<usize>> {
    tree.with_arena(crate::cv02::cv02_violations)
}

/// Build the reflow sequence natively and describe each element as a dict,
/// so tests can compare it with Python's `ReflowSequence.from_root`.
///
/// `config` is the reusable Rust representation of Python's expanded reflow
/// configuration. Segments are leaf indices into `raw_segments`; ancestors
/// are stack indices.
#[pyfunction]
fn reflow_sequence<'py>(
    py: Python<'py>,
    tree: &PyTree,
    config: &PyReflowConfig,
) -> PyResult<Vec<Bound<'py, PyDict>>> {
    use crate::reflow::{build, PositionType, ReflowElement};

    tree.with_arena(|arena| {
        let seq = build(arena, &config.config);
        let leaf_idx = seq.leaf_index_map();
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

#[allow(clippy::type_complexity)]
type PyReflowResult = (
    usize,
    String,
    Vec<(&'static str, usize, Vec<(&'static str, Py<PyAny>)>)>,
    bool,
);

/// Encode Rust rule violations into the shared leaf-indexed Python wire format:
/// `[(anchor_leaf_idx, description, [(kind, fix_anchor_leaf_idx, [(edit_kind, value)])], defer_to_fix)]`.
fn encode_violations_with_map(
    py: Python<'_>,
    leaf: &HashMap<NodeId, usize>,
    results: Vec<crate::result::RuleViolation>,
) -> PyResult<Vec<PyReflowResult>> {
    use crate::result::EditPiece;

    if results.is_empty() {
        return Ok(Vec::new());
    }
    results
        .into_iter()
        .map(|r| {
            let fixes = r
                .fixes
                .into_iter()
                .map(|f| {
                    let edits = f
                        .edits
                        .into_iter()
                        .map(|e| match e {
                            EditPiece::Existing(id) => {
                                Ok(("existing", leaf[&id].into_pyobject(py)?.into_any().unbind()))
                            }
                            EditPiece::EditTarget(raw) => {
                                Ok(("edit_target", raw.into_pyobject(py)?.into_any().unbind()))
                            }
                            EditPiece::NewWhitespace(raw) => {
                                Ok(("whitespace", raw.into_pyobject(py)?.into_any().unbind()))
                            }
                            EditPiece::NewNewline => Ok(("newline", py.None())),
                            EditPiece::NewLeaf {
                                raw,
                                segment_class,
                                segment_type,
                            } => Ok((
                                "new_leaf_spec",
                                (raw, segment_class, segment_type)
                                    .into_pyobject(py)?
                                    .into_any()
                                    .unbind(),
                            )),
                        })
                        .collect::<PyResult<Vec<_>>>()?;
                    Ok((f.kind.as_str(), leaf[&f.fix_anchor], edits))
                })
                .collect::<PyResult<Vec<_>>>()?;
            Ok((leaf[&r.anchor], r.description, fixes, r.defer_to_fix))
        })
        .collect()
}

fn encode_reflow_results(
    py: Python<'_>,
    seq: &crate::reflow::ReflowSequence,
    results: Vec<crate::result::RuleViolation>,
) -> PyResult<Vec<PyReflowResult>> {
    if results.is_empty() {
        return Ok(Vec::new());
    }
    let leaf = seq.leaf_index_map();
    encode_violations_with_map(py, &leaf, results)
}

/// Pre-parsed specification for one Rust-native lint rule.
///
/// Construct via static constructors (`RsRuleSpec.cp01(...)`, `RsRuleSpec.lt01(...)`,
/// etc.) and combine into a frozen `RsRuleBatch` cached per `(RulePack, config)`.
#[pyclass(name = "RsRuleSpec", module = "sqlfluffrs", frozen)]
pub struct PyRuleSpec {
    spec: crate::registry::RustRuleSpec,
    reflow_config: Option<Arc<crate::reflow::ReflowConfig>>,
}

#[pymethods]
impl PyRuleSpec {
    #[staticmethod]
    #[pyo3(signature = (policy, ignore_words=vec![], ignore_templated=false))]
    fn cp01(policy: String, ignore_words: Vec<String>, ignore_templated: bool) -> Self {
        Self {
            spec: crate::registry::RustRuleSpec::Cp01 {
                policy,
                ignore_words: ignore_words.into_iter().collect(),
                ignore_templated,
            },
            reflow_config: None,
        }
    }

    #[staticmethod]
    #[pyo3(signature = (policy, unquoted_identifiers_policy="all".to_string(), dialect="ansi".to_string(), ignore_words=vec![]))]
    fn cp02(
        policy: String,
        unquoted_identifiers_policy: String,
        dialect: String,
        ignore_words: Vec<String>,
    ) -> Self {
        Self {
            spec: crate::registry::RustRuleSpec::Cp02 {
                policy,
                unquoted_identifiers_policy,
                dialect,
                ignore_words: ignore_words.into_iter().collect(),
            },
            reflow_config: None,
        }
    }

    #[staticmethod]
    #[pyo3(signature = (policy, dialect="ansi".to_string(), ignore_words=vec![], ignore_templated=false))]
    fn cp03(
        policy: String,
        dialect: String,
        ignore_words: Vec<String>,
        ignore_templated: bool,
    ) -> Self {
        Self {
            spec: crate::registry::RustRuleSpec::Cp03 {
                policy,
                dialect,
                ignore_words: ignore_words.into_iter().collect(),
                ignore_templated,
            },
            reflow_config: None,
        }
    }

    #[staticmethod]
    #[pyo3(signature = (policy, ignore_words=vec![], ignore_templated=false))]
    fn cp04(policy: String, ignore_words: Vec<String>, ignore_templated: bool) -> Self {
        Self {
            spec: crate::registry::RustRuleSpec::Cp04 {
                policy,
                ignore_words: ignore_words.into_iter().collect(),
                ignore_templated,
            },
            reflow_config: None,
        }
    }

    #[staticmethod]
    #[pyo3(signature = (policy, dialect="ansi".to_string(), ignore_words=vec![], ignore_templated=false))]
    fn cp05(
        policy: String,
        dialect: String,
        ignore_words: Vec<String>,
        ignore_templated: bool,
    ) -> Self {
        Self {
            spec: crate::registry::RustRuleSpec::Cp05 {
                policy,
                dialect,
                ignore_words: ignore_words.into_iter().collect(),
                ignore_templated,
            },
            reflow_config: None,
        }
    }

    #[staticmethod]
    fn cv02() -> Self {
        Self {
            spec: crate::registry::RustRuleSpec::Cv02,
            reflow_config: None,
        }
    }

    #[staticmethod]
    #[pyo3(signature = (reflow_config=None))]
    fn lt01(reflow_config: Option<&PyReflowConfig>) -> Self {
        Self {
            spec: crate::registry::RustRuleSpec::Lt01,
            reflow_config: reflow_config.map(|c| Arc::clone(&c.config)),
        }
    }

    #[staticmethod]
    #[pyo3(signature = (reflow_config=None))]
    fn lt02(reflow_config: Option<&PyReflowConfig>) -> Self {
        Self {
            spec: crate::registry::RustRuleSpec::Lt02,
            reflow_config: reflow_config.map(|c| Arc::clone(&c.config)),
        }
    }

    #[staticmethod]
    #[pyo3(signature = (ignore_comment_lines=false, ignore_comment_clauses=false, ignore_url_comment_lines=false, reflow_config=None))]
    fn lt05(
        ignore_comment_lines: bool,
        ignore_comment_clauses: bool,
        ignore_url_comment_lines: bool,
        reflow_config: Option<&PyReflowConfig>,
    ) -> Self {
        Self {
            spec: crate::registry::RustRuleSpec::Lt05 {
                ignore_comment_lines,
                ignore_comment_clauses,
                ignore_url_comment_lines,
            },
            reflow_config: reflow_config.map(|c| Arc::clone(&c.config)),
        }
    }

    #[getter]
    fn code(&self) -> &'static str {
        self.spec.code()
    }

    #[getter]
    fn needs_reflow(&self) -> bool {
        self.spec.needs_reflow()
    }
}

/// Frozen, reusable batch of compiled Rust rule specs + optional reflow config.
///
/// Built once per `(RulePack, config)` and passed to `eval_rust_rule_batch`
/// so `ignore_words` `HashSet`s and `ReflowConfig` are never rebuilt per file.
#[pyclass(name = "RsRuleBatch", module = "sqlfluffrs", frozen)]
pub struct PyRuleBatch {
    rules: Vec<crate::registry::RustRuleSpec>,
    reflow_config: Option<Arc<crate::reflow::ReflowConfig>>,
}

#[pymethods]
impl PyRuleBatch {
    #[new]
    #[pyo3(signature = (specs, reflow_config=None))]
    fn new(
        specs: Vec<PyRef<'_, PyRuleSpec>>,
        reflow_config: Option<&PyReflowConfig>,
    ) -> PyResult<Self> {
        let resolved_reflow = if let Some(cfg) = reflow_config {
            Some(Arc::clone(&cfg.config))
        } else {
            let mut found: Option<Arc<crate::reflow::ReflowConfig>> = None;
            for spec in &specs {
                if let Some(cfg) = &spec.reflow_config {
                    if let Some(existing) = &found {
                        if !Arc::ptr_eq(existing, cfg) && existing != cfg {
                            return Err(pyo3::exceptions::PyValueError::new_err(
                                "All specs in an RsRuleBatch must share the same RsReflowConfig",
                            ));
                        }
                    } else {
                        found = Some(Arc::clone(cfg));
                    }
                }
            }
            found
        };
        let rules = specs.iter().map(|s| s.spec.clone()).collect();
        Ok(Self {
            rules,
            reflow_config: resolved_reflow,
        })
    }

    fn __len__(&self) -> usize {
        self.rules.len()
    }

    #[getter]
    fn codes(&self) -> Vec<&'static str> {
        self.rules.iter().map(|r| r.code()).collect()
    }
}

type PyRuleBatchEntry = (usize, u8, Py<PyAny>, f64);

/// Outcome kind tags returned by `eval_rust_rule_batch`:
/// - `0`: `Declined` (payload is `None`)
/// - `1`: `LeafEdits` (payload is `list[tuple[int, str, str]]`)
/// - `2`: `ArenaViolations` (payload is `list[PyReflowResult]`)
#[pyfunction]
#[pyo3(signature = (tree, batch, start_idx=0, stop_on_non_empty=false))]
fn eval_rust_rule_batch(
    py: Python<'_>,
    tree: &PyTree,
    batch: &PyRuleBatch,
    start_idx: usize,
    stop_on_non_empty: bool,
) -> PyResult<Vec<PyRuleBatchEntry>> {
    use crate::registry::RuleEvalOutcome;

    tree.with_arena(|arena| {
        let (results, seq_opt) = crate::registry::eval_rules_on_arena(
            arena,
            batch.reflow_config.as_deref(),
            &batch.rules,
            start_idx,
            stop_on_non_empty,
        );

        let mut leaf_idx_cache: Option<HashMap<NodeId, usize>> = None;
        let mut out = Vec::with_capacity(results.len());

        for r in results {
            let elapsed = r.elapsed.as_secs_f64();
            match r.outcome {
                RuleEvalOutcome::Declined => {
                    out.push((r.slot_idx, 0u8, py.None(), elapsed));
                }
                RuleEvalOutcome::LeafEdits(edits) => {
                    let payload = if edits.is_empty() {
                        PyList::empty(py).into_any().unbind()
                    } else {
                        edits.into_pyobject(py)?.into_any().unbind()
                    };
                    out.push((r.slot_idx, 1u8, payload, elapsed));
                }
                RuleEvalOutcome::Violations(vs) => {
                    let payload = if vs.is_empty() {
                        PyList::empty(py).into_any().unbind()
                    } else {
                        let leaf_map = leaf_idx_cache.get_or_insert_with(|| {
                            if let Some(ref seq) = seq_opt {
                                seq.leaf_index_map()
                            } else {
                                arena
                                    .raw_segments(arena.root())
                                    .into_iter()
                                    .enumerate()
                                    .map(|(i, id)| (id, i))
                                    .collect()
                            }
                        });
                        encode_violations_with_map(py, leaf_map, vs)?
                            .into_pyobject(py)?
                            .into_any()
                            .unbind()
                    };
                    out.push((r.slot_idx, 2u8, payload, elapsed));
                }
            }
        }

        Ok(out)
    })
}

/// Run LT01 over the arena, returning leaf-indexed fixes, or decline cases
/// that require Python's full reflow implementation.
#[pyfunction]
fn reflow_respace(
    py: Python<'_>,
    tree: &PyTree,
    config: &PyReflowConfig,
) -> PyResult<Option<Vec<PyReflowResult>>> {
    tree.with_arena(|arena| {
        let seq = crate::reflow::build(arena, &config.config);
        let Some(results) = crate::reflow::respace(arena, &config.config, &seq) else {
            return Ok(None);
        };
        encode_reflow_results(py, &seq, results).map(Some)
    })
}

/// Run LT02 (`layout.indent`) over the arena, returning leaf-indexed fixes,
/// or `None` for templated files / unsupported configs that fall back to Python.
#[pyfunction]
fn reflow_reindent(
    py: Python<'_>,
    tree: &PyTree,
    config: &PyReflowConfig,
) -> PyResult<Option<Vec<PyReflowResult>>> {
    tree.with_arena(|arena| {
        let seq = crate::reflow::build(arena, &config.config);
        let Some(results) = crate::reflow::reindent(arena, &config.config, &seq) else {
            return Ok(None);
        };
        encode_reflow_results(py, &seq, results).map(Some)
    })
}

/// Run LT05 (`layout.long_lines`) over the arena, returning leaf-indexed fixes,
/// or `None` for unsupported edge cases that fall back to Python.
#[pyfunction]
#[pyo3(signature = (
    tree,
    config,
    ignore_comment_lines=false,
    ignore_url_comment_lines=false,
    ignore_comment_clauses=false,
))]
fn reflow_break_long_lines(
    py: Python<'_>,
    tree: &PyTree,
    config: &PyReflowConfig,
    ignore_comment_lines: bool,
    ignore_url_comment_lines: bool,
    ignore_comment_clauses: bool,
) -> PyResult<Option<Vec<PyReflowResult>>> {
    tree.with_arena(|arena| {
        let seq = crate::reflow::build(arena, &config.config);
        let Some(results) = crate::reflow::break_long_lines(
            arena,
            &config.config,
            &seq,
            ignore_comment_lines,
            ignore_url_comment_lines,
            ignore_comment_clauses,
        ) else {
            return Ok(None);
        };
        encode_reflow_results(py, &seq, results).map(Some)
    })
}

/// Register this crate's rule bindings on the extension module.
pub fn register(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_class::<PyReflowConfig>()?;
    m.add_class::<PyRuleSpec>()?;
    m.add_class::<PyRuleBatch>()?;
    m.add_function(wrap_pyfunction!(eval_rust_rule_batch, m)?)?;
    m.add_function(wrap_pyfunction!(reflow_sequence, m)?)?;
    m.add_function(wrap_pyfunction!(reflow_respace, m)?)?;
    m.add_function(wrap_pyfunction!(reflow_reindent, m)?)?;
    m.add_function(wrap_pyfunction!(reflow_break_long_lines, m)?)?;
    m.add_function(wrap_pyfunction!(cp01_violations, m)?)?;
    m.add_function(wrap_pyfunction!(cp02_violations, m)?)?;
    m.add_function(wrap_pyfunction!(cp03_violations, m)?)?;
    m.add_function(wrap_pyfunction!(cp04_violations, m)?)?;
    m.add_function(wrap_pyfunction!(cp05_violations, m)?)?;
    m.add_function(wrap_pyfunction!(cv02_violations, m)?)?;
    Ok(())
}
