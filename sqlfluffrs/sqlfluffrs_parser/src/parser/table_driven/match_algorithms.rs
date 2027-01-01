use sqlfluffrs_types::{BracketPairSet, GrammarId, Token};

use crate::parser::{ParseError, Parser};

/// Module-level implementations of the table-driven match algorithms.
///
/// These functions implement the matching helpers used by the table-driven
/// parser but take explicit parameters instead of borrowing the `Parser`.
/// The goals are:
/// - decouple matching logic from `&mut Parser` so it can be reused and
///   unit-tested more easily;
/// - keep thin `Parser` wrapper methods for backward compatibility.
///
/// Common calling conventions:
/// - `tokens_len`: the length of the token stream (usually `self.tokens.len()`).
/// - `start_idx` / `pos`: starting index in the token stream for a tentative
///   match attempt.
/// - `max_idx`: the maximum index to search up to (exclusive). Implementations
///   should clamp this against `tokens_len` before scanning.
/// - `grammar_ctx`: an `Option<&GrammarContext>`; when `None`, the function
///   should take the fast-path early-return behaviour (no table-driven matching
///   possible).
/// - `try_match`: a mutable closure of the shape
///   `FnMut(GrammarId, usize, &[GrammarId]) -> Result<usize, ParseError>`
///   which attempts to match the given grammar at the given position and
///   returns the end index on success. The closure is expected to perform any
///   necessary parser delegation (for example, calling the iterative engine).
fn try_match_grammar_at_depth(
    parser: &mut Parser<'_>,
    grammar_id: GrammarId,
    pos: usize,
    terminators: &[GrammarId],
    depth: usize,
) -> Result<usize, ParseError> {
    // Save current state
    let saved_pos = parser.pos;

    // Set position for tentative parse
    parser.pos = pos;

    let result = parser.parse_table_iterative_match_result_at_depth(grammar_id, terminators, depth);

    // Capture end_pos
    let end_pos = parser.pos;
    vdebug!(
        "[TRY_MATCH_TABLE] try_match_grammar: grammar_id={:?}, pos={} -> end_pos={}, result={:?}",
        grammar_id,
        pos,
        end_pos,
        result
    );

    // Restore position regardless of match success
    parser.pos = saved_pos;

    // An empty match reports `pos` (no progress).
    let mr = result?;
    Ok(if end_pos > pos && !mr.is_empty() {
        end_pos
    } else {
        pos
    })
}

/// The result of scanning forward for how an unresolved opening bracket at
/// `open_idx` is eventually accounted for.
enum BracketScanResult {
    /// A closer of the wrong type was found. `idx` is its position,
    /// `actual_close` its raw text, and `expected_open` the raw text of the
    /// innermost still-open bracket it should have closed instead.
    Mismatch {
        idx: usize,
        actual_close: String,
        expected_open: String,
    },
    /// Nothing closed it before `tokens.len()`. `idx` is the innermost
    /// still-open bracket at that point, i.e. the one Python's recursive
    /// `resolve_bracket` would have been sitting in when it hit EOF.
    Unclosed { idx: usize },
}

/// Scan forward from `from_idx` for the first bracket-like token not already
/// resolved by lexing (i.e. one whose `matching_bracket_idx` is `None`),
/// skipping over any properly nested, already-resolved bracket pairs along
/// the way (same technique as `greedy_match`'s own bracket-skip).
///
/// `open_idx` is the position of the opener already known to be unresolved
/// (normally `from_idx - 1`). It, and the bracket type it opens with, track
/// the innermost bracket currently "active", updating to each further
/// unresolved opener found along the way, matching Python's
/// `resolve_bracket` recursing one level deeper for every bracket it opens
/// - so the position they end up at is always where Python's own
///   recursive call would raise from.
///
/// Used to distinguish Python's two distinct bracket-resolution failures
/// (`resolve_bracket`, match_algorithms.py): "Couldn't find closing bracket
/// for opening bracket" (genuinely unclosed) vs. "Found unexpected end
/// bracket!, was expecting X, but got Y" (closed by the wrong type).
///
/// `bracket_pairs` is the dialect's full bracket-pairs set (see
/// `Dialect::get_bracket_pairs`), so dialect-specific brackets are recognised
/// identically to round/square/curly, not just the universal ASCII trio.
fn find_mismatched_closing_bracket(
    tokens: &[Token],
    from_idx: usize,
    open_idx: usize,
    bracket_pairs: &BracketPairSet,
) -> BracketScanResult {
    let mut idx = from_idx;
    let mut innermost_idx = open_idx;
    let mut open_raw = tokens[open_idx].raw().to_string();
    while idx < tokens.len() {
        let raw = tokens[idx].raw();
        if bracket_pairs.is_open(raw) {
            match tokens[idx].matching_bracket_idx {
                Some(matching_idx) => idx = matching_idx + 1,
                None => {
                    innermost_idx = idx;
                    open_raw = raw.to_string();
                    idx += 1;
                }
            }
        } else if bracket_pairs.is_close(raw) {
            return BracketScanResult::Mismatch {
                idx,
                actual_close: raw.to_string(),
                expected_open: open_raw,
            };
        } else {
            idx += 1;
        }
    }
    BracketScanResult::Unclosed { idx: innermost_idx }
}

impl Parser<'_> {
    pub(crate) fn try_match_grammar_at_depth(
        &mut self,
        grammar_id: GrammarId,
        pos: usize,
        terminators: &[GrammarId],
        depth: usize,
    ) -> Result<usize, ParseError> {
        // Delegate to module-level implementation
        try_match_grammar_at_depth(self, grammar_id, pos, terminators, depth)
    }

    /// Returns true if position `i` in the token stream is preceded (looking
    /// backwards past meta/transparent tokens) by a whitespace or newline token.
    ///
    /// PYTHON PARITY: In `greedy_match()`, Python checks `matcher.simple()` and
    /// if all returned strings are alphabetical with no token-type matches,
    /// requires that the matched segment is preceded by whitespace:
    ///
    /// ```python
    /// if all(_s.isalpha() for _s in _strings) and not _types:
    ///     # work backward looking for whitespace
    /// ```
    ///
    /// Edge case: if the terminator is at the very start of the search range
    /// (`_start_idx == working_idx`), Python allows it without whitespace.
    ///
    /// A closing bracket, a closing quote or a star also counts: a keyword
    /// glued to one (`(a)FROM t`, `"a"FROM t`, `*FROM t`) is still a
    /// terminator, because no word-like token can absorb it.
    pub(crate) fn is_preceded_by_whitespace(
        &self,
        tokens: &[Token],
        i: usize,
        start_idx: usize,
    ) -> bool {
        if i == 0 || i <= start_idx {
            // At the very start — Python allows these (working_idx == start_idx case)
            return true;
        }
        let mut idx = i;
        while idx > start_idx {
            idx -= 1;
            let tok = &tokens[idx];
            if tok.is_meta {
                continue;
            }
            // Found a concrete token before position i
            let token_type: &str = &tok.token_type;
            let token_raw = tok.raw();
            return tok.is_whitespace()
                || token_type == "newline"
                || token_type == "whitespace"
                // A closing bracket is an unambiguous code boundary: a keyword
                // may follow one directly (`(a)FROM t`) and should still
                // terminate. Only a word-like token could absorb the keyword
                // into the preceding token, so the whitespace requirement does
                // not apply after a bracket. The Rust lexer leaves brackets as
                // `raw` tokens (the Python parser re-types them), so match on
                // the raw bracket rather than the segment type.
                // PYTHON PARITY: `greedy_match()` in `match_algorithms.py`.
                || (tok.is_code()
                    && (token_raw == ")" || token_raw == "]" || token_raw == "}"))
                // So is a closing quote, after a quoted name or a string
                // (`"a"FROM t`, `'x'FROM t`): no word-like token ends in one,
                // so it can't absorb the keyword either.
                // PYTHON PARITY: `greedy_match()` in `match_algorithms.py`.
                || (tok.is_code() && token_raw.ends_with(['\'', '"', '`']))
                // And so is a star (`SELECT *FROM t`, `SELECT t.*FROM t`): it's
                // never part of a word-like token.
                // PYTHON PARITY: `greedy_match()` in `match_algorithms.py`.
                || (tok.is_code() && token_raw == "*");
        }
        // Went all the way back to start_idx — allow it (first element)
        true
    }

    /// True when the simple hint has raws, no token types, and all its raws are
    /// alphabetic (a keyword). A terminator with no simple hint doesn't count.
    pub(crate) fn terminator_requires_whitespace(&self, term_id: GrammarId) -> bool {
        if term_id == GrammarId::NONCODE {
            return false;
        }
        let tables = self.grammar_ctx.tables();
        tables
            .get_simple_hint_for_grammar(term_id)
            .is_some_and(|hint| {
                let start = hint.raw_values_start as usize;
                let end = start + hint.raw_values_count as usize;
                hint.raw_values_count > 0
                    && hint.token_types_count == 0
                    && tables.hint_string_indices[start..end].iter().all(|&idx| {
                        let raw = tables.strings[idx as usize];
                        !raw.is_empty() && raw.chars().all(char::is_alphabetic)
                    })
            })
    }

    #[cfg(test)]
    pub(crate) fn greedy_match(
        &mut self,
        start_idx: usize,
        terminators: &[GrammarId],
        max_idx: usize,
    ) -> Result<(usize, usize), ParseError> {
        self.greedy_match_at_depth(start_idx, terminators, max_idx, 0)
    }

    pub(crate) fn greedy_match_at_depth(
        &mut self,
        start_idx: usize,
        terminators: &[GrammarId],
        max_idx: usize,
        depth: usize,
    ) -> Result<(usize, usize), ParseError> {
        // PYTHON PARITY: `greedy_match` enters `deeper_match("GreedyUntil")` (+1).
        let greedy_depth = depth + crate::parser::table_driven::parity::DEPTH_STEP_COMBINATOR;
        self.check_parse_depth(greedy_depth, start_idx, None)?;

        let tokens = self.tokens;
        let tokens_len = tokens.len();
        let bracket_pairs = self.dialect.get_bracket_pairs();
        let tables = self.grammar_ctx.tables();

        if start_idx >= tokens_len {
            return Ok((tokens_len, tokens_len));
        }

        // Scan forward for a terminator, skipping over bracketed sections.
        let max_idx = std::cmp::min(max_idx, tokens_len);
        let mut i = start_idx;
        while i < max_idx {
            let token = &tokens[i];
            let raw = token.raw();
            // PYTHON PARITY: terminators are checked before brackets
            // (next_ex_bracket_match order), so a `(` terminator wins.
            for &term_id in terminators {
                // NONCODE is a sentinel handled by is_terminated; tables panic on it.
                if term_id == GrammarId::NONCODE {
                    continue;
                }
                // PYTHON PARITY: only probe where the simple hint fits this
                // token, as next_match does.
                if let Some(hint) = tables.get_simple_hint_for_grammar(term_id) {
                    if !tables.hint_can_match(
                        hint,
                        token.raw_upper(),
                        &token.instance_types,
                        &token.class_types,
                    ) {
                        continue;
                    }
                }
                vdebug!(
                    "[GREEDY_MATCH_TABLE] greedy_match: checking terminator {:?} at {}",
                    term_id,
                    i
                );
                let cache_key = (i, term_id.0);
                let cached = self.terminator_match_cache.get(&cache_key).copied();
                let matched = if let Some(hit) = cached {
                    hit
                } else {
                    // Frame-free for terminal terminators (see
                    // terminator_matches_at); full sub-parse otherwise.
                    let result =
                        self.terminator_matches_at(term_id, i, terminators, greedy_depth)?;
                    self.terminator_match_cache.insert(cache_key, result);
                    result
                };
                if matched {
                    if self.terminator_requires_whitespace(term_id)
                        && !self.is_preceded_by_whitespace(tokens, i, start_idx)
                    {
                        vdebug!(
                                "[GREEDY_MATCH_TABLE] greedy_match: skipping {:?} at {} — all-alpha token not preceded by whitespace",
                                term_id, i
                            );
                        continue;
                    }
                    vdebug!(
                        "[GREEDY_MATCH_TABLE] greedy_match: terminator {:?} matched at {}",
                        term_id,
                        i
                    );
                    let stop_idx = self.skip_stop_index_backward_to_code(i, start_idx);
                    return Ok((i, stop_idx));
                }
            }
            // Block comments lex per line, so a comment piece can be `)`.
            let is_code = token.is_code();
            if is_code && bracket_pairs.is_open(raw) {
                if let Some(matching_idx) = token.matching_bracket_idx {
                    // PYTHON PARITY: `resolve_bracket` recurses with
                    // `deeper_match("Bracket")` (+1) for every nested opening
                    // bracket inside the outer pair. O(1) bound check first: a
                    // span of `matching_idx - i` tokens can hold at most
                    // `(matching_idx - i) / 2` nested bracket pairs, so normal
                    // queries never scan inside the bracket.
                    if self.max_parse_depth > 0 {
                        let remaining = self.max_parse_depth.saturating_sub(greedy_depth);
                        if (matching_idx - i) / 2 > remaining {
                            let mut nested_depth = 0usize;
                            for (tok_idx, inner_tok) in
                                tokens.iter().enumerate().take(matching_idx).skip(i + 1)
                            {
                                if !inner_tok.is_code() {
                                    continue;
                                }
                                let inner_raw = inner_tok.raw();
                                if bracket_pairs.is_open(inner_raw) {
                                    nested_depth += 1;
                                    self.check_parse_depth(
                                        greedy_depth + nested_depth,
                                        tok_idx,
                                        None,
                                    )?;
                                } else if bracket_pairs.is_close(inner_raw) {
                                    nested_depth = nested_depth.saturating_sub(1);
                                }
                            }
                        }
                    }
                    vdebug!(
                        "[GREEDY_MATCH_TABLE] greedy_match: skipping bracket at {} to {}",
                        i,
                        matching_idx + 1
                    );
                    i = matching_idx + 1;
                    continue;
                } else {
                    // PYTHON PARITY: mirror Python's resolve_bracket by raising
                    // its specific "wrong bracket type" error when the closer
                    // ahead is mismatched, keeping the generic "never closed"
                    // message for the true unclosed-to-EOF case. Either way,
                    // blame the innermost still-open bracket, matching
                    // resolve_bracket's own recursive call.
                    match find_mismatched_closing_bracket(tokens, i + 1, i, bracket_pairs) {
                        BracketScanResult::Mismatch {
                            idx: mismatch_idx,
                            actual_close,
                            expected_open,
                        } => {
                            // Lookup can't miss (expected_open is always a
                            // registered opener), but fall back to the opener
                            // text rather than panicking.
                            let expected_close = bracket_pairs
                                .find_by_open(&expected_open)
                                .map(|p| p.close)
                                .unwrap_or(expected_open.as_str());
                            vdebug!(
                                "[GREEDY_MATCH_TABLE] greedy_match: mismatched closing bracket '{}' at {} for opening bracket at {} (expected '{}')",
                                actual_close, mismatch_idx, i, expected_close
                            );
                            return Err(ParseError::with_context(
                                format!(
                                    "Found unexpected end bracket!, was expecting <StringParser: '{}'>, but got <StringParser: '{}'>",
                                    expected_close, actual_close
                                ),
                                Some(mismatch_idx),
                                None,
                            ));
                        }
                        BracketScanResult::Unclosed { idx: innermost_idx } => {
                            vdebug!(
                                "[GREEDY_MATCH_TABLE] greedy_match: no matching closing bracket for opening bracket at {}",
                                innermost_idx
                            );
                            return Err(ParseError::with_context(
                                "Couldn't find closing bracket for opening bracket.".to_string(),
                                Some(innermost_idx),
                                None,
                            ));
                        }
                    }
                }
            }

            // PYTHON PARITY: a closing bracket reached here is stray, not
            // nested inside anything we're currently scanning past (an
            // opening bracket's matching_bracket_idx skip would have
            // consumed it otherwise). Mirror Python's next_ex_bracket_match
            // (match_algorithms.py), which treats this as "unexpected end
            // bracket! Return no match": abort the terminator search and
            // claim everything through max_idx, rather than scan past the
            // stray bracket to a later terminator like `FROM` or `UNION`.
            if is_code && bracket_pairs.is_close(raw) {
                vdebug!(
                    "[GREEDY_MATCH_TABLE] greedy_match: unexpected closing bracket at {} — aborting terminator search, claiming through {}",
                    i, max_idx
                );
                return Ok((start_idx, max_idx));
            }

            i += 1;
        }
        vdebug!(
            "[GREEDY_MATCH_TABLE] greedy_match: returning max_idx={}",
            max_idx
        );
        Ok((start_idx, max_idx))
    }
}

#[cfg(test)]
mod tests {
    use std::str::FromStr;

    use sqlfluffrs_dialects::Dialect;
    use sqlfluffrs_lexer::{LexInput, Lexer};

    use crate::parser::Parser;

    #[test]
    fn test_greedy_match_terminator_hint_whitespace() {
        for (dialect_name, grammar_name, expected) in [
            ("ansi", "FromKeywordSegment", "FROM"),
            ("bigquery", "SelectClauseTerminatorGrammar", "from"),
            ("ansi", "FunctionNameIdentifierSegment", "from"),
        ] {
            let dialect = Dialect::from_str(dialect_name).expect("dialect");
            let lexer = Lexer::new(None, dialect.get_lexers().to_vec());
            let (tokens, _) = lexer.lex(LexInput::String("a:from FROM t".to_string()), false);
            let terminator = dialect
                .get_segment_grammar(grammar_name)
                .expect("terminator grammar")
                .grammar_id;
            let mut parser = Parser::new(&tokens, dialect, hashbrown::HashMap::new());
            let (term_idx, _) = parser
                .greedy_match(1, &[terminator], tokens.len())
                .expect("greedy_match");

            assert_eq!(tokens[term_idx].raw(), expected, "{grammar_name}");
        }
    }

    /// Only keyword hints need whitespace: hints whose strings are all words,
    /// with no token types. "No hint" (try a full match) and "empty hint"
    /// (Nothing(), never matches) are different here, so each has a case;
    /// neither is a keyword.
    #[test]
    fn test_terminator_requires_whitespace() {
        let dialect = Dialect::Ansi;
        let tokens = Vec::new();
        let parser = Parser::new(&tokens, dialect, hashbrown::HashMap::new());
        // Each row uses a real grammar as an example, so we make sure that the
        // grammar we are using as a test case is doing what we are using it as an
        // example of - a break here might mean we need to find a different example.
        for (name, expected_hint, needs_whitespace) in [
            ("FromKeywordSegment", "strings only", true),
            ("SemicolonSegment", "strings only", false),
            ("ObjectReferenceTerminatorGrammar", "has token types", false),
            ("AliasExpressionSegment", "no hint", false),
            ("IsNullGrammar", "empty", false),
        ] {
            let root = dialect.get_segment_grammar(name).expect(name);
            let hint = match root.tables.get_simple_hint_for_grammar(root.grammar_id) {
                None => "no hint",
                Some(h) if h.raw_values_count == 0 && h.token_types_count == 0 => "empty",
                Some(h) if h.token_types_count > 0 => "has token types",
                Some(_) => "strings only",
            };
            assert_eq!(hint, expected_hint, "{name}'s hint");
            assert_eq!(
                parser.terminator_requires_whitespace(root.grammar_id),
                needs_whitespace,
                "{name}"
            );
        }
    }

    /// Issue 8612: a `(` terminator must win over skipping the bracket pair.
    #[test]
    fn test_greedy_match_bracket_terminator_beats_bracket_skip() {
        let dialect = Dialect::Ansi;
        let lexer = Lexer::new(None, dialect.get_lexers().to_vec());
        let (tokens, _) = lexer.lex(LexInput::String("a = b (c) d".to_string()), false);
        let start_bracket = dialect
            .get_segment_grammar("StartBracketSegment")
            .expect("StartBracketSegment")
            .grammar_id;

        let mut parser = Parser::new(&tokens, dialect, hashbrown::HashMap::new());
        let (term_idx, stop_idx) = parser
            .greedy_match(0, &[start_bracket], tokens.len())
            .expect("greedy_match");

        assert_eq!(tokens[term_idx].raw(), "(");
        assert_eq!(tokens[stop_idx - 1].raw(), "b");
    }
}
