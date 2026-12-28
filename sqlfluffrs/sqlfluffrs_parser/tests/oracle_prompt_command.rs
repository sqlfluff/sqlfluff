//! Regression tests for the Oracle PROMPT/ACCEPT/REMARK line-anchored lexers.
//!
//! These mirror ``test_sqlplus_command_not_matched_mid_line`` on the Python
//! side so the Rust lexer keeps parity: a qualified identifier whose prefix
//! happens to abbreviate a SQL*Plus command must not be swallowed as a
//! comment, and an unlexable character in the middle of a line must not
//! re-enable the matchers for the rest of that line.

use sqlfluffrs_dialects::Dialect;
use sqlfluffrs_lexer::{LexInput, Lexer};
use std::str::FromStr;

fn lex_oracle(sql: &str) -> (Vec<String>, Vec<(String, String)>) {
    let dialect = Dialect::from_str("oracle").unwrap();
    let (tokens, _errors) = Lexer::for_dialect(dialect).lex(LexInput::String(sql.into()), false);
    let types: Vec<String> = tokens.iter().map(|t| t.get_type()).collect();
    let pairs: Vec<(String, String)> = tokens
        .iter()
        .map(|t| (t.get_type(), t.raw().to_string()))
        .collect();
    (types, pairs)
}

/// Assert that no ``comment`` token has a raw starting with ``prefix``. The
/// Rust token layer flattens the CommentSegment subclasses (PROMPT, ACCEPT,
/// REMARK) to the shared ``comment`` type, so we compare on raw prefixes.
fn assert_no_comment_prefix(sql: &str, prefix: &str) {
    let (_types, pairs) = lex_oracle(sql);
    let matches: Vec<&(String, String)> = pairs
        .iter()
        .filter(|(t, r)| t == "comment" && r.starts_with(prefix))
        .collect();
    assert!(
        matches.is_empty(),
        "Unexpected comment starting with `{prefix:?}` in `{sql:?}`: {matches:?}\nAll tokens: {pairs:?}"
    );
}

fn assert_has_token_with_raw(sql: &str, type_name: &str, expected_raw: &str) {
    let (_types, pairs) = lex_oracle(sql);
    assert!(
        pairs
            .iter()
            .any(|(t, r)| t == type_name && r == expected_raw),
        "Expected `({type_name}, {expected_raw:?})` in `{sql:?}`: tokens = {pairs:?}"
    );
}

// ---------------------------------------------------------------------------
// Negative: a qualified identifier whose prefix is a SQL*Plus command
// abbreviation must not become a client command.

#[test]
fn pro_qualified_column_indented_is_not_a_command() {
    assert_no_comment_prefix("SELECT\n    pro.name\nFROM mytable pro;\n", "pro");
}

#[test]
fn pro_qualified_column_unindented_is_not_a_command() {
    assert_no_comment_prefix("SELECT\npro.name\nFROM mytable pro;\n", "pro");
}

#[test]
fn acc_qualified_column_indented_is_not_a_command() {
    assert_no_comment_prefix("SELECT\n    acc.id\nFROM mytable acc;\n", "acc");
}

#[test]
fn rem_qualified_column_indented_is_not_a_command() {
    assert_no_comment_prefix("SELECT\n    rem.id\nFROM mytable rem;\n", "rem");
}

// ---------------------------------------------------------------------------
// Negative: PROMPT_LOG / PROMPTED remain identifiers (no word-boundary
// surprise with the trailing character).

#[test]
fn prompt_log_is_not_a_command() {
    assert_no_comment_prefix("SELECT x FROM PROMPT_LOG;\n", "PROMPT");
}

#[test]
fn prompted_is_not_a_command() {
    assert_no_comment_prefix("SELECT PROMPTED FROM t;\n", "PROMPT");
}

// ---------------------------------------------------------------------------
// Positive: PROMPT/ACCEPT/REMARK at the start of a line (with or without a
// leading indent) still match. These are controls that the earlier fix did
// not regress. The Rust token layer collapses CommentSegment subclasses to
// a top-level ``comment`` type, so compare on the raw text consumed.

#[test]
fn prompt_at_start_still_matches() {
    assert_has_token_with_raw("PROMPT hello\n", "comment", "PROMPT hello");
}

#[test]
fn prompt_after_newline_still_matches() {
    assert_has_token_with_raw(
        "SELECT 1 FROM t;\nPROMPT hello\n",
        "comment",
        "PROMPT hello",
    );
}

#[test]
fn prompt_indented_after_newline_still_matches() {
    assert_has_token_with_raw(
        "SELECT 1 FROM t;\n    PROMPT hello\n",
        "comment",
        "PROMPT hello",
    );
}

#[test]
fn accept_at_start_still_matches() {
    assert_has_token_with_raw("ACCEPT myvar\n", "comment", "ACCEPT myvar");
}

#[test]
fn remark_at_start_still_matches() {
    assert_has_token_with_raw("REMARK a note here\n", "comment", "REMARK a note here");
}

// ---------------------------------------------------------------------------
// Line-start state must survive the last-resort (unlexable) fallback: a
// backslash in the middle of a line must not re-enable PROMPT for what
// follows on the same line.

#[test]
fn prompt_after_midline_unlexable_is_not_a_command() {
    assert_no_comment_prefix("SELECT \\ PROMPT not a command FROM t;\n", "PROMPT");
}
