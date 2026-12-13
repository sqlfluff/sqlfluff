use sqlfluffrs_parser::NodeId;

use super::config::ReflowBlockConfig;
use super::depthmap::DepthInfo;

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
