//! Shared pure-Rust rule output IR emitted by rules running over [`sqlfluffrs_parser::Arena`].
//!
//! Keeping this IR crate-level (independent of PyO3 and of any specific rule
//! family) lets capitalisation, convention, reflow, and future AST/scope rules
//! all emit one representation consumable by both Python's `_eval_rust_arena`
//! bridge and `sqlfluffrs_engine`.

use sqlfluffrs_parser::NodeId;

/// Kind of edit a [`RuleFix`] performs relative to its anchor leaf.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum FixKind {
    Delete,
    Replace,
    CreateAfter,
    CreateBefore,
}

impl FixKind {
    /// Wire-format string matching Python `LintFix.edit_type`.
    pub fn as_str(self) -> &'static str {
        match self {
            FixKind::Delete => "delete",
            FixKind::Replace => "replace",
            FixKind::CreateAfter => "create_after",
            FixKind::CreateBefore => "create_before",
        }
    }
}

/// One segment inside a [`RuleFix`]'s replacement or insertion list.
#[derive(Clone, Debug, PartialEq, Eq)]
pub enum EditPiece {
    /// Reuse an existing leaf segment from the tree verbatim (by [`NodeId`]).
    Existing(NodeId),
    /// Edit the fix's target segment to a new raw string (`target.edit(raw)`).
    EditTarget(String),
    /// Construct a fresh `WhitespaceSegment(raw)`.
    NewWhitespace(String),
    /// Construct a fresh `NewlineSegment()`.
    NewNewline,
    /// Construct a fresh leaf segment with explicit class, type, and raw text
    /// (e.g. CV02's `WordSegment(raw="COALESCE", type="function_name_identifier")`).
    NewLeaf {
        raw: String,
        segment_class: String,
        segment_type: String,
    },
}

/// One `LintFix`-equivalent edit emitted by a Rust rule.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct RuleFix {
    pub kind: FixKind,
    pub fix_anchor: NodeId,
    pub edits: Vec<EditPiece>,
}

/// One `LintResult`-equivalent violation emitted by a Rust rule.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct RuleViolation {
    pub anchor: NodeId,
    pub description: String,
    pub fixes: Vec<RuleFix>,
    pub defer_to_fix: bool,
}

impl RuleViolation {
    /// Construct a [`RuleViolation`] with `defer_to_fix = false`.
    pub fn new(anchor: NodeId, description: String, fixes: Vec<RuleFix>) -> Self {
        Self {
            anchor,
            description,
            fixes,
            defer_to_fix: false,
        }
    }
}
