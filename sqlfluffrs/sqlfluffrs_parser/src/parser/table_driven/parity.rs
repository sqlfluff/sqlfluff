//! Python-parity invariants — single source of truth.
//!
//! The iterative engine must produce the same parse trees as the Python parser
//! (`sqlfluff/core`). Historically the rules that enforce that were duplicated across
//! the per-variant handlers and held together by ~scattered "mirror Python" comments.
//! This module centralises the parity-sensitive *formulas* so each one is defined once;
//! every item names the Python concept it mirrors. Grep for `MIRRORS` to enumerate the
//! whole parity surface.
//!
//! See the Python-parity contract in [`ENGINE.md`](../../../../ENGINE.md) for the rules these helpers encode.
//!
//! | Invariant | Python concept | Owner |
//! |-----------|----------------|-------|
//! | Which grammars may be frame-cached | element-level memoization in `longest_match` | [`is_frame_cacheable`] |
//! | Effective parse mode (incl. Bracketed→child inheritance) | `ParseMode` resolution | [`effective_parse_mode`] |
//! | Which candidate match wins | `longest_match` best-candidate selection | [`is_better_candidate`] |
//! | `max_parse_depth` accounting | `ParseContext.deeper_match()` nesting | [`exceeds_max_parse_depth`], [`ref_target_depth_step`], [`oneof_depth_step`] |

use sqlfluffrs_types::{GrammarInst, GrammarVariant, ParseMode};

use crate::parser::table_driven::frame::TableParseFrame;

/// Whether a *complete* match for this grammar variant is safe to store in the frame
/// cache (`TableCacheKey { pos, grammar_id, max_idx }`).
///
/// MIRRORS: Python caches at the element level inside `longest_match`, not at the
/// complete-grammar level. Only these variants are deterministic enough that caching a
/// complete result is equivalent:
/// - `Ref`: deterministic indirection.
/// - `OneOf`: picks the single best alternative; no partial-match pollution.
/// - `Bracketed`: deterministic open/close.
/// - `Delimited`: deterministic delimiter pattern.
///
/// `Sequence` / `AnyNumberOf` / `AnySetOf` are intentionally excluded: a partial GREEDY
/// or N-vs-N+M match would pollute the cache.
///
/// This predicate MUST be identical at cache-store and cache-lookup time; both go through
/// this one function so they cannot drift (a mismatch would store under one key and look
/// up under another, silently corrupting results).
#[inline]
pub(crate) fn is_frame_cacheable(variant: GrammarVariant) -> bool {
    matches!(
        variant,
        GrammarVariant::Ref
            | GrammarVariant::OneOf
            | GrammarVariant::Delimited
            | GrammarVariant::Bracketed
    )
}

/// Match-quality policy: how a grammar decides whether a new candidate match
/// beats the best one seen so far. The two policies exist deliberately — see
/// the `longest_match` fields on `OneOfState` / `AnyNumberOfState`.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub(crate) enum MatchQualityPolicy {
    /// Longest *clean* match wins (OneOf): candidates are compared by extent,
    /// but a clean (no-unparsable) candidate beats an unclean one of equal
    /// extent, and an unclean one must be strictly longer to displace a clean one.
    LongestClean,
    /// Longest match by extent only (AnyNumberOf): cleanliness is ignored.
    LongestEnd,
}

/// Whether a new candidate match beats the current best under `policy`.
///
/// `*_extent` is the policy's length metric — consumed token count for OneOf,
/// absolute end position for AnyNumberOf. Ties keep the current best, which
/// preserves "earliest tried wins" ordering. [`MatchQualityPolicy::LongestEnd`]
/// ignores the cleanliness flags.
///
/// MIRRORS: Python's `longest_match` (match_algorithms.py) — the best candidate
/// is the one consuming the most segments, ties going to the earliest listed
/// option; OneOf's clean-vs-unclean tiebreak mirrors how a shorter clean match
/// that leaves content unparsed loses to a longer match that covers everything.
#[inline]
pub(crate) fn is_better_candidate(
    policy: MatchQualityPolicy,
    new_extent: usize,
    new_is_clean: bool,
    current_extent: usize,
    current_is_clean: bool,
) -> bool {
    match policy {
        MatchQualityPolicy::LongestEnd => new_extent > current_extent,
        MatchQualityPolicy::LongestClean => {
            if new_is_clean && !current_is_clean {
                // Clean beats unclean only if it consumed at least as much.
                // A shorter clean match that leaves content unparsed is worse
                // than a longer unclean match that covers everything.
                new_extent >= current_extent
            } else {
                // Unclean only beats clean if strictly longer (same length:
                // prefer clean); clean-vs-clean and unclean-vs-unclean compare
                // by extent alone.
                new_extent > current_extent
            }
        }
    }
}

/// The parse mode a frame actually parses under.
///
/// MIRRORS: Python's parse-mode resolution, including the case where a parent (e.g.
/// `Bracketed`) imposes a mode on its child via `parse_mode_override`. When no override is
/// present the grammar's own declared `parse_mode` applies.
#[inline]
pub(crate) fn effective_parse_mode(frame: &TableParseFrame, inst: &GrammarInst) -> ParseMode {
    frame.parse_mode_override.unwrap_or(inst.parse_mode)
}

// ============================================================================
// Parse-depth accounting (`max_parse_depth` parity with Python)
// ============================================================================

/// Depth step for a single `ParseContext.deeper_match()` entry in Python:
/// `Sequence`, `OneOf`, `AnyNumberOf`, `AnySetOf`, `Delimited`, `Delimited-Term`,
/// `Ref`, `*-Exclude`, `Bracketed-StartBracket`, `Bracketed-EndBracket`,
/// `Trim-GreedyA-@0`, `Trim-GreedyB-@0`, `GreedyUntil`, and `Bracket`.
///
/// MIRRORS: `ParseContext.deeper_match()` in `src/sqlfluff/core/parser/context.py`.
pub(crate) const DEPTH_STEP_COMBINATOR: usize = 1;

/// Depth step from a `Bracketed` frame's entry depth to its content elements.
///
/// MIRRORS: `Bracketed.match()` (`src/sqlfluff/core/parser/grammar/sequence.py`),
/// which enters `deeper_match("Bracketed-Content")` (+1) and then delegates to
/// `Sequence.match()`, which enters `deeper_match("Sequence-@idx")` (+1) for
/// each content element. Rust's table-driven `Bracketed` evaluates content
/// elements directly without an intermediate `Sequence` frame, so it advances
/// by 2 here to keep the same `max_parse_depth` boundary.
pub(crate) const DEPTH_STEP_BRACKETED_CONTENT: usize = 2;

/// Whether `depth` exceeds `max_parse_depth` (with `0` disabling the guard).
///
/// MIRRORS: `_DeeperMatchContext.__enter__()` in `src/sqlfluff/core/parser/context.py`:
/// `if ctx.max_parse_depth > 0 and next_depth > ctx.max_parse_depth`.
#[inline]
pub(crate) fn exceeds_max_parse_depth(depth: usize, max_parse_depth: usize) -> bool {
    max_parse_depth > 0 && depth > max_parse_depth
}

/// Depth step from a `Ref` frame's entry depth to its resolved target grammar.
///
/// MIRRORS: `Ref.match()` (`src/sqlfluff/core/parser/grammar/base.py`) entering
/// `deeper_match(name=self._ref)` (+1), followed by `BaseSegment.match()`
/// (`src/sqlfluff/core/parser/segments/base.py`) entering `deeper_match(name=cls.__name__)`
/// (+1 more) whenever the referenced target is a `BaseSegment` subclass with a
/// `match_grammar` (not a bare `Token` matched via `isinstance`, not a plain
/// `BaseGrammar`, and not at EOF where `BaseSegment.match()` returns early).
#[inline]
pub(crate) fn ref_target_depth_step(
    is_segment_class: bool,
    child_variant: GrammarVariant,
    at_eof: bool,
) -> usize {
    if is_segment_class && child_variant != GrammarVariant::Token && !at_eof {
        2
    } else {
        1
    }
}

/// Depth step for a `OneOf` frame.
///
/// MIRRORS: `OneOf.match()` (`src/sqlfluff/core/parser/grammar/anyof.py`) enters
/// `deeper_match("OneOf")` (+1), whereas `Delimited.match()` calls
/// `longest_match(self._elements)` directly inside `deeper_match("Delimited")`
/// without an extra `OneOf`. For a synthetic `OneOf` generated by
/// `utils/build_parsers.py` to wrap multi-element `Delimited` choices,
/// `skip_own_depth` is `true` and the step is 0.
#[inline]
pub(crate) fn oneof_depth_step(skip_own_depth: bool) -> usize {
    if skip_own_depth {
        0
    } else {
        DEPTH_STEP_COMBINATOR
    }
}

#[cfg(test)]
mod tests {
    use std::str::FromStr;

    use sqlfluffrs_dialects::Dialect;
    use sqlfluffrs_lexer::{LexInput, Lexer};
    use sqlfluffrs_types::GrammarVariant;

    use super::*;
    use crate::parser::Parser;

    #[test]
    fn test_exceeds_max_parse_depth() {
        assert!(!exceeds_max_parse_depth(100, 0));
        assert!(!exceeds_max_parse_depth(5, 5));
        assert!(exceeds_max_parse_depth(6, 5));
    }

    #[test]
    fn test_ref_target_depth_step() {
        // Ref to a compound BaseSegment subclass adds +2 (Ref + BaseSegment.match).
        assert_eq!(
            ref_target_depth_step(true, GrammarVariant::Sequence, false),
            2
        );
        assert_eq!(ref_target_depth_step(true, GrammarVariant::OneOf, false), 2);
        // At EOF BaseSegment.match returns before entering deeper_match -> +1.
        assert_eq!(
            ref_target_depth_step(true, GrammarVariant::Sequence, true),
            1
        );
        // Bare Token matched via isinstance returns before deeper_match -> +1.
        assert_eq!(ref_target_depth_step(true, GrammarVariant::Token, false), 1);
        // Ref to a plain grammar or terminal parser adds only +1.
        assert_eq!(
            ref_target_depth_step(false, GrammarVariant::Sequence, false),
            1
        );
        assert_eq!(
            ref_target_depth_step(false, GrammarVariant::StringParser, false),
            1
        );
    }

    #[test]
    fn test_oneof_depth_step() {
        assert_eq!(oneof_depth_step(false), 1);
        assert_eq!(oneof_depth_step(true), 0);
    }

    #[test]
    fn test_parse_depth_propagates_through_excludes_and_terminators() {
        let dialect = Dialect::from_str("ansi").expect("dialect");
        let lexer = Lexer::new(None, dialect.get_lexers().to_vec());
        let sql = "WITH a AS (SELECT 1 AS x), b AS (SELECT 2 AS x) \
                   SELECT a.x FROM a JOIN b ON a.x = b.x";
        let (tokens, _) = lexer.lex(LexInput::String(sql.to_string()), false);
        let root = dialect.get_root_grammar().grammar_id;

        // Matches Python's exact peak depth (73) through AliasExpressionSegment-Exclude
        // and Delimited-Term (ObjectReferenceTerminatorGrammar).
        let mut failing =
            Parser::new_with_max_parse_depth(&tokens, dialect, hashbrown::HashMap::new(), 72);
        let err = failing
            .parse_table_iterative_match_result(root, &[])
            .expect_err("limit 72 should exceed max_parse_depth");
        assert!(err.is_budget_error(), "unexpected error: {}", err.message);

        let mut passing =
            Parser::new_with_max_parse_depth(&tokens, dialect, hashbrown::HashMap::new(), 73);
        passing
            .parse_table_iterative_match_result(root, &[])
            .expect("limit 73 should succeed");
    }

    #[test]
    fn test_greedy_match_nested_brackets_enforce_max_parse_depth() {
        let dialect = Dialect::Ansi;
        let lexer = Lexer::new(None, dialect.get_lexers().to_vec());
        let sql = "((((1)))) FROM t";
        let (tokens, _) = lexer.lex(LexInput::String(sql.to_string()), false);
        let from_kw = dialect
            .get_segment_grammar("FromKeywordSegment")
            .expect("FromKeywordSegment")
            .grammar_id;

        // Outer '(' is at greedy_depth=1; 3 nested '(' reach depth 4.
        let mut failing =
            Parser::new_with_max_parse_depth(&tokens, dialect, hashbrown::HashMap::new(), 3);
        let err = failing
            .greedy_match_at_depth(0, &[from_kw], tokens.len(), 0)
            .expect_err("nested brackets in greedy_match should hit limit 3");
        assert!(err.is_budget_error(), "unexpected error: {}", err.message);

        let mut passing =
            Parser::new_with_max_parse_depth(&tokens, dialect, hashbrown::HashMap::new(), 4);
        let (term_idx, _) = passing
            .greedy_match_at_depth(0, &[from_kw], tokens.len(), 0)
            .expect("limit 4 should succeed");
        assert_eq!(tokens[term_idx].raw(), "FROM");
    }
}
