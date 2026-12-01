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
pub(crate) struct ReflowTypeConfig {
    pub spacing_before: Option<String>,
    pub spacing_after: Option<String>,
    pub spacing_within: Option<String>,
    pub line_position: Option<String>,
    pub keyword_line_position: Option<String>,
    pub keyword_line_position_exclusions: Option<String>,
}

pub(crate) struct ReflowConfig {
    pub(crate) types: HashMap<String, ReflowTypeConfig>,
}

impl ReflowConfig {
    pub(crate) fn from_layout(layout: HashMap<String, HashMap<String, String>>) -> Self {
        let types = layout
            .into_iter()
            .map(|(seg_type, mut cfg)| {
                let mut take = |k: &str| cfg.remove(k).filter(|v| !v.is_empty());
                let tc = ReflowTypeConfig {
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
pub(crate) struct ReflowBlockConfig {
    pub(crate) spacing_before: String,
    pub(crate) spacing_after: String,
    pub(crate) spacing_within: Option<String>,
    pub(crate) line_position: Option<String>,
    pub(crate) keyword_line_position: Option<String>,
    pub(crate) keyword_line_position_exclusions: Vec<String>,
}

impl Default for ReflowBlockConfig {
    fn default() -> Self {
        ReflowBlockConfig {
            spacing_before: "single".into(),
            spacing_after: "single".into(),
            spacing_within: None,
            line_position: None,
            keyword_line_position: None,
            keyword_line_position_exclusions: Vec::new(),
        }
    }
}

impl ReflowBlockConfig {
    /// `BlockConfig.incorporate(config=...)`.
    fn incorporate(&mut self, c: &ReflowTypeConfig) {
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

#[derive(Clone, Copy, Debug, PartialEq)]
pub(crate) enum PositionType {
    None,
    Solo,
    Start,
    End,
}

/// Python's `StackPosition`.
#[derive(Clone, Copy)]
pub(crate) struct StackPosition {
    pub(crate) idx: u32,
    pub(crate) len: u32,
    pub(crate) ty: PositionType,
}

/// Python's `DepthInfo`. `positions[i]` is the position, within `stack[i]`,
/// of the child on the path to this raw. Siblings share `stack`.
#[derive(Clone)]
pub(crate) struct DepthInfo {
    pub(crate) stack: Rc<[NodeId]>,
    pub(crate) stack_class_types: Rc<[Arc<Vec<String>>]>,
    pub(crate) positions: Rc<[StackPosition]>,
}

#[derive(Clone)]
pub(crate) struct ReflowBlock {
    pub(crate) segment: NodeId,
    pub(crate) config: ReflowBlockConfig,
    pub(crate) depth_info: DepthInfo,
    /// (stack index, value) for each ancestor that configures it.
    pub(crate) stack_spacing_configs: Vec<(u32, String)>,
    pub(crate) line_position_configs: Vec<(u32, String)>,
    pub(crate) keyword_line_position_configs: Vec<(u32, String)>,
    pub(crate) keyword_line_position_exclusions_configs: Vec<(u32, Vec<String>)>,
}

#[derive(Clone)]
pub(crate) struct ReflowPoint {
    pub(crate) segments: Vec<NodeId>,
    pub(crate) impulse: i32,
    pub(crate) trough: i32,
    pub(crate) implicit_indents: Vec<i32>,
}

#[derive(Clone)]
pub(crate) enum ReflowElement {
    Block(Box<ReflowBlock>),
    Point(ReflowPoint),
}

pub(crate) struct ReflowSequence {
    pub(crate) elements: Vec<ReflowElement>,
    /// Depth info for every raw, in raw order (Python's `DepthMap`).
    pub(crate) depth_map: Vec<(NodeId, DepthInfo)>,
}

struct ReflowBuilder<'a> {
    arena: &'a Arena,
    config: &'a ReflowConfig,
    code: HashMap<NodeId, bool>,
    /// Python's `get_parent_block_config` cache, per ancestor node.
    parent_cfg: HashMap<NodeId, Option<Rc<ReflowBlockConfig>>>,
    depth_map: Vec<(NodeId, DepthInfo)>,
}

struct WalkFrame {
    node: NodeId,
    stack: Rc<[NodeId]>,
    class_types: Rc<[Arc<Vec<String>>]>,
    positions: Rc<[StackPosition]>,
    first_code: Option<usize>,
    last_code: Option<usize>,
    n_code: usize,
    next_child: usize,
}

impl<'a> ReflowBuilder<'a> {
    /// `is_code`, memoised (the arena recomputes it for containers).
    fn is_code(&mut self, id: NodeId) -> bool {
        if let Some(&c) = self.code.get(&id) {
            return c;
        }

        let mut pending = vec![(id, false)];
        while let Some((node, visited)) = pending.pop() {
            if self.code.contains_key(&node) {
                continue;
            }
            let kids = self.arena.children(node);
            if kids.is_empty() {
                self.code.insert(node, self.arena.is_code(node));
            } else if visited {
                let any_code = kids
                    .iter()
                    .any(|child| self.code.get(child).copied().unwrap_or(false));
                self.code.insert(node, any_code);
            } else {
                pending.push((node, true));
                pending.extend(kids.iter().rev().map(|&child| (child, false)));
            }
        }
        self.code.get(&id).copied().unwrap_or(false)
    }

    fn walk_frame(
        &mut self,
        node: NodeId,
        stack: Rc<[NodeId]>,
        class_types: Rc<[Arc<Vec<String>>]>,
        positions: Rc<[StackPosition]>,
    ) -> WalkFrame {
        let mut first_code = None;
        let mut last_code = None;
        let mut n_code = 0;
        for (i, &child) in self.arena.children(node).iter().enumerate() {
            if self.is_code(child) {
                n_code += 1;
                first_code.get_or_insert(i);
                last_code = Some(i);
            }
        }
        WalkFrame {
            node,
            stack,
            class_types,
            positions,
            first_code,
            last_code,
            n_code,
            next_child: 0,
        }
    }

    /// `DepthMap.from_parent`.
    fn walk(
        &mut self,
        node: NodeId,
        stack: Rc<[NodeId]>,
        class_types: Rc<[Arc<Vec<String>>]>,
        positions: Rc<[StackPosition]>,
    ) {
        let mut frames = vec![self.walk_frame(node, stack, class_types, positions)];
        while let Some(frame) = frames.last_mut() {
            let kids = self.arena.children(frame.node);
            if frame.next_child >= kids.len() {
                frames.pop();
                continue;
            }

            let i = frame.next_child;
            frame.next_child += 1;
            let child = kids[i];
            let ty = if frame.n_code == 1 {
                PositionType::Solo
            } else if Some(i) == frame.first_code {
                PositionType::Start
            } else if Some(i) == frame.last_code {
                PositionType::End
            } else {
                PositionType::None
            };
            let child_positions: Rc<[StackPosition]> = frame
                .positions
                .iter()
                .copied()
                .chain(std::iter::once(StackPosition {
                    idx: i as u32,
                    len: kids.len() as u32,
                    ty,
                }))
                .collect();
            let stack = frame.stack.clone();
            let class_types = frame.class_types.clone();

            if self.arena.children(child).is_empty() {
                self.depth_map.push((
                    child,
                    DepthInfo {
                        stack,
                        stack_class_types: class_types,
                        positions: child_positions,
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
                    .chain(std::iter::once(self.arena.class_types(child)))
                    .collect();
                let child_frame = self.walk_frame(child, child_stack, child_ct, child_positions);
                frames.push(child_frame);
            }
        }
    }

    /// `ReflowConfig.get_parent_block_config`: `None` when nothing is configured.
    fn parent_block_config(
        &mut self,
        node: NodeId,
        class_types: &[String],
    ) -> Option<Rc<ReflowBlockConfig>> {
        if let Some(c) = self.parent_cfg.get(&node) {
            return c.clone();
        }
        let mut cfg: Option<ReflowBlockConfig> = None;
        for t in class_types {
            if let Some(tc) = self.config.types.get(t) {
                cfg.get_or_insert_with(ReflowBlockConfig::default)
                    .incorporate(tc);
            }
        }
        let cfg = cfg.map(Rc::new);
        self.parent_cfg.insert(node, cfg.clone());
        cfg
    }

    /// `ReflowBlock.from_config`.
    fn block(&mut self, seg: NodeId, depth_info: DepthInfo) -> ReflowBlock {
        let types = &self.config.types;
        // `ReflowConfig.get_block_config`.
        let mut config = ReflowBlockConfig::default();
        let (mut parent_start, mut parent_end) = (true, true);
        for i in (0..depth_info.stack.len()).rev() {
            let ty = depth_info.positions[i].ty;
            if !matches!(ty, PositionType::Solo | PositionType::Start) {
                parent_start = false;
            }
            if !matches!(ty, PositionType::Solo | PositionType::End) {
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

        let mut block = ReflowBlock {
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
fn point(arena: &Arena, segments: Vec<NodeId>) -> ReflowPoint {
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
    ReflowPoint {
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
pub(crate) fn build(arena: &Arena, config: &ReflowConfig) -> ReflowSequence {
    let root = arena.root();
    let mut b = ReflowBuilder {
        arena,
        config,
        code: HashMap::new(),
        parent_cfg: HashMap::new(),
        depth_map: Vec::new(),
    };
    let stack: Rc<[NodeId]> = Rc::from(vec![root]);
    let class_types: Rc<[Arc<Vec<String>>]> = Rc::from(vec![arena.class_types(root)]);
    b.walk(root, stack, class_types, Rc::from([]));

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
            elements.push(ReflowElement::Point(point(
                arena,
                std::mem::take(&mut buff),
            )));
        }
        elements.push(ReflowElement::Block(Box::new(
            b.block(*seg, depth_info.clone()),
        )));
    }
    if !buff.is_empty() {
        elements.push(ReflowElement::Point(point(arena, buff)));
    }
    ReflowSequence {
        elements,
        depth_map,
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use sqlfluffrs_parser::parser::{Node, RawSegmentKwargs};

    fn raw(segment_type: &str, raw: &str) -> Node {
        Node::new_raw(
            format!("{segment_type}Segment"),
            segment_type.to_string(),
            raw.to_string(),
            None,
            vec![segment_type.to_string()],
            RawSegmentKwargs::default(),
        )
    }

    #[test]
    fn build_matches_python_sequence_shape() {
        let select = Node::Segment {
            segment_class: "SelectStatementSegment".into(),
            segment_type: Some("select_statement".into()),
            pos_marker: None,
            class_types: vec!["select_statement".to_string(), "statement".to_string()],
            children: vec![
                raw("keyword", "SELECT"),
                raw("whitespace", " "),
                raw("naked_identifier", "foo"),
            ],
        };
        let tree = Node::Segment {
            segment_class: "FileSegment".into(),
            segment_type: Some("file".into()),
            pos_marker: None,
            class_types: vec!["file".to_string(), "base".to_string()],
            children: vec![raw("whitespace", "\n"), select, raw("newline", "\n")],
        };
        let arena = Arena::from_node(&tree);
        let config = ReflowConfig::from_layout(HashMap::from([(
            "select_statement".to_string(),
            HashMap::from([
                ("spacing_before".to_string(), "touch".to_string()),
                ("spacing_after".to_string(), "touch:inline".to_string()),
            ]),
        )]));

        let sequence = build(&arena, &config);

        assert_eq!(sequence.elements.len(), 5);
        assert_eq!(sequence.depth_map.len(), 5);
        let leading = match sequence.elements.first() {
            Some(ReflowElement::Point(point)) => point,
            _ => panic!("expected leading point"),
        };
        assert_eq!(leading.segments.len(), 1);
        assert_eq!((leading.impulse, leading.trough), (0, 0));
        assert!(leading.implicit_indents.is_empty());
        assert!(matches!(
            sequence.elements.last(),
            Some(ReflowElement::Point(_))
        ));

        let first = match &sequence.elements[1] {
            ReflowElement::Block(block) => block,
            ReflowElement::Point(_) => panic!("expected leading select block"),
        };
        assert_eq!(arena.raw(first.segment), "SELECT");
        assert_eq!(first.config.spacing_before, "touch");
        assert_eq!(
            first
                .depth_info
                .positions
                .iter()
                .map(|p| p.ty)
                .collect::<Vec<_>>(),
            vec![PositionType::Solo, PositionType::Start]
        );
        assert_eq!(
            first
                .depth_info
                .positions
                .iter()
                .map(|p| (p.idx, p.len))
                .collect::<Vec<_>>(),
            vec![(1, 3), (0, 3)]
        );

        let last = match &sequence.elements[3] {
            ReflowElement::Block(block) => block,
            ReflowElement::Point(_) => panic!("expected trailing identifier block"),
        };
        assert_eq!(arena.raw(last.segment), "foo");
        assert_eq!(last.config.spacing_after, "touch:inline");
        assert_eq!(
            last.depth_info
                .positions
                .iter()
                .map(|p| p.ty)
                .collect::<Vec<_>>(),
            vec![PositionType::Solo, PositionType::End]
        );
        assert_eq!(
            last.depth_info
                .positions
                .iter()
                .map(|p| (p.idx, p.len))
                .collect::<Vec<_>>(),
            vec![(1, 3), (2, 3)]
        );
    }
}
