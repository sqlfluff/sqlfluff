//! Rust-native lint rules, run over the parse arena's public read API.
//!
//! ## STATUS: early — the capitalisation bundle (CP01–CP05) is wired up,
//! gated by `core.use_rust_rules`
//!
//! Each rule's *detection* runs entirely in Rust over [`sqlfluffrs_parser::Arena`]
//! (read-only) and returns a compact result; *fix application* stays on the
//! Python side for now (the linter anchors a `LintFix` from the returned data).
//! Moving fixing into Rust waits on the arena's mutation milestone.
//!
//! Each rule's PyO3 binding lives next to its logic, gated behind the optional
//! `python` feature, and is registered on the module by [`python::register`].
//! Rule *detection* stays pure Rust (no feature needed) and unit-testable.

pub mod capitalisation;
pub mod cp01;
pub mod cp02;
pub mod cp03;
pub mod cp04;
pub mod cp05;
pub mod cv02;
pub(crate) mod reflow;
pub mod registry;
pub mod result;

#[cfg(feature = "python")]
pub mod python;
