use hashbrown::HashMap;
use pyo3::intern;
use pyo3::prelude::*;
use pyo3::types::{PyDict, PyList, PyString, PyTuple};
use uuid::Uuid;

use sqlfluffrs_python::pyo3_helpers::{
    make_py_slice, py_quoted_value, pylist_of_str_pairs, pytuple_of_strs,
};
use sqlfluffrs_python::token::{PySourceFix, PyToken};
use sqlfluffrs_types::token::Token;

const KIND_RAW: u8 = 0;
const KIND_META: u8 = 1;
const KIND_TEMPLATE: u8 = 2;

struct LexDictKeys<'py> {
    dict_attr: Bound<'py, PyString>,
    pos_marker: Bound<'py, PyString>,
    raw: Bound<'py, PyString>,
    raw_upper: Bound<'py, PyString>,
    raw_value: Bound<'py, PyString>,
    segments: Bound<'py, PyString>,
    instance_types: Bound<'py, PyString>,
    trim_start: Bound<'py, PyString>,
    trim_chars: Bound<'py, PyString>,
    source_fixes: Bound<'py, PyString>,
    uuid: Bound<'py, PyString>,
    quoted_value: Bound<'py, PyString>,
    escape_replacements: Bound<'py, PyString>,
    casefold: Bound<'py, PyString>,
    rstoken: Bound<'py, PyString>,
    is_template: Bound<'py, PyString>,
    block_uuid: Bound<'py, PyString>,
    source_str: Bound<'py, PyString>,
    block_type: Bound<'py, PyString>,
    source_slice: Bound<'py, PyString>,
    templated_slice: Bound<'py, PyString>,
    templated_file: Bound<'py, PyString>,
    working_line_no: Bound<'py, PyString>,
    working_line_pos: Bound<'py, PyString>,
}

impl<'py> LexDictKeys<'py> {
    fn new(py: Python<'py>) -> Self {
        Self {
            dict_attr: intern!(py, "__dict__").clone(),
            pos_marker: intern!(py, "pos_marker").clone(),
            raw: intern!(py, "_raw").clone(),
            raw_upper: intern!(py, "_raw_upper").clone(),
            raw_value: intern!(py, "_raw_value").clone(),
            segments: intern!(py, "segments").clone(),
            instance_types: intern!(py, "instance_types").clone(),
            trim_start: intern!(py, "trim_start").clone(),
            trim_chars: intern!(py, "trim_chars").clone(),
            source_fixes: intern!(py, "_source_fixes").clone(),
            uuid: intern!(py, "uuid").clone(),
            quoted_value: intern!(py, "quoted_value").clone(),
            escape_replacements: intern!(py, "escape_replacements").clone(),
            casefold: intern!(py, "casefold").clone(),
            rstoken: intern!(py, "_rstoken").clone(),
            is_template: intern!(py, "is_template").clone(),
            block_uuid: intern!(py, "block_uuid").clone(),
            source_str: intern!(py, "source_str").clone(),
            block_type: intern!(py, "block_type").clone(),
            source_slice: intern!(py, "source_slice").clone(),
            templated_slice: intern!(py, "templated_slice").clone(),
            templated_file: intern!(py, "templated_file").clone(),
            working_line_no: intern!(py, "working_line_no").clone(),
            working_line_pos: intern!(py, "working_line_pos").clone(),
        }
    }
}

enum BuiltToken<'py> {
    /// Segment is completely initialized.
    Ready(Bound<'py, PyAny>),
    /// RawSegment needs `seg.normalize()` run after the `PyToken` borrow is dropped.
    NeedsNormalize(Bound<'py, PyAny>, Bound<'py, PyDict>),
    /// Delegate to `cls.from_rstoken(item, py_template)` after the `PyToken` borrow is dropped.
    Fallback(Bound<'py, PyAny>),
}

struct MaterializeCtx<'a, 'py> {
    py: Python<'py>,
    py_template: &'a Bound<'py, PyAny>,
    pos_marker_cls: &'a Bound<'py, PyAny>,
    obj_new: &'a Bound<'py, PyAny>,
    empty_tuple: Bound<'py, PyTuple>,
    empty_str: Bound<'py, PyString>,
    py_false: Bound<'py, PyAny>,
    py_none: Bound<'py, PyAny>,
    keys: LexDictKeys<'py>,
    instance_types_cache: HashMap<Vec<String>, Bound<'py, PyTuple>>,
    block_uuid_cache: HashMap<Uuid, Bound<'py, PyAny>>,
}

impl<'a, 'py> MaterializeCtx<'a, 'py> {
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
    fn build_pos_marker(&self, tok: &Token) -> PyResult<Bound<'py, PyAny>> {
        let py = self.py;
        let Some(ref pm) = tok.pos_marker else {
            return Ok(self.py_none.clone());
        };
        let src_s = make_py_slice(py, pm.source_slice.start, pm.source_slice.stop)?;
        let tpl_s = make_py_slice(py, pm.templated_slice.start, pm.templated_slice.stop)?;
        if pm.working_line_no > 0 && pm.working_line_pos > 0 {
            let (marker, d) = self.alloc_instance(self.pos_marker_cls)?;
            let ln = pm.working_line_no.into_pyobject(py)?.into_any();
            let lp = pm.working_line_pos.into_pyobject(py)?.into_any();
            d.set_item(&self.keys.source_slice, &src_s)?;
            d.set_item(&self.keys.templated_slice, &tpl_s)?;
            d.set_item(&self.keys.templated_file, self.py_template)?;
            d.set_item(&self.keys.working_line_no, &ln)?;
            d.set_item(&self.keys.working_line_pos, &lp)?;
            Ok(marker)
        } else {
            self.pos_marker_cls.call1((src_s, tpl_s, self.py_template))
        }
    }

    #[inline]
    fn get_instance_types(&mut self, types: &[String]) -> PyResult<Bound<'py, PyTuple>> {
        if types.is_empty() {
            return Ok(self.empty_tuple.clone());
        }
        if let Some(cached) = self.instance_types_cache.get(types) {
            return Ok(cached.clone());
        }
        let tup = pytuple_of_strs(self.py, types)?;
        self.instance_types_cache
            .insert(types.to_vec(), tup.clone());
        Ok(tup)
    }

    #[inline]
    fn get_block_uuid(&mut self, uuid_opt: Option<Uuid>) -> PyResult<Bound<'py, PyAny>> {
        let Some(u) = uuid_opt else {
            return Ok(self.py_none.clone());
        };
        if let Some(cached) = self.block_uuid_cache.get(&u) {
            return Ok(cached.clone());
        }
        let obj = u.into_pyobject(self.py)?.into_any();
        self.block_uuid_cache.insert(u, obj.clone());
        Ok(obj)
    }

    #[inline]
    fn build_raw(
        &mut self,
        cls: &Bound<'py, PyAny>,
        tok: &Token,
        py_tok: &Bound<'py, PyAny>,
    ) -> PyResult<BuiltToken<'py>> {
        let py = self.py;
        let pos_marker = self.build_pos_marker(tok)?;
        let raw_str = tok.raw();
        let py_raw = if raw_str.is_empty() {
            self.empty_str.clone()
        } else {
            PyString::new(py, raw_str)
        };
        let py_raw_upper = if raw_str.is_ascii() {
            if raw_str.bytes().any(|b| b.is_ascii_lowercase()) {
                PyString::new(py, &raw_str.to_ascii_uppercase())
            } else {
                py_raw.clone()
            }
        } else {
            py_raw
                .call_method0(intern!(py, "upper"))?
                .cast_into::<PyString>()?
        };

        let instance_types = self.get_instance_types(&tok.instance_types)?;
        let trim_start: Bound<'py, PyAny> = match tok.trim_start.as_deref() {
            Some(v) if !v.is_empty() => pytuple_of_strs(py, v)?.into_any(),
            _ => self.py_none.clone(),
        };
        let trim_chars: Bound<'py, PyAny> = match tok.trim_chars.as_deref() {
            Some(v) if !v.is_empty() => pytuple_of_strs(py, v)?.into_any(),
            _ => self.py_none.clone(),
        };
        let source_fixes: Bound<'py, PyAny> = match tok.source_fixes.as_deref() {
            Some(v) if !v.is_empty() => {
                PyList::new(py, v.iter().cloned().map(PySourceFix))?.into_any()
            }
            _ => self.py_none.clone(),
        };
        let uuid_val = if tok.uuid != 0 {
            tok.uuid
        } else {
            sqlfluffrs_types::identity::next_id()
        };
        let py_uuid = uuid_val.into_pyobject(py)?.into_any();

        let has_qv = tok.quoted_value().is_some();
        let quoted_value: Bound<'py, PyAny> = match tok.quoted_value() {
            Some((pattern, group)) => py_quoted_value(py, pattern, group)?,
            None => self.py_none.clone(),
        };
        let has_er = tok
            .escape_replacements()
            .is_some_and(|pairs| !pairs.is_empty());
        let escape_replacements: Bound<'py, PyAny> = match tok.escape_replacements() {
            Some(pairs) => pylist_of_str_pairs(py, pairs)?.into_any(),
            None => self.py_none.clone(),
        };

        let (seg, d) = self.alloc_instance(cls)?;
        d.set_item(&self.keys.pos_marker, &pos_marker)?;
        d.set_item(&self.keys.raw, &py_raw)?;
        d.set_item(&self.keys.raw_upper, &py_raw_upper)?;
        d.set_item(&self.keys.segments, &self.empty_tuple)?;
        d.set_item(&self.keys.instance_types, &instance_types)?;
        d.set_item(&self.keys.trim_start, &trim_start)?;
        d.set_item(&self.keys.trim_chars, &trim_chars)?;
        d.set_item(&self.keys.source_fixes, &source_fixes)?;
        d.set_item(&self.keys.uuid, &py_uuid)?;
        d.set_item(&self.keys.quoted_value, &quoted_value)?;
        d.set_item(&self.keys.escape_replacements, &escape_replacements)?;
        d.set_item(&self.keys.casefold, &self.py_none)?;
        d.set_item(&self.keys.rstoken, py_tok)?;
        if has_qv || has_er {
            // Defer seg.normalize() until after PyRef<PyToken> is dropped so callbacks
            // cannot hit a PyO3 borrow conflict.
            Ok(BuiltToken::NeedsNormalize(seg, d))
        } else {
            d.set_item(&self.keys.raw_value, &py_raw)?;
            Ok(BuiltToken::Ready(seg))
        }
    }

    #[inline]
    fn populate_meta_dict(
        &mut self,
        d: &Bound<'py, PyDict>,
        tok: &Token,
        py_tok: &Bound<'py, PyAny>,
    ) -> PyResult<()> {
        let pos_marker = self.build_pos_marker(tok)?;
        let block_uuid = self.get_block_uuid(tok.block_uuid)?;
        let py_uuid = sqlfluffrs_types::identity::next_id()
            .into_pyobject(self.py)?
            .into_any();
        d.set_item(&self.keys.pos_marker, &pos_marker)?;
        d.set_item(&self.keys.raw, &self.empty_str)?;
        d.set_item(&self.keys.raw_upper, &self.empty_str)?;
        d.set_item(&self.keys.segments, &self.empty_tuple)?;
        d.set_item(&self.keys.instance_types, &self.empty_tuple)?;
        d.set_item(&self.keys.trim_start, &self.py_none)?;
        d.set_item(&self.keys.trim_chars, &self.py_none)?;
        d.set_item(&self.keys.source_fixes, &self.py_none)?;
        d.set_item(&self.keys.uuid, &py_uuid)?;
        d.set_item(&self.keys.quoted_value, &self.py_none)?;
        d.set_item(&self.keys.escape_replacements, &self.py_none)?;
        d.set_item(&self.keys.casefold, &self.py_none)?;
        d.set_item(&self.keys.raw_value, &self.empty_str)?;
        d.set_item(&self.keys.is_template, &self.py_false)?;
        d.set_item(&self.keys.block_uuid, &block_uuid)?;
        d.set_item(&self.keys.rstoken, py_tok)?;
        Ok(())
    }

    #[inline]
    fn build_meta(
        &mut self,
        cls: &Bound<'py, PyAny>,
        tok: &Token,
        py_tok: &Bound<'py, PyAny>,
    ) -> PyResult<BuiltToken<'py>> {
        let (seg, d) = self.alloc_instance(cls)?;
        self.populate_meta_dict(&d, tok, py_tok)?;
        Ok(BuiltToken::Ready(seg))
    }

    #[inline]
    fn build_template(
        &mut self,
        cls: &Bound<'py, PyAny>,
        tok: &Token,
        py_tok: &Bound<'py, PyAny>,
    ) -> PyResult<BuiltToken<'py>> {
        let Some(ref src) = tok.source_str else {
            return Ok(BuiltToken::Fallback(cls.clone()));
        };
        let (seg, d) = self.alloc_instance(cls)?;
        let py_src = if src.is_empty() {
            self.empty_str.clone()
        } else {
            PyString::new(self.py, src)
        };
        let py_bt: Bound<'py, PyAny> = match tok.block_type.as_deref() {
            Some("") => self.empty_str.clone().into_any(),
            Some(bt) => PyString::new(self.py, bt).into_any(),
            None => self.py_none.clone(),
        };
        d.set_item(&self.keys.source_str, &py_src)?;
        d.set_item(&self.keys.block_type, &py_bt)?;
        self.populate_meta_dict(&d, tok, py_tok)?;
        Ok(BuiltToken::Ready(seg))
    }
}

pub(crate) fn tokens_to_segments_impl<'py>(
    py: Python<'py>,
    tokens: &Bound<'py, PyAny>,
    py_template: &Bound<'py, PyAny>,
    segment_type_entries: &Bound<'py, PyDict>,
    default_raw_cls: &Bound<'py, PyAny>,
    pos_marker_cls: &Bound<'py, PyAny>,
    obj_new: &Bound<'py, PyAny>,
) -> PyResult<Py<PyTuple>> {
    let iter = tokens.try_iter()?;
    let cap = match tokens.len() {
        Ok(0) => return Ok(PyTuple::empty(py).unbind()),
        Ok(n) => n,
        Err(_) => 0,
    };

    // Copy the small (~20-entry) type dispatch table once into a Rust HashMap so the
    // per-token loop avoids Python dict hashing and string allocation.
    let mut type_map: HashMap<String, (Bound<'py, PyAny>, u8)> =
        HashMap::with_capacity(segment_type_entries.len());
    for (k, v) in segment_type_entries.iter() {
        let key: String = k.extract()?;
        let tup = v.cast::<PyTuple>()?;
        let cls = tup.get_item(0)?;
        let kind: u8 = tup.get_item(1)?.extract()?;
        type_map.insert(key, (cls, kind));
    }

    let mut out: Vec<Bound<'py, PyAny>> = Vec::with_capacity(cap);
    let mut ctx = MaterializeCtx {
        py,
        py_template,
        pos_marker_cls,
        obj_new,
        empty_tuple: PyTuple::empty(py),
        empty_str: PyString::new(py, ""),
        py_false: false.into_pyobject(py)?.to_owned().into_any(),
        py_none: py.None().into_bound(py),
        keys: LexDictKeys::new(py),
        instance_types_cache: HashMap::with_capacity(16),
        block_uuid_cache: HashMap::with_capacity(32),
    };

    for item_res in iter {
        let item = item_res?;
        // Scope PyRef<PyToken> tightly so it is dropped before any Python callback
        // (from_rstoken / normalize) runs on the token.
        let built: Option<BuiltToken<'py>> =
            if let Ok(tok_ref) = item.extract::<PyRef<'_, PyToken>>() {
                let tok = &tok_ref.0;
                let (cls, kind) = match type_map.get(tok.token_type.as_ref()) {
                    Some((c, k)) => (c, *k),
                    None => (default_raw_cls, KIND_RAW),
                };
                let res = match kind {
                    KIND_RAW => ctx.build_raw(cls, tok, &item)?,
                    KIND_META => ctx.build_meta(cls, tok, &item)?,
                    KIND_TEMPLATE => ctx.build_template(cls, tok, &item)?,
                    _ => BuiltToken::Fallback(cls.clone()),
                };
                Some(res)
            } else {
                None
            };

        let seg = match built {
            Some(BuiltToken::Ready(seg)) => seg,
            Some(BuiltToken::NeedsNormalize(seg, d)) => {
                let raw_value = seg.call_method0(intern!(py, "normalize"))?;
                d.set_item(&ctx.keys.raw_value, &raw_value)?;
                seg
            }
            Some(BuiltToken::Fallback(cls)) => {
                cls.call_method1(intern!(py, "from_rstoken"), (&item, py_template))?
            }
            None => {
                // Non-RsToken fallback (e.g. Mock objects in unit tests).
                let tok_type_attr = item.getattr(intern!(py, "type"))?;
                let cls = match tok_type_attr.extract::<String>() {
                    Ok(tok_type) => match type_map.get(tok_type.as_str()) {
                        Some((c, _)) => c,
                        None => default_raw_cls,
                    },
                    Err(_) => default_raw_cls,
                };
                cls.call_method1(intern!(py, "from_rstoken"), (&item, py_template))?
            }
        };
        out.push(seg);
    }

    Ok(PyTuple::new(py, out)?.unbind())
}
