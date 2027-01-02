use hashbrown::HashMap;
use pyo3::exceptions::PyException;
use pyo3::prelude::*;
use pyo3::types::{PyDict, PyList, PyTuple};

use crate::parser::MetaSegment;

use super::match_result::{MatchResult, MetaSegmentExclusions};
use super::python_apply::apply_match_result_to_python;
use super::types::NodeTupleValue;
use super::{Node, ParseError, Parser};
use sqlfluffrs_dialects::Dialect;
use sqlfluffrs_python::pyo3_helpers::{pylist_of_str_pairs, pylist_of_strs, pytuple_of_strs};
use sqlfluffrs_python::token::PyToken;
use sqlfluffrs_types::Token;
use std::str::FromStr;

// Create a custom Python exception for parse errors with position info
pyo3::create_exception!(
    sqlfluffrs,
    RsParseError,
    PyException,
    "Rust parser error with position information"
);

/// Helper to convert ParseError to Python exception with position attribute
fn parse_error_to_pyerr(e: ParseError) -> PyErr {
    Python::attach(|py| {
        // Create the exception
        let exc = RsParseError::new_err(e.message.clone());

        // If we have position info, set it as an attribute
        if let Some(pos) = e.pos {
            let _ = exc.value(py).setattr("pos", pos);
        }

        exc
    })
}

/// Python-wrapped Node for AST representation
#[pyclass(name = "RsNode", module = "sqlfluffrs", from_py_object)]
#[derive(Clone)]
pub struct PyNode(pub Node);

#[pymethods]
impl PyNode {
    /// Get the node type as a string
    #[getter]
    fn node_type(&self) -> String {
        match &self.0 {
            Node::Raw { .. } => "raw".to_string(),
            Node::Segment { .. } => "segment".to_string(),
            Node::Meta { .. } => "meta".to_string(),
            Node::Unparsable { .. } => "unparsable".to_string(),
            Node::Empty => "empty".to_string(),
        }
    }

    /// Get the segment type (semantic type like "keyword", "select_statement", etc.)
    #[getter]
    fn segment_type(&self) -> Option<String> {
        self.0.segment_type().map(|s| s.to_string())
    }

    /// Get the segment class name (e.g., "KeywordSegment", "SelectStatementSegment")
    #[getter]
    fn segment_class(&self) -> Option<String> {
        match &self.0 {
            Node::Raw { segment_class, .. } | Node::Segment { segment_class, .. } => {
                Some(segment_class.to_string())
            }
            _ => None,
        }
    }

    /// Get raw text of this node (recursively joins children for containers)
    #[getter]
    fn raw(&self) -> String {
        self.0.raw().to_owned()
    }

    /// Check if node is empty
    fn is_empty(&self) -> bool {
        self.0.is_empty()
    }

    /// Check if node is code (not whitespace/meta)
    fn is_code(&self) -> bool {
        self.0.is_code()
    }

    /// Get children nodes (for Segment and Unparsable nodes)
    fn children(&self) -> Option<Vec<PyNode>> {
        match &self.0 {
            Node::Segment { children, .. } | Node::Unparsable { children, .. } => {
                Some(children.iter().map(|n| PyNode(n.clone())).collect())
            }
            _ => None,
        }
    }

    /// Get instance_types (for Raw nodes)
    fn instance_types<'py>(&self, py: Python<'py>) -> PyResult<Option<Bound<'py, PyList>>> {
        match &self.0 {
            Node::Raw { instance_types, .. } => Ok(Some(pylist_of_strs(py, instance_types)?)),
            _ => Ok(None),
        }
    }

    /// Get class_types — mirrors Python's class_types property.
    fn class_types<'py>(&self, py: Python<'py>) -> PyResult<Option<Bound<'py, PyList>>> {
        match &self.0 {
            Node::Raw { class_types, .. } => Ok(Some(pylist_of_strs(py, class_types)?)),
            Node::Segment { class_types, .. } => {
                if class_types.is_empty() {
                    Ok(None)
                } else {
                    Ok(Some(pylist_of_strs(py, class_types)?))
                }
            }
            _ => Ok(None),
        }
    }

    /// Convert to tuple representation (mirrors Python's to_tuple)
    #[pyo3(signature = (code_only=false, show_raw=false, include_meta=false))]
    fn to_tuple(
        &self,
        py: Python,
        code_only: bool,
        show_raw: bool,
        include_meta: bool,
    ) -> PyResult<Py<PyAny>> {
        let tuple_val = self.0.to_tuple(code_only, show_raw, include_meta);
        Self::tuple_value_to_python(py, &tuple_val)
    }

    /// Get record representation (for YAML serialization)
    #[pyo3(signature = (code_only=false, show_raw=false, include_meta=false))]
    fn as_record(
        &self,
        py: Python,
        code_only: bool,
        show_raw: bool,
        include_meta: bool,
    ) -> PyResult<Option<Py<PyAny>>> {
        match self.0.as_record(code_only, show_raw, include_meta) {
            Some(yaml_val) => {
                let py_obj = Self::yaml_to_python(py, &yaml_val)?;
                Ok(Some(py_obj))
            }
            None => Ok(None),
        }
    }

    /// Represent node as string
    fn __repr__(&self) -> String {
        match &self.0 {
            Node::Raw {
                segment_type, raw, ..
            } => {
                format!("RsNode(Raw(type='{}', raw='{}'))", segment_type, raw)
            }
            Node::Segment {
                segment_class,
                children,
                ..
            } => {
                format!(
                    "RsNode(Segment(class='{}', {} children))",
                    segment_class,
                    children.len()
                )
            }
            Node::Meta { meta_type, .. } => {
                format!("RsNode(Meta({:?}))", meta_type)
            }
            Node::Unparsable {
                expected, children, ..
            } => {
                format!(
                    "RsNode(Unparsable(expected='{}', {} children))",
                    expected,
                    children.len()
                )
            }
            Node::Empty => "RsNode(Empty)".to_string(),
        }
    }

    /// String representation
    fn __str__(&self) -> String {
        self.__repr__()
    }
}

impl PyNode {
    fn tuple_value_to_python(py: Python, val: &NodeTupleValue) -> PyResult<Py<PyAny>> {
        match val {
            NodeTupleValue::Raw(key, s) => Ok((key, s).into_pyobject(py)?.into()),
            NodeTupleValue::Tuple(key, children) => {
                let py_children = PyList::empty(py);
                for child in children {
                    py_children.append(Self::tuple_value_to_python(py, child)?)?;
                }
                Ok((key, py_children).into_pyobject(py)?.into())
            }
        }
    }

    fn yaml_to_python(py: Python, val: &serde_yaml_ng::Value) -> PyResult<Py<PyAny>> {
        use serde_yaml_ng::Value;
        match val {
            Value::Null => Ok(py.None()),
            Value::Bool(b) => Ok(b.into_pyobject(py)?.as_any().clone().unbind()),
            Value::Number(n) => {
                if let Some(i) = n.as_i64() {
                    Ok(i.into_pyobject(py)?.as_any().clone().unbind())
                } else if let Some(f) = n.as_f64() {
                    Ok(f.into_pyobject(py)?.as_any().clone().unbind())
                } else {
                    Ok(py.None())
                }
            }
            Value::String(s) => Ok(s.into_pyobject(py)?.as_any().clone().unbind()),
            Value::Sequence(seq) => {
                let py_list = PyList::empty(py);
                for item in seq {
                    py_list.append(Self::yaml_to_python(py, item)?)?;
                }
                Ok(py_list.into())
            }
            Value::Mapping(map) => {
                let py_dict = PyDict::new(py);
                for (k, v) in map {
                    let key = Self::yaml_to_python(py, k)?;
                    let value = Self::yaml_to_python(py, v)?;
                    py_dict.set_item(key, value)?;
                }
                Ok(py_dict.into())
            }
            Value::Tagged(tagged) => Self::yaml_to_python(py, &tagged.value),
        }
    }
}

impl From<Node> for PyNode {
    fn from(node: Node) -> Self {
        PyNode(node)
    }
}

/// Python-wrapped MatchResult for deferred AST construction
///
/// This allows Python code to receive match results and apply them using
/// Python's existing apply() logic, avoiding double-counting issues in Rust.
///
/// frozen=true makes this immutable (matches Python's @dataclass(frozen=True))
#[pyclass(name = "RsMatchResult", module = "sqlfluffrs", frozen, from_py_object)]
#[derive(Clone)]
pub struct PyMatchResult(pub MatchResult);

#[pymethods]
impl PyMatchResult {
    /// Inspect accepted parents without transferring the full native match tree.
    fn matches_with_child_class(&self, name: &str) -> Vec<PyMatchResult> {
        self.0
            .matches_with_child_class(name)
            .into_iter()
            .map(PyMatchResult)
            .collect()
    }

    /// Filter before all tree builders, including the native arena builder.
    fn without_meta_inserts(&self, exclusions: MetaSegmentExclusions) -> PyMatchResult {
        PyMatchResult(self.0.without_meta_inserts(&exclusions))
    }

    /// Get the matched slice as a Python tuple (start, stop)
    #[getter]
    fn matched_slice(&self) -> (usize, usize) {
        (self.0.matched_slice.start, self.0.matched_slice.end)
    }

    /// Get the matched class type as a string (or None)
    #[getter]
    fn matched_class(&self) -> Option<String> {
        self.0
            .matched_class
            .as_ref()
            .map(|s| s.class_name.to_string())
    }

    /// Get child matches as a list of PyMatchResult objects
    #[getter]
    fn child_matches(&self) -> Vec<PyMatchResult> {
        self.0
            .child_matches
            .iter()
            .map(|m| PyMatchResult((**m).clone()))
            .collect()
    }

    /// Get instance_types (semantic type markers like "keyword", "star")
    #[getter]
    fn instance_types<'py>(&self, py: Python<'py>) -> PyResult<Option<Bound<'py, PyList>>> {
        self.0
            .matched_class
            .as_ref()
            .and_then(|s| s.segment_kwargs.instance_types.as_ref())
            .map(|v| pylist_of_strs(py, v))
            .transpose()
    }

    /// Get trim_chars for the segment
    #[getter]
    fn trim_chars<'py>(&self, py: Python<'py>) -> PyResult<Option<Bound<'py, PyTuple>>> {
        self.0
            .matched_class
            .as_ref()
            .and_then(|s| s.segment_kwargs.trim_chars.as_ref())
            .map(|v| pytuple_of_strs(py, v))
            .transpose()
    }

    /// Get casefold mode (for case-insensitive matching)
    #[getter]
    fn casefold(&self) -> Option<String> {
        match self
            .0
            .matched_class
            .as_ref()
            .map(|s| s.segment_kwargs.casefold)
            .unwrap_or_default()
        {
            sqlfluffrs_types::token::CaseFold::None => None,
            sqlfluffrs_types::token::CaseFold::Upper => Some("upper".to_string()),
            sqlfluffrs_types::token::CaseFold::Lower => Some("lower".to_string()),
        }
    }

    /// Get quoted_value for identifier normalization
    #[getter]
    fn quoted_value(&self, py: Python<'_>) -> Option<(String, Py<PyAny>)> {
        self.0
            .matched_class
            .as_ref()
            .and_then(|s| s.segment_kwargs.quoted_value.clone())
            .as_ref()
            .map(|(pattern, group)| {
                let py_group: Py<PyAny> = match group {
                    sqlfluffrs_types::regex::RegexModeGroup::Index(idx) => {
                        idx.into_pyobject(py).unwrap().into()
                    }
                    sqlfluffrs_types::regex::RegexModeGroup::Name(name) => {
                        name.clone().into_pyobject(py).unwrap().into()
                    }
                };
                (pattern.clone(), py_group)
            })
    }

    /// Get escape_replacements for escape sequence handling
    #[getter]
    fn escape_replacements<'py>(&self, py: Python<'py>) -> PyResult<Option<Bound<'py, PyList>>> {
        self.0
            .matched_class
            .as_ref()
            .and_then(|s| s.segment_kwargs.escape_replacements.as_deref())
            .map(|pairs| pylist_of_str_pairs(py, pairs))
            .transpose()
    }

    /// Get insert_segments (meta segments like Indent/Dedent to insert)
    #[getter]
    fn insert_segments(&self) -> Vec<(usize, String, bool)> {
        self.0
            .insert_segments
            .iter()
            .map(|(idx, seg_type)| {
                let (type_name, is_implicit) = match seg_type {
                    MetaSegment::Indent { is_implicit } => ("indent", is_implicit),
                    MetaSegment::Dedent { is_implicit } => ("dedent", is_implicit),
                };
                (*idx, type_name.to_string(), *is_implicit)
            })
            .collect()
    }

    /// Get parse_error (error message and token position) if present
    #[getter]
    fn parse_error(&self) -> Option<(String, usize)> {
        self.0
            .matched_class
            .as_ref()
            .and_then(|s| s.segment_kwargs.parse_error.clone())
    }

    /// Get segment_kwargs dictionary (e.g., parsed properties for segments)
    #[getter]
    fn segment_kwargs(&self, py: Python) -> PyResult<Py<PyAny>> {
        let dict = PyDict::new(py);

        if let Some(matched_class) = self.0.matched_class.as_ref() {
            let sk = &matched_class.segment_kwargs;

            if let Some((ref msg, _pos)) = sk.parse_error.as_ref() {
                dict.set_item("expected", msg.clone())?;
            }
        }

        Ok(dict.into())
    }

    /// Check if this is an empty match
    fn is_empty(&self) -> bool {
        self.0.matched_slice.is_empty()
    }

    /// Get length of matched slice
    fn __len__(&self) -> usize {
        self.0.matched_slice.end - self.0.matched_slice.start
    }

    /// Boolean conversion - truthy if has length
    fn __bool__(&self) -> bool {
        !self.0.matched_slice.is_empty() || !self.0.insert_segments.is_empty()
    }

    /// String representation for debugging
    fn __repr__(&self) -> String {
        format!(
            "RsMatchResult(slice={}..{}, class={:?}, {} children)",
            self.0.matched_slice.start,
            self.0.matched_slice.end,
            self.0.matched_class,
            self.0.child_matches.len()
        )
    }

    /// Build the mutable arena tree (`RsTree`) from this MatchResult and tokens.
    ///
    /// Applies the match result against the provided tokens directly into the
    /// id-addressable arena that backs the Rust-side segment façade
    /// (`RsTree`/`RsHandle`) used by linting and (in later milestones) fixing —
    /// so per-node navigation never round-trips through Python's segment tree.
    /// Optionally prepend `leading` and append `trailing` non-code tokens to
    /// the root.
    ///
    /// PyO3 entry-point for Rust-backed `PyTree` construction (see also
    /// `apply_to_python` for direct Python `BaseSegment` materialization).
    #[pyo3(signature = (tokens, leading=None, trailing=None))]
    fn apply_as_tree<'py>(
        &self,
        tokens: &Bound<'py, PyList>,
        leading: Option<&Bound<'py, PyList>>,
        trailing: Option<&Bound<'py, PyList>>,
    ) -> PyResult<super::arena_py::PyTree> {
        fn borrow_list<'py>(list: &Bound<'py, PyList>) -> PyResult<Vec<PyRef<'py, PyToken>>> {
            let mut out = Vec::with_capacity(list.len());
            for item in list.iter() {
                out.push(item.cast_into::<PyToken>()?.try_borrow()?);
            }
            Ok(out)
        }
        let tok_refs = borrow_list(tokens)?;
        let lead_refs = match leading {
            Some(l) if !l.is_empty() => borrow_list(l)?,
            _ => Vec::new(),
        };
        let trail_refs = match trailing {
            Some(t) if !t.is_empty() => borrow_list(t)?,
            _ => Vec::new(),
        };
        let tok_ptrs: Vec<&Token> = tok_refs.iter().map(|r| &r.0).collect();
        let lead_ptrs: Vec<&Token> = lead_refs.iter().map(|r| &r.0).collect();
        let trail_ptrs: Vec<&Token> = trail_refs.iter().map(|r| &r.0).collect();
        Ok(super::arena_py::PyTree::new(
            super::arena::Arena::from_match_result(&self.0, &tok_ptrs, &lead_ptrs, &trail_ptrs),
        ))
    }

    /// Materialize a Python BaseSegment tuple directly from this MatchResult in
    /// a single Rust-driven pass.
    #[pyo3(signature = (
        segments,
        tokens,
        py_template,
        pos_marker_cls,
        obj_new,
        class_cache,
        resolve_class,
        indent_cls,
        implicit_indent_cls,
        dedent_cls,
        point_pos_fn,
        sql_parse_error_cls,
        str_upper,
        str_lower,
        max_parse_nodes = 0,
        current_parse_nodes = 0,
    ))]
    #[allow(clippy::too_many_arguments)]
    fn apply_to_python<'py>(
        &self,
        py: Python<'py>,
        segments: &Bound<'py, PyTuple>,
        tokens: &Bound<'py, PyList>,
        py_template: Option<Bound<'py, PyAny>>,
        pos_marker_cls: &Bound<'py, PyAny>,
        obj_new: &Bound<'py, PyAny>,
        class_cache: &Bound<'py, PyDict>,
        resolve_class: &Bound<'py, PyAny>,
        indent_cls: &Bound<'py, PyAny>,
        implicit_indent_cls: &Bound<'py, PyAny>,
        dedent_cls: &Bound<'py, PyAny>,
        point_pos_fn: &Bound<'py, PyAny>,
        sql_parse_error_cls: &Bound<'py, PyAny>,
        str_upper: &Bound<'py, PyAny>,
        str_lower: &Bound<'py, PyAny>,
        max_parse_nodes: usize,
        current_parse_nodes: usize,
    ) -> PyResult<(Py<PyTuple>, usize)> {
        apply_match_result_to_python(
            &self.0,
            py,
            segments,
            tokens,
            py_template,
            pos_marker_cls,
            obj_new,
            class_cache,
            resolve_class,
            indent_cls,
            implicit_indent_cls,
            dedent_cls,
            point_pos_fn,
            sql_parse_error_cls,
            str_upper,
            str_lower,
            max_parse_nodes,
            current_parse_nodes,
        )
    }
}

/// Python-wrapped Parser
#[pyclass(name = "RsParser", module = "sqlfluffrs")]
pub struct PyParser {
    dialect: Dialect,
    indent_config: hashbrown::HashMap<&'static str, bool>,
    max_parser_iterations: usize,
    parser_warn_threshold: usize,
    max_parse_depth: usize,
    max_parse_nodes: usize,
}

#[pymethods]
impl PyParser {
    #[new]
    #[pyo3(signature = (dialect=None, indent_config=None, max_parser_iterations=None, parser_warn_threshold=None, max_parse_depth=0, max_parse_nodes=0))]
    pub fn new(
        dialect: Option<&str>,
        indent_config: Option<HashMap<String, bool>>,
        max_parser_iterations: Option<usize>,
        parser_warn_threshold: Option<usize>,
        max_parse_depth: usize,
        max_parse_nodes: usize,
    ) -> PyResult<Self> {
        let dialect = dialect
            .and_then(|d| Dialect::from_str(d).ok())
            .unwrap_or(Dialect::Ansi);

        let indent_config = crate::parser::intern_indent_config(indent_config.unwrap_or_default());

        Ok(PyParser {
            dialect,
            indent_config,
            max_parser_iterations: max_parser_iterations.unwrap_or(3_000_000),
            parser_warn_threshold: parser_warn_threshold.unwrap_or(2_000_000),
            max_parse_depth,
            max_parse_nodes,
        })
    }

    /// Get dialect name
    #[getter]
    fn dialect(&self) -> String {
        format!("{:?}", self.dialect).to_lowercase()
    }

    /// Parse SQL from tokens and return MatchResult (deferred AST construction)
    ///
    /// This returns a MatchResult that Python can apply using its own apply() logic,
    /// avoiding double-counting issues and allowing Python to maintain control over
    /// the AST construction process.
    pub fn parse_match_result_from_tokens(&self, tokens: Vec<PyToken>) -> PyResult<PyMatchResult> {
        // Convert PyToken to internal Token
        let mut rust_tokens: Vec<Token> = tokens.into_iter().map(|t| t.into()).collect();

        // Compute bracket pairs for the tokens.
        // When tokens come from Python (lexed by Python lexer), matching_bracket_idx is None.
        // We need to compute it for the Bracketed grammar to work correctly.
        self.dialect
            .get_bracket_pairs()
            .compute_matching_indices(&mut rust_tokens);

        // Create parser
        let mut parser = Parser::new_with_max_parse_depth(
            &rust_tokens,
            self.dialect,
            self.indent_config.clone(),
            self.max_parse_depth,
        )
        .with_parser_limits(self.max_parser_iterations, self.parser_warn_threshold)
        .with_node_limit(self.max_parse_nodes);

        // Parse and get the MatchResult directly
        let match_result = parser.call_rule_as_root().map_err(parse_error_to_pyerr)?;

        Ok(PyMatchResult(match_result))
    }

    /// Parse SQL from tokens and return MatchResult along with parser statistics.
    ///
    /// This is used for comparing Python and Rust parser behavior to verify
    /// that both parsers are doing equivalent work (pruning, caching, etc.)
    ///
    /// Returns a tuple: (PyMatchResult, stats_dict)
    /// where stats_dict contains:
    /// - cache_hits: number of cache hits
    /// - cache_misses: number of cache misses
    /// - cache_entries: number of cache entries
    /// - pruning_calls: number of prune_options calls
    /// - pruning_total: total options considered
    /// - pruning_kept: options kept after pruning
    /// - pruning_hinted: options that had hints
    /// - pruning_complex: options that returned None (complex)
    pub fn parse_match_result_with_stats(
        &self,
        tokens: Vec<PyToken>,
    ) -> PyResult<(PyMatchResult, HashMap<String, usize>)> {
        // Convert PyToken to internal Token
        let mut rust_tokens: Vec<Token> = tokens.into_iter().map(|t| t.into()).collect();

        // Compute bracket pairs for the tokens.
        self.dialect
            .get_bracket_pairs()
            .compute_matching_indices(&mut rust_tokens);

        // Create parser
        let mut parser = Parser::new_with_max_parse_depth(
            &rust_tokens,
            self.dialect,
            self.indent_config.clone(),
            self.max_parse_depth,
        )
        .with_parser_limits(self.max_parser_iterations, self.parser_warn_threshold)
        .with_node_limit(self.max_parse_nodes);

        // Parse and get the MatchResult directly
        let match_result = parser
            .call_rule_as_root()
            .map_err(|e| PyErr::new::<pyo3::exceptions::PyRuntimeError, _>(e.message))?;

        // Collect statistics
        let (cache_hits, cache_misses, _) = parser.table_cache.stats();
        let cache_entries = parser.table_cache.len();

        let mut stats = HashMap::new();
        stats.insert("cache_hits".to_string(), cache_hits);
        stats.insert("cache_misses".to_string(), cache_misses);
        stats.insert("cache_entries".to_string(), cache_entries);
        // Diagnostic counters are owned by the parser; pull them as a unit.
        stats.extend(parser.diagnostics());

        Ok((PyMatchResult(match_result), stats))
    }

    /// Parse SQL from tokens and return grammar call counts for debugging.
    ///
    /// Returns a tuple: (PyMatchResult, grammar_counts_dict)
    /// where grammar_counts_dict maps grammar names to call counts.
    ///
    /// This is used to identify which grammars are called most frequently,
    /// helping debug performance differences between Python and Rust parsers.
    pub fn parse_match_result_with_grammar_counts(
        &self,
        tokens: Vec<PyToken>,
    ) -> PyResult<(PyMatchResult, HashMap<String, usize>)> {
        // Convert PyToken to internal Token
        let mut rust_tokens: Vec<Token> = tokens.into_iter().map(|t| t.into()).collect();

        // Compute bracket pairs for the tokens.
        self.dialect
            .get_bracket_pairs()
            .compute_matching_indices(&mut rust_tokens);

        // Create parser with grammar counting enabled
        let mut parser = Parser::new_with_max_parse_depth(
            &rust_tokens,
            self.dialect,
            self.indent_config.clone(),
            self.max_parse_depth,
        )
        .with_parser_limits(self.max_parser_iterations, self.parser_warn_threshold)
        .with_node_limit(self.max_parse_nodes);

        // Track grammar calls using cache misses as a proxy
        // Each unique (grammar_id, pos) pair in the cache represents one grammar call
        let match_result = parser
            .call_rule_as_root()
            .map_err(|e| PyErr::new::<pyo3::exceptions::PyRuntimeError, _>(e.message))?;

        // Count calls per grammar by iterating cache entries
        let mut grammar_counts = HashMap::new();

        for (key, _result) in parser.table_cache.iter() {
            let grammar_id = sqlfluffrs_types::GrammarId(key.grammar_id);

            // Skip invalid grammar IDs (can happen during failed parse attempts)
            if grammar_id.get() as usize >= parser.grammar_ctx.len() {
                continue;
            }

            // Use grammar_id_name which handles all variants (Ref, StringParser, etc.)
            let grammar_name = parser.grammar_ctx.grammar_id_name(grammar_id);
            *grammar_counts.entry(grammar_name).or_insert(0) += 1;
        }

        Ok((PyMatchResult(match_result), grammar_counts))
    }

    /// Validate that `segment_name`'s grammar in `dialect_name` matches all
    /// `segments` (`0..len`) without introducing new unparsable segments.
    ///
    /// Returns `Some(true)` / `Some(false)` when decided natively, or `None`
    /// when the caller should fall back to Python (unknown dialect/segment or
    /// pre-existing unparsables that require segment-level set comparison).
    #[staticmethod]
    #[pyo3(signature = (dialect_name, segment_name, segments, max_parse_depth=0, max_parse_nodes=0, has_opening_unparsables=false))]
    fn validate_segment_with_reparse<'py>(
        py: Python<'py>,
        dialect_name: &str,
        segment_name: &str,
        segments: &Bound<'py, PyTuple>,
        max_parse_depth: usize,
        max_parse_nodes: usize,
        has_opening_unparsables: bool,
    ) -> PyResult<Option<bool>> {
        use pyo3::intern;
        use std::sync::Arc;

        let Ok(dialect) = Dialect::from_str(dialect_name) else {
            return Ok(None);
        };
        if segment_name != "Root" && dialect.get_segment_grammar(segment_name).is_none() {
            return Ok(None);
        }

        if max_parse_nodes > 0 && segments.len() > max_parse_nodes {
            return Err(parse_error_to_pyerr(ParseError::with_context(
                format!(
                    "Maximum parse node count exceeded (limit {}). This may indicate unusually large SQL or a malicious input.",
                    max_parse_nodes
                ),
                Some(0),
                None,
            )));
        }

        struct CachedRawClass {
            token_type: String,
            class_types: Arc<hashbrown::HashSet<String>>,
            is_code: bool,
            is_whitespace: bool,
            is_comment: bool,
        }

        let k_raw = intern!(py, "_raw");
        let k_instance_types = intern!(py, "instance_types");
        let k_class_types = intern!(py, "_class_types");
        let k_type = intern!(py, "type");
        let k_is_code = intern!(py, "_is_code");
        let k_is_whitespace = intern!(py, "_is_whitespace");
        let k_is_comment = intern!(py, "_is_comment");

        let mut class_cache: HashMap<usize, CachedRawClass> = HashMap::with_capacity(16);
        let mut rust_tokens: Vec<Token> = Vec::with_capacity(segments.len());

        for seg in segments.iter() {
            let raw: String = seg.getattr(k_raw)?.extract()?;
            let inst_obj = seg.getattr(k_instance_types)?;
            let instance_types: Vec<String> = if let Ok(tup) = inst_obj.cast::<PyTuple>() {
                if tup.is_empty() {
                    Vec::new()
                } else {
                    let mut v = Vec::with_capacity(tup.len());
                    for item in tup.iter() {
                        v.push(item.extract::<String>()?);
                    }
                    v
                }
            } else {
                inst_obj.extract::<Vec<String>>()?
            };

            let cls = seg.get_type();
            let cls_ptr = cls.as_ptr() as usize;
            let cached = match class_cache.entry(cls_ptr) {
                hashbrown::hash_map::Entry::Occupied(e) => e.into_mut(),
                hashbrown::hash_map::Entry::Vacant(e) => {
                    let token_type: String = cls.getattr(k_type)?.extract()?;
                    let is_code: bool = cls.getattr(k_is_code)?.extract()?;
                    let is_whitespace: bool = cls.getattr(k_is_whitespace)?.extract()?;
                    let is_comment: bool = cls.getattr(k_is_comment)?.extract()?;
                    let ct_obj = cls.getattr(k_class_types)?;
                    let mut ct_set = hashbrown::HashSet::new();
                    for item in ct_obj.try_iter()? {
                        ct_set.insert(item?.extract::<String>()?);
                    }
                    e.insert(CachedRawClass {
                        token_type,
                        class_types: Arc::new(ct_set),
                        is_code,
                        is_whitespace,
                        is_comment,
                    })
                }
            };

            rust_tokens.push(Token::for_validation(
                raw,
                cached.token_type.clone(),
                Arc::clone(&cached.class_types),
                instance_types,
                cached.is_code,
                cached.is_whitespace,
                cached.is_comment,
            ));
        }

        dialect
            .get_bracket_pairs()
            .compute_matching_indices(&mut rust_tokens);

        let mut parser = Parser::new_with_max_parse_depth(
            &rust_tokens,
            dialect,
            HashMap::new(),
            max_parse_depth,
        )
        .with_node_limit(max_parse_nodes);

        parser
            .validate_segment(segment_name, has_opening_unparsables)
            .map_err(parse_error_to_pyerr)
    }

    /// Apply leaf-anchored fixes directly on `tree`'s Rust arena and return an
    /// [`RsFixPlan`](PyFixPlan), or `None` if any fix falls outside the
    /// supported subset or fails validation.
    ///
    /// Wire format for `fixes`: `(anchor_node_idx, edit_type, specs)` using
    /// `RsFixPlan.EDIT_TYPE_*` and `RsFixPlan.LEAF_SPEC_*` constants.
    #[staticmethod]
    #[pyo3(signature = (
        tree,
        dialect_name,
        templated_file,
        fixes,
        new_leaves,
        loose_ends,
        no_match_grammar,
        whitespace_class,
        newline_class,
        max_parse_depth,
        max_parse_nodes,
        indent_config=None,
    ))]
    #[allow(clippy::too_many_arguments, clippy::type_complexity)]
    fn apply_leaf_fixes(
        tree: &super::arena_py::PyTree,
        dialect_name: &str,
        templated_file: sqlfluffrs_python::templater::templatefile::PySqlFluffTemplatedFile,
        fixes: Vec<(usize, u8, Vec<(u8, usize, String)>)>,
        new_leaves: Vec<(
            String,
            String,
            String,
            String,
            Vec<String>,
            Vec<String>,
            bool,
            bool,
            bool,
            u8,
        )>,
        loose_ends: Vec<String>,
        no_match_grammar: Vec<String>,
        whitespace_class: (String, String, Vec<String>),
        newline_class: (String, String, Vec<String>),
        max_parse_depth: usize,
        max_parse_nodes: usize,
        indent_config: Option<HashMap<String, bool>>,
    ) -> PyResult<Option<PyFixPlan>> {
        use super::arena::NodeId;
        use super::arena_fix::{EditOp, FallbackReason};
        use std::sync::Arc;

        let Ok(dialect) = Dialect::from_str(dialect_name) else {
            log::debug!("apply_leaf_fixes fallback: unknown dialect {dialect_name:?}");
            return Ok(None);
        };
        let templated_file: Arc<sqlfluffrs_types::TemplatedFile> = templated_file.into();
        let loose_ends: hashbrown::HashSet<String> = loose_ends.into_iter().collect();
        let no_match_grammar: hashbrown::HashSet<String> = no_match_grammar.into_iter().collect();
        let Some(parsed_new_leaves) = parse_wire_new_leaves(new_leaves) else {
            return Ok(None);
        };

        tree.with_arena(|arena| {
            let n_nodes = arena.len();
            let mut fix_map: hashbrown::HashMap<NodeId, Vec<EditOp>> =
                hashbrown::HashMap::with_capacity(fixes.len());
            for (anchor_idx, edit_type, raw_specs) in fixes {
                if anchor_idx >= n_nodes {
                    log::debug!(
                        "apply_leaf_fixes fallback: anchor index {anchor_idx} >= {n_nodes}"
                    );
                    return Ok(None);
                }
                let Some(anchor) = NodeId::try_from_index(anchor_idx) else {
                    return Ok(None);
                };
                let Some((_, op)) =
                    parse_wire_edit_op(edit_type, raw_specs, parsed_new_leaves.len(), |node_idx| {
                        (node_idx < n_nodes)
                            .then(|| NodeId::try_from_index(node_idx))
                            .flatten()
                    })
                else {
                    return Ok(None);
                };
                fix_map.entry(anchor).or_default().push(op);
            }

            let result = run_fixer_with_validate(
                arena,
                fix_map,
                dialect,
                &loose_ends,
                &no_match_grammar,
                &whitespace_class,
                &newline_class,
                &parsed_new_leaves,
                templated_file,
                max_parse_depth,
                max_parse_nodes,
                indent_config,
                |f| f.run(),
            );

            match result {
                Ok((new_arena, plan)) => Ok(Some(PyFixPlan {
                    tree: super::arena_py::PyTree::new(new_arena),
                    raw: plan.raw,
                    ops: plan.ops,
                    texts: plan.texts,
                    slices: plan.slices,
                })),
                Err(FallbackReason::ParseLimitExceeded(err)) => Err(parse_error_to_pyerr(err)),
                Err(reason) => {
                    log::debug!("apply_leaf_fixes fallback: {reason:?}");
                    Ok(None)
                }
            }
        })
    }

    /// Apply leaf-indexed fixes directly on `tree` (`Arc<Arena>`) without
    /// constructing a Python `BaseSegment` tree or materialization `Plan`.
    ///
    /// Wire format for `leaf_fixes`: `(anchor_leaf_idx, edit_type, specs)` where
    /// `anchor_leaf_idx` and `EditAnchor`/`CopyNode` indices are **leaf indices**
    /// (into `arena.raw_segments(root)`), using `RsFixPlan.EDIT_TYPE_*` and
    /// `RsFixPlan.LEAF_SPEC_*` constants. When `adjust_anchors` is true,
    /// `CreateBefore`/`CreateAfter` anchors are hoisted up the parent chain
    /// matching `BaseRule._choose_anchor_segment(..., filter_meta=False)`.
    ///
    /// Returns `(new_tree, new_raw)` on success, or `None` if any anchor has
    /// conflicting fixes, validation fails, or a fix falls outside the
    /// supported subset.
    #[staticmethod]
    #[pyo3(signature = (
        tree,
        dialect_name,
        templated_file,
        leaf_fixes,
        new_leaves,
        adjust_anchors,
        loose_ends,
        no_match_grammar,
        whitespace_class,
        newline_class,
        max_parse_depth,
        max_parse_nodes,
        indent_config=None,
    ))]
    #[allow(clippy::too_many_arguments, clippy::type_complexity)]
    fn apply_arena_fixes(
        tree: &super::arena_py::PyTree,
        dialect_name: &str,
        templated_file: sqlfluffrs_python::templater::templatefile::PySqlFluffTemplatedFile,
        leaf_fixes: Vec<(usize, u8, Vec<(u8, usize, String)>)>,
        new_leaves: Vec<WireNewLeafTuple>,
        adjust_anchors: bool,
        loose_ends: Vec<String>,
        no_match_grammar: Vec<String>,
        whitespace_class: (String, String, Vec<String>),
        newline_class: (String, String, Vec<String>),
        max_parse_depth: usize,
        max_parse_nodes: usize,
        indent_config: Option<HashMap<String, bool>>,
    ) -> PyResult<Option<(super::arena_py::PyTree, String)>> {
        use super::arena::NodeId;
        use super::arena_fix::{hoist_anchor, EditOp, FallbackReason};
        use std::sync::Arc;

        let Ok(dialect) = Dialect::from_str(dialect_name) else {
            log::debug!("apply_arena_fixes fallback: unknown dialect {dialect_name:?}");
            return Ok(None);
        };
        let templated_file: Arc<sqlfluffrs_types::TemplatedFile> = templated_file.into();
        let loose_ends: hashbrown::HashSet<String> = loose_ends.into_iter().collect();
        let no_match_grammar: hashbrown::HashSet<String> = no_match_grammar.into_iter().collect();
        let Some(parsed_new_leaves) = parse_wire_new_leaves(new_leaves) else {
            return Ok(None);
        };

        tree.with_arena(|arena| {
            let leaves = arena.raw_segments(arena.root());
            let mut fix_map: hashbrown::HashMap<NodeId, Vec<EditOp>> =
                hashbrown::HashMap::with_capacity(leaf_fixes.len());
            for (anchor_leaf_idx, edit_type, raw_specs) in leaf_fixes {
                let Some(&leaf_id) = leaves.get(anchor_leaf_idx) else {
                    log::debug!(
                        "apply_arena_fixes fallback: leaf index {anchor_leaf_idx} >= {}",
                        leaves.len()
                    );
                    return Ok(None);
                };
                let Some((edit_kind, op)) =
                    parse_wire_edit_op(edit_type, raw_specs, parsed_new_leaves.len(), |idx| {
                        leaves.get(idx).copied()
                    })
                else {
                    return Ok(None);
                };
                let anchor = if adjust_anchors {
                    hoist_anchor(arena, leaf_id, edit_kind, &loose_ends)
                } else {
                    leaf_id
                };
                let entry = fix_map.entry(anchor).or_default();
                if !entry.contains(&op) {
                    entry.push(op);
                }
            }

            // Mirror `AnchorEditInfo.is_valid`: each anchor may carry at most
            // one fix, or a single `(CreateBefore, CreateAfter)` pair.
            for ops in fix_map.values() {
                let valid = ops.len() <= 1
                    || (ops.len() == 2
                        && ((ops[0].is_create_before() && ops[1].is_create_after())
                            || (ops[0].is_create_after() && ops[1].is_create_before())));
                if !valid {
                    log::debug!("apply_arena_fixes fallback: conflicting fixes on same anchor");
                    return Ok(None);
                }
            }

            let result = run_fixer_with_validate(
                arena,
                fix_map,
                dialect,
                &loose_ends,
                &no_match_grammar,
                &whitespace_class,
                &newline_class,
                &parsed_new_leaves,
                templated_file,
                max_parse_depth,
                max_parse_nodes,
                indent_config,
                |f| f.run_arena_only(),
            );

            match result {
                Ok((new_arena, new_raw)) => {
                    Ok(Some((super::arena_py::PyTree::new(new_arena), new_raw)))
                }
                Err(FallbackReason::ParseLimitExceeded(err)) => Err(parse_error_to_pyerr(err)),
                Err(reason) => {
                    log::debug!("apply_arena_fixes fallback: {reason:?}");
                    Ok(None)
                }
            }
        })
    }
}

type WireNewLeafTuple = (
    String,
    String,
    String,
    String,
    Vec<String>,
    Vec<String>,
    bool,
    bool,
    bool,
    u8,
);

fn parse_wire_new_leaves(
    new_leaves: Vec<WireNewLeafTuple>,
) -> Option<Vec<super::arena_fix::NewLeafMeta>> {
    use super::arena_fix::NewLeafMeta;
    use super::types::RawSegmentKwargs;
    use sqlfluffrs_types::token::CaseFold;

    let mut out = Vec::with_capacity(new_leaves.len());
    for (
        segment_class,
        segment_type,
        class_type,
        raw,
        instance_types,
        class_types,
        is_code,
        is_whitespace,
        is_comment,
        casefold_code,
    ) in new_leaves
    {
        let casefold = match casefold_code {
            0 => CaseFold::None,
            1 => CaseFold::Upper,
            2 => CaseFold::Lower,
            _ => return None,
        };
        out.push(NewLeafMeta {
            segment_class,
            segment_type,
            class_type,
            raw,
            instance_types,
            class_types,
            is_code,
            is_whitespace,
            is_comment,
            kwargs: RawSegmentKwargs {
                casefold,
                ..RawSegmentKwargs::default()
            },
        });
    }
    Some(out)
}

fn parse_wire_edit_op(
    edit_type: u8,
    raw_specs: Vec<(u8, usize, String)>,
    new_leaves_len: usize,
    resolve_node: impl Fn(usize) -> Option<super::arena::NodeId>,
) -> Option<(super::arena_fix::WireEditType, super::arena_fix::EditOp)> {
    use super::arena_fix::{EditOp, LeafSpec, WireEditType, WireLeafSpec};

    let edit_kind = WireEditType::try_from(edit_type).ok()?;
    let mut specs = Vec::with_capacity(raw_specs.len());
    for (spec_kind, idx, raw) in raw_specs {
        let kind = WireLeafSpec::try_from(spec_kind).ok()?;
        let spec = match kind {
            WireLeafSpec::Whitespace => LeafSpec::Whitespace(raw),
            WireLeafSpec::Newline => LeafSpec::Newline,
            WireLeafSpec::EditAnchor => LeafSpec::EditAnchor {
                from: resolve_node(idx)?,
                raw,
            },
            WireLeafSpec::CopyNode => LeafSpec::CopyNode(resolve_node(idx)?),
            WireLeafSpec::NewLeaf => {
                if idx >= new_leaves_len {
                    return None;
                }
                LeafSpec::NewLeaf(idx)
            }
        };
        specs.push(spec);
    }
    let op = match edit_kind {
        WireEditType::Delete => EditOp::Delete,
        WireEditType::Replace => EditOp::Replace(specs),
        WireEditType::CreateBefore => EditOp::CreateBefore(specs),
        WireEditType::CreateAfter => EditOp::CreateAfter(specs),
    };
    Some((edit_kind, op))
}

#[allow(clippy::too_many_arguments)]
fn run_fixer_with_validate<R>(
    arena: &super::arena::Arena,
    fix_map: hashbrown::HashMap<super::arena::NodeId, Vec<super::arena_fix::EditOp>>,
    dialect: Dialect,
    loose_ends: &hashbrown::HashSet<String>,
    no_match_grammar: &hashbrown::HashSet<String>,
    whitespace_class: &(String, String, Vec<String>),
    newline_class: &(String, String, Vec<String>),
    new_leaves: &[super::arena_fix::NewLeafMeta],
    templated_file: std::sync::Arc<sqlfluffrs_types::TemplatedFile>,
    max_parse_depth: usize,
    max_parse_nodes: usize,
    indent_config: Option<HashMap<String, bool>>,
    run_fn: impl FnOnce(super::arena_fix::Fixer<'_>) -> Result<R, super::arena_fix::FallbackReason>,
) -> Result<R, super::arena_fix::FallbackReason> {
    use super::arena_fix::{mark_ancestors, Fixer};

    let indent_config = crate::parser::intern_indent_config(indent_config.unwrap_or_default());
    let marked = mark_ancestors(arena, fix_map.keys().copied());
    let mut validate = |segment_name: &str,
                        mut tokens: Vec<Token>,
                        has_opening_unparsables: bool|
     -> Result<Option<bool>, ParseError> {
        dialect
            .get_bracket_pairs()
            .compute_matching_indices(&mut tokens);
        let mut parser = Parser::new_with_max_parse_depth(
            &tokens,
            dialect,
            indent_config.clone(),
            max_parse_depth,
        )
        .with_node_limit(max_parse_nodes);
        parser.validate_segment(segment_name, has_opening_unparsables)
    };

    run_fn(Fixer {
        arena,
        fixes: fix_map,
        marked,
        loose_ends,
        no_match_grammar,
        whitespace: whitespace_class,
        newline: newline_class,
        new_leaves,
        templated_file,
        validate: &mut validate,
    })
}

/// Typed result and shared wire constants for `PyParser::apply_leaf_fixes`.
#[pyclass(name = "RsFixPlan", module = "sqlfluffrs")]
pub struct PyFixPlan {
    #[pyo3(get)]
    tree: super::arena_py::PyTree,
    #[pyo3(get)]
    raw: String,
    #[pyo3(get)]
    ops: Vec<i64>,
    #[pyo3(get)]
    texts: Vec<String>,
    #[pyo3(get)]
    slices: Vec<usize>,
}

#[pymethods]
impl PyFixPlan {
    #[classattr]
    const EDIT_TYPE_DELETE: u8 = super::arena_fix::WireEditType::Delete as u8;
    #[classattr]
    const EDIT_TYPE_REPLACE: u8 = super::arena_fix::WireEditType::Replace as u8;
    #[classattr]
    const EDIT_TYPE_CREATE_BEFORE: u8 = super::arena_fix::WireEditType::CreateBefore as u8;
    #[classattr]
    const EDIT_TYPE_CREATE_AFTER: u8 = super::arena_fix::WireEditType::CreateAfter as u8;

    #[classattr]
    const LEAF_SPEC_WHITESPACE: u8 = super::arena_fix::WireLeafSpec::Whitespace as u8;
    #[classattr]
    const LEAF_SPEC_NEWLINE: u8 = super::arena_fix::WireLeafSpec::Newline as u8;
    #[classattr]
    const LEAF_SPEC_EDIT_ANCHOR: u8 = super::arena_fix::WireLeafSpec::EditAnchor as u8;
    #[classattr]
    const LEAF_SPEC_COPY_NODE: u8 = super::arena_fix::WireLeafSpec::CopyNode as u8;
    #[classattr]
    const LEAF_SPEC_NEW_LEAF: u8 = super::arena_fix::WireLeafSpec::NewLeaf as u8;

    #[classattr]
    const PLAN_OP_REUSE_SUBTREE: i64 = super::arena_fix::PlanOp::ReuseSubtree as i64;
    #[classattr]
    const PLAN_OP_REPOSITION_LEAF: i64 = super::arena_fix::PlanOp::RepositionLeaf as i64;
    #[classattr]
    const PLAN_OP_EDIT_LEAF: i64 = super::arena_fix::PlanOp::EditLeaf as i64;
    #[classattr]
    const PLAN_OP_NEW_WHITESPACE: i64 = super::arena_fix::PlanOp::NewWhitespace as i64;
    #[classattr]
    const PLAN_OP_NEW_NEWLINE: i64 = super::arena_fix::PlanOp::NewNewline as i64;
    #[classattr]
    const PLAN_OP_REBUILD_CONTAINER: i64 = super::arena_fix::PlanOp::RebuildContainer as i64;
    #[classattr]
    const PLAN_OP_COPY_LEAF: i64 = super::arena_fix::PlanOp::CopyLeaf as i64;
    #[classattr]
    const PLAN_OP_NEW_LEAF: i64 = super::arena_fix::PlanOp::NewLeaf as i64;
    #[classattr]
    const PLAN_OP_COPY_CONTAINER: i64 = super::arena_fix::PlanOp::CopyContainer as i64;
}
