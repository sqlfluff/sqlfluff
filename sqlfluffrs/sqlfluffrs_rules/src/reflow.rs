//! The reflow sequence (Python's `ReflowSequence.from_root`): depth map,
//! per-block layout config and the block/point elements, built over the arena.
//!
//! Nothing lints from it yet; the reflow rules build on it.

use std::collections::HashMap;
use std::rc::Rc;
use std::sync::Arc;

use sqlfluffrs_parser::{Arena, NodeId};

/// `[sqlfluff:layout:type:<type>]` for one segment type.
#[derive(Default, Clone)]
pub struct TypeConfig {
    pub spacing_before: Option<String>,
    pub spacing_after: Option<String>,
    pub spacing_within: Option<String>,
    pub line_position: Option<String>,
    pub keyword_line_position: Option<String>,
    pub keyword_line_position_exclusions: Option<String>,
}

pub struct ReflowConfig {
    pub types: HashMap<String, TypeConfig>,
}

impl ReflowConfig {
    pub fn from_layout(layout: HashMap<String, HashMap<String, String>>) -> Self {
        let types = layout
            .into_iter()
            .map(|(seg_type, mut cfg)| {
                let mut take = |k: &str| cfg.remove(k).filter(|v| !v.is_empty());
                let tc = TypeConfig {
                    spacing_before: take("spacing_before"),
                    spacing_after: take("spacing_after"),
                    spacing_within: take("spacing_within"),
                    line_position: take("line_position"),
                    keyword_line_position: take("keyword_line_position"),
                    keyword_line_position_exclusions: take("keyword_line_position_exclusions"),
                };
                (seg_type, tc)
            })
            .collect();
        ReflowConfig { types }
    }
}

/// Python's `BlockConfig`.
#[derive(Clone)]
pub struct BlockConfig {
    pub spacing_before: String,
    pub spacing_after: String,
    pub spacing_within: Option<String>,
    pub line_position: Option<String>,
    pub keyword_line_position: Option<String>,
    pub keyword_line_position_exclusions: Vec<String>,
}

impl Default for BlockConfig {
    fn default() -> Self {
        BlockConfig {
            spacing_before: "single".into(),
            spacing_after: "single".into(),
            spacing_within: None,
            line_position: None,
            keyword_line_position: None,
            keyword_line_position_exclusions: Vec::new(),
        }
    }
}

impl BlockConfig {
    /// `BlockConfig.incorporate(config=...)`.
    fn incorporate(&mut self, c: &TypeConfig) {
        if let Some(v) = &c.spacing_before {
            self.spacing_before.clone_from(v);
        }
        if let Some(v) = &c.spacing_after {
            self.spacing_after.clone_from(v);
        }
        if c.spacing_within.is_some() {
            self.spacing_within.clone_from(&c.spacing_within);
        }
        if c.line_position.is_some() {
            self.line_position.clone_from(&c.line_position);
        }
        if c.keyword_line_position.is_some() {
            self.keyword_line_position
                .clone_from(&c.keyword_line_position);
        }
        if let Some(v) = &c.keyword_line_position_exclusions {
            self.keyword_line_position_exclusions = v
                .split(',')
                .map(|s| s.trim().to_string())
                .filter(|s| !s.is_empty())
                .collect();
        }
    }
}

#[derive(Clone, Copy, PartialEq)]
pub enum PosType {
    None,
    Solo,
    Start,
    End,
}

/// Python's `StackPosition`.
#[derive(Clone, Copy)]
pub struct StackPosition {
    pub idx: u32,
    pub len: u32,
    pub ty: PosType,
}

/// Python's `DepthInfo`. `positions[i]` is the position, within `stack[i]`,
/// of the child on the path to this raw. Siblings share `stack`.
#[derive(Clone)]
pub struct DepthInfo {
    pub stack: Rc<[NodeId]>,
    pub stack_class_types: Rc<[Arc<Vec<String>>]>,
    pub positions: Vec<StackPosition>,
}

#[derive(Clone)]
pub struct Block {
    pub segment: NodeId,
    pub config: BlockConfig,
    pub depth_info: DepthInfo,
    /// (stack index, value) for each ancestor that configures it.
    pub stack_spacing_configs: Vec<(u32, String)>,
    pub line_position_configs: Vec<(u32, String)>,
    pub keyword_line_position_configs: Vec<(u32, String)>,
    pub keyword_line_position_exclusions_configs: Vec<(u32, Vec<String>)>,
}

#[derive(Clone)]
pub struct Point {
    pub segments: Vec<NodeId>,
    pub impulse: i32,
    pub trough: i32,
    pub implicit_indents: Vec<i32>,
}

#[derive(Clone)]
pub enum Element {
    Block(Box<Block>),
    Point(Point),
}

pub struct ReflowSequence {
    pub elements: Vec<Element>,
    /// Depth info for every raw, in raw order (Python's `DepthMap`).
    pub depth_map: Vec<(NodeId, DepthInfo)>,
}

struct Builder<'a> {
    arena: &'a Arena,
    config: &'a ReflowConfig,
    code: HashMap<NodeId, bool>,
    /// Python's `get_parent_block_config` cache, per ancestor node.
    parent_cfg: HashMap<NodeId, Option<Rc<BlockConfig>>>,
    depth_map: Vec<(NodeId, DepthInfo)>,
}

impl<'a> Builder<'a> {
    /// `is_code`, memoised (the arena recomputes it for containers).
    fn is_code(&mut self, id: NodeId) -> bool {
        if let Some(&c) = self.code.get(&id) {
            return c;
        }
        let kids = self.arena.children(id);
        let c = if kids.is_empty() {
            self.arena.is_code(id)
        } else {
            let mut any = false;
            for &k in kids {
                // Visit all, so every child is memoised.
                any |= self.is_code(k);
            }
            any
        };
        self.code.insert(id, c);
        c
    }

    /// `DepthMap.from_parent`.
    fn walk(
        &mut self,
        node: NodeId,
        stack: &Rc<[NodeId]>,
        class_types: &Rc<[Arc<Vec<String>>]>,
        positions: &mut Vec<StackPosition>,
    ) {
        let arena = self.arena;
        let kids = arena.children(node);
        let mut first_code = None;
        let mut last_code = None;
        let mut n_code = 0;
        for (i, &k) in kids.iter().enumerate() {
            if self.is_code(k) {
                n_code += 1;
                first_code.get_or_insert(i);
                last_code = Some(i);
            }
        }
        for (i, &child) in kids.iter().enumerate() {
            let ty = if n_code == 1 {
                PosType::Solo
            } else if Some(i) == first_code {
                PosType::Start
            } else if Some(i) == last_code {
                PosType::End
            } else {
                PosType::None
            };
            positions.push(StackPosition {
                idx: i as u32,
                len: kids.len() as u32,
                ty,
            });
            if arena.children(child).is_empty() {
                self.depth_map.push((
                    child,
                    DepthInfo {
                        stack: stack.clone(),
                        stack_class_types: class_types.clone(),
                        positions: positions.clone(),
                    },
                ));
            } else {
                let child_stack: Rc<[NodeId]> = stack
                    .iter()
                    .copied()
                    .chain(std::iter::once(child))
                    .collect();
                let child_ct: Rc<[Arc<Vec<String>>]> = class_types
                    .iter()
                    .cloned()
                    .chain(std::iter::once(arena.class_types(child)))
                    .collect();
                self.walk(child, &child_stack, &child_ct, positions);
            }
            positions.pop();
        }
    }

    /// `ReflowConfig.get_parent_block_config`: `None` when nothing is configured.
    fn parent_block_config(
        &mut self,
        node: NodeId,
        class_types: &[String],
    ) -> Option<Rc<BlockConfig>> {
        if let Some(c) = self.parent_cfg.get(&node) {
            return c.clone();
        }
        let mut cfg: Option<BlockConfig> = None;
        for t in class_types {
            if let Some(tc) = self.config.types.get(t) {
                cfg.get_or_insert_with(BlockConfig::default).incorporate(tc);
            }
        }
        let cfg = cfg.map(Rc::new);
        self.parent_cfg.insert(node, cfg.clone());
        cfg
    }

    /// `ReflowBlock.from_config`.
    fn block(&mut self, seg: NodeId, depth_info: DepthInfo) -> Block {
        let types = &self.config.types;
        // `ReflowConfig.get_block_config`.
        let mut config = BlockConfig::default();
        let (mut parent_start, mut parent_end) = (true, true);
        for i in (0..depth_info.stack.len()).rev() {
            let ty = depth_info.positions[i].ty;
            if !matches!(ty, PosType::Solo | PosType::Start) {
                parent_start = false;
            }
            if !matches!(ty, PosType::Solo | PosType::End) {
                parent_end = false;
            }
            if !(parent_start || parent_end) {
                break;
            }
            for t in depth_info.stack_class_types[i].iter() {
                if let Some(tc) = types.get(t) {
                    if parent_start {
                        if let Some(v) = &tc.spacing_before {
                            config.spacing_before.clone_from(v);
                        }
                    }
                    if parent_end {
                        if let Some(v) = &tc.spacing_after {
                            config.spacing_after.clone_from(v);
                        }
                    }
                }
            }
        }
        for t in self.arena.class_types(seg).iter() {
            if let Some(tc) = types.get(t) {
                config.incorporate(tc);
            }
        }

        let mut block = Block {
            segment: seg,
            config,
            stack_spacing_configs: Vec::new(),
            line_position_configs: Vec::new(),
            keyword_line_position_configs: Vec::new(),
            keyword_line_position_exclusions_configs: Vec::new(),
            depth_info,
        };
        for i in 0..block.depth_info.stack.len() {
            let node = block.depth_info.stack[i];
            let ct = block.depth_info.stack_class_types[i].clone();
            let Some(cfg) = self.parent_block_config(node, &ct) else {
                continue;
            };
            let i = i as u32;
            if let Some(v) = &cfg.spacing_within {
                block.stack_spacing_configs.push((i, v.clone()));
            }
            if let Some(v) = &cfg.line_position {
                block.line_position_configs.push((i, v.clone()));
            }
            if let Some(v) = &cfg.keyword_line_position {
                block.keyword_line_position_configs.push((i, v.clone()));
            }
            if !cfg.keyword_line_position_exclusions.is_empty() {
                block
                    .keyword_line_position_exclusions_configs
                    .push((i, cfg.keyword_line_position_exclusions.clone()));
            }
        }
        block
    }
}

/// `ReflowPoint._generate_indent_stats`.
fn point(arena: &Arena, segments: Vec<NodeId>) -> Point {
    let (mut trough, mut sum, mut implicit) = (0, 0, Vec::new());
    for &seg in &segments {
        if let Some(is_implicit) = arena.is_implicit(seg) {
            sum += if arena.is_type(seg, "dedent") { -1 } else { 1 };
            if is_implicit {
                implicit.push(sum);
            }
        }
        if sum < trough {
            trough = sum;
        }
    }
    Point {
        segments,
        impulse: sum,
        trough,
        implicit_indents: implicit,
    }
}

/// Is this raw point-like: whitespace, newline, indent, or a literal
/// placeholder that consumed only whitespace.
fn is_point_segment(arena: &Arena, seg: NodeId) -> bool {
    if arena.is_type(seg, "whitespace")
        || arena.is_type(seg, "newline")
        || arena.is_type(seg, "indent")
    {
        return true;
    }
    match arena.source_str(seg) {
        Some(src) if arena.block_type(seg).as_deref() == Some("literal") => {
            !src.is_empty() && src.chars().all(py_isspace)
        }
        _ => false,
    }
}

/// Python's `str.isspace` for one char: Rust's `White_Space` plus the
/// information separators U+001C to U+001F.
fn py_isspace(c: char) -> bool {
    c.is_whitespace() || ('\u{1c}'..='\u{1f}').contains(&c)
}

/// `ReflowSequence.from_root`.
pub fn build(arena: &Arena, config: &ReflowConfig) -> ReflowSequence {
    let root = arena.root();
    let mut b = Builder {
        arena,
        config,
        code: HashMap::new(),
        parent_cfg: HashMap::new(),
        depth_map: Vec::new(),
    };
    let stack: Rc<[NodeId]> = Rc::from(vec![root]);
    let class_types: Rc<[Arc<Vec<String>>]> = Rc::from(vec![arena.class_types(root)]);
    b.walk(root, &stack, &class_types, &mut Vec::new());

    // `_elements_from_raw_segments`.
    let depth_map = std::mem::take(&mut b.depth_map);
    let mut elements = Vec::with_capacity(depth_map.len());
    let mut buff: Vec<NodeId> = Vec::new();
    for (seg, depth_info) in &depth_map {
        if is_point_segment(arena, *seg) {
            buff.push(*seg);
            continue;
        }
        if !elements.is_empty() || !buff.is_empty() {
            elements.push(Element::Point(point(arena, std::mem::take(&mut buff))));
        }
        elements.push(Element::Block(Box::new(b.block(*seg, depth_info.clone()))));
    }
    if !buff.is_empty() {
        elements.push(Element::Point(point(arena, buff)));
    }
    ReflowSequence {
        elements,
        depth_map,
    }
}
