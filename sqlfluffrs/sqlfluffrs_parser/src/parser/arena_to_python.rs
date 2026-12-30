//! Fast single-pass materialization of an immutable [`Arena`] into a full
//! Python `BaseSegment` tree.
//!
//! Exploits the arena's pre-order invariant (`parent.index() < child.index()`)
//! to build the entire Python tree bottom-up in a single reverse linear loop
//! (`(0..arena.len()).rev()`) with zero recursion stack, using direct
//! `object.__new__` + `__dict__` population (mirroring `python_apply.rs`).

use hashbrown::HashMap;
use pyo3::exceptions::PyRuntimeError;
use pyo3::intern;
use pyo3::prelude::*;
use pyo3::types::{PyDict, PyString, PyTuple, PyWeakrefReference};

use sqlfluffrs_python::pyo3_helpers::{make_py_slice, pylist_of_str_pairs, pytuple_of_strs};
use sqlfluffrs_types::token::CaseFold;
use sqlfluffrs_types::PositionMarker;

use super::arena::{Arena, ArenaKind, ArenaMeta, ClassId, NodeId};

const KIND_BRACKETED: u8 = 2;
const KIND_CUSTOM: u8 = 4;

struct PyDictKeys<'py> {
    dict_attr: Bound<'py, PyString>,
    pos_marker: Bound<'py, PyString>,
    segments: Bound<'py, PyString>,
    uuid: Bound<'py, PyString>,
    parent: Bound<'py, PyString>,
    parent_idx: Bound<'py, PyString>,
    start_bracket: Bound<'py, PyString>,
    end_bracket: Bound<'py, PyString>,
    file_path: Bound<'py, PyString>,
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
            file_path: intern!(py, "_file_path").clone(),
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

#[derive(Clone)]
struct ResolvedClass<'py> {
    cls: Bound<'py, PyAny>,
    kind: u8,
    has_std_normalize: bool,
}

struct MaterializeCtx<'a, 'py> {
    py: Python<'py>,
    py_template: Option<&'a Bound<'py, PyAny>>,
    pos_marker_cls: &'a Bound<'py, PyAny>,
    obj_new: &'a Bound<'py, PyAny>,
    class_cache: &'a Bound<'py, PyDict>,
    resolve_class: &'a Bound<'py, PyAny>,
    indent_cls: &'a Bound<'py, PyAny>,
    implicit_indent_cls: &'a Bound<'py, PyAny>,
    dedent_cls: &'a Bound<'py, PyAny>,
    end_of_file_cls: &'a Bound<'py, PyAny>,
    template_seg_cls: &'a Bound<'py, PyAny>,
    template_loop_cls: &'a Bound<'py, PyAny>,
    unparsable_cls: &'a Bound<'py, PyAny>,
    uuid_cls: &'a Bound<'py, PyAny>,
    str_upper: &'a Bound<'py, PyAny>,
    str_lower: &'a Bound<'py, PyAny>,
    raw_normalize: Bound<'py, PyAny>,
    empty_tuple: Bound<'py, PyTuple>,
    empty_str: Bound<'py, PyString>,
    py_false: Bound<'py, PyAny>,
    py_true: Bound<'py, PyAny>,
    py_none: Bound<'py, PyAny>,
    keys: PyDictKeys<'py>,
    class_by_id: HashMap<ClassId, ResolvedClass<'py>>,
    inst_types_by_id: HashMap<ClassId, Bound<'py, PyTuple>>,
    block_uuid_cache: HashMap<u128, Bound<'py, PyAny>>,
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
    fn make_pos_marker(&self, pm: Option<&PositionMarker>) -> PyResult<Bound<'py, PyAny>> {
        let (Some(pm), Some(tf)) = (pm, self.py_template) else {
            return Ok(self.py_none.clone());
        };
        let py = self.py;
        let (obj, d) = self.alloc_instance(self.pos_marker_cls)?;
        let src_s = make_py_slice(py, pm.source_slice.start, pm.source_slice.stop)?;
        let tpl_s = make_py_slice(py, pm.templated_slice.start, pm.templated_slice.stop)?;
        let ln = pm.working_line_no.into_pyobject(py)?.into_any();
        let lp = pm.working_line_pos.into_pyobject(py)?.into_any();
        d.set_item(&self.keys.source_slice, &src_s)?;
        d.set_item(&self.keys.templated_slice, &tpl_s)?;
        d.set_item(&self.keys.templated_file, tf)?;
        d.set_item(&self.keys.working_line_no, &ln)?;
        d.set_item(&self.keys.working_line_pos, &lp)?;
        Ok(obj)
    }

    fn resolve_class_for_id(
        &mut self,
        class_id: ClassId,
        class_name: &str,
    ) -> PyResult<ResolvedClass<'py>> {
        if let Some(cached) = self.class_by_id.get(&class_id) {
            return Ok(cached.clone());
        }
        let py = self.py;
        let entry = match self.class_cache.get_item(class_name)? {
            Some(v) => v,
            None => self.resolve_class.call1((class_name,))?,
        };
        if entry.is_none() {
            return Err(PyRuntimeError::new_err(format!(
                "Unable to resolve segment class {class_name:?} during arena materialization"
            )));
        }
        let tup = entry.cast::<PyTuple>()?;
        let cls = tup.get_item(0)?;
        let kind: u8 = tup.get_item(1)?.extract()?;
        let has_std_normalize = cls
            .getattr(intern!(py, "normalize"))
            .is_ok_and(|attr| attr.is(&self.raw_normalize));
        let resolved = ResolvedClass {
            cls,
            kind,
            has_std_normalize,
        };
        self.class_by_id.insert(class_id, resolved.clone());
        Ok(resolved)
    }

    fn get_instance_types_tuple(
        &mut self,
        class_id: ClassId,
        arena: &Arena,
        node_id: NodeId,
    ) -> PyResult<Bound<'py, PyTuple>> {
        if let Some(cached) = self.inst_types_by_id.get(&class_id) {
            return Ok(cached.clone());
        }
        let inst = arena.instance_types_arc(node_id);
        let tup = if inst.is_empty() {
            self.empty_tuple.clone()
        } else {
            pytuple_of_strs(self.py, &inst)?
        };
        self.inst_types_by_id.insert(class_id, tup.clone());
        Ok(tup)
    }

    fn get_block_uuid(&mut self, block_id: Option<u128>) -> PyResult<Bound<'py, PyAny>> {
        let Some(u) = block_id else {
            return Ok(self.py_none.clone());
        };
        if let Some(cached) = self.block_uuid_cache.get(&u) {
            return Ok(cached.clone());
        }
        let py = self.py;
        let kwargs = PyDict::new(py);
        kwargs.set_item(intern!(py, "int"), u)?;
        let obj = self.uuid_cls.call((), Some(&kwargs))?;
        self.block_uuid_cache.insert(u, obj.clone());
        Ok(obj)
    }

    fn build_meta_indent_or_dedent(
        &mut self,
        cls: &Bound<'py, PyAny>,
        pos_marker: &Bound<'py, PyAny>,
        is_template: bool,
        block_uuid: Option<u128>,
    ) -> PyResult<Bound<'py, PyAny>> {
        let py = self.py;
        let py_bu = self.get_block_uuid(block_uuid)?;
        let (seg, d) = self.alloc_instance(cls)?;
        let uuid = sqlfluffrs_types::identity::next_id()
            .into_pyobject(py)?
            .into_any();
        let py_is_tpl = if is_template {
            &self.py_true
        } else {
            &self.py_false
        };
        d.set_item(&self.keys.pos_marker, pos_marker)?;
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
        d.set_item(&self.keys.is_template, py_is_tpl)?;
        d.set_item(&self.keys.block_uuid, &py_bu)?;
        Ok(seg)
    }
}

#[allow(clippy::too_many_arguments)]
pub(crate) fn materialize_arena_to_python<'py>(
    py: Python<'py>,
    arena: &Arena,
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
    if arena.is_empty() {
        return Err(PyRuntimeError::new_err("Cannot materialize an empty Arena"));
    }

    let raw_mod = py.import("sqlfluff.core.parser.segments.raw")?;
    let raw_seg_cls = raw_mod.getattr("RawSegment")?;
    let raw_normalize = raw_seg_cls.getattr(intern!(py, "normalize"))?;

    let mut ctx = MaterializeCtx {
        py,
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
        raw_normalize,
        empty_tuple: PyTuple::empty(py),
        empty_str: PyString::new(py, ""),
        py_false: false.into_pyobject(py)?.to_owned().into_any(),
        py_true: true.into_pyobject(py)?.to_owned().into_any(),
        py_none: py.None().into_bound(py),
        keys: PyDictKeys::new(py),
        class_by_id: HashMap::new(),
        inst_types_by_id: HashMap::new(),
        block_uuid_cache: HashMap::new(),
    };

    let n = arena.len();
    let root_id = arena.root();
    let mut objs: Vec<Option<Bound<'py, PyAny>>> = vec![None; n];

    // Pre-order invariant guarantees every child has index > parent.index(),
    // so iterating in reverse visits every child before its parent.
    for idx in (0..n).rev() {
        let id = NodeId(idx as u32);
        let obj = match arena.kind(id) {
            ArenaKind::Raw {
                class_id,
                raw,
                kwargs,
            } => {
                let class_name = arena.segment_class(id).unwrap_or("RawSegment");
                let resolved = ctx.resolve_class_for_id(*class_id, class_name)?;
                let pos_marker = ctx.make_pos_marker(arena.pos_marker_ref(id))?;
                let py_raw = PyString::new(py, raw);
                let py_raw_upper = PyString::new(py, &raw.to_uppercase());
                let inst_types = ctx.get_instance_types_tuple(*class_id, arena, id)?;

                let (
                    trim_start,
                    trim_chars,
                    quoted_value,
                    escape_replacements,
                    casefold,
                    need_norm,
                ) = if let Some(kw) = kwargs.as_deref() {
                    let ts = match kw.trim_start.as_deref() {
                        Some(v) if !v.is_empty() => pytuple_of_strs(py, v)?.into_any(),
                        _ => ctx.py_none.clone(),
                    };
                    let tc = match kw.trim_chars.as_deref() {
                        Some(v) if !v.is_empty() => pytuple_of_strs(py, v)?.into_any(),
                        _ => ctx.py_none.clone(),
                    };
                    let (qv, has_qv) = match kw.quoted_value.as_ref() {
                        Some((pat, grp)) => {
                            let py_pat = PyString::new(py, pat).into_any();
                            let py_grp = match grp.parse::<usize>() {
                                Ok(n) => n.into_pyobject(py)?.into_any(),
                                Err(_) => PyString::new(py, grp).into_any(),
                            };
                            (PyTuple::new(py, [py_pat, py_grp])?.into_any(), true)
                        }
                        None => (ctx.py_none.clone(), false),
                    };
                    let (er, has_er) = match kw.escape_replacements.as_deref() {
                        Some(pairs) if !pairs.is_empty() => {
                            (pylist_of_str_pairs(py, pairs)?.into_any(), true)
                        }
                        _ => (ctx.py_none.clone(), false),
                    };
                    let cf = match kw.casefold {
                        CaseFold::None => ctx.py_none.clone(),
                        CaseFold::Upper => ctx.str_upper.clone(),
                        CaseFold::Lower => ctx.str_lower.clone(),
                    };
                    (ts, tc, qv, er, cf, has_qv || has_er)
                } else {
                    (
                        ctx.py_none.clone(),
                        ctx.py_none.clone(),
                        ctx.py_none.clone(),
                        ctx.py_none.clone(),
                        ctx.py_none.clone(),
                        false,
                    )
                };

                let (seg, d) = ctx.alloc_instance(&resolved.cls)?;
                let uuid = sqlfluffrs_types::identity::next_id()
                    .into_pyobject(py)?
                    .into_any();
                d.set_item(&ctx.keys.pos_marker, &pos_marker)?;
                d.set_item(&ctx.keys.raw, &py_raw)?;
                d.set_item(&ctx.keys.raw_upper, &py_raw_upper)?;
                d.set_item(&ctx.keys.segments, &ctx.empty_tuple)?;
                d.set_item(&ctx.keys.instance_types, &inst_types)?;
                d.set_item(&ctx.keys.trim_start, &trim_start)?;
                d.set_item(&ctx.keys.trim_chars, &trim_chars)?;
                d.set_item(&ctx.keys.source_fixes, &ctx.py_none)?;
                d.set_item(&ctx.keys.uuid, &uuid)?;
                d.set_item(&ctx.keys.quoted_value, &quoted_value)?;
                d.set_item(&ctx.keys.escape_replacements, &escape_replacements)?;
                d.set_item(&ctx.keys.casefold, &casefold)?;
                let raw_value: Bound<'py, PyAny> = if need_norm || !resolved.has_std_normalize {
                    seg.call_method0(intern!(py, "normalize"))?
                } else {
                    py_raw.into_any()
                };
                d.set_item(&ctx.keys.raw_value, &raw_value)?;
                seg
            }
            ArenaKind::Meta {
                meta_type,
                block_uuid,
            } => {
                let pos_marker = ctx.make_pos_marker(arena.pos_marker_ref(id))?;
                let block_id = block_uuid.as_deref().copied();
                match meta_type {
                    ArenaMeta::EndOfFile => ctx.end_of_file_cls.call1((&pos_marker,))?,
                    ArenaMeta::Indent { is_implicit: true } => ctx.build_meta_indent_or_dedent(
                        ctx.implicit_indent_cls,
                        &pos_marker,
                        false,
                        block_id,
                    )?,
                    ArenaMeta::Indent { is_implicit: false } => ctx.build_meta_indent_or_dedent(
                        ctx.indent_cls,
                        &pos_marker,
                        block_id.is_some(),
                        block_id,
                    )?,
                    ArenaMeta::Dedent { .. } => ctx.build_meta_indent_or_dedent(
                        ctx.dedent_cls,
                        &pos_marker,
                        block_id.is_some(),
                        block_id,
                    )?,
                    ArenaMeta::TemplateLoop => {
                        let py_bu = ctx.get_block_uuid(block_id)?;
                        ctx.template_loop_cls
                            .call1((&pos_marker, &ctx.py_none, &py_bu))?
                    }
                    ArenaMeta::Template(boxed) => {
                        let (source_str, block_type) = boxed.as_ref();
                        let py_bu = ctx.get_block_uuid(block_id)?;
                        ctx.template_seg_cls.call1((
                            &pos_marker,
                            source_str.as_str(),
                            block_type.as_str(),
                            &ctx.py_none,
                            &py_bu,
                        ))?
                    }
                }
            }
            ArenaKind::Segment { class_id } => {
                let class_name = arena.segment_class(id).unwrap_or("BaseSegment");
                let resolved = ctx.resolve_class_for_id(*class_id, class_name)?;
                let child_ids = arena.children(id);
                let mut child_objs: Vec<Bound<'py, PyAny>> = Vec::with_capacity(child_ids.len());
                for &cid in child_ids {
                    if let Some(cobj) = objs[cid.index()].take() {
                        child_objs.push(cobj);
                    }
                }
                let result_tuple = PyTuple::new(py, &child_objs)?;
                if resolved.kind == KIND_CUSTOM && id != root_id {
                    let empty_kwargs = PyDict::new(py);
                    resolved.cls.call_method1(
                        pyo3::intern!(py, "from_result_segments"),
                        (&result_tuple, &empty_kwargs),
                    )?
                } else {
                    let (seg, d) = ctx.alloc_instance(&resolved.cls)?;
                    let parent_ref = PyWeakrefReference::new(&seg)?.into_any();
                    let len = child_objs.len();
                    if resolved.kind == KIND_BRACKETED && len >= 2 {
                        let sb = PyTuple::new(py, [&child_objs[0]])?;
                        let eb = PyTuple::new(py, [&child_objs[len - 1]])?;
                        d.set_item(&ctx.keys.start_bracket, &sb)?;
                        d.set_item(&ctx.keys.end_bracket, &eb)?;
                    }
                    for (cidx, child) in child_objs.iter().enumerate() {
                        let cd = child.getattr(&ctx.keys.dict_attr)?.cast_into::<PyDict>()?;
                        let py_idx = cidx.into_pyobject(py)?.into_any();
                        cd.set_item(&ctx.keys.parent, &parent_ref)?;
                        cd.set_item(&ctx.keys.parent_idx, &py_idx)?;
                    }
                    // Reuse child's PositionMarker for single-child containers only
                    // when the container and its sole child share the exact same
                    // position marker (after arena_fix or leaf-edit batches, an
                    // edited leaf's slice may collapse to a zero-width point while
                    // its single-child container keeps the original span).
                    let pos_marker = if len == 1
                        && match (arena.pos_marker_ref(id), arena.pos_marker_ref(child_ids[0])) {
                            (Some(p), Some(c)) => {
                                p.source_slice == c.source_slice
                                    && p.templated_slice == c.templated_slice
                                    && p.working_line_no == c.working_line_no
                                    && p.working_line_pos == c.working_line_pos
                            }
                            _ => false,
                        } {
                        let cd = child_objs[0]
                            .getattr(&ctx.keys.dict_attr)?
                            .cast_into::<PyDict>()?;
                        match cd.get_item(&ctx.keys.pos_marker)? {
                            Some(pm) => pm,
                            None => ctx.make_pos_marker(arena.pos_marker_ref(id))?,
                        }
                    } else {
                        ctx.make_pos_marker(arena.pos_marker_ref(id))?
                    };
                    let uuid = sqlfluffrs_types::identity::next_id()
                        .into_pyobject(py)?
                        .into_any();
                    d.set_item(&ctx.keys.pos_marker, &pos_marker)?;
                    d.set_item(&ctx.keys.segments, &result_tuple)?;
                    d.set_item(&ctx.keys.uuid, &uuid)?;
                    if id == root_id {
                        let py_fname = match fname {
                            Some(f) => PyString::new(py, f).into_any(),
                            None => ctx.py_none.clone(),
                        };
                        d.set_item(&ctx.keys.file_path, &py_fname)?;
                    }
                    seg
                }
            }
            ArenaKind::Unparsable { expected } => {
                let child_ids = arena.children(id);
                let mut child_objs: Vec<Bound<'py, PyAny>> = Vec::with_capacity(child_ids.len());
                for &cid in child_ids {
                    if let Some(cobj) = objs[cid.index()].take() {
                        child_objs.push(cobj);
                    }
                }
                let result_tuple = PyTuple::new(py, child_objs)?;
                let pos_marker = ctx.make_pos_marker(arena.pos_marker_ref(id))?;
                ctx.unparsable_cls
                    .call1((result_tuple, pos_marker, expected.as_str()))?
            }
            ArenaKind::Empty => continue,
        };
        objs[idx] = Some(obj);
    }

    objs[root_id.index()]
        .take()
        .ok_or_else(|| PyRuntimeError::new_err("Root node was not materialized"))
}
