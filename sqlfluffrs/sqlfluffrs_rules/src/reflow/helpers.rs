//! Shared utilities and fix types used across Rust reflow rules (`LT01`, …).

use sqlfluffrs_parser::{Arena, NodeId};

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(crate) enum FixKind {
    Delete,
    Replace,
    CreateAfter,
    CreateBefore,
}

impl FixKind {
    pub fn as_str(self) -> &'static str {
        match self {
            FixKind::Delete => "delete",
            FixKind::Replace => "replace",
            FixKind::CreateAfter => "create_after",
            FixKind::CreateBefore => "create_before",
        }
    }
}

/// One segment inside a reflow `LintFix`'s replacement/insertion list.
#[derive(Clone, Debug, PartialEq, Eq)]
pub(crate) enum EditPiece {
    /// Edit the fix's target segment to a new raw string (`target.edit(raw)`).
    EditTarget(String),
    /// Construct a fresh `WhitespaceSegment(raw)`.
    NewWhitespace(String),
}

/// One `LintFix` emitted by a reflow pass.
#[derive(Clone, Debug, PartialEq, Eq)]
pub(crate) struct ReflowFix {
    pub kind: FixKind,
    pub fix_anchor: NodeId,
    pub edits: Vec<EditPiece>,
}

/// One `LintResult` emitted by a reflow pass (may carry multiple fixes).
#[derive(Clone, Debug, PartialEq, Eq)]
pub(crate) struct ReflowLintResult {
    pub anchor: NodeId,
    pub description: String,
    pub fixes: Vec<ReflowFix>,
}

/// Python's `repr()` of a `str`.
pub(crate) fn py_repr(s: &str) -> String {
    let quote = if s.contains('\'') && !s.contains('"') {
        '"'
    } else {
        '\''
    };
    let mut out = String::with_capacity(s.len() + 2);
    out.push(quote);
    for c in s.chars() {
        match c {
            '\\' => out.push_str("\\\\"),
            '\n' => out.push_str("\\n"),
            '\r' => out.push_str("\\r"),
            '\t' => out.push_str("\\t"),
            c if c == quote => {
                out.push('\\');
                out.push(c);
            }
            c if (c as u32) < 0x20 || c as u32 == 0x7f => {
                out.push_str(&format!("\\x{:02x}", c as u32));
            }
            c if !c.is_ascii() && (c.is_whitespace() || c.is_control()) => {
                let n = c as u32;
                if n <= 0xff {
                    out.push_str(&format!("\\x{n:02x}"));
                } else if n <= 0xffff {
                    out.push_str(&format!("\\u{n:04x}"));
                } else {
                    out.push_str(&format!("\\U{n:08x}"));
                }
            }
            c => out.push(c),
        }
    }
    out.push(quote);
    out
}

/// `helpers.pretty_segment_name`.
pub(crate) fn pretty_segment_name(arena: &Arena, seg: NodeId) -> String {
    if arena.is_type(seg, "symbol") {
        format!(
            "{} {}",
            arena.get_type(seg).replace('_', " "),
            py_repr(&arena.raw_cow(seg))
        )
    } else if arena.is_type(seg, "keyword") {
        format!("{} keyword", py_repr(&arena.raw_cow(seg)))
    } else {
        arena.get_type(seg).replace('_', " ")
    }
}

/// Whether a segment's position marker is literal (or absent, e.g. synthetic).
pub(crate) fn is_literal(arena: &Arena, seg: NodeId) -> bool {
    arena.pos_marker_ref(seg).is_none_or(|pm| pm.is_literal())
}
