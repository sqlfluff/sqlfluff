//! Reflow configuration, sequencing, and spacing operations.

mod config;
mod depthmap;
mod elements;
mod helpers;
mod line_length;
mod rebreak;
mod reindent;
mod respace;
mod sequence;

pub use config::{ReflowConfig, ReflowTypeConfig};
#[cfg(feature = "python")]
pub(crate) use depthmap::PositionType;
#[cfg(feature = "python")]
pub(crate) use elements::ReflowElement;
pub(crate) use line_length::break_long_lines;
pub(crate) use reindent::reindent;
pub(crate) use respace::respace;
pub(crate) use sequence::build;
pub use sequence::ReflowSequence;
