use sqlfluffrs_parser::{Arena, NodeId};

use super::config::ReflowBlockConfig;
use super::depthmap::DepthInfo;
use super::helpers::is_literal;

/// Python's `IndentStats`.
#[derive(Clone, Debug, Default, PartialEq, Eq)]
pub(crate) struct IndentStats {
    pub(crate) impulse: i32,
    pub(crate) trough: i32,
    pub(crate) implicit_indents: Vec<i32>,
}

impl IndentStats {
    /// `IndentStats.from_combination`.
    pub(crate) fn from_combination(first: Option<&Self>, second: Self) -> Self {
        let Some(first) = first else {
            return second;
        };
        Self {
            impulse: first.impulse + second.impulse,
            trough: first.trough.min(first.impulse + second.trough),
            implicit_indents: second.implicit_indents,
        }
    }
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

impl ReflowPoint {
    pub(crate) fn indent_stats(&self) -> IndentStats {
        IndentStats {
            impulse: self.impulse,
            trough: self.trough,
            implicit_indents: self.implicit_indents.clone(),
        }
    }

    /// `ReflowPoint.num_newlines` (for untemplated/plain segments; also counts
    /// literal placeholder newlines).
    pub(crate) fn num_newlines(&self, arena: &Arena) -> usize {
        self.segments
            .iter()
            .filter(|&&seg| {
                if arena.is_type(seg, "newline") {
                    true
                } else if arena.is_type(seg, "placeholder") {
                    arena.source_str(seg).is_some_and(|src| src.contains('\n'))
                } else {
                    false
                }
            })
            .count()
    }

    /// `reindent.has_untemplated_newline`.
    pub(crate) fn has_untemplated_newline(&self, arena: &Arena) -> bool {
        self.segments.iter().any(|&seg| {
            if arena.is_type(seg, "newline") && is_literal(arena, seg) {
                return true;
            }
            if arena.is_type(seg, "placeholder")
                && arena.block_type(seg).as_deref() == Some("literal")
            {
                return arena.source_str(seg).is_some_and(|s| s.contains('\n'));
            }
            false
        })
    }
}

#[derive(Clone)]
pub(crate) enum ReflowElement {
    Block(Box<ReflowBlock>),
    Point(ReflowPoint),
}

impl ReflowElement {
    pub(crate) fn first_segment(&self) -> Option<NodeId> {
        match self {
            ReflowElement::Block(b) => Some(b.segment),
            ReflowElement::Point(p) => p.segments.first().copied(),
        }
    }

    pub(crate) fn is_type(&self, arena: &Arena, target: &str) -> bool {
        match self {
            ReflowElement::Block(b) => arena.is_type(b.segment, target),
            ReflowElement::Point(p) => p.segments.iter().any(|&s| arena.is_type(s, target)),
        }
    }
}
