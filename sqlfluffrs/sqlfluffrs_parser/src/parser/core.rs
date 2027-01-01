//! Core Parser struct and implementation
//!
//! This module contains the Parser struct definition and its core methods
//! including the main entry point for parsing with grammar.

use crate::parser::match_result::{self, MatchedClass, SegmentKwargs};
use std::borrow::Cow;
use std::sync::Arc;

use crate::parser::table_driven::frame::{TableFrameResult, TableParseFrame};
use crate::parser::FrameState;
use crate::parser::{MatchResult, MetaSegment};

use super::{cache::TableParseCache, Node, ParseError};
use sqlfluffrs_dialects::Dialect;
use sqlfluffrs_types::regex::RegexMode;
use sqlfluffrs_types::Token;
// NEW: Table-driven grammar support
use sqlfluffrs_types::{GrammarContext, GrammarId, GrammarVariant, NO_REGEX, NO_STRING};

/// Read a string-id list from aux_data region starting at ``offset``.
/// Layout is ``[count, string_id_0, string_id_1, ...]``.
///
/// Returns an empty Vec when data is absent/corrupt or pre-schema-extension.
fn read_string_ids_from_aux(
    tables: &sqlfluffrs_types::GrammarTables,
    offset: usize,
    aux_end: usize,
) -> Vec<u32> {
    if offset >= aux_end {
        return Vec::new();
    }
    let count = tables.aux_data[offset] as usize;
    let start = offset + 1;
    let end = start.saturating_add(count);
    if end > aux_end {
        return Vec::new();
    }
    tables.aux_data[start..end]
        .iter()
        .copied()
        .filter(|id| *id != NO_STRING)
        .collect()
}

/// Returns the `[start, end)` bounds of `grammar_id`'s `aux_data` block.
///
/// The end is always `aux_data.len()`: the inst/class_types reads in the
/// callers are count-prefixed and self-delimiting, so `aux_end` is only a
/// safety bound, never a delimiter. The next grammar's offset slot can't be
/// used: blocks aren't stored in grammar-id order, and some variants (e.g.
/// Ref) store a string id there, which truncated this block's class_types.
///
/// NOTE: codegen (build_parsers.py) unconditionally emits the new-schema fields
/// (instance_types + class_types) for every String/Typed/Multi/Regex parser, so
/// those fields are always present for the grammars that reach these handlers;
/// the `aux_end >= aux_start + N` checks in the callers are bounds guards, not a
/// real old- vs new-schema discriminator.
#[inline]
fn aux_block_bounds(
    tables: &sqlfluffrs_types::GrammarTables,
    grammar_id: GrammarId,
) -> (usize, usize) {
    let aux_start = tables.aux_data_offsets[grammar_id.get() as usize] as usize;
    (aux_start, tables.aux_data.len())
}

/// Diagnostic counters accumulated during a parse.
///
/// Pure instrumentation: nothing here affects parse results, so every field is a
/// `Cell<usize>` updated through `&self`. Grouped into one struct to keep the
/// `Parser` struct focused on parsing state and to expose the counters as a unit
/// via [`Parser::diagnostics`] rather than field-by-field across the FFI boundary.
#[derive(Debug, Default)]
pub struct ParserMetrics {
    /// Number of `prune_options` calls.
    pub pruning_calls: std::cell::Cell<usize>,
    /// Total options considered across all prune calls.
    pub pruning_total: std::cell::Cell<usize>,
    /// Options kept after pruning.
    pub pruning_kept: std::cell::Cell<usize>,
    /// Options that had a simple hint.
    pub pruning_hinted: std::cell::Cell<usize>,
    /// Options that returned None (too complex to hint).
    pub pruning_complex: std::cell::Cell<usize>,
    /// Match attempts (mirrors Python's `longest_match` accounting).
    pub match_attempts: std::cell::Cell<usize>,
    /// Successful matches.
    pub match_successes: std::cell::Cell<usize>,
    /// Early exits taken on an already-complete match.
    pub complete_match_early_exits: std::cell::Cell<usize>,
    /// Terminator checks performed.
    pub terminator_checks: std::cell::Cell<usize>,
    /// Terminator hits (early exits caused by a terminator).
    pub terminator_hits: std::cell::Cell<usize>,
    /// `try_terminal_inline` calls that matched a terminal variant frame-free.
    pub terminal_fast_path_hits: std::cell::Cell<usize>,
    /// `try_terminal_inline` calls that fell back to the frame-based path
    /// (candidate was not a synchronous terminal variant).
    pub terminal_fast_path_misses: std::cell::Cell<usize>,
}

impl ParserMetrics {
    /// Snapshot the counters as a name -> value map (for debug/FFI reporting).
    fn as_map(&self) -> std::collections::HashMap<String, usize> {
        let mut m = std::collections::HashMap::new();
        m.insert("pruning_calls".to_string(), self.pruning_calls.get());
        m.insert("pruning_total".to_string(), self.pruning_total.get());
        m.insert("pruning_kept".to_string(), self.pruning_kept.get());
        m.insert("pruning_hinted".to_string(), self.pruning_hinted.get());
        m.insert("pruning_complex".to_string(), self.pruning_complex.get());
        m.insert("match_attempts".to_string(), self.match_attempts.get());
        m.insert("match_successes".to_string(), self.match_successes.get());
        m.insert(
            "complete_match_early_exits".to_string(),
            self.complete_match_early_exits.get(),
        );
        m.insert(
            "terminator_checks".to_string(),
            self.terminator_checks.get(),
        );
        m.insert("terminator_hits".to_string(), self.terminator_hits.get());
        m.insert(
            "terminal_fast_path_hits".to_string(),
            self.terminal_fast_path_hits.get(),
        );
        m.insert(
            "terminal_fast_path_misses".to_string(),
            self.terminal_fast_path_misses.get(),
        );
        m
    }
}

/// Every indent-config key handed out so far. The parser keys `indent_config`
/// by `&'static str`, so each distinct key is leaked once per process, not once
/// per parse.
static INDENT_KEYS: std::sync::LazyLock<std::sync::Mutex<hashbrown::HashSet<&'static str>>> =
    std::sync::LazyLock::new(Default::default);

/// Build a parser `indent_config` from owned keys, interning each key.
pub fn intern_indent_config(
    config: impl IntoIterator<Item = (String, bool)>,
) -> hashbrown::HashMap<&'static str, bool> {
    config
        .into_iter()
        .map(|(k, v)| {
            // Lock per key: holding it across `config`'s iterator would
            // deadlock an iterator that itself interns.
            let mut keys = INDENT_KEYS.lock().unwrap_or_else(|e| e.into_inner());
            let key = match keys.get(k.as_str()) {
                Some(&key) => key,
                None => {
                    let key: &'static str = Box::leak(k.into_boxed_str());
                    keys.insert(key);
                    key
                }
            };
            (key, v)
        })
        .collect()
}

/// The main parser struct that holds parsing state and provides parsing methods.
///
/// Fields are `pub(crate)`: the parser's public API is the methods re-exported from
/// [`crate::parser`] (plus the `PyParser` bindings), not its internal state.
pub struct Parser<'a> {
    pub(crate) tokens: &'a [Token],
    pub(crate) pos: usize, // current position in tokens
    pub(crate) dialect: Dialect,
    pub(crate) table_cache: TableParseCache, // Frame-level cache
    pub(crate) cache_enabled: bool,
    /// Diagnostic counters (instrumentation only; see [`ParserMetrics`]).
    pub(crate) metrics: ParserMetrics,
    /// Cache for terminator match results: (position, grammar_id) -> matches
    /// Key insight: the same terminator at the same position will always give the same result.
    /// This avoids redundant parse_table_iterative calls from nested Delimited grammars.
    pub(crate) terminator_match_cache: hashbrown::HashMap<(usize, u32), bool>,
    // Table-driven grammar support
    pub(crate) grammar_ctx: GrammarContext<'static>,
    /// Indentation configuration (key -> enabled)
    /// Used by conditional meta segments (e.g., indented_joins=true enables Indent/Dedent)
    pub(crate) indent_config: hashbrown::HashMap<&'static str, bool>,
    /// Memoizes a Ref's resolved child grammar (ref grammar_id -> child grammar_id).
    /// The resolution (element children / by-name dialect lookup) depends only on
    /// the Ref's grammar_id, but the same Ref is hit thousands of times per parse,
    /// so caching it avoids repeating the by-name `get_*_segment_grammar` match.
    /// `None` value = no child (the Ref resolves to Empty).
    pub(crate) ref_child_cache: hashbrown::HashMap<u32, Option<u32>>,
    /// Maximum number of main-loop iterations before aborting.
    /// Configurable via `rust_parser_max_iterations` in `.sqlfluff`.
    pub(crate) max_parser_iterations: usize,
    /// Iteration count at which a warning is emitted (the former hard limit).
    /// Configurable via `rust_parser_warn_threshold` in `.sqlfluff`.
    pub(crate) parser_warn_threshold: usize,
    /// Maximum parse depth (mirrors Python's `ParseContext.match_depth`). 0 = no limit.
    pub(crate) max_parse_depth: usize,
    /// Active Python-parity parse depth for re-entrant sub-parses (excludes,
    /// terminators, greedy scans). Always restored on return.
    pub(crate) current_depth: usize,
    /// Maximum parse nodes in the accepted parse tree. 0 = no limit.
    pub(crate) max_parse_nodes: usize,
    /// Frame-stack buffers reused across (re-entrant) iterative parses, so
    /// terminator probes don't regrow a fresh stack each time.
    pub(crate) frame_stack_pool: Vec<Vec<TableParseFrame>>,
    /// Shared empty terminator set (avoids allocating an empty `Arc<[_]>`).
    pub(crate) empty_terminators: Arc<[GrammarId]>,
    /// Last terminator set built from a slice, reused while the same slice
    /// recurs (e.g. greedy_match probing one set at many positions).
    pub(crate) last_terminators: Arc<[GrammarId]>,
}

impl<'a> Parser<'a> {
    /// Default max parse depth when not specified (DoS mitigation; matches Python config default).
    pub const DEFAULT_MAX_PARSE_DEPTH: usize = 600;

    /// Create a new Parser instance with table-driven grammar support.
    /// Uses DEFAULT_MAX_PARSE_DEPTH (600) unless overridden via new_with_max_parse_depth.
    pub fn new(
        tokens: &'a [Token],
        dialect: Dialect,
        indent_config: hashbrown::HashMap<&'static str, bool>,
    ) -> Parser<'a> {
        Self::new_with_max_parse_depth(
            tokens,
            dialect,
            indent_config,
            Self::DEFAULT_MAX_PARSE_DEPTH,
        )
    }

    /// Create a new Parser with a max parse depth (DoS mitigation).
    /// A value of 0 disables the limit.
    pub fn new_with_max_parse_depth(
        tokens: &'a [Token],
        dialect: Dialect,
        indent_config: hashbrown::HashMap<&'static str, bool>,
        max_parse_depth: usize,
    ) -> Parser<'a> {
        let root = dialect.get_root_grammar();
        let grammar_ctx = GrammarContext::new(root.tables);
        Parser {
            tokens,
            pos: 0,
            dialect,
            // The frame cache grows to several times the token count; pre-size it
            // to avoid repeated rehashing of a map that reaches thousands of entries.
            table_cache: TableParseCache::with_capacity(tokens.len().saturating_mul(8)),
            metrics: ParserMetrics::default(),
            terminator_match_cache: hashbrown::HashMap::new(),
            cache_enabled: true,
            grammar_ctx,
            indent_config,
            ref_child_cache: hashbrown::HashMap::new(),
            max_parser_iterations: 3_000_000,
            parser_warn_threshold: 2_000_000,
            max_parse_depth,
            current_depth: 0,
            max_parse_nodes: 0,
            frame_stack_pool: Vec::new(),
            empty_terminators: Arc::from([]),
            last_terminators: Arc::from([]),
        }
    }

    /// Override the iteration limits for this parser (builder pattern).
    pub fn with_parser_limits(
        mut self,
        max_parser_iterations: usize,
        parser_warn_threshold: usize,
    ) -> Self {
        self.max_parser_iterations = max_parser_iterations;
        self.parser_warn_threshold = parser_warn_threshold;
        self
    }

    /// Override the parse tree node limit for this parser (builder pattern).
    pub fn with_node_limit(mut self, max_parse_nodes: usize) -> Self {
        self.max_parse_nodes = max_parse_nodes;
        self
    }

    /// Check whether `depth` exceeds `max_parse_depth`.
    #[inline]
    pub(crate) fn check_parse_depth(
        &self,
        depth: usize,
        pos: usize,
        grammar_id: Option<GrammarId>,
    ) -> Result<(), ParseError> {
        if crate::parser::table_driven::parity::exceeds_max_parse_depth(depth, self.max_parse_depth)
        {
            return Err(ParseError::max_parse_depth_exceeded(
                self.max_parse_depth,
                Some(pos),
                grammar_id,
            ));
        }
        Ok(())
    }

    fn check_parse_node_limit(
        &self,
        match_result: &MatchResult,
        base_node_count: usize,
    ) -> Result<(), ParseError> {
        if self.max_parse_nodes == 0 {
            return Ok(());
        }

        let node_count = base_node_count + match_result.node_count();
        if node_count > self.max_parse_nodes {
            return Err(ParseError::with_context(
                format!(
                    "Maximum parse node count exceeded (limit {}). This may indicate unusually large SQL or a malicious input.",
                    self.max_parse_nodes
                ),
                Some(match_result.start()),
                None,
            ));
        }

        Ok(())
    }

    pub(crate) fn check_parse_subtree_limit(
        &self,
        match_result: &MatchResult,
    ) -> Result<(), ParseError> {
        if self.max_parse_nodes == 0 {
            return Ok(());
        }

        let node_count = match_result.node_count();
        if node_count > self.max_parse_nodes {
            return Err(ParseError::with_context(
                format!(
                    "Maximum parse node count exceeded (limit {}). This may indicate unusually large SQL or a malicious input.",
                    self.max_parse_nodes
                ),
                Some(match_result.start()),
                None,
            ));
        }

        Ok(())
    }

    /// Enable or disable the parse cache (for debugging)
    pub fn set_cache_enabled(&mut self, enabled: bool) {
        self.cache_enabled = enabled;
    }

    /// Current position in the token stream (index of the next token to consume).
    pub fn position(&self) -> usize {
        self.pos
    }

    /// Snapshot the parser's diagnostic counters as a name -> value map.
    ///
    /// Pure instrumentation; the values have no effect on parse results. Used by the
    /// Python bindings and perf debugging instead of reaching into individual counters.
    pub fn diagnostics(&self) -> std::collections::HashMap<String, usize> {
        self.metrics.as_map()
    }

    /// Borrow the raw diagnostic counters.
    ///
    /// Cheaper than [`Parser::diagnostics`] (no map allocation), so benchmarks can read
    /// individual counters inside timed regions without distorting measurements.
    pub fn metrics(&self) -> &ParserMetrics {
        &self.metrics
    }

    /// Parse-cache stats as `(hits, misses, hit_rate)`.
    pub fn cache_stats(&self) -> (usize, usize, f64) {
        self.table_cache.stats()
    }

    /// Number of entries currently held in the parse cache.
    pub fn cache_entries(&self) -> usize {
        self.table_cache.len()
    }

    /// Parse and return MatchResult
    ///
    /// We can pass either Rust's or Python's implementation of `apply` to convert the MatchResult into a Node.
    pub fn call_rule_as_root(&mut self) -> Result<MatchResult, ParseError> {
        // Obtain the root grammar for this dialect
        let root_grammar = self.dialect.get_root_grammar().clone();

        // Find the last code token position (for trailing non-code tokens)
        let mut last_code_pos = self.tokens.len();
        for (i, token) in self.tokens.iter().enumerate().rev() {
            if token.is_code() {
                last_code_pos = i + 1;
                break;
            }
        }

        let token_slice_orig = self.tokens;
        let token_slice = &self.tokens[..last_code_pos];

        if token_slice.is_empty() {
            // Return empty match result
            return Ok(MatchResult::empty_at(0));
        }

        self.tokens = token_slice;

        // Parse using the root grammar
        let grammar_id = root_grammar.grammar_id;
        let tables = root_grammar.tables;
        self.grammar_ctx = GrammarContext::new(tables);
        let result = self.parse_table_iterative_match_result(grammar_id, &[]);
        self.tokens = token_slice_orig;

        match result {
            Ok(match_result) => {
                self.check_parse_node_limit(&match_result, token_slice.len())?;
                Ok(match_result)
            }
            Err(err) => Err(err),
        }
    }

    /// Validate that `segment_name`'s grammar matches all tokens (`0..len`)
    /// without introducing unparsable segments.
    ///
    /// Mirrors `BaseSegment.validate_segment_with_reparse`:
    /// - `Ok(Some(true))`  — full match with no unparsables.
    /// - `Ok(Some(false))` — incomplete match, or an unparsable was introduced
    ///   when `has_opening_unparsables` is false.
    /// - `Ok(None)`        — grammar not found in Rust tables, or both opening
    ///   and closing trees contain unparsables (caller should fall back to
    ///   Python's segment-equality comparison).
    pub fn validate_segment(
        &mut self,
        segment_name: &str,
        has_opening_unparsables: bool,
    ) -> Result<Option<bool>, ParseError> {
        let root_grammar = if segment_name == "Root" {
            self.dialect.get_root_grammar()
        } else {
            let Some(g) = self.dialect.get_segment_grammar(segment_name) else {
                return Ok(None);
            };
            g
        };

        if self.max_parse_nodes > 0 && self.tokens.len() > self.max_parse_nodes {
            return Err(ParseError::with_context(
                format!(
                    "Maximum parse node count exceeded (limit {}). This may indicate unusually large SQL or a malicious input.",
                    self.max_parse_nodes
                ),
                Some(0),
                None,
            ));
        }

        self.grammar_ctx = GrammarContext::new(root_grammar.tables);
        let match_result = self.parse_table_iterative_match_result(root_grammar.grammar_id, &[])?;
        self.check_parse_node_limit(&match_result, self.tokens.len())?;

        if match_result.matched_slice != (0..self.tokens.len()) {
            return Ok(Some(false));
        }

        if !match_result.contains_unparsable() {
            return Ok(Some(true));
        }

        if !has_opening_unparsables {
            return Ok(Some(false));
        }

        // Both opening and closing have unparsables: let Python compare the
        // actual unparsable segment sets (`opening_unparsables >= closing_unparsables`).
        Ok(None)
    }

    pub fn root_parse(&mut self) -> Result<Node, ParseError> {
        // Obtain the root grammar for this dialect
        let root_grammar = self.dialect.get_root_grammar().clone();

        // Find first code position (trim leading non-code), mirroring Python's _start_idx loop
        let mut first_code_pos = self.tokens.len();
        for (i, token) in self.tokens.iter().enumerate() {
            if token.is_code() {
                first_code_pos = i;
                break;
            }
        }

        // Find last code position (trim trailing non-code), mirroring Python's _end_idx loop
        let mut last_code_pos = self.tokens.len();
        for (i, token) in self.tokens.iter().enumerate().rev() {
            if token.is_code() {
                last_code_pos = i + 1;
                break;
            }
        }

        // No code tokens at all — return a file segment containing only non-code, mirroring
        // Python's `if _start_idx == _end_idx: return cls(segments, fname=fname)`.
        if first_code_pos >= last_code_pos {
            let file_mr = MatchResult {
                matched_slice: 0..self.tokens.len(),
                matched_class: Some(MatchedClass::root()),
                insert_segments: vec![],
                child_matches: vec![],
            };
            self.check_parse_node_limit(&file_mr, self.tokens.len())?;
            let nodes = file_mr.apply(self.tokens);
            return Ok(nodes.into_iter().next().unwrap_or_default());
        }

        let token_slice_orig = self.tokens;
        // Mirror Python: pass segments[:_end_idx] and start matching at _start_idx
        self.tokens = &token_slice_orig[..last_code_pos];
        self.pos = first_code_pos;

        // Parse using the root grammar
        let grammar_id = root_grammar.grammar_id;
        let tables = root_grammar.tables;
        self.grammar_ctx = GrammarContext::new(tables);
        let grammar_name = self.grammar_ctx.grammar_id_name(grammar_id).to_string();
        let match_result = self.parse_table_iterative_match_result(grammar_id, &[])?;
        let match_end = match_result.end();

        // Restore parser state
        self.tokens = token_slice_orig;
        self.pos = 0;

        // Build the content child, mirroring Python's three-way branch:
        //   if not match      → UnparsableSegment(segments[_start_idx:_end_idx])
        //   elif _unmatched   → matched + non-code gap + UnparsableSegment(first_code..)
        //   else              → matched (+ any trailing non-code via gap-fill)
        let content_child: Arc<MatchResult> = if match_result.is_empty() {
            // No match at all – wrap the entire code region as unparsable
            Arc::new(MatchResult::with_error(
                first_code_pos,
                last_code_pos,
                grammar_name,
                first_code_pos,
            ))
        } else if match_end < last_code_pos {
            // Partial match – find the first code token in the unmatched tail
            let first_code_in_unmatched = token_slice_orig[match_end..last_code_pos]
                .iter()
                .position(|t| t.is_code())
                .map(|i| match_end + i)
                .unwrap_or(last_code_pos);

            // Wrap the code tail as UnparsableSegment("Nothing else in FileSegment.")
            let unparsable = Arc::new(MatchResult::with_error(
                first_code_in_unmatched,
                last_code_pos,
                "Nothing else in FileSegment.".to_string(),
                first_code_in_unmatched,
            ));

            // A wrapper (no segment class) that holds both the matched result and
            // the unparsable tail; gap-fill handles non-code between them.
            Arc::new(MatchResult {
                matched_slice: first_code_pos..last_code_pos,
                matched_class: None,
                insert_segments: vec![],
                child_matches: vec![Arc::new(match_result), unparsable],
            })
        } else {
            // Full match — trailing non-code is captured by gap-fill in apply()
            Arc::new(match_result)
        };

        // Wrap content in a root (file) node spanning ALL tokens so that leading and
        // trailing non-code are gap-filled, mirroring Python's
        // `cls(segments[:_start_idx] + content + segments[_end_idx:], fname=fname)`.
        let file_mr = MatchResult {
            matched_slice: 0..token_slice_orig.len(),
            matched_class: Some(MatchedClass::root()),
            insert_segments: vec![],
            child_matches: vec![content_child],
        };
        self.check_parse_node_limit(&file_mr, token_slice_orig.len())?;
        let root_nodes = file_mr.apply(token_slice_orig);
        Ok(root_nodes.into_iter().next().unwrap_or_default())
    }

    // ============================================================================
    // Table-Driven Handler Methods (Base Parsers)
    // ============================================================================

    /// Handle StringParser using table-driven approach
    pub(crate) fn handle_string_parser(
        &mut self,
        grammar_id: GrammarId,
    ) -> Result<MatchResult, ParseError> {
        // Extract all data from tables first (before any self methods)
        let tables = self.grammar_ctx.tables();

        // StringParser stores either:
        //   old schema: [template_id, token_type_id, raw_class_id]
        //   new schema: [template_id, token_type_id, raw_class_id, inst_count, inst_type_ids...,
        //                class_types_count, class_type_ids...]
        // aux_data_offsets maps instruction -> aux_data start for variable-length aux.
        let (aux_start, aux_end) = aux_block_bounds(tables, grammar_id);
        let template_id = tables.aux_data[aux_start];
        let token_type_id = tables.aux_data[aux_start + 1];
        let raw_class_id = tables.aux_data[aux_start + 2];

        let template = tables.get_string(template_id);
        let token_type = tables.get_string(token_type_id);
        let raw_class = tables.get_string(raw_class_id);
        let (configured_instance_type_ids, raw_class_class_type_ids) = if aux_end >= aux_start + 4 {
            let inst_count = tables.aux_data[aux_start + 3] as usize;
            let inst_start = aux_start + 4;
            let inst_end = inst_start.saturating_add(inst_count);
            let inst_ids = if inst_end <= aux_end {
                tables.aux_data[inst_start..inst_end]
                    .iter()
                    .copied()
                    .filter(|id| *id != NO_STRING)
                    .collect::<Vec<_>>()
            } else {
                vec![token_type_id]
            };
            // Read raw_class._class_types ids from aux_data (after instance_types)
            let ct_ids = read_string_ids_from_aux(tables, inst_end, aux_end);
            (inst_ids, ct_ids)
        } else {
            (vec![token_type_id], vec![])
        };
        let casefold = self.grammar_ctx.casefold(grammar_id);
        let grammar_trim_chars = self.grammar_ctx.trim_chars(grammar_id);

        vdebug!(
            "StringParser[table]: pos={}, template='{}', token_type='{}', raw_class='{}'",
            self.pos,
            template,
            token_type,
            raw_class
        );

        match self.peek() {
            Some(tok)
                if tok.raw().eq_ignore_ascii_case(template)
                    && tok.is_code()
                    // Client text is matched by type only (see `Token::client_text_token`).
                    && !tok.is_type(&["client_text"]) =>
            {
                let token_pos = self.pos;
                let configured_instance_types = configured_instance_type_ids
                    .iter()
                    .map(|id| tables.get_string(*id).to_string())
                    .collect::<Vec<_>>();
                let raw_class_class_types = raw_class_class_type_ids
                    .iter()
                    .map(|id| tables.get_string(*id).to_string())
                    .collect::<Vec<_>>();
                let mut segment_kwargs = match_result::segment_kwargs_from_token(
                    tok,
                    token_type,
                    Some(configured_instance_types),
                    casefold,
                );
                segment_kwargs.class_types = Some(raw_class_class_types);
                if let Some(grammar_tc) = grammar_trim_chars {
                    segment_kwargs.trim_chars = Some(grammar_tc);
                }
                let result = MatchResult {
                    matched_slice: token_pos..token_pos + 1,
                    matched_class: Some(MatchedClass {
                        class_name: Cow::Borrowed(raw_class),
                        segment_type: Some(Cow::Borrowed(token_type)),
                        class_type: self.dialect.get_segment_type(raw_class).map(Cow::Borrowed),
                        segment_kwargs,
                    }),
                    ..Default::default()
                };

                #[cfg(feature = "verbose-debug")]
                {
                    let raw = tok.raw().to_owned();

                    vdebug!(
                        "StringParser[table] MATCHED: token='{}' as {} (type={}) at pos={}",
                        raw,
                        raw_class,
                        token_type,
                        token_pos
                    );
                }
                self.bump();

                // PYTHON PARITY: matched_class is the raw_class (segment class name)
                // and instance_types contains the token_type from the parser
                // This matches Python's _match_at() which sets:
                // - matched_class=self.raw_class
                // - segment_kwargs with instance_types from segment_kwargs()
                Ok(result)
            }
            _ => {
                vdebug!(
                    "StringParser[table] NOMATCH: template='{}', token={:?}",
                    template,
                    self.peek().map(|t| t.raw())
                );
                Ok(MatchResult::empty_at(self.pos))
            }
        }
    }

    /// Handle TypedParser using table-driven approach
    pub(crate) fn handle_typed_parser(
        &mut self,
        mut frame: TableParseFrame,
    ) -> Result<TableFrameResult, ParseError> {
        vdebug!(
            "START TypedParser: frame_id={}, pos={}, grammar_id={:?}",
            frame.frame_id,
            frame.pos,
            frame.grammar_id
        );
        self.pos = frame.pos;
        let match_result = self.typed_parser_match(frame.grammar_id)?;
        // On a failed match `typed_parser_match` leaves the position at the
        // frame position, so `self.pos` is the correct end position either way.
        frame.end_pos = Some(self.pos);
        frame.state = FrameState::Complete(Arc::new(match_result));
        Ok(TableFrameResult::Push(frame))
    }

    /// Frame-less core of the TypedParser match, shared by the frame handler
    /// above and the inline terminal fast path in OneOf. Matches at
    /// `self.pos`, which is advanced past the token on success and left
    /// unchanged on a failed match.
    pub(crate) fn typed_parser_match(
        &mut self,
        grammar_id: GrammarId,
    ) -> Result<MatchResult, ParseError> {
        let ctx = &self.grammar_ctx;
        // Extract all data from tables first (before any self methods)
        let tables = ctx.tables();

        // TypedParser stores either:
        //   old schema: [template_id, token_type_id, raw_class_id]
        //   new schema: [template_id, token_type_id, raw_class_id, inst_count, inst_type_ids...,
        //                class_types_count, class_type_ids...]
        // aux_data_offsets maps instruction -> aux_data start for variable-length aux.
        let (aux_start, aux_end) = aux_block_bounds(tables, grammar_id);
        let template_id = tables.aux_data[aux_start];
        let token_type_id = tables.aux_data[aux_start + 1];
        let raw_class_id = tables.aux_data[aux_start + 2];

        let template = tables.get_string(template_id);
        let token_type = tables.get_string(token_type_id);
        let raw_class = tables.get_string(raw_class_id);
        let (configured_instance_type_ids, raw_class_class_type_ids) = if aux_end >= aux_start + 4 {
            let inst_count = tables.aux_data[aux_start + 3] as usize;
            let inst_start = aux_start + 4;
            let inst_end = inst_start.saturating_add(inst_count);
            let inst_ids = if inst_end <= aux_end {
                tables.aux_data[inst_start..inst_end]
                    .iter()
                    .copied()
                    .filter(|id| *id != NO_STRING)
                    .collect::<Vec<_>>()
            } else {
                vec![token_type_id]
            };
            let ct_ids = read_string_ids_from_aux(tables, inst_end, aux_end);
            (inst_ids, ct_ids)
        } else {
            (vec![token_type_id], vec![])
        };
        let casefold = self.grammar_ctx.casefold(grammar_id);
        let grammar_trim_chars = self.grammar_ctx.trim_chars(grammar_id);

        vdebug!(
            "TypedParser[table]: pos={}, template='{}', token_type='{}'",
            self.pos,
            template,
            token_type
        );

        match self.peek() {
            Some(tok) if tok.is_type(&[template]) => {
                // Capture all token-derived data before mutating self
                let token_pos = self.pos;
                #[cfg(feature = "verbose-debug")]
                {
                    let raw = tok.raw().to_owned();
                    let token_type_val = tok.token_type.clone();
                    let inst_types = tok.instance_types.clone();
                    let class_types = tok.class_types();

                    vdebug!(
                        "TypedParser[table] MATCHED: type='{}', raw='{}' at pos={}",
                        token_type_val,
                        raw,
                        token_pos
                    );

                    // Extra debug: show token instance/class types
                    vdebug!(
                        "TypedParser[table] MATCH DETAILS: grammar_id={:?}, token_idx={}, instance_types={:?}, class_types={:?}",
                        grammar_id,
                        token_pos,
                        inst_types,
                        class_types
                    );
                }

                // Build instance_types following Python TypedParser logic.
                //
                // Python parity note: `Ref("CodeSegment")` in Python resolves to
                // `CodeSegment.match()` which uses `isinstance(seg, CodeSegment)`.
                // When a token matches via isinstance (e.g. WordSegment is-a CodeSegment),
                // Python returns the segment UNCHANGED - preserving its original type.
                //
                // TypedParser only overrides the type when an explicit `type=` argument
                // was given. This is detectable: if `_instance_types[0] == raw_class.type`
                // there was no explicit override. If they differ, there was.
                //
                // In Rust, "no explicit override" means `token_type == cls_type` (the
                // TypedParser's configured type equals the class's base type). In that
                // case we preserve the token's own type (isinstance semantics). Otherwise
                // we keep the TypedParser's configured override type.
                let mut configured_instance_types = configured_instance_type_ids
                    .iter()
                    .map(|id| tables.get_string(*id).to_string())
                    .collect::<Vec<_>>();
                if configured_instance_types.is_empty() {
                    configured_instance_types.push(token_type.to_string());
                }

                let class_type = self.dialect.get_segment_type(raw_class);

                let (effective_segment_type, instance_types_vec) = if let Some(cls_type) =
                    class_type
                {
                    // Python parity: TypedParser always overrides the token's
                    // instance_types with its configured `_instance_types`
                    // (= `configured_instance_types`), so the leaf type is
                    // `_instance_types[0]` (e.g. `literal`, not the token's
                    // lexer type `file_literal`).
                    let mut vec = configured_instance_types;
                    if !vec.iter().any(|t| t == cls_type) {
                        vec.push(cls_type.to_string());
                    }
                    if template != cls_type && !vec.iter().any(|t| t == template) {
                        vec.push(template.to_string());
                    }
                    let effective_type = vec
                        .first()
                        .cloned()
                        .unwrap_or_else(|| token_type.to_string());
                    vdebug!(
                        "TypedParser[table] configured-path: token_type='{}' cls_type='{}' template='{}' instance_types={:?}",
                        token_type,
                        cls_type,
                        template,
                        vec
                    );
                    (effective_type, vec)
                } else {
                    // Fallback: no class type info available, use TypedParser config as-is
                    log::warn!(
                        "Could not find segment type for class '{}', using fallback",
                        raw_class
                    );
                    let mut vec = configured_instance_types;
                    if template != token_type && !vec.iter().any(|t| t == template) {
                        vec.push(template.to_string());
                    }
                    let effective_type = vec
                        .first()
                        .cloned()
                        .unwrap_or_else(|| token_type.to_string());
                    (effective_type, vec)
                };

                vdebug!(
                    "TypedParser[table] final: effective_segment_type='{}', instance_types={:?} (raw_class={}, class_type={:?}, template={})",
                    effective_segment_type,
                    instance_types_vec,
                    raw_class,
                    class_type,
                    template
                );

                // Return MatchResult with raw_class as matched_class (segment class)
                // and computed instance_types (semantic type hierarchy)
                let mut segment_kwargs = match_result::segment_kwargs_from_token(
                    tok,
                    &effective_segment_type,
                    Some(instance_types_vec),
                    casefold,
                );
                let raw_class_class_types = raw_class_class_type_ids
                    .iter()
                    .map(|id| tables.get_string(*id).to_string())
                    .collect::<Vec<_>>();
                segment_kwargs.class_types = Some(raw_class_class_types);
                if let Some(grammar_tc) = grammar_trim_chars {
                    segment_kwargs.trim_chars = Some(grammar_tc);
                }
                let match_result = MatchResult {
                    matched_slice: token_pos..token_pos + 1,
                    matched_class: Some(MatchedClass {
                        class_name: Cow::Borrowed(raw_class),
                        segment_type: Some(Cow::Owned(effective_segment_type.clone())),
                        class_type: class_type.map(Cow::Borrowed),
                        segment_kwargs,
                    }),
                    ..Default::default()
                };

                // Advance position after capturing token data
                self.bump();

                Ok(match_result)
            }
            Some(_tok) => {
                // Include instance and class type diagnostics to help debug why a
                // typed parser didn't match (e.g. instance_types contains the
                // expected seg type but token_type differs).
                #[cfg(feature = "verbose-debug")]
                let inst_types = _tok.instance_types.clone();
                #[cfg(feature = "verbose-debug")]
                let class_types = _tok.class_types();
                vdebug!(
                    "TypedParser[table] NOMATCH: expected type='{}', token_type='{}', raw='{}', instance_types={:?}, class_types={:?}",
                    template,
                    _tok.get_type(),
                    _tok.raw(),
                    inst_types,
                    class_types
                );
                Ok(MatchResult::empty_at(self.pos))
            }

            None => {
                vdebug!("TypedParser[table] NOMATCH: EOF at pos={}", self.pos);
                Ok(MatchResult::empty_at(self.pos))
            }
        }
    }

    /// Handle MultiStringParser using table-driven approach
    pub(crate) fn handle_multi_string_parser(
        &mut self,
        grammar_id: GrammarId,
    ) -> Result<MatchResult, ParseError> {
        // Extract all data from tables first (before any self methods)
        let tables = self.grammar_ctx.tables();

        // MultiStringParser stores either:
        //   old schema: [templates_start, templates_count, token_type_id, raw_class_id]
        //   new schema: [templates_start, templates_count, token_type_id, raw_class_id,
        //                inst_count, inst_type_ids..., class_types_count, class_type_ids...]
        // The aux_data offset is stored in the separate AUX_DATA_OFFSETS table, NOT in first_child_idx
        let (aux_start, aux_end) = aux_block_bounds(tables, grammar_id);
        let templates_start = tables.aux_data[aux_start] as usize;
        let templates_count = tables.aux_data[aux_start + 1] as usize;
        let token_type_id = tables.aux_data[aux_start + 2];
        let raw_class_id = tables.aux_data[aux_start + 3];

        // Guard against NO_STRING (`u32::MAX`) in aux data entries, which
        // means "no value" in the tables. Skip sentinel entries and collect
        // only valid templates. Also guard token_type_id.
        let template_ids: Vec<u32> = (0..templates_count)
            .filter_map(|i| {
                let template_id = tables.aux_data[templates_start + i];
                if template_id == NO_STRING {
                    None
                } else {
                    Some(template_id)
                }
            })
            .collect();

        let token_type = if token_type_id == NO_STRING {
            // No token type specified; use empty string so matching will fail.
            ""
        } else {
            tables.get_string(token_type_id)
        };
        let (configured_instance_type_ids, raw_class_class_type_ids) = if aux_end >= aux_start + 5 {
            let inst_count = tables.aux_data[aux_start + 4] as usize;
            let inst_start = aux_start + 5;
            let inst_end = inst_start.saturating_add(inst_count);
            let inst_ids = if inst_end <= aux_end {
                tables.aux_data[inst_start..inst_end]
                    .iter()
                    .copied()
                    .filter(|id| *id != NO_STRING)
                    .collect::<Vec<_>>()
            } else {
                vec![token_type_id]
            };
            let ct_ids = read_string_ids_from_aux(tables, inst_end, aux_end);
            (inst_ids, ct_ids)
        } else {
            (vec![token_type_id], vec![])
        };

        let raw_class = if raw_class_id == NO_STRING {
            "RawSegment"
        } else {
            tables.get_string(raw_class_id)
        };

        let casefold = self.grammar_ctx.casefold(grammar_id);
        let grammar_trim_chars = self.grammar_ctx.trim_chars(grammar_id);

        vdebug!(
            "MultiStringParser[table]: pos={}, templates={:?}, token_type='{}', raw_class='{}'",
            self.pos,
            template_ids,
            token_type,
            raw_class
        );

        match self.peek() {
            Some(tok)
                if tok.is_code()
                    && template_ids
                        .iter()
                        .any(|id| tok.raw().eq_ignore_ascii_case(tables.get_string(*id)))
                    // Client text is matched by type only (see `Token::client_text_token`).
                    && !tok.is_type(&["client_text"]) =>
            {
                let token_pos = self.pos;
                #[cfg(feature = "verbose-debug")]
                {
                    let raw = tok.raw().to_owned();

                    vdebug!(
                        "MultiStringParser[table] MATCHED: token='{}' as {} (type={}) at pos={}",
                        raw,
                        raw_class,
                        token_type,
                        token_pos
                    );
                }

                // PYTHON PARITY: matched_class is the raw_class (segment class name)
                // and instance_types contains the token_type from the parser
                let configured_instance_types = configured_instance_type_ids
                    .iter()
                    .map(|id| tables.get_string(*id).to_string())
                    .collect::<Vec<_>>();
                let raw_class_class_types = raw_class_class_type_ids
                    .iter()
                    .map(|id| tables.get_string(*id).to_string())
                    .collect::<Vec<_>>();
                let mut segment_kwargs = match_result::segment_kwargs_from_token(
                    tok,
                    token_type,
                    Some(configured_instance_types),
                    casefold,
                );
                segment_kwargs.class_types = Some(raw_class_class_types);
                if let Some(grammar_tc) = grammar_trim_chars {
                    segment_kwargs.trim_chars = Some(grammar_tc);
                }
                let result = MatchResult {
                    matched_slice: token_pos..token_pos + 1,
                    matched_class: Some(MatchedClass {
                        class_name: Cow::Borrowed(raw_class),
                        segment_type: Some(Cow::Borrowed(token_type)),
                        class_type: self.dialect.get_segment_type(raw_class).map(Cow::Borrowed),
                        segment_kwargs,
                    }),
                    ..Default::default()
                };
                self.bump();
                Ok(result)
            }
            _ => {
                vdebug!(
                    "MultiStringParser[table] NOMATCH: templates={:?}, token={:?}",
                    template_ids,
                    self.peek().map(|t| t.raw())
                );
                Ok(MatchResult::empty_at(self.pos))
            }
        }
    }

    /// Dump table-driven grammar / table information useful for debugging
    /// (variants, children, terminators, aux data, regex patterns etc.).
    /// If `grammar_id` is None, dumps all grammars in the tables.
    pub fn dump_grammar_info(&self, grammar_id: Option<GrammarId>) -> Result<String, ParseError> {
        let ctx = &self.grammar_ctx;
        let tables = ctx.tables();

        // Use aux_data_offsets length as the number of instructions
        let total = tables.aux_data_offsets.len();

        let ids: Vec<GrammarId> = if let Some(gid) = grammar_id {
            vec![gid]
        } else {
            (0..total).map(|i| GrammarId(i as u32)).collect()
        };

        let mut out = String::new();

        for gid in &ids {
            let inst = ctx.inst(*gid);
            out.push_str(&format!("GrammarId {}: variant={:?}, child_count={}, first_child_idx={}, flags={:?}, parse_mode={:?}\n", gid.0, inst.variant, inst.child_count, inst.first_child_idx, inst.flags, inst.parse_mode));

            // children / element_children / terminators
            let children: Vec<u32> = ctx.children(*gid).map(|g| g.0).collect();
            out.push_str(&format!("  children: {:?}\n", children));
            let element_children: Vec<u32> = ctx.element_children(*gid).map(|g| g.0).collect();
            out.push_str(&format!("  element_children: {:?}\n", element_children));
            let terminators: Vec<u32> = ctx.terminators(*gid).map(|g| g.0).collect();
            out.push_str(&format!("  terminators: {:?}\n", terminators));
            if let Some(ex) = ctx.exclude(*gid) {
                out.push_str(&format!("  exclude: {}\n", ex.0));
            }

            // Variant-specific diagnostics
            match ctx.variant(*gid) {
                GrammarVariant::Ref => {
                    let name = ctx.ref_name(*gid);
                    out.push_str(&format!("  Ref name: {}\n", name));
                }
                GrammarVariant::StringParser
                | GrammarVariant::TypedParser
                | GrammarVariant::MultiStringParser
                | GrammarVariant::RegexParser => {
                    let tpl = ctx.template(*gid);
                    out.push_str(&format!("  template: {}\n", tpl));

                    // Print a few aux_data entries around the instruction's aux offset
                    let aux_off = tables.aux_data_offsets[(*gid).get() as usize] as usize;
                    let mut aux_vals: Vec<u32> = Vec::new();
                    for j in 0..4 {
                        if aux_off + j < tables.aux_data.len() {
                            aux_vals.push(tables.aux_data[aux_off + j]);
                        }
                    }
                    out.push_str(&format!("  aux_data@{}: {:?}\n", aux_off, aux_vals));

                    // If RegexParser, attempt to resolve regex/anti ids to patterns
                    if let GrammarVariant::RegexParser = ctx.variant(*gid) {
                        // Resolve pattern / anti-pattern / token_type / raw_class using helper to
                        // ensure aux_data_offsets logic is centralized and correct.
                        if let Some((pattern, anti_opt, token_type_opt, raw_class)) =
                            self.regex_quad_for(*gid)
                        {
                            out.push_str(&format!("  regex_aux_resolved: pattern='{}'\n", pattern));
                            if let Some(anti) = anti_opt {
                                out.push_str(&format!("  anti_pattern: {}\n", anti));
                            }
                            if let Some(tt) = token_type_opt {
                                out.push_str(&format!("  token_type: {}\n", tt));
                            }
                            out.push_str(&format!("  raw_class: {}\n", raw_class));
                        }
                    }
                }
                other => {
                    out.push_str(&format!("  other_variant: {:?}\n", other));
                }
            }

            out.push('\n');
        }

        log::info!("Dumped {} grammars", ids.len());
        log::info!("{}", out);
        Ok(out)
    }

    /// Helper to resolve regex pattern, optional anti-pattern, optional token_type,
    /// and raw_class for a given table-driven grammar id. Returns None if context
    /// missing or aux data invalid.
    pub fn regex_quad_for(
        &self,
        grammar_id: GrammarId,
    ) -> Option<(String, Option<String>, Option<String>, String)> {
        let ctx = &self.grammar_ctx;
        let tables = ctx.tables();

        let aux_start = tables.aux_data_offsets[grammar_id.get() as usize] as usize;
        if aux_start + 3 >= tables.aux_data.len() {
            return None;
        }

        let regex_id_raw = tables.aux_data[aux_start];
        let anti_raw = tables.aux_data[aux_start + 1];
        let token_type_raw = tables.aux_data[aux_start + 2];
        let raw_class_raw = tables.aux_data[aux_start + 3];

        if regex_id_raw == NO_REGEX || (regex_id_raw as usize) >= tables.regex_patterns.len() {
            return None;
        }

        let pattern = tables.regex_patterns[regex_id_raw as usize].to_string();

        let anti_opt = if anti_raw != NO_REGEX && (anti_raw as usize) < tables.regex_patterns.len()
        {
            Some(tables.regex_patterns[anti_raw as usize].to_string())
        } else {
            None
        };

        let token_type_opt = if token_type_raw != NO_STRING {
            Some(tables.get_string(token_type_raw).to_string())
        } else {
            None
        };

        let raw_class = tables.get_string(raw_class_raw).to_string();

        Some((pattern, anti_opt, token_type_opt, raw_class))
    }

    /// Handle RegexParser using table-driven approach
    pub(crate) fn handle_regex_parser(
        &mut self,
        grammar_id: GrammarId,
    ) -> Result<MatchResult, ParseError> {
        // Use helper to resolve pattern/anti/token_type/raw_class to centralize aux indexing
        let (pattern_str, anti_opt, token_type_opt, raw_class) =
            match self.regex_quad_for(grammar_id) {
                Some((p, a, t, r)) => (p, a, t, r),
                None => {
                    log::warn!(
                        "RegexParser[table]: invalid aux for grammar_id={} when resolving pattern",
                        grammar_id
                    );
                    return Ok(MatchResult::empty_at(self.pos));
                }
            };

        // RegexParser stores either:
        //   old schema: [regex_id, anti_regex_id, token_type_id, raw_class_id]
        //   new schema: [regex_id, anti_regex_id, token_type_id, raw_class_id,
        //                inst_count, inst_type_ids..., class_types_count, class_type_ids...]
        let tables = self.grammar_ctx.tables();
        let (aux_start, aux_end) = aux_block_bounds(tables, grammar_id);
        let token_type_id = if aux_start + 2 < tables.aux_data.len() {
            tables.aux_data[aux_start + 2]
        } else {
            NO_STRING
        };
        let (configured_instance_type_ids, raw_class_class_type_ids) = if aux_end >= aux_start + 5 {
            let inst_count = tables.aux_data[aux_start + 4] as usize;
            let inst_start = aux_start + 5;
            let inst_end = inst_start.saturating_add(inst_count);
            let inst_ids = if inst_end <= aux_end {
                tables.aux_data[inst_start..inst_end]
                    .iter()
                    .copied()
                    .filter(|id| *id != NO_STRING)
                    .collect::<Vec<_>>()
            } else {
                token_type_opt
                    .as_ref()
                    .map(|_| vec![token_type_id])
                    .unwrap_or_default()
            };
            let ct_ids = read_string_ids_from_aux(tables, inst_end, aux_end);
            (inst_ids, ct_ids)
        } else {
            (
                token_type_opt
                    .as_ref()
                    .map(|_| vec![token_type_id])
                    .unwrap_or_default(),
                vec![],
            )
        };

        // Compile regex patterns (with caching). Normalize patterns by
        // stripping a single pair of leading '^' and trailing '$' if present
        // because emitted aux_data sometimes contains explicitly anchored
        // templates (e.g., anti_templates like '^...$'). RegexMode::new will
        // itself wrap the pattern with anchors, so leaving anchors in the
        // stored pattern results in double-anchoring and prevents matches.
        fn normalize_for_compile(s: &str) -> &str {
            if s.starts_with('^') && s.ends_with('$') {
                // Safe to slice off the first and last char
                &s[1..s.len() - 1]
            } else {
                s
            }
        }

        // Case-sensitive matching for `RegexParser(ignore_case=False)`.
        // Default is case-insensitive; the template AND the
        // anti-template share the parser's case mode.
        let case_insensitive = !self.grammar_ctx.inst(grammar_id).flags.case_sensitive();

        let pattern =
            RegexMode::cached_with_flags(normalize_for_compile(&pattern_str), case_insensitive);
        let anti_pattern = anti_opt.as_ref().map(|anti_str| {
            RegexMode::cached_with_flags(normalize_for_compile(anti_str), case_insensitive)
        });

        vdebug!(
            "RegexParser[table]: pos={}, pattern='{}', anti='{}', token_type='{}'",
            self.pos,
            pattern_str,
            anti_opt.as_deref().unwrap_or("<none>"),
            token_type_opt.as_deref().unwrap_or("")
        );

        match self.peek() {
            Some(tok) => {
                // PYTHON PARITY: match against the full-unicode uppercase form
                // when case-insensitive, like Python's str.upper() (e.g.
                // 'straße' -> 'STRASSE') - the regex crate only does simple
                // folding, which misses that. Uses the token's precomputed
                // raw_upper(), so this stays cheap under backtracking.
                let raw = if case_insensitive {
                    tok.raw_upper()
                } else {
                    tok.raw()
                };

                // Check anti-pattern first (if present, should NOT match)
                if let Some(ref anti) = anti_pattern {
                    vdebug!("RegexParser[table] checking anti-pattern against '{}'", raw);
                    if anti.is_match(raw) {
                        vdebug!("RegexParser[table] anti-pattern matched, returning Empty");
                        return Ok(MatchResult::empty_at(self.pos));
                    }
                }

                // Check main pattern. Client text is matched by type only (see
                // `Token::client_text_token`).
                if pattern.is_match(raw) && !tok.is_type(&["client_text"]) {
                    let token_pos = self.pos;

                    vdebug!(
                        "RegexParser[table] MATCHED: token='{}' at pos={}",
                        raw,
                        token_pos
                    );

                    // Return MatchResult with raw_class as matched_class
                    let token_type = token_type_opt.unwrap_or_default();
                    let configured_instance_types = configured_instance_type_ids
                        .iter()
                        .map(|id| tables.get_string(*id).to_string())
                        .collect::<Vec<_>>();
                    let raw_class_class_types = raw_class_class_type_ids
                        .iter()
                        .map(|id| tables.get_string(*id).to_string())
                        .collect::<Vec<_>>();
                    let casefold = self.grammar_ctx.casefold(grammar_id);
                    let grammar_trim_chars = self.grammar_ctx.trim_chars(grammar_id);
                    let mut segment_kwargs = match_result::segment_kwargs_from_token(
                        tok,
                        &token_type,
                        Some(configured_instance_types),
                        casefold,
                    );
                    segment_kwargs.class_types = Some(raw_class_class_types);
                    if let Some(grammar_tc) = grammar_trim_chars {
                        segment_kwargs.trim_chars = Some(grammar_tc);
                    }
                    let result = MatchResult {
                        matched_slice: token_pos..token_pos + 1,
                        matched_class: Some(MatchedClass {
                            class_name: Cow::Owned(raw_class.clone()),
                            segment_type: Some(Cow::Owned(token_type.clone())),
                            class_type: self
                                .dialect
                                .get_segment_type(&raw_class)
                                .map(Cow::Borrowed),
                            segment_kwargs,
                        }),
                        ..Default::default()
                    };
                    self.bump();
                    Ok(result)
                } else {
                    vdebug!(
                        "RegexParser[table] NOMATCH: pattern '{}' didn't match token='{}'",
                        pattern_str,
                        raw
                    );
                    Ok(MatchResult::empty_at(self.pos))
                }
            }
            None => {
                vdebug!("RegexParser[table] NOMATCH: EOF at pos={}", self.pos);
                Ok(MatchResult::empty_at(self.pos))
            }
        }
    }

    // ============================================================================
    // Table-Driven Handler Methods (Base Grammars)
    // ============================================================================

    /// Handle Nothing using table-driven approach
    pub(crate) fn handle_nothing(&mut self) -> Result<MatchResult, ParseError> {
        vdebug!("Nothing[table]: pos={}, returning Empty", self.pos);
        Ok(MatchResult::empty_at(self.pos))
    }

    /// Handle Empty using table-driven approach
    pub(crate) fn handle_empty(&mut self) -> Result<MatchResult, ParseError> {
        vdebug!("Empty[table]: pos={}, returning Empty", self.pos);
        Ok(MatchResult::empty_at(self.pos))
    }

    /// Handle Missing using table-driven approach
    pub(crate) fn handle_missing(&mut self) -> Result<MatchResult, ParseError> {
        vdebug!("Missing[table]: encountered at pos={}", self.pos);
        Err(ParseError::with_context(
            "Encountered Missing grammar".into(),
            Some(self.pos),
            None,
        ))
    }

    fn skip_non_code_and_meta_backward(&self, mut idx: isize) -> isize {
        while idx >= 0 {
            let tok = &self.tokens[idx as usize];
            if !tok.is_code() || tok.is_meta {
                idx -= 1;
            } else {
                break;
            }
        }
        idx
    }

    pub(crate) fn handle_preceded_by(
        &mut self,
        grammar_id: GrammarId,
    ) -> Result<MatchResult, ParseError> {
        let tables = self.grammar_ctx.tables();
        let aux_offset = tables.aux_data_offsets[grammar_id.get() as usize] as usize;
        let sequence_count = tables.aux_data[aux_offset] as usize;

        for sequence_idx in 0..sequence_count {
            let sequence_meta_offset = aux_offset + 1 + (sequence_idx * 2);
            let preceding_start = tables.aux_data[sequence_meta_offset] as usize;
            let preceding_count = tables.aux_data[sequence_meta_offset + 1] as usize;

            if self.match_preceding_sequence(preceding_start, preceding_count) {
                if self.pos < self.tokens.len() {
                    return Ok(MatchResult {
                        matched_slice: self.pos..self.pos + 1,
                        ..Default::default()
                    });
                }

                return Ok(MatchResult::empty_at(self.pos));
            }
        }

        Ok(MatchResult::empty_at(self.pos))
    }

    fn match_preceding_sequence(&self, preceding_start: usize, preceding_count: usize) -> bool {
        let tables = self.grammar_ctx.tables();
        let mut prev = self.pos as isize - 1;

        for i in 0..preceding_count {
            prev = self.skip_non_code_and_meta_backward(prev);
            if prev < 0 {
                return false;
            }

            let keyword_idx = tables.aux_data[preceding_start + (preceding_count - 1 - i)];
            let expected = tables.get_string(keyword_idx);
            if self.tokens[prev as usize].raw_upper() != expected {
                return false;
            }
            prev -= 1;
        }

        true
    }

    /// Skip whitespace and meta tokens forwards from `idx`.
    fn skip_gaps_forward(&self, mut idx: usize) -> usize {
        while idx < self.tokens.len() {
            let tok = &self.tokens[idx];
            if tok.is_meta || tok.token_type.as_ref() == "whitespace" {
                idx += 1;
            } else {
                break;
            }
        }
        idx
    }

    /// Skip whitespace and meta tokens backwards from `idx`.
    fn skip_gaps_backward(&self, mut idx: isize) -> isize {
        while idx >= 0 {
            let tok = &self.tokens[idx as usize];
            if tok.is_meta || tok.token_type.as_ref() == "whitespace" {
                idx -= 1;
            } else {
                break;
            }
        }
        idx
    }

    /// Check whether `idx` (which may be out of bounds) sits on a line boundary.
    ///
    /// Out of bounds means the start or end of the stream, which counts as a
    /// boundary.
    fn is_line_boundary(&self, idx: isize) -> bool {
        if idx < 0 || idx as usize >= self.tokens.len() {
            return true;
        }
        self.tokens[idx as usize].token_type.as_ref() == "newline"
    }

    /// Handle StandaloneLine using table-driven approach.
    ///
    /// Matches the inner raw string on its own line, ignoring whitespace and meta.
    /// By default, comments prevent a match. A configured resume-keyword list
    /// allows a trailing comment when the next non-gap token is a keyword or EOF.
    pub(crate) fn handle_standalone_line(
        &mut self,
        grammar_id: GrammarId,
    ) -> Result<MatchResult, ParseError> {
        if self.pos >= self.tokens.len() {
            return Ok(MatchResult::empty_at(self.pos));
        }
        if !self.tokens[self.pos].is_code() {
            return Ok(MatchResult::empty_at(self.pos));
        }

        let prev = self.skip_gaps_backward(self.pos as isize - 1);
        if !self.is_line_boundary(prev) {
            return Ok(MatchResult::empty_at(self.pos));
        }

        let tables = self.grammar_ctx.tables();
        let (aux_offset, aux_end) = aux_block_bounds(tables, grammar_id);
        // aux block: [template_id, keyword_count, keyword_ids...]. The count
        // keeps the keyword list self-delimiting: aux_data blocks are not
        // stored in grammar-id order, so `aux_end` can only be an upper bound.
        let keyword_start = aux_offset + 2;
        let keyword_count = if aux_offset + 1 < aux_end {
            tables.aux_data[aux_offset + 1] as usize
        } else {
            0
        };
        let keyword_ids: &[u32] = if keyword_start < aux_end {
            &tables.aux_data[keyword_start..(keyword_start + keyword_count).min(aux_end)]
        } else {
            &[]
        };
        let next = self.skip_gaps_forward(self.pos + 1);
        if !self.is_line_boundary(next as isize) {
            if keyword_ids.is_empty() || !self.tokens[next].is_comment() {
                return Ok(MatchResult::empty_at(self.pos));
            }
            let mut i = next;
            while i < self.tokens.len()
                && (self.tokens[i].is_comment()
                    || self.tokens[i].is_meta
                    || self.tokens[i].token_type.as_ref() == "whitespace")
            {
                i += 1;
            }
            if i < self.tokens.len() && self.tokens[i].token_type.as_ref() != "newline" {
                return Ok(MatchResult::empty_at(self.pos));
            }
            while i < self.tokens.len()
                && (self.tokens[i].is_comment()
                    || self.tokens[i].is_meta
                    || self.tokens[i].token_type.as_ref() == "whitespace"
                    || self.tokens[i].token_type.as_ref() == "newline")
            {
                i += 1;
            }
            if i < self.tokens.len()
                && !keyword_ids
                    .iter()
                    .any(|id| self.tokens[i].raw_upper() == tables.get_string(*id))
            {
                return Ok(MatchResult::empty_at(self.pos));
            }
        }
        let expected = tables.get_string(tables.aux_data[aux_offset]);

        if self.tokens[self.pos].raw_upper() != expected {
            return Ok(MatchResult::empty_at(self.pos));
        }

        let token_pos = self.pos;
        self.bump();

        Ok(MatchResult {
            matched_slice: token_pos..token_pos + 1,
            ..Default::default()
        })
    }

    /// Handle Token using table-driven approach
    pub(crate) fn handle_token(
        &mut self,
        grammar_id: GrammarId,
    ) -> Result<MatchResult, ParseError> {
        // Extract token_type from tables
        let tables = self.grammar_ctx.tables();

        // Token aux block: [type_id, class_name_id, flags, ct_count, ct_ids...].
        // A bare class matches iff the token is already an isinstance, and is
        // then kept unchanged (no re-mint). isinstance = class's _class_types ⊆
        // token's class chain, plus is_code/is_comment/is_whitespace equality
        // for raw targets (flags bit3): CodeSegment's chain is only {base,raw},
        // so without the flags a whitespace/comment token passes the subset.
        let (aux_start, aux_end) = aux_block_bounds(tables, grammar_id);
        #[cfg(feature = "verbose-debug")]
        let token_type = tables.get_string(tables.aux_data[aux_start]).to_string();
        let class_flags = if aux_start + 2 < aux_end {
            tables.aux_data[aux_start + 2]
        } else {
            0
        };
        let class_type_ids = read_string_ids_from_aux(tables, aux_start + 3, aux_end);

        vdebug!(
            "Token[table]: pos={}, token_type='{}'",
            self.pos,
            token_type
        );

        let is_instance = |tok: &sqlfluffrs_types::Token| -> bool {
            let chain = &tok.class_types;
            if !class_type_ids
                .iter()
                .all(|id| chain.contains(tables.get_string(*id)))
            {
                return false;
            }
            if class_flags & 0b1000 != 0 {
                tok.is_code() == (class_flags & 0b0001 != 0)
                    && tok.is_comment() == (class_flags & 0b0010 != 0)
                    && tok.is_whitespace() == (class_flags & 0b0100 != 0)
            } else {
                true
            }
        };

        match self.peek() {
            Some(tok) if is_instance(tok) => {
                let token_pos = self.pos;
                #[cfg(feature = "verbose-debug")]
                let raw = tok.raw().to_owned();
                self.bump();

                vdebug!(
                    "Token[table] MATCHED (instance, kept unchanged): type='{}', raw='{}' at pos={}",
                    token_type,
                    raw,
                    token_pos
                );

                Ok(MatchResult {
                    matched_slice: token_pos..token_pos + 1,
                    matched_class: None,
                    ..Default::default()
                })
            }
            Some(_tok) => {
                // Don't return an Err here; return Empty so the table-driven
                // engine can try other branches instead of aborting the
                // sequence. Include instance/class types for diagnostics.
                #[cfg(feature = "verbose-debug")]
                let inst_types = _tok.instance_types.clone();
                #[cfg(feature = "verbose-debug")]
                let class_types = _tok.class_types();
                vdebug!(
                    "Token[table] NOMATCH: expected='{}', token_type='{}', raw='{}', instance_types={:?}, class_types={:?}'",
                    token_type,
                    _tok.get_type(),
                    _tok.raw(),
                    inst_types,
                    class_types
                );
                Ok(MatchResult::empty_at(self.pos))
            }
            None => {
                vdebug!("Token[table] NOMATCH: EOF at pos={}", self.pos);
                Ok(MatchResult::empty_at(self.pos))
            }
        }
    }

    /// Handle Meta using table-driven approach
    pub(crate) fn handle_meta(&mut self, grammar_id: GrammarId) -> Result<MatchResult, ParseError> {
        // Extract token_type from tables
        let tables = self.grammar_ctx.tables();

        // Meta stores token_type string id in aux_data at the instruction's aux offset
        // (generator encodes it there). Read via aux_data_offsets to get the string id.
        let token_type_id = tables.aux_data_offsets[grammar_id.get() as usize] as usize;
        let token_type = tables.get_string(token_type_id as u32).to_string();

        vdebug!("Meta[table]: pos={}, token_type='{}'", self.pos, token_type);

        // Meta creates zero-length inserts. Determine type and is_implicit flag.
        let meta_type = match token_type.as_str() {
            "indent" => MetaSegment::Indent { is_implicit: false },
            "implicit_indent" => MetaSegment::Indent { is_implicit: true },
            "dedent" => MetaSegment::Dedent { is_implicit: false },
            _ => {
                log::warn!("Unknown meta token_type: {}", token_type);
                return Ok(MatchResult::empty_at(self.pos));
            }
        };

        // Return MatchResult with insert_segments
        Ok(MatchResult {
            matched_slice: self.pos..self.pos,
            insert_segments: vec![(self.pos, meta_type)],
            ..Default::default()
        })
    }

    /// Handle NonCodeMatcher using table-driven approach
    ///
    /// Matches ALL consecutive non-code segments (whitespace, newline, comment, EOF).
    /// This implements Python parity with NonCodeMatcher.match() which loops through
    /// segments until finding a code token, returning MatchResult with the full slice.
    pub(crate) fn handle_noncode_matcher(&mut self) -> Result<MatchResult, ParseError> {
        let start_pos = self.pos;
        vdebug!("NonCodeMatcher[table]: pos={}", start_pos);

        // Count consecutive non-code tokens
        let mut count = 0;

        while let Some(tok) = self.peek() {
            // Check if this is a code token
            if tok.is_code() {
                #[cfg(feature = "verbose-debug")]
                let typ = tok.get_type();
                vdebug!(
                    "NonCodeMatcher[table]: stopped at code token type='{}' at pos={}",
                    typ,
                    self.pos
                );
                break;
            }

            // This is a non-code token - skip it
            #[cfg(feature = "verbose-debug")]
            let typ = tok.get_type();
            #[cfg(feature = "verbose-debug")]
            let raw = tok.raw().to_string();
            self.bump();
            count += 1;

            vdebug!(
                "NonCodeMatcher[table]: matched non-code type='{}', raw='{}' at pos={}",
                typ,
                raw,
                self.pos - 1
            );
        }

        if count == 0 {
            vdebug!(
                "NonCodeMatcher[table] NOMATCH: no non-code tokens at pos={}",
                start_pos
            );
            Ok(MatchResult::empty_at(start_pos))
        } else {
            vdebug!(
                "NonCodeMatcher[table] MATCHED: {} non-code tokens from pos {} to {}",
                count,
                start_pos,
                self.pos
            );

            // Return MatchResult with slice spanning all non-code tokens
            // apply() will retrieve token data using the slice
            Ok(MatchResult {
                matched_slice: start_pos..self.pos,
                ..Default::default()
            })
        }
    }

    // ========================================================================
    // Table-Driven Anything Handler
    // ========================================================================

    /// Handle Anything using table-driven approach
    /// Consumes all tokens until terminator or EOF, preserving bracket structure
    pub(crate) fn handle_anything_initial(
        &mut self,
        mut frame: TableParseFrame,
        grammar_id: GrammarId,
        parent_terminators: &[GrammarId],
        parent_max_idx: Option<usize>,
    ) -> Result<TableFrameResult, ParseError> {
        let start_pos = self.pos;
        let mut child_matches: Vec<MatchResult> = vec![];
        vdebug!(
            "Anything[table]: pos={}, parent_terminators={}, parent_max_idx={:?}",
            start_pos,
            parent_terminators.len(),
            parent_max_idx
        );

        let mut terminators_vec: Vec<GrammarId> =
            self.grammar_ctx.terminators(grammar_id).collect();
        if !self.grammar_ctx.inst(grammar_id).flags.reset_terminators() {
            terminators_vec.extend(parent_terminators.iter().cloned());
        }
        // PYTHON PARITY: Anything.match() calls greedy_match() only when
        // terminators are present, which enters `deeper_match("GreedyUntil")`.
        let greedy_depth = if !terminators_vec.is_empty() {
            let d = frame.depth + crate::parser::table_driven::parity::DEPTH_STEP_COMBINATOR;
            self.check_parse_depth(d, start_pos, Some(grammar_id))?;
            d
        } else {
            frame.depth
        };
        // PYTHON PARITY: like greedy_match, keyword terminators need whitespace.
        let glued_terminators: Vec<GrammarId> = terminators_vec
            .iter()
            .copied()
            .filter(|t| !self.terminator_requires_whitespace(*t))
            .collect();
        // Next code position, reused across a run of non-code tokens.
        let mut next_code: Option<usize> = None;

        loop {
            // Check if we've reached our parent_max_idx boundary
            if let Some(max_idx) = parent_max_idx {
                if self.pos >= max_idx {
                    vdebug!(
                        "Anything[table]: reached parent_max_idx={}, stopping at pos={}",
                        max_idx,
                        self.pos
                    );
                    break;
                }
            }

            let code_pos = match next_code {
                Some(c) if c >= self.pos => c,
                _ => {
                    let c = self.skip_start_index_forward_to_code(self.pos, self.tokens.len());
                    next_code = Some(c);
                    c
                }
            };
            let terminators = if self.is_preceded_by_whitespace(self.tokens, code_pos, start_pos) {
                &terminators_vec
            } else {
                &glued_terminators
            };
            if self.is_terminated_at_depth(terminators, greedy_depth)? || self.is_at_end() {
                break;
            }

            if let Some(tok) = self.peek() {
                let tok_raw = tok.raw().to_owned();

                // Handle bracket openers - match the entire bracketed section,
                // recursing into any nested brackets (Python parity: resolve_bracket).
                let opener_persists = self
                    .dialect
                    .get_bracket_pairs()
                    .find_by_open(&tok_raw)
                    .map(|p| p.persists);
                if let Some(persists) = opener_persists {
                    let bracket_match = self.match_bracket_recursively(
                        tok_raw.as_str(),
                        persists,
                        true,
                        greedy_depth,
                    )?;
                    child_matches.push(bracket_match);
                } else {
                    // Regular token - just bump, it'll be part of the raw content
                    self.bump();
                }
            }
        }

        vdebug!(
            "Anything[table]: matched {} child_matches, pos {} -> {}",
            child_matches.len(),
            start_pos,
            self.pos
        );

        // Return a MatchResult with child_matches for brackets
        // Python's apply() will use child_matches to reconstruct brackets
        let result = MatchResult {
            matched_slice: start_pos..self.pos,
            child_matches: child_matches.into_iter().map(Arc::new).collect(),
            ..Default::default()
        };
        frame.state = FrameState::Complete(Arc::new(result));
        frame.end_pos = Some(self.pos);

        Ok(TableFrameResult::Push(frame))
    }

    /// Compatibility wrapper expected by `core.rs`.
    /// `core.rs` calls `handle_anything`; implement a thin wrapper
    /// that forwards to `handle_anything_initial` with a dummy frame.
    pub(crate) fn handle_anything(
        &mut self,
        grammar_id: GrammarId,
        parent_terminators: &[GrammarId],
        parent_max_idx: Option<usize>,
        depth: usize,
    ) -> Result<MatchResult, ParseError> {
        // Create a temporary table-driven frame to use the initial handler and then extract MatchResult
        let terms = self.terminators_arc(parent_terminators);
        let frame = TableParseFrame::new_child(0, grammar_id, self.pos, &terms, None, depth);

        match self.handle_anything_initial(frame, grammar_id, parent_terminators, parent_max_idx)? {
            TableFrameResult::Push(f) => {
                if let FrameState::Complete(match_result) = f.state {
                    return Ok((*match_result).clone());
                }
                Ok(MatchResult::empty_at(self.pos))
            }
            TableFrameResult::Done => Ok(MatchResult::empty_at(self.pos)),
        }
    }

    /// Recursively match brackets. `nested_match` mirrors Python's
    /// `resolve_bracket`: when true, directly-nested brackets are attached as
    /// structured children; the recursive call passes false, so deeper brackets
    /// are consumed but flattened to raw siblings (pure-Python parity).
    ///
    /// Reaching end of input without finding `close_bracket` is always an
    /// error, regardless of parse_mode - never a silent partial match.
    fn match_bracket_recursively(
        &mut self,
        open_bracket: &str,
        persists: bool,
        nested_match: bool,
        depth: usize,
    ) -> Result<MatchResult, ParseError> {
        // `get_bracket_pairs` returns a `&'static` reference, so it can be held
        // across the `&mut self` calls in the scan loop below.
        let bracket_pairs = self.dialect.get_bracket_pairs();
        let opener = bracket_pairs
            .find_by_open(open_bracket)
            .expect("match_bracket_recursively called with an unregistered opener");
        let (close_bracket, start_bracket_type, end_bracket_type) =
            (opener.close, opener.start_type, opener.end_type);

        let bracket_start = self.pos;

        // Record opening bracket position with SymbolSegment class
        let open_bracket_match = MatchResult {
            matched_slice: self.pos..self.pos + 1,
            matched_class: Some(MatchedClass {
                class_name: Cow::Borrowed("SymbolSegment"),
                segment_type: Some(Cow::Borrowed(start_bracket_type)),
                class_type: Some(Cow::Borrowed("symbol")),
                segment_kwargs: SegmentKwargs {
                    instance_types: Some(vec![start_bracket_type.to_string()]),
                    // SymbolSegment._class_types, as native's bracket segments.
                    class_types: Some(vec!["base".into(), "raw".into(), "symbol".into()]),
                    ..Default::default()
                },
            }),
            ..Default::default()
        };
        self.bump();

        // Collect nested child matches (for nested brackets inside)
        let mut inner_child_matches: Vec<Arc<MatchResult>> = vec![Arc::new(open_bracket_match)];

        // Match everything until matching close bracket, recursively handling nested brackets
        let mut closed = false;
        while !self.is_at_end() {
            if let Some(inner_tok) = self.peek() {
                let inner_raw = inner_tok.raw().to_owned();

                if inner_raw == close_bracket {
                    // Found our closing bracket
                    closed = true;
                    break;
                } else if let Some(nested_persists) =
                    bracket_pairs.find_by_open(&inner_raw).map(|p| p.persists)
                {
                    // Found a nested bracket (any registered opener) - recurse,
                    // carrying its own dialect persists flag.
                    // PYTHON PARITY: `resolve_bracket` enters `deeper_match("Bracket")`.
                    let nested_depth =
                        depth + crate::parser::table_driven::parity::DEPTH_STEP_COMBINATOR;
                    self.check_parse_depth(nested_depth, self.pos, None)?;
                    let nested_bracket = self.match_bracket_recursively(
                        inner_raw.as_str(),
                        nested_persists,
                        false,
                        nested_depth,
                    )?;
                    // Only attach directly-nested brackets; deeper ones flatten.
                    if nested_match {
                        inner_child_matches.push(Arc::new(nested_bracket));
                    }
                } else if bracket_pairs.is_close(&inner_raw) {
                    // A closing bracket of a different type than the one we
                    // opened is a crossed bracket (Python's resolve_bracket
                    // raises here rather than swallowing it as content).
                    return Err(ParseError::with_context(
                        format!(
                            "Found unexpected end bracket!, was expecting <StringParser: '{}'>, but got <StringParser: '{}'>",
                            close_bracket, inner_raw
                        ),
                        Some(self.pos),
                        None,
                    ));
                } else {
                    // Regular token - just bump
                    self.bump();
                }
            } else {
                break;
            }
        }

        if !closed {
            return Err(ParseError::with_context(
                "Couldn't find closing bracket for opening bracket.".to_string(),
                Some(bracket_start),
                None,
            ));
        }

        // Record closing bracket position with SymbolSegment class
        self.bump(); // consume the close bracket
        let bracket_end = self.pos;

        let close_bracket_match = MatchResult {
            matched_slice: bracket_end - 1..bracket_end,
            matched_class: Some(MatchedClass {
                class_name: Cow::Borrowed("SymbolSegment"),
                segment_type: Some(Cow::Borrowed(end_bracket_type)),
                class_type: Some(Cow::Borrowed("symbol")),
                segment_kwargs: SegmentKwargs {
                    instance_types: Some(vec![end_bracket_type.to_string()]),
                    // SymbolSegment._class_types, as native's bracket segments.
                    class_types: Some(vec!["base".into(), "raw".into(), "symbol".into()]),
                    ..Default::default()
                },
            }),
            ..Default::default()
        };
        inner_child_matches.push(Arc::new(close_bracket_match));

        Ok(MatchResult::bracketed(
            bracket_start,
            bracket_end,
            inner_child_matches,
            persists,
        ))
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn intern_indent_config_leaks_each_key_once() {
        let config = || {
            [
                ("intern_test_a".to_string(), true),
                ("intern_test_b".to_string(), false),
            ]
        };
        let first = intern_indent_config(config());
        for _ in 0..100 {
            let again = intern_indent_config(config());
            assert_eq!(again, first);
            for (k, _) in &again {
                let (orig, _) = first.get_key_value(k).unwrap();
                assert!(std::ptr::eq(*k, *orig), "{k} was re-leaked");
            }
        }
    }

    #[test]
    fn intern_indent_config_allows_reentrant_iterator() {
        // An iterator that interns while being consumed must not deadlock.
        let config = (0..2).map(|i| {
            intern_indent_config([(format!("intern_inner_{i}"), true)]);
            (format!("intern_outer_{i}"), false)
        });
        assert_eq!(intern_indent_config(config).len(), 2);
    }

    /// Expected ends are Python's `Anything().match` with FROM and `;`.
    #[test]
    fn anything_skips_keyword_terminator_without_whitespace() {
        use std::str::FromStr;

        use sqlfluffrs_dialects::Dialect;
        use sqlfluffrs_lexer::{LexInput, Lexer};
        use sqlfluffrs_types::GrammarVariant;

        let dialect = Dialect::from_str("ansi").expect("dialect");
        let from_kw = dialect
            .get_segment_grammar("FromKeywordSegment")
            .expect("FROM keyword");
        let anything_id = from_kw
            .tables
            .instructions
            .iter()
            .position(|i| {
                i.variant == GrammarVariant::Anything
                    && i.terminator_count == 0
                    && !i.flags.reset_terminators()
            })
            .map(|i| GrammarId(i as u32))
            .expect("an Anything grammar");
        let semicolon = dialect
            .get_segment_grammar("SemicolonSegment")
            .expect("semicolon")
            .grammar_id;
        let lexer = Lexer::new(None, dialect.get_lexers().to_vec());
        for (sql, expected_end) in [
            ("a:from:b FROM t", 5),
            ("FROM t", 0),
            ("a FROM t", 1),
            ("a\nFROM t", 1),
            ("(a)FROM t", 3),
            ("a/*c*/FROM t;x", 5),
            ("a /*c*/FROM t;x", 6),
            ("a:from;x", 3),
            ("a.from FROM t", 3),
            ("(a FROM b) FROM t", 7),
            ("a:from:from FROM t", 5),
            ("a;b", 1),
            ("a:from;b", 3),
        ] {
            let (tokens, _) = lexer.lex(LexInput::String(sql.to_string()), false);
            let mut parser = Parser::new(&tokens, dialect, hashbrown::HashMap::new());
            let mr = parser
                .handle_anything(anything_id, &[from_kw.grammar_id, semicolon], None, 0)
                .expect("parse");
            assert_eq!(mr.end(), expected_end, "{sql:?}");
        }
    }
}
