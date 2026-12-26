//! Reflow configuration, sequencing, and spacing operations.

#![cfg_attr(not(feature = "python"), allow(dead_code))]

mod config;
mod depthmap;
mod elements;
mod helpers;
mod reindent;
mod respace;
mod sequence;

#[cfg(feature = "python")]
pub(crate) use config::{ReflowConfig, ReflowTypeConfig};
#[cfg(feature = "python")]
pub(crate) use depthmap::PositionType;
#[cfg(feature = "python")]
pub(crate) use elements::ReflowElement;
#[cfg(feature = "python")]
pub(crate) use helpers::{EditPiece, ReflowLintResult};
#[cfg(feature = "python")]
pub(crate) use reindent::reindent;
#[cfg(feature = "python")]
pub(crate) use respace::respace;
#[cfg(feature = "python")]
pub(crate) use sequence::{build, ReflowSequence};
