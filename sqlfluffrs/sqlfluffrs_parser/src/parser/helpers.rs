//! Helper methods for the Parser
//!
//! This module contains utility methods used by both iterative and recursive parsers
//! including token navigation, whitespace handling, and terminator checking.

use smallvec::SmallVec;

use super::core::Parser;
use sqlfluffrs_types::{GrammarId, ParseMode, Token};
use std::sync::Arc;

impl<'a> Parser<'a> {
    /// Log cache statistics at debug level
    pub fn print_cache_stats(&self) {
        let (table_hits, table_misses, table_hit_rate) = self.table_cache.stats();
        log::debug!(
            "Table Parse Cache Statistics:\n  Hits: {}\n  Misses: {}\n  Entries: {}\n  Hit Rate: {:.2}%",
            table_hits,
            table_misses,
            self.table_cache.len(),
            table_hit_rate * 100.0
        );

        let calls = self.metrics.pruning_calls.get();
        let total = self.metrics.pruning_total.get();
        let kept = self.metrics.pruning_kept.get();
        let pruned = total.saturating_sub(kept);
        let hinted = self.metrics.pruning_hinted.get();
        let complex = self.metrics.pruning_complex.get();

        if calls > 0 {
            let pct = |n: usize, d: usize| {
                if d > 0 {
                    100.0 * n as f64 / d as f64
                } else {
                    0.0
                }
            };
            log::debug!(
                "SimpleHint Pruning Statistics:\n  Pruning calls: {}\n  Total options: {}\n  \
                 Options with hints: {} ({:.1}%)\n  Complex options (no hint): {} ({:.1}%)\n  \
                 Options kept: {} ({:.1}%)\n  Options pruned: {} ({:.1}%)\n  \
                 Pruning effectiveness: {:.1}% of hinted options pruned\n  \
                 Avg options per call: {:.1}",
                calls,
                total,
                hinted,
                pct(hinted, total),
                complex,
                pct(complex, total),
                kept,
                pct(kept, total),
                pruned,
                pct(pruned, total),
                pct(pruned, hinted),
                total as f64 / calls as f64
            );
        }
    }

    /// Peek at the current token without consuming it
    #[inline]
    pub fn peek(&self) -> Option<&Token> {
        self.tokens.get(self.pos)
    }

    /// Consume the current token and advance position
    #[inline]
    pub fn bump(&mut self) {
        self.pos += 1;
    }

    /// Check if we've reached the end of the token stream
    pub fn is_at_end(&self) -> bool {
        self.pos >= self.tokens.len()
    }

    /// Skip all transparent tokens (whitespace, newlines) without collecting them
    /// IMPORTANT: Comments are NOT transparent - they should be collected, not skipped!
    pub fn skip_transparent(&mut self, allow_gaps: bool) {
        if !allow_gaps {
            return;
        }
        while let Some(tok) = self.peek() {
            match tok {
                // Skip only whitespace/newlines, NOT comments
                tok if !tok.is_code() && !tok.is_comment() => {
                    vdebug!("NOCODE skipping token: {:?}", tok);
                    self.bump() // bump() handles bracket depth tracking
                }
                _ => break,
            }
        }
    }

    /// Skip forward through non-code tokens (whitespace, newlines, comments) to the next code token.
    /// This matches Python's skip_start_index_forward_to_code which only checks is_code.
    /// Comments have is_code=False, so they ARE skipped (to be collected elsewhere).
    /// Returns the index of the first code token, or max_idx if none found.
    pub(crate) fn skip_start_index_forward_to_code(
        &self,
        start_idx: usize,
        max_idx: usize,
    ) -> usize {
        for _idx in start_idx..max_idx {
            let tok = &self.tokens[_idx];
            if tok.is_code() {
                return _idx;
            }
        }
        max_idx
    }

    /// Skip forward to the next code token, but only when `allow_gaps` is set;
    /// otherwise return `pos` unchanged.
    ///
    /// Folds the `if allow_gaps { skip_start_index_forward_to_code(..) } else { pos }`
    /// idiom that every compound handler repeats at child boundaries. `bound` is
    /// the exclusive ceiling for the scan (callers pass either `max_idx` or
    /// `self.tokens.len()` depending on whether their window is known yet).
    #[inline]
    pub(crate) fn skip_to_code_if_gaps(&self, pos: usize, bound: usize, allow_gaps: bool) -> usize {
        if allow_gaps {
            self.skip_start_index_forward_to_code(pos, bound)
        } else {
            pos
        }
    }

    /// Move an index backward through tokens until tokens[index - 1] is code or comment.
    /// Returns the index after the last code/comment token, or min_idx if none found.
    /// IMPORTANT: Comments are NOT skipped - they should be collected like code tokens!
    /// Note: this keeps comments, unlike Python's `skip_stop_index_backward_to_code`,
    /// so the name spells out what it actually keeps.
    pub(crate) fn skip_stop_index_backward_to_code_or_comment(
        &self,
        stop_idx: usize,
        min_idx: usize,
    ) -> usize {
        for _idx in (min_idx..stop_idx).rev() {
            let tok = &self.tokens[_idx];
            if tok.is_code() || tok.is_comment() {
                return _idx + 1;
            }
        }
        min_idx
    }

    /// Move an index backward through tokens until tokens[index - 1] is code,
    /// trimming trailing comments too. Matches Python's canonical
    /// `skip_stop_index_backward_to_code` (src/sqlfluff/core/parser/
    /// match_algorithms.py), which checks only `segments[_idx - 1].is_code`.
    /// Use this (rather than `skip_stop_index_backward_to_code_or_comment` above,
    /// which keeps comments for `calculate_max_idx`) when trimming a GREEDY-mode
    /// "leftover content" span before wrapping it as UnparsableSegment (e.g.
    /// Bracketed.match's gap/leftover handling): a trailing comment there
    /// should stay outside the unparsable span as its own sibling, the same
    /// as trailing whitespace.
    /// Returns the index after the last code token, or `min_idx` if none found.
    pub(crate) fn skip_stop_index_backward_to_code(
        &self,
        stop_idx: usize,
        min_idx: usize,
    ) -> usize {
        for _idx in (min_idx..stop_idx).rev() {
            if self.tokens[_idx].is_code() {
                return _idx + 1;
            }
        }
        min_idx
    }

    /// Get the pre-computed matching bracket index for a token.
    /// This is a public wrapper for accessing pre-computed bracket pairs.
    /// Returns None if not a bracket, if matching bracket wasn't found during lexing,
    /// or if the pre-computed index is invalid (can happen with trimmed token arrays).
    ///
    /// IMPORTANT: When tokens are trimmed (e.g., leading comments removed), the
    /// pre-computed indices from lexing may point to the wrong token. This function
    /// validates that the token at matching_idx is actually the expected closing bracket.
    pub(crate) fn get_matching_bracket_idx(&self, token_idx: usize) -> Option<usize> {
        let open_tok = self.tokens.get(token_idx)?;
        let matching_idx = open_tok.matching_bracket_idx?;

        // Validate the pre-computed index is within bounds
        if matching_idx >= self.tokens.len() {
            vdebug!(
                "get_matching_bracket_idx: Pre-computed match {} is out of bounds (len={})",
                matching_idx,
                self.tokens.len()
            );
            return None;
        }

        // Validate the token at matching_idx is actually the expected closing bracket.
        let close_tok = self.tokens.get(matching_idx)?;
        let open_raw = open_tok.raw();
        let expected_close = self
            .dialect
            .get_bracket_pairs()
            .find_by_open(open_raw)
            .map(|p| p.close)?;

        if close_tok.raw() == expected_close {
            Some(matching_idx)
        } else {
            vdebug!(
                "get_matching_bracket_idx: Pre-computed match {} points to '{}' not '{}', returning None",
                matching_idx,
                close_tok.raw(),
                expected_close
            );
            None
        }
    }

    // ============================================================================
    // TABLE-DRIVEN UTILITY FUNCTIONS
    // ============================================================================
    //
    // These are table-driven equivalents of the Arc<Grammar> utility functions above.
    // They work with GrammarId and use GrammarContext for
    // table access.

    /// Combine parent and local terminators for table-driven parsing.
    ///
    /// The single source of truth for the reset-vs-combine rule, used by every compound
    /// handler (Sequence, OneOf, Delimited, Bracketed, AnyNumberOf, Ref). If
    /// `reset_terminators` is true only `local_terminators` are used; otherwise the local
    /// and parent terminators are combined. Mirrors Python's terminator handling.
    #[inline]
    pub(crate) fn combine_terminators(
        &mut self,
        local_terminators: &[u32],
        parent_terminators: &Arc<[GrammarId]>,
        reset_terminators: bool,
    ) -> Arc<[GrammarId]> {
        if local_terminators.is_empty() {
            return if reset_terminators {
                Arc::clone(&self.empty_terminators)
            } else {
                Arc::clone(parent_terminators)
            };
        }
        let local = local_terminators.iter().map(|&id| GrammarId::new(id));
        if reset_terminators {
            local.collect()
        } else {
            local.chain(parent_terminators.iter().copied()).collect()
        }
    }

    /// `terminators` as a shared set, reusing the empty or last-built one when equal.
    #[inline]
    pub(crate) fn terminators_arc(&mut self, terminators: &[GrammarId]) -> Arc<[GrammarId]> {
        if terminators.is_empty() {
            Arc::clone(&self.empty_terminators)
        } else if *self.last_terminators == *terminators {
            Arc::clone(&self.last_terminators)
        } else {
            self.last_terminators = Arc::from(terminators);
            Arc::clone(&self.last_terminators)
        }
    }

    /// Calculate max_idx for table-driven parsing, considering terminators and parent constraints.
    ///
    /// This is the table-driven equivalent of calculate_max_idx().
    #[inline]
    pub(crate) fn calculate_max_idx(
        &mut self,
        start_idx: usize,
        terminators: &[GrammarId],
        parse_mode: ParseMode,
        parent_max_idx: Option<usize>,
        depth: usize,
    ) -> Result<usize, crate::parser::ParseError> {
        // Calculate initial max_idx based on parse_mode
        let mut max_idx = if parse_mode == ParseMode::Greedy {
            self.trim_to_terminator_at_depth(start_idx, terminators, depth)?
        } else {
            self.tokens.len()
        };

        // Trim backward to last code token
        if max_idx > 0 {
            max_idx = self.skip_stop_index_backward_to_code_or_comment(max_idx, start_idx);
        }

        // Apply parent's constraint
        if let Some(parent_limit) = parent_max_idx {
            max_idx = max_idx.min(parent_limit);
        }

        vdebug!(
            "calculate_max_idx: start_idx={}, terminators.len()={}, parse_mode={:?}, parent_max_idx={:?}, final_max_idx={}",
            start_idx, terminators.len(), parse_mode, parent_max_idx, max_idx
        );

        Ok(max_idx)
    }

    /// Prune options for table-driven parsing based on simple hints.
    ///
    /// This is the table-driven equivalent of prune_options().
    pub(crate) fn prune_options(
        &mut self,
        options: impl ExactSizeIterator<Item = GrammarId> + Clone,
    ) -> SmallVec<[GrammarId; 8]> {
        // Track stats
        self.metrics
            .pruning_calls
            .set(self.metrics.pruning_calls.get() + 1);
        self.metrics
            .pruning_total
            .set(self.metrics.pruning_total.get() + options.len());

        // Find first code token
        let first_code_token = self.tokens.iter().skip(self.pos).find(|t| t.is_code());

        // If no code token found, can't prune - return all options
        let Some(first_token) = first_code_token else {
            self.metrics
                .pruning_kept
                .set(self.metrics.pruning_kept.get() + options.len());
            return options.collect();
        };

        // Get token properties for matching
        let first_raw = first_token.raw_upper();

        vdebug!(
            "Pruning {} options at pos {} (token: '{}')",
            options.len(),
            self.pos,
            first_raw
        );

        let mut available_options = SmallVec::<[GrammarId; 8]>::new();

        // Get grammar tables if available
        let tables = Some(self.grammar_ctx.tables());

        for opt_id in options.clone() {
            // Skip the NONCODE sentinel (not a real grammar id; handled by
            // `is_terminated`). Indexing the grammar tables with it would panic.
            if opt_id == GrammarId::NONCODE {
                continue;
            }
            // Try to get simple hint for this grammar from tables
            if let Some(tables) = tables {
                if let Some(hint) = tables.get_simple_hint_for_grammar(opt_id) {
                    // We have a hint - track it
                    self.metrics
                        .pruning_hinted
                        .set(self.metrics.pruning_hinted.get() + 1);
                    // Use hint to filter
                    if tables.hint_can_match(
                        hint,
                        first_raw,
                        &first_token.instance_types,
                        &first_token.class_types,
                    ) {
                        available_options.push(opt_id);
                    } else {
                        // Hint says no match possible - skip this option
                        continue;
                    }
                } else {
                    // No hint = complex grammar, must try it
                    self.metrics
                        .pruning_complex
                        .set(self.metrics.pruning_complex.get() + 1);
                    available_options.push(opt_id);
                }
            } else {
                // No tables available - keep all options (conservative)
                self.metrics
                    .pruning_complex
                    .set(self.metrics.pruning_complex.get() + 1);
                available_options.push(opt_id);
            }
        }

        // Compute human-readable names for kept and dropped options for debugging
        // This is expensive (iterates all options, builds String vecs) so only
        // compile it in when verbose-debug is enabled.
        #[cfg(feature = "verbose-debug")]
        {
            let ctx = &self.grammar_ctx;
            let mut kept_names: Vec<String> = Vec::new();
            let mut dropped_names: Vec<String> = Vec::new();
            for opt_id in options.clone() {
                let var = ctx.variant(opt_id);
                let name = match var {
                    sqlfluffrs_types::GrammarVariant::Ref => ctx.ref_name(opt_id).to_string(),
                    sqlfluffrs_types::GrammarVariant::StringParser
                    | sqlfluffrs_types::GrammarVariant::TypedParser
                    | sqlfluffrs_types::GrammarVariant::RegexParser => {
                        ctx.template(opt_id).to_string()
                    }
                    sqlfluffrs_types::GrammarVariant::Meta => {
                        let aux = ctx.tables().aux_data_offsets[opt_id.get() as usize];
                        ctx.tables().get_string(aux).to_string()
                    }
                    other => format!("{:?}", other),
                };
                if available_options.contains(&opt_id) {
                    kept_names.push(name);
                } else {
                    dropped_names.push(name);
                }
            }
            vdebug!(
                "Prune result: kept={} dropped={} kept_names={:?} dropped_names={:?}",
                available_options.len(),
                options.len() - available_options.len(),
                kept_names,
                dropped_names
            );
        }

        self.metrics
            .pruning_kept
            .set(self.metrics.pruning_kept.get() + available_options.len());

        available_options
    }

    /// Check if we're at a terminator for table-driven parsing, propagating
    /// parse-budget errors while tracking Python-parity `depth`.
    pub(crate) fn is_terminated_at_depth(
        &mut self,
        terminators: &[GrammarId],
        depth: usize,
    ) -> Result<bool, crate::parser::ParseError> {
        self.metrics
            .terminator_checks
            .set(self.metrics.terminator_checks.get() + 1);
        let init_pos = self.pos;

        // CRITICAL: Check for GrammarId::NONCODE BEFORE skipping transparent tokens!
        // NONCODE should match non-code tokens at the CURRENT position,
        // not after skipping them. This is essential for allow_gaps=false behavior.
        let has_noncode_terminator = terminators.contains(&GrammarId::NONCODE);
        vdebug!(
            "  is_terminated at pos {}: has_noncode_terminator={}",
            init_pos,
            has_noncode_terminator
        );
        if has_noncode_terminator {
            if let Some(tok) = self.peek() {
                let is_code = tok.is_code();
                vdebug!(
                    "  is_terminated: current token is_code={}, type={}",
                    is_code,
                    tok.get_type()
                );
                if !is_code {
                    vdebug!("  TERMED NONCODE found non-code token at current position");
                    self.metrics
                        .terminator_hits
                        .set(self.metrics.terminator_hits.get() + 1);
                    return Ok(true);
                }
            }
        }

        // Filter out NONCODE from terminators for the rest of the check
        // We've already checked it at the current position above.
        // Avoid allocation when no filtering is needed (the common case).
        let filtered_storage: Vec<GrammarId>;
        let terminators_without_noncode: &[GrammarId] = if has_noncode_terminator {
            filtered_storage = terminators
                .iter()
                .filter(|&t| *t != GrammarId::NONCODE)
                .copied()
                .collect();
            &filtered_storage
        } else {
            terminators
        };

        self.skip_transparent(true);
        let saved_pos = self.pos;

        // Check if we've reached end of file
        if self.is_at_end() {
            vdebug!("  TERMED Reached end of file");
            self.pos = init_pos;
            self.metrics
                .terminator_hits
                .set(self.metrics.terminator_hits.get() + 1);
            return Ok(true);
        }

        // Check if current token is end_of_file type
        if let Some(tok) = self.peek() {
            if tok.get_type() == "end_of_file" {
                vdebug!("  TERMED Found end_of_file token");
                self.pos = init_pos;
                self.metrics
                    .terminator_hits
                    .set(self.metrics.terminator_hits.get() + 1);
                return Ok(true);
            }
        }

        // Prune terminators before checking
        vdebug!(
            "  TERM Before prune: {} terminators at pos {}: {:?}",
            terminators_without_noncode.len(),
            self.pos,
            terminators_without_noncode
        );
        let pruned_terminators = self.prune_terminators(terminators_without_noncode);
        vdebug!(
            "  TERM Checking {} pruned terminators at pos {}",
            pruned_terminators.len(),
            self.pos
        );

        // Get current token for simple matching
        let current_token = self.peek();
        if current_token.is_none() {
            vdebug!("  NOTERM No current token");
            self.pos = init_pos;
            return Ok(false);
        }
        // PYTHON PARITY: no whitespace rule here; greedy_match and Anything have it.
        for term_id in pruned_terminators.iter() {
            // Skip NONCODE - already handled above
            if *term_id == GrammarId::NONCODE {
                continue;
            }

            // Check terminator match cache first - key is (position after skipping transparent, grammar_id)
            let cache_key = (saved_pos, term_id.0);
            if let Some(&cached_result) = self.terminator_match_cache.get(&cache_key) {
                vdebug!(
                    "  TERMCACHE HIT at pos {} for {:?}: {}",
                    saved_pos,
                    term_id,
                    cached_result
                );
                if cached_result {
                    vdebug!("  TERMED Terminator matched (cached): {:?}", term_id);
                    self.pos = init_pos;
                    self.metrics
                        .terminator_hits
                        .set(self.metrics.terminator_hits.get() + 1);
                    return Ok(true);
                }
                // Cached false - skip this terminator
                continue;
            }

            // Cache miss - probe the terminator (frame-free for terminals).
            let matched = match self.terminator_matches_at(*term_id, saved_pos, &[], depth) {
                Ok(m) => m,
                Err(e) => {
                    self.pos = init_pos;
                    return Err(e);
                }
            };
            self.terminator_match_cache.insert(cache_key, matched);
            if matched {
                vdebug!("  TERMED Terminator matched (table-driven): {:?}", term_id);
                self.pos = init_pos;
                self.metrics
                    .terminator_hits
                    .set(self.metrics.terminator_hits.get() + 1);
                return Ok(true);
            }
            vdebug!("  Terminator did not match (table-driven): {:?}", term_id);
        }

        vdebug!("  NOTERM No terminators matched");
        self.pos = init_pos;
        Ok(false)
    }

    /// Check whether a single terminator grammar matches at `pos`.
    ///
    /// Terminal terminators (keywords, symbols, typed/token matchers - the
    /// overwhelming majority) are evaluated frame-free via
    /// `try_terminal_inline`; compound terminators fall back to a full
    /// sub-parse through `try_match_grammar_at_depth`. The parser position is
    /// restored afterwards. Budget errors (`max_parse_depth`, `max_parse_nodes`)
    /// always propagate; other probe errors count as "no match", matching the
    /// previous call sites' behaviour.
    #[inline]
    pub(crate) fn terminator_matches_at(
        &mut self,
        term_id: GrammarId,
        pos: usize,
        sub_terminators: &[GrammarId],
        depth: usize,
    ) -> Result<bool, crate::parser::ParseError> {
        let saved = self.pos;
        self.pos = pos;
        let result = match self.try_terminal_inline(term_id, None, depth) {
            Ok(Some(mr)) => Ok(!mr.is_empty()),
            Ok(None) => match self.try_match_grammar_at_depth(term_id, pos, sub_terminators, depth)
            {
                Ok(end_pos) => Ok(end_pos > pos),
                Err(e) if e.is_budget_error() => Err(e),
                Err(_) => Ok(false),
            },
            Err(e) if e.is_budget_error() => Err(e),
            Err(_) => Ok(false),
        };
        self.pos = saved;
        result
    }

    /// Prune terminators for table-driven parsing based on simple matchers.
    ///
    /// This is the table-driven equivalent of prune_terminators().
    fn prune_terminators(&mut self, terminators: &[GrammarId]) -> SmallVec<[GrammarId; 8]> {
        // Reuse the same pruning logic as prune_options
        self.prune_options(terminators.iter().copied())
    }

    pub(crate) fn trim_to_terminator_at_depth(
        &mut self,
        start_idx: usize,
        terminators: &[GrammarId],
        depth: usize,
    ) -> Result<usize, crate::parser::ParseError> {
        let segments = self.tokens;

        if start_idx >= segments.len() {
            vdebug!(
                "[TRIM_TO_TERM_TABLE] start_idx {} >= segments.len() {}, returning {}",
                start_idx,
                segments.len(),
                segments.len()
            );
            return Ok(segments.len());
        }

        // PYTHON PARITY: `trim_to_terminator` enters `deeper_match("Trim-GreedyA-@0")` (+1)
        // for the immediate terminator check.
        let imm_depth = depth + crate::parser::table_driven::parity::DEPTH_STEP_COMBINATOR;
        self.check_parse_depth(imm_depth, start_idx, None)?;

        let pruned_terms = self.prune_options(terminators.iter().copied());
        vdebug!(
            "[TRIM_TO_TERM_TABLE] Scanning for terminators from idx={}, pruned_terms={:?}",
            start_idx,
            pruned_terms
        );
        for term in pruned_terms.iter() {
            #[cfg(feature = "verbose-debug")]
            let grammar_name = self.grammar_ctx.grammar_id_name(*term);
            vdebug!(
                "[TRIM_TO_TERM_TABLE] Trying terminator {:?} (name: {}) at idx={}",
                term,
                grammar_name,
                start_idx
            );
            if self.terminator_matches_at(*term, start_idx, &[], imm_depth)? {
                vdebug!(
                    "[TRIM_TO_TERM_TABLE] Terminator {:?} (name: {}) matched immediately at idx={}, returning start_idx={}",
                    term,
                    grammar_name,
                    start_idx,
                    start_idx
                );
                // Terminator matched immediately at (or right after) start_idx.
                // Return start_idx so that max_idx is trimmed to exclude the
                // terminator and any content it covers.
                return Ok(start_idx);
            } else {
                vdebug!(
                    "[TRIM_TO_TERM_TABLE] Terminator {:?} (name: {}) did NOT match at idx={}",
                    term,
                    grammar_name,
                    start_idx
                );
            }
        }

        // PYTHON PARITY: `trim_to_terminator` enters `deeper_match("Trim-GreedyB-@0")` (+1)
        // before calling `greedy_match`, which enters `deeper_match("GreedyUntil")` (+1).
        let greedy_parent_depth =
            depth + crate::parser::table_driven::parity::DEPTH_STEP_COMBINATOR;
        self.check_parse_depth(greedy_parent_depth, start_idx, None)?;
        let term_match = self.greedy_match_at_depth(
            start_idx,
            terminators,
            self.tokens.len(),
            greedy_parent_depth,
        )?;
        vdebug!(
            "[TRIM_TO_TERM_TABLE] greedy_match returned {:?}",
            term_match
        );
        // term_match.1 is already the last code index before the terminator (computed by greedy_match)
        let final_idx = term_match.1;
        vdebug!(
            "[TRIM_TO_TERM_TABLE] Using term_match.1 as final_idx: {}",
            final_idx
        );
        Ok(final_idx)
    }
}

#[cfg(test)]
mod tests {
    use std::str::FromStr;

    use sqlfluffrs_dialects::Dialect;
    use sqlfluffrs_lexer::{LexInput, Lexer};

    use crate::parser::Parser;

    /// The glued second `BEGIN` still terminates, so like Python there's no match.
    #[test]
    fn test_keyword_terminator_not_preceded_by_whitespace() {
        let dialect = Dialect::from_str("oracle").expect("dialect");
        let grammar_id = dialect
            .get_segment_grammar("BeginEndSegment")
            .expect("segment grammar")
            .grammar_id;
        let lexer = Lexer::new(None, dialect.get_lexers().to_vec());
        let (tokens, _) = lexer.lex(
            LexInput::String("BEGIN\nBEGIN\n    NULL;\nEND".to_string()),
            false,
        );
        assert_eq!(tokens[1].token_type, "newline");
        let mut adjacent = tokens.clone();
        adjacent.remove(1);
        for (label, toks) in [("gap kept", &tokens), ("adjacent", &adjacent)] {
            let mut parser = Parser::new(toks, dialect, hashbrown::HashMap::new());
            let mr = parser
                .parse_table_iterative_match_result(grammar_id, &[])
                .expect("parse");
            assert!(mr.is_empty(), "{label}: matched to {}", mr.end());
        }
    }
}
