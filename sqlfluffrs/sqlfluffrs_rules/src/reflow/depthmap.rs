use std::rc::Rc;
use std::sync::Arc;

use sqlfluffrs_parser::NodeId;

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
    #[cfg_attr(not(feature = "python"), allow(dead_code))]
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
