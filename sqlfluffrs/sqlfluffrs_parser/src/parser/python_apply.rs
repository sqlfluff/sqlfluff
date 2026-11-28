use std::sync::Arc;

use hashbrown::HashMap;
use pyo3::exceptions::{PyAssertionError, PyRuntimeError, PyValueError};
use pyo3::ffi;
use pyo3::intern;
use pyo3::prelude::*;
use pyo3::types::{PyDict, PyList, PyString, PyTuple};

use super::match_result::{MatchResult, MetaSegment, SegmentKwargs};
use sqlfluffrs_python::pyo3_helpers::{
    make_py_slice, py_quoted_value, pylist_of_str_pairs, pytuple_of_strs,
};
use sqlfluffrs_python::token::PyToken;
use sqlfluffrs_types::templater::templatefile::TemplatedFile as RsTemplatedFile;

const KIND_BASE: u8 = 0;
const KIND_RAW: u8 = 1;
const KIND_BRACKETED: u8 = 2;
const KIND_UNPARSABLE: u8 = 3;

const OVERLAP_ERR: &str = "Segment skip ahead error. An outer match contains \
    overlapping child matches. This MatchResult was wrongly constructed.";

#[derive(Clone, Copy)]
struct NodeSpan {
    src_start: usize,
    src_stop: usize,
    tpl_start: usize,
    tpl_stop: usize,
    line_no: usize,
    line_pos: usize,
    is_code_or_meta: bool,
    has_code: bool,
}

struct ChildItem<'py> {
    obj: Bound<'py, PyAny>,
    span: Option<NodeSpan>,
}

struct PyDictKeys<'py> {
    dict_attr: Bound<'py, PyString>,
    pos_marker: Bound<'py, PyString>,
    segments: Bound<'py, PyString>,
    uuid: Bound<'py, PyString>,
    parent: Bound<'py, PyString>,
    parent_idx: Bound<'py, PyString>,
    start_bracket: Bound<'py, PyString>,
    end_bracket: Bound<'py, PyString>,
    raw: Bound<'py, PyString>,
    raw_upper: Bound<'py, PyString>,
    raw_value: Bound<'py, PyString>,
    instance_types: Bound<'py, PyString>,
    trim_start: Bound<'py, PyString>,
    trim_chars: Bound<'py, PyString>,
    source_fixes: Bound<'py, PyString>,
    quoted_value: Bound<'py, PyString>,
    escape_replacements: Bound<'py, PyString>,
    casefold: Bound<'py, PyString>,
    is_template: Bound<'py, PyString>,
    block_uuid: Bound<'py, PyString>,
    source_slice: Bound<'py, PyString>,
    templated_slice: Bound<'py, PyString>,
    templated_file: Bound<'py, PyString>,
    working_line_no: Bound<'py, PyString>,
    working_line_pos: Bound<'py, PyString>,
}

impl<'py> PyDictKeys<'py> {
    fn new(py: Python<'py>) -> Self {
        Self {
            dict_attr: intern!(py, "__dict__").clone(),
            pos_marker: intern!(py, "pos_marker").clone(),
            segments: intern!(py, "segments").clone(),
            uuid: intern!(py, "uuid").clone(),
            parent: intern!(py, "_parent").clone(),
            parent_idx: intern!(py, "_parent_idx").clone(),
            start_bracket: intern!(py, "start_bracket").clone(),
            end_bracket: intern!(py, "end_bracket").clone(),
            raw: intern!(py, "_raw").clone(),
            raw_upper: intern!(py, "_raw_upper").clone(),
            raw_value: intern!(py, "_raw_value").clone(),
            instance_types: intern!(py, "instance_types").clone(),
            trim_start: intern!(py, "trim_start").clone(),
            trim_chars: intern!(py, "trim_chars").clone(),
            source_fixes: intern!(py, "_source_fixes").clone(),
            quoted_value: intern!(py, "quoted_value").clone(),
            escape_replacements: intern!(py, "escape_replacements").clone(),
            casefold: intern!(py, "casefold").clone(),
            is_template: intern!(py, "is_template").clone(),
            block_uuid: intern!(py, "block_uuid").clone(),
            source_slice: intern!(py, "source_slice").clone(),
            templated_slice: intern!(py, "templated_slice").clone(),
            templated_file: intern!(py, "templated_file").clone(),
            working_line_no: intern!(py, "working_line_no").clone(),
            working_line_pos: intern!(py, "working_line_pos").clone(),
        }
    }
}

#[inline]
fn dict_get_req<'py>(
    dict: &Bound<'py, PyDict>,
    key: &Bound<'py, PyString>,
) -> PyResult<Bound<'py, PyAny>> {
    dict.get_item(key)?.ok_or_else(|| {
        PyValueError::new_err(format!("Missing expected attribute '{}' in __dict__", key))
    })
}

#[inline]
fn new_weakref<'py>(py: Python<'py>, obj: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyAny>> {
    unsafe {
        let ptr = ffi::PyWeakref_NewRef(obj.as_ptr(), std::ptr::null_mut());
        Bound::from_owned_ptr_or_err(py, ptr)
    }
}

#[inline]
fn segment_kwargs_are_empty(sk: &SegmentKwargs) -> bool {
    sk.parse_error.is_none()
        && sk.instance_types.as_ref().is_none_or(Vec::is_empty)
        && sk.trim_chars.as_ref().is_none_or(Vec::is_empty)
        && matches!(sk.casefold, sqlfluffrs_types::token::CaseFold::None)
        && sk.quoted_value.is_none()
        && sk.escape_replacements.as_deref().is_none_or(Vec::is_empty)
}

#[derive(Clone)]
struct ResolvedClass<'py> {
    cls: Bound<'py, PyAny>,
    kind: u8,
    can_non_code: bool,
    is_code: bool,
    is_meta: bool,
}

enum ApplyTrigger<'a> {
    Insert(MetaSegment),
    Child(&'a MatchResult),
}

enum FrameTriggers<'a> {
    /// Common fast path: sorted child_matches with no insert_segments (zero allocation).
    Slice(&'a [Arc<MatchResult>]),
    /// Unsorted child_matches with no insert_segments.
    SortedVec(Vec<&'a MatchResult>),
    /// Merged insert_segments (rank 0) + child_matches (rank 1).
    Merged(Vec<(usize, ApplyTrigger<'a>)>),
}

impl<'a> FrameTriggers<'a> {
    #[inline]
    fn len(&self) -> usize {
        match self {
            FrameTriggers::Slice(s) => s.len(),
            FrameTriggers::SortedVec(v) => v.len(),
            FrameTriggers::Merged(v) => v.len(),
        }
    }

    #[inline]
    fn get(&self, idx: usize) -> (usize, ApplyTrigger<'a>) {
        match self {
            FrameTriggers::Slice(s) => {
                let child = s[idx].as_ref();
                (child.matched_slice.start, ApplyTrigger::Child(child))
            }
            FrameTriggers::SortedVec(v) => {
                let child = v[idx];
                (child.matched_slice.start, ApplyTrigger::Child(child))
            }
            FrameTriggers::Merged(v) => {
                let (pos, ref trig) = v[idx];
                let copied = match trig {
                    ApplyTrigger::Insert(meta) => ApplyTrigger::Insert(*meta),
                    ApplyTrigger::Child(c) => ApplyTrigger::Child(c),
                };
                (pos, copied)
            }
        }
    }
}

struct ContainerTarget<'a, 'py> {
    resolved: ResolvedClass<'py>,
    sk: &'a SegmentKwargs,
    children: Vec<ChildItem<'py>>,
}

struct ApplyFrame<'a, 'py> {
    stop: usize,
    max_idx: usize,
    prev_pos: Option<usize>,
    triggers: FrameTriggers<'a>,
    cursor: usize,
    /// `Some` when this frame constructs a segment on exit; `None` for transparent wrappers
    /// that write directly into the nearest enclosing container's `children` Vec (or root `out`).
    target: Option<ContainerTarget<'a, 'py>>,
}

struct PyApplyCtx<'a, 'py> {
    py: Python<'py>,
    segments: &'a Bound<'py, PyTuple>,
    leaf_spans: Vec<Option<NodeSpan>>,
    rs_template: Option<Arc<RsTemplatedFile>>,
    py_template: Option<Bound<'py, PyAny>>,
    pos_marker_cls: &'a Bound<'py, PyAny>,
    obj_new: &'a Bound<'py, PyAny>,
    class_cache: &'a Bound<'py, PyDict>,
    resolve_class: &'a Bound<'py, PyAny>,
    indent_cls: &'a Bound<'py, PyAny>,
    implicit_indent_cls: &'a Bound<'py, PyAny>,
    dedent_cls: &'a Bound<'py, PyAny>,
    point_pos_fn: &'a Bound<'py, PyAny>,
    sql_parse_error_cls: &'a Bound<'py, PyAny>,
    str_upper: &'a Bound<'py, PyAny>,
    str_lower: &'a Bound<'py, PyAny>,
    empty_tuple: Bound<'py, PyTuple>,
    empty_str: Bound<'py, PyString>,
    py_false: Bound<'py, PyAny>,
    py_none: Bound<'py, PyAny>,
    keys: PyDictKeys<'py>,
    raw_normalize: Bound<'py, PyAny>,
    raw_prop: Bound<'py, PyAny>,
    raw_get_kwargs: Bound<'py, PyAny>,
    raw_source_ok: HashMap<usize, bool>,
    local_classes: HashMap<&'a str, Option<ResolvedClass<'py>>>,
    instance_types_cache: HashMap<&'a [String], Bound<'py, PyTuple>>,
    max_parse_nodes: usize,
    parse_nodes: usize,
}

impl<'a, 'py> PyApplyCtx<'a, 'py> {
    #[inline]
    fn alloc_instance(
        &self,
        cls: &Bound<'py, PyAny>,
    ) -> PyResult<(Bound<'py, PyAny>, Bound<'py, PyDict>)> {
        let obj = self.obj_new.call1((cls,))?;
        let dict = obj.getattr(&self.keys.dict_attr)?.cast_into::<PyDict>()?;
        Ok((obj, dict))
    }

    #[inline]
    fn make_pos_marker(
        &self,
        tf: &Bound<'py, PyAny>,
        span: &NodeSpan,
    ) -> PyResult<Bound<'py, PyAny>> {
        let py = self.py;
        let (pm, d) = self.alloc_instance(self.pos_marker_cls)?;
        let src_s = make_py_slice(py, span.src_start, span.src_stop)?;
        let tpl_s = make_py_slice(py, span.tpl_start, span.tpl_stop)?;
        let ln = span.line_no.into_pyobject(py)?.into_any();
        let lp = span.line_pos.into_pyobject(py)?.into_any();
        d.set_item(&self.keys.source_slice, &src_s)?;
        d.set_item(&self.keys.templated_slice, &tpl_s)?;
        d.set_item(&self.keys.templated_file, tf)?;
        d.set_item(&self.keys.working_line_no, &ln)?;
        d.set_item(&self.keys.working_line_pos, &lp)?;
        Ok(pm)
    }

    #[inline]
    fn increment_parse_nodes(&mut self) -> PyResult<()> {
        self.parse_nodes += 1;
        if self.max_parse_nodes > 0 && self.parse_nodes > self.max_parse_nodes {
            let msg = format!(
                "Maximum parse node count exceeded (limit {}). \
                 This may indicate unusually large SQL or a malicious input.",
                self.max_parse_nodes
            );
            let err_obj = self.sql_parse_error_cls.call1((msg,))?;
            return Err(PyErr::from_value(err_obj));
        }
        Ok(())
    }

    #[inline]
    fn resolve_segment_class(&mut self, name: &'a str) -> PyResult<Option<ResolvedClass<'py>>> {
        if let Some(entry) = self.local_classes.get(name) {
            return Ok(entry.clone());
        }
        let val = match self.class_cache.get_item(name)? {
            Some(v) => v,
            None => self.resolve_class.call1((name,))?,
        };
        let resolved = if val.is_none() {
            None
        } else {
            let tup = val.cast::<PyTuple>()?;
            Some(ResolvedClass {
                cls: tup.get_item(0)?,
                kind: tup.get_item(1)?.extract()?,
                can_non_code: tup.get_item(2)?.extract()?,
                is_code: tup.get_item(3)?.extract()?,
                is_meta: tup.get_item(4)?.extract()?,
            })
        };
        self.local_classes.insert(name, resolved.clone());
        Ok(resolved)
    }

    #[inline]
    fn get_instance_types_tuple(
        &mut self,
        types: Option<&'a Vec<String>>,
    ) -> PyResult<Bound<'py, PyTuple>> {
        match types {
            None => Ok(self.empty_tuple.clone()),
            Some(v) if v.is_empty() => Ok(self.empty_tuple.clone()),
            Some(v) => {
                let slice = v.as_slice();
                if let Some(cached) = self.instance_types_cache.get(slice) {
                    return Ok(cached.clone());
                }
                let tup = pytuple_of_strs(self.py, v)?;
                self.instance_types_cache.insert(slice, tup.clone());
                Ok(tup)
            }
        }
    }

    #[inline]
    fn push_leaf(&self, idx: usize, target: &mut Vec<ChildItem<'py>>) -> PyResult<()> {
        let obj = self.segments.get_item(idx)?;
        let span = self.leaf_spans.get(idx).copied().flatten();
        target.push(ChildItem { obj, span });
        Ok(())
    }

    #[inline]
    fn build_meta(&self, idx: usize, meta: MetaSegment) -> PyResult<ChildItem<'py>> {
        let cls = match meta {
            MetaSegment::Indent { is_implicit: true } => self.implicit_indent_cls,
            MetaSegment::Indent { is_implicit: false } => self.indent_cls,
            MetaSegment::Dedent { .. } => self.dedent_cls,
        };
        // Fast path: point marker at start of leaf_spans[idx], or end of the last leaf when
        // idx == leaf_spans.len() (common EOF Dedent on semicolon-free SQL).
        let point_coords: Option<(usize, usize, usize, usize)> = if self.py_template.is_some() {
            if let Some(Some(sp)) = self.leaf_spans.get(idx) {
                Some((sp.src_start, sp.tpl_start, sp.line_no, sp.line_pos))
            } else if idx == self.leaf_spans.len() && idx > 0 {
                if let (Some(Some(sp)), Some(ref rs_tf)) =
                    (self.leaf_spans.get(idx - 1), &self.rs_template)
                {
                    let (line_no, line_pos) = rs_tf.get_line_pos_of_char_pos(sp.tpl_stop, false);
                    if line_no > 0 && line_pos > 0 {
                        Some((sp.src_stop, sp.tpl_stop, line_no, line_pos))
                    } else {
                        None
                    }
                } else {
                    None
                }
            } else {
                None
            }
        } else {
            None
        };

        if let (Some((src_pt, tpl_pt, line_no, line_pos)), Some(ref tf)) =
            (point_coords, &self.py_template)
        {
            let span = NodeSpan {
                src_start: src_pt,
                src_stop: src_pt,
                tpl_start: tpl_pt,
                tpl_stop: tpl_pt,
                line_no,
                line_pos,
                is_code_or_meta: true,
                has_code: false,
            };
            let pos = self.make_pos_marker(tf, &span)?;
            let (seg, d) = self.alloc_instance(cls)?;
            let uuid = sqlfluffrs_types::identity::next_id()
                .into_pyobject(self.py)?
                .into_any();
            d.set_item(&self.keys.pos_marker, &pos)?;
            d.set_item(&self.keys.raw, &self.empty_str)?;
            d.set_item(&self.keys.raw_upper, &self.empty_str)?;
            d.set_item(&self.keys.segments, &self.empty_tuple)?;
            d.set_item(&self.keys.instance_types, &self.empty_tuple)?;
            d.set_item(&self.keys.trim_start, &self.py_none)?;
            d.set_item(&self.keys.trim_chars, &self.py_none)?;
            d.set_item(&self.keys.source_fixes, &self.py_none)?;
            d.set_item(&self.keys.uuid, &uuid)?;
            d.set_item(&self.keys.quoted_value, &self.py_none)?;
            d.set_item(&self.keys.escape_replacements, &self.py_none)?;
            d.set_item(&self.keys.casefold, &self.py_none)?;
            d.set_item(&self.keys.raw_value, &self.empty_str)?;
            d.set_item(&self.keys.is_template, &self.py_false)?;
            d.set_item(&self.keys.block_uuid, &self.py_none)?;
            return Ok(ChildItem {
                obj: seg,
                span: Some(span),
            });
        }
        let pos = self.point_pos_fn.call1((self.segments, idx))?;
        let obj = cls.call1((pos,))?;
        Ok(ChildItem { obj, span: None })
    }

    fn build_kwargs_dict(&mut self, sk: &'a SegmentKwargs) -> PyResult<Bound<'py, PyDict>> {
        let dict = PyDict::new(self.py);
        if let Some(ref v) = sk.instance_types {
            if !v.is_empty() {
                let tup = self.get_instance_types_tuple(Some(v))?;
                dict.set_item("instance_types", tup)?;
            }
        }
        if let Some((ref msg, _)) = sk.parse_error {
            dict.set_item("expected", msg.as_str())?;
        }
        if let Some(ref tc) = sk.trim_chars {
            if !tc.is_empty() {
                dict.set_item("trim_chars", pytuple_of_strs(self.py, tc)?)?;
            }
        }
        match sk.casefold {
            sqlfluffrs_types::token::CaseFold::None => {}
            sqlfluffrs_types::token::CaseFold::Upper => {
                dict.set_item("casefold", self.str_upper)?;
            }
            sqlfluffrs_types::token::CaseFold::Lower => {
                dict.set_item("casefold", self.str_lower)?;
            }
        }
        if let Some((ref pattern, ref group)) = sk.quoted_value {
            dict.set_item("quoted_value", py_quoted_value(self.py, pattern, group)?)?;
        }
        if let Some(ref er) = sk.escape_replacements {
            if !er.is_empty() {
                dict.set_item("escape_replacements", pylist_of_str_pairs(self.py, er)?)?;
            }
        }
        Ok(dict)
    }

    #[inline]
    fn is_std_raw_source(&mut self, raw_seg: &Bound<'py, PyAny>) -> PyResult<bool> {
        let raw_cls = raw_seg.get_type();
        let key = raw_cls.as_ptr() as usize;
        if let Some(&ok) = self.raw_source_ok.get(&key) {
            return Ok(ok);
        }
        let py = self.py;
        let ok = raw_cls
            .getattr(intern!(py, "normalize"))
            .is_ok_and(|attr| attr.is(&self.raw_normalize))
            && raw_cls
                .getattr(intern!(py, "raw"))
                .is_ok_and(|attr| attr.is(&self.raw_prop))
            && raw_cls
                .getattr(intern!(py, "_get_raw_segment_kwargs"))
                .is_ok_and(|attr| attr.is(&self.raw_get_kwargs));
        self.raw_source_ok.insert(key, ok);
        Ok(ok)
    }

    #[inline]
    fn build_raw_segment(
        &mut self,
        resolved: &ResolvedClass<'py>,
        raw_seg: &Bound<'py, PyAny>,
        raw_span: Option<NodeSpan>,
        sk: &'a SegmentKwargs,
    ) -> PyResult<ChildItem<'py>> {
        let py = self.py;
        if !self.is_std_raw_source(raw_seg)? {
            let result_tuple = PyTuple::new(py, [raw_seg])?;
            let kwargs = self.build_kwargs_dict(sk)?;
            let obj = resolved
                .cls
                .call_method1(intern!(py, "from_result_segments"), (result_tuple, kwargs))?;
            return Ok(ChildItem { obj, span: None });
        }
        let rd = raw_seg
            .getattr(&self.keys.dict_attr)?
            .cast_into::<PyDict>()?;
        let pos_marker = dict_get_req(&rd, &self.keys.pos_marker)?;
        let raw = dict_get_req(&rd, &self.keys.raw)?;
        let raw_upper = dict_get_req(&rd, &self.keys.raw_upper)?;

        let instance_types = self.get_instance_types_tuple(sk.instance_types.as_ref())?;
        let trim_chars: Bound<'py, PyAny> = match sk.trim_chars.as_ref() {
            Some(tc) if !tc.is_empty() => pytuple_of_strs(py, tc)?.into_any(),
            _ => self.py_none.clone(),
        };
        let casefold: Bound<'py, PyAny> = match sk.casefold {
            sqlfluffrs_types::token::CaseFold::None => dict_get_req(&rd, &self.keys.casefold)?,
            sqlfluffrs_types::token::CaseFold::Upper => self.str_upper.clone(),
            sqlfluffrs_types::token::CaseFold::Lower => self.str_lower.clone(),
        };
        let has_qv_override = sk.quoted_value.is_some();
        let has_er_override = sk
            .escape_replacements
            .as_deref()
            .is_some_and(|p| !p.is_empty());
        let quoted_value: Bound<'py, PyAny> = match sk.quoted_value.as_ref() {
            Some((pattern, group)) => py_quoted_value(py, pattern, group)?,
            None => dict_get_req(&rd, &self.keys.quoted_value)?,
        };
        let escape_replacements: Bound<'py, PyAny> = match sk.escape_replacements.as_deref() {
            Some(pairs) if !pairs.is_empty() => pylist_of_str_pairs(py, pairs)?.into_any(),
            _ => dict_get_req(&rd, &self.keys.escape_replacements)?,
        };

        let (seg, d) = self.alloc_instance(&resolved.cls)?;
        let uuid = sqlfluffrs_types::identity::next_id()
            .into_pyobject(py)?
            .into_any();
        d.set_item(&self.keys.pos_marker, &pos_marker)?;
        d.set_item(&self.keys.raw, &raw)?;
        d.set_item(&self.keys.raw_upper, &raw_upper)?;
        d.set_item(&self.keys.segments, &self.empty_tuple)?;
        d.set_item(&self.keys.instance_types, &instance_types)?;
        d.set_item(&self.keys.trim_start, &self.py_none)?;
        d.set_item(&self.keys.trim_chars, &trim_chars)?;
        d.set_item(&self.keys.source_fixes, &self.py_none)?;
        d.set_item(&self.keys.uuid, &uuid)?;
        d.set_item(&self.keys.quoted_value, &quoted_value)?;
        d.set_item(&self.keys.escape_replacements, &escape_replacements)?;
        d.set_item(&self.keys.casefold, &casefold)?;
        // normalize() depends only on quoted_value and escape_replacements, so reuse
        // the source token's pre-normalized _raw_value when neither is overridden.
        let raw_value = if has_qv_override || has_er_override {
            seg.call_method0(intern!(py, "normalize"))?
        } else {
            dict_get_req(&rd, &self.keys.raw_value)?
        };
        d.set_item(&self.keys.raw_value, &raw_value)?;
        // Update code/meta flags to reflect the target class rather than the source token.
        let updated_span = raw_span.map(|mut sp| {
            sp.has_code = resolved.is_code;
            sp.is_code_or_meta = resolved.is_code || resolved.is_meta;
            sp
        });
        Ok(ChildItem {
            obj: seg,
            span: updated_span,
        })
    }

    #[inline]
    fn build_container_segment(
        &self,
        cls: &Bound<'py, PyAny>,
        children: Vec<ChildItem<'py>>,
        is_bracketed: bool,
        can_start_end_non_code: bool,
    ) -> PyResult<ChildItem<'py>> {
        let py = self.py;
        let len = children.len();
        if len == 0 {
            return Err(PyRuntimeError::new_err(
                "Setting segment with a zero length segment set. This shouldn't happen.",
            ));
        }

        let agg_span: Option<NodeSpan> = if self.py_template.is_some() {
            if let Some(first_sp) = children[0].span {
                let mut src_start = first_sp.src_start;
                let mut src_stop = first_sp.src_stop;
                let mut tpl_start = first_sp.tpl_start;
                let mut tpl_stop = first_sp.tpl_stop;
                let mut line_no = first_sp.line_no;
                let mut line_pos = first_sp.line_pos;
                let mut any_code = first_sp.has_code;
                let mut all_have_span = true;
                for c in &children[1..] {
                    if let Some(sp) = c.span {
                        if sp.src_start < src_start {
                            src_start = sp.src_start;
                        }
                        if sp.src_stop > src_stop {
                            src_stop = sp.src_stop;
                        }
                        if sp.tpl_start < tpl_start {
                            tpl_start = sp.tpl_start;
                            line_no = sp.line_no;
                            line_pos = sp.line_pos;
                        }
                        if sp.tpl_stop > tpl_stop {
                            tpl_stop = sp.tpl_stop;
                        }
                        any_code |= sp.has_code;
                    } else {
                        all_have_span = false;
                        break;
                    }
                }
                if all_have_span {
                    Some(NodeSpan {
                        src_start,
                        src_stop,
                        tpl_start,
                        tpl_stop,
                        line_no,
                        line_pos,
                        is_code_or_meta: any_code,
                        has_code: any_code,
                    })
                } else {
                    None
                }
            } else {
                None
            }
        } else {
            None
        };

        // Fall back to Python __init__ if any child lacked a fast span.
        let (Some(span), Some(ref tf)) = (agg_span, &self.py_template) else {
            let result_tuple = PyTuple::new(py, children.into_iter().map(|c| c.obj))?;
            let obj = if is_bracketed {
                let sb = PyTuple::new(py, [result_tuple.get_item(0)?])?;
                let eb = PyTuple::new(py, [result_tuple.get_item(len - 1)?])?;
                cls.call1((result_tuple, sb, eb))?
            } else {
                cls.call1((result_tuple,))?
            };
            return Ok(ChildItem { obj, span: None });
        };

        let first_ok = children[0].span.unwrap().is_code_or_meta;
        let last_ok = children[len - 1].span.unwrap().is_code_or_meta;

        // Reuse frozen PositionMarker for single-child containers.
        let pos_marker = if len == 1 {
            let cd = children[0]
                .obj
                .getattr(&self.keys.dict_attr)?
                .cast_into::<PyDict>()?;
            dict_get_req(&cd, &self.keys.pos_marker)?
        } else {
            self.make_pos_marker(tf, &span)?
        };

        let (seg, d) = self.alloc_instance(cls)?;
        let parent_ref = new_weakref(py, &seg)?;

        if is_bracketed {
            let sb = PyTuple::new(py, [&children[0].obj])?;
            let eb = PyTuple::new(py, [&children[len - 1].obj])?;
            d.set_item(&self.keys.start_bracket, &sb)?;
            d.set_item(&self.keys.end_bracket, &eb)?;
        }

        for (idx, child) in children.iter().enumerate() {
            let cd = child
                .obj
                .getattr(&self.keys.dict_attr)?
                .cast_into::<PyDict>()?;
            let py_idx = idx.into_pyobject(py)?.into_any();
            cd.set_item(&self.keys.parent, &parent_ref)?;
            cd.set_item(&self.keys.parent_idx, &py_idx)?;
        }

        let result_tuple = PyTuple::new(py, children.into_iter().map(|c| c.obj))?;
        let uuid = sqlfluffrs_types::identity::next_id()
            .into_pyobject(py)?
            .into_any();
        d.set_item(&self.keys.pos_marker, &pos_marker)?;
        d.set_item(&self.keys.segments, &result_tuple)?;
        d.set_item(&self.keys.uuid, &uuid)?;

        if !(can_start_end_non_code || (first_ok && last_ok)) {
            seg.call_method0(intern!(py, "validate_non_code_ends"))?;
        }

        Ok(ChildItem {
            obj: seg,
            span: Some(span),
        })
    }

    fn build_frame_triggers(m: &'a MatchResult) -> FrameTriggers<'a> {
        if m.insert_segments.is_empty() {
            let is_sorted = m
                .child_matches
                .windows(2)
                .all(|w| w[0].matched_slice.start <= w[1].matched_slice.start);
            if is_sorted {
                FrameTriggers::Slice(&m.child_matches)
            } else {
                let mut sorted_children: Vec<&'a MatchResult> =
                    m.child_matches.iter().map(|c| c.as_ref()).collect();
                sorted_children.sort_by_key(|c| c.matched_slice.start);
                FrameTriggers::SortedVec(sorted_children)
            }
        } else {
            let mut triggers: Vec<(usize, u8, ApplyTrigger<'a>)> =
                Vec::with_capacity(m.insert_segments.len() + m.child_matches.len());
            for &(idx, meta) in &m.insert_segments {
                triggers.push((idx, 0, ApplyTrigger::Insert(meta)));
            }
            for child in &m.child_matches {
                triggers.push((child.matched_slice.start, 1, ApplyTrigger::Child(child)));
            }
            triggers.sort_by_key(|t| (t.0, t.1));
            FrameTriggers::Merged(triggers.into_iter().map(|(pos, _, t)| (pos, t)).collect())
        }
    }

    fn finalize_container(&mut self, target: ContainerTarget<'a, 'py>) -> PyResult<ChildItem<'py>> {
        let ContainerTarget {
            resolved,
            sk,
            children,
        } = target;
        let item = if resolved.kind == KIND_BASE && segment_kwargs_are_empty(sk) {
            self.build_container_segment(&resolved.cls, children, false, resolved.can_non_code)?
        } else if resolved.kind == KIND_RAW && children.len() == 1 && sk.parse_error.is_none() {
            let child = children.into_iter().next().unwrap();
            self.build_raw_segment(&resolved, &child.obj, child.span, sk)?
        } else if resolved.kind == KIND_BRACKETED
            && children.len() >= 2
            && segment_kwargs_are_empty(sk)
        {
            self.build_container_segment(&resolved.cls, children, true, resolved.can_non_code)?
        } else if resolved.kind == KIND_UNPARSABLE {
            let result_tuple = PyTuple::new(self.py, children.into_iter().map(|c| c.obj))?;
            let expected = sk
                .parse_error
                .as_ref()
                .map(|(msg, _)| msg.as_str())
                .unwrap_or("");
            let obj = resolved
                .cls
                .call1((result_tuple, self.py.None(), expected))?;
            ChildItem { obj, span: None }
        } else {
            let result_tuple = PyTuple::new(self.py, children.into_iter().map(|c| c.obj))?;
            let kwargs = self.build_kwargs_dict(sk)?;
            let obj = resolved
                .cls
                .call_method1("from_result_segments", (result_tuple, kwargs))?;
            ChildItem { obj, span: None }
        };
        self.increment_parse_nodes()?;
        Ok(item)
    }

    /// Return a mutable reference to the active output Vec for the top of the frame stack
    /// (the nearest enclosing container's `children` Vec, or `root_out`).
    #[inline]
    fn active_out<'b>(
        frames: &'b mut [ApplyFrame<'a, 'py>],
        root_out: &'b mut Vec<ChildItem<'py>>,
    ) -> &'b mut Vec<ChildItem<'py>> {
        for frame in frames.iter_mut().rev() {
            if let Some(ref mut target) = frame.target {
                return &mut target.children;
            }
        }
        root_out
    }

    /// Handle a `MatchResult` node either inline (zero-length, leaf raw, or leaf transparent)
    /// or by pushing an iterative frame onto `frames`.
    fn dispatch_node(
        &mut self,
        m: &'a MatchResult,
        frames: &mut Vec<ApplyFrame<'a, 'py>>,
        root_out: &mut Vec<ChildItem<'py>>,
    ) -> PyResult<()> {
        let start = m.matched_slice.start;
        let stop = m.matched_slice.end;

        if start > stop || stop > self.segments.len() {
            return Err(PyAssertionError::new_err(format!(
                "Invalid matched slice ({}, {}) for {} segments",
                start,
                stop,
                self.segments.len()
            )));
        }

        // Zero-length match: only meta inserts are valid.
        if start == stop {
            if m.matched_class.is_some() {
                return Err(PyAssertionError::new_err(
                    "Zero-length MatchResult must not have a matched_class",
                ));
            }
            if !m.child_matches.is_empty() {
                return Err(PyAssertionError::new_err(
                    "Zero-length MatchResult must not have child_matches",
                ));
            }
            for &(idx, meta) in &m.insert_segments {
                if idx != start {
                    return Err(PyAssertionError::new_err(format!(
                        "Tried to insert @{} outside of matched slice ({}, {})",
                        idx, start, stop
                    )));
                }
                self.increment_parse_nodes()?;
                let item = self.build_meta(idx, meta)?;
                Self::active_out(frames, root_out).push(item);
            }
            return Ok(());
        }

        let resolved = match m.matched_class.as_ref() {
            Some(mc) => self.resolve_segment_class(&mc.class_name)?,
            None => None,
        };

        // Transparent wrapper (matched_class is None).
        let Some(resolved) = resolved else {
            if m.child_matches.is_empty() && m.insert_segments.is_empty() {
                let out = Self::active_out(frames, root_out);
                for i in start..stop {
                    self.push_leaf(i, out)?;
                }
                return Ok(());
            }
            frames.push(ApplyFrame {
                stop,
                max_idx: start,
                prev_pos: None,
                triggers: Self::build_frame_triggers(m),
                cursor: 0,
                target: None,
            });
            return Ok(());
        };

        let mc = m.matched_class.as_ref().unwrap();
        let sk = &mc.segment_kwargs;

        // Leaf raw segment fast path (single token, no children, no inserts).
        if resolved.kind == KIND_RAW
            && m.child_matches.is_empty()
            && m.insert_segments.is_empty()
            && stop == start + 1
            && sk.parse_error.is_none()
        {
            let raw_seg = self.segments.get_item(start)?;
            let raw_span = self.leaf_spans.get(start).copied().flatten();
            let item = self.build_raw_segment(&resolved, &raw_seg, raw_span, sk)?;
            self.increment_parse_nodes()?;
            Self::active_out(frames, root_out).push(item);
            return Ok(());
        }

        let cap = if m.child_matches.is_empty() && m.insert_segments.is_empty() {
            stop - start
        } else {
            m.child_matches.len() + m.insert_segments.len() + 2
        };
        frames.push(ApplyFrame {
            stop,
            max_idx: start,
            prev_pos: None,
            triggers: Self::build_frame_triggers(m),
            cursor: 0,
            target: Some(ContainerTarget {
                resolved,
                sk,
                children: Vec::with_capacity(cap),
            }),
        });
        Ok(())
    }

    /// Iteratively materialize the MatchResult tree on a heap-allocated frame stack so
    /// deeply nested SQL cannot overflow the native Rust call stack.
    fn apply_iterative(&mut self, root: &'a MatchResult) -> PyResult<Vec<ChildItem<'py>>> {
        let mut root_out: Vec<ChildItem<'py>> = Vec::with_capacity(4);
        let mut frames: Vec<ApplyFrame<'a, 'py>> = Vec::with_capacity(64);
        self.dispatch_node(root, &mut frames, &mut root_out)?;

        while let Some(top_idx) = frames.len().checked_sub(1) {
            let trig_len = frames[top_idx].triggers.len();
            let cursor = frames[top_idx].cursor;

            if cursor < trig_len {
                let (idx, trigger) = frames[top_idx].triggers.get(cursor);
                frames[top_idx].cursor = cursor + 1;

                let gap_range = if frames[top_idx].prev_pos != Some(idx) {
                    let max_idx = frames[top_idx].max_idx;
                    if idx < max_idx {
                        return Err(PyValueError::new_err(OVERLAP_ERR));
                    }
                    frames[top_idx].prev_pos = Some(idx);
                    if idx > max_idx {
                        frames[top_idx].max_idx = idx;
                        Some(max_idx..idx)
                    } else {
                        None
                    }
                } else {
                    None
                };

                if let Some(range) = gap_range {
                    let out = Self::active_out(&mut frames, &mut root_out);
                    for i in range {
                        self.push_leaf(i, out)?;
                    }
                }

                match trigger {
                    ApplyTrigger::Insert(meta) => {
                        let item = self.build_meta(idx, meta)?;
                        Self::active_out(&mut frames, &mut root_out).push(item);
                    }
                    ApplyTrigger::Child(child) => {
                        frames[top_idx].max_idx = child.matched_slice.end;
                        self.dispatch_node(child, &mut frames, &mut root_out)?;
                    }
                }
            } else {
                let max_idx = frames[top_idx].max_idx;
                let stop = frames[top_idx].stop;
                if max_idx < stop {
                    let out = Self::active_out(&mut frames, &mut root_out);
                    for i in max_idx..stop {
                        self.push_leaf(i, out)?;
                    }
                }
                let finished = frames.pop().unwrap();
                if let Some(target) = finished.target {
                    let item = self.finalize_container(target)?;
                    Self::active_out(&mut frames, &mut root_out).push(item);
                }
            }
        }

        Ok(root_out)
    }
}

/// Materialize a `MatchResult` into a Python `tuple[BaseSegment, ...]` in a single pass.
///
/// Precondition: `tokens[i]` corresponds to `segments[i]` (and its `pos_marker` reflects
/// `segments[i].pos_marker` for the common `Lexer.lex() -> RustParser.parse()` flow).
#[allow(clippy::too_many_arguments)]
pub(super) fn apply_match_result_to_python<'py>(
    root: &MatchResult,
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
    // Pre-extract leaf token spans once in Rust so container position markers can be
    // aggregated bottom-up without reading Python PositionMarker attributes.
    let mut leaf_spans: Vec<Option<NodeSpan>> = Vec::with_capacity(segments.len());
    let mut rs_template: Option<Arc<RsTemplatedFile>> = None;
    let mut spans_valid = py_template.is_some() && tokens.len() == segments.len();
    if spans_valid {
        let mut first_tf_ptr: Option<*const RsTemplatedFile> = None;
        for item in tokens.iter() {
            if let Ok(tok_ref) = item.extract::<PyRef<'_, PyToken>>() {
                let tok = &tok_ref.0;
                if let Some(ref pm) = tok.pos_marker {
                    if pm.working_line_no == 0 || pm.working_line_pos == 0 {
                        spans_valid = false;
                        break;
                    }
                    let tf_ptr = Arc::as_ptr(&pm.templated_file);
                    match first_tf_ptr {
                        None => {
                            first_tf_ptr = Some(tf_ptr);
                            rs_template = Some(Arc::clone(&pm.templated_file));
                        }
                        Some(p) if p != tf_ptr => {
                            spans_valid = false;
                            break;
                        }
                        _ => {}
                    }
                    leaf_spans.push(Some(NodeSpan {
                        src_start: pm.source_slice.start,
                        src_stop: pm.source_slice.stop,
                        tpl_start: pm.templated_slice.start,
                        tpl_stop: pm.templated_slice.stop,
                        line_no: pm.working_line_no,
                        line_pos: pm.working_line_pos,
                        is_code_or_meta: tok.is_code() || tok.is_meta,
                        has_code: tok.is_code(),
                    }));
                } else {
                    leaf_spans.push(None);
                }
            } else {
                spans_valid = false;
                break;
            }
        }
    }
    if !spans_valid {
        leaf_spans.clear();
        rs_template = None;
    }

    let keys = PyDictKeys::new(py);
    let raw_seg_cls = py
        .import(intern!(py, "sqlfluff.core.parser.segments.raw"))?
        .getattr(intern!(py, "RawSegment"))?;
    let raw_normalize = raw_seg_cls.getattr(intern!(py, "normalize"))?;
    let raw_prop = raw_seg_cls.getattr(intern!(py, "raw"))?;
    let raw_get_kwargs = raw_seg_cls.getattr(intern!(py, "_get_raw_segment_kwargs"))?;
    let empty_str = PyString::new(py, "");
    let py_false = false.into_pyobject(py)?.to_owned().into_any();
    let py_none = py.None().into_bound(py);

    let mut ctx = PyApplyCtx {
        py,
        segments,
        leaf_spans,
        rs_template,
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
        empty_tuple: PyTuple::empty(py),
        empty_str,
        py_false,
        py_none,
        keys,
        raw_normalize,
        raw_prop,
        raw_get_kwargs,
        raw_source_ok: HashMap::with_capacity(16),
        local_classes: HashMap::with_capacity(64),
        instance_types_cache: HashMap::with_capacity(32),
        max_parse_nodes,
        parse_nodes: current_parse_nodes,
    };

    let out = ctx.apply_iterative(root)?;
    let result_tuple = PyTuple::new(py, out.into_iter().map(|c| c.obj))?.unbind();
    Ok((result_tuple, ctx.parse_nodes - current_parse_nodes))
}
