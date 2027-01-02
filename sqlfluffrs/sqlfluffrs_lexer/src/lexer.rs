use std::sync::{Arc, LazyLock, RwLock};

use log::debug;

use sqlfluffrs_dialects::Dialect;
use sqlfluffrs_types::{
    marker::PositionMarker,
    matcher::{
        BracketPairEntry, BracketPairSet, FirstByteSet, LexMatcher, LexMatcherConfig, LexedElement,
    },
    slice::Slice,
    templater::{fileslice::TemplatedFileSlice, templatefile::TemplatedFile},
    token::{python_repr, Token},
    ClientCommandRules,
};

use hashbrown::{HashMap, HashSet};

use std::{
    fmt::Display,
    ops::{Bound, RangeBounds},
};

use uuid::Uuid;

use itertools::multipeek;

mod client_script;
use client_script::ClientScriptLexer;
#[cfg(feature = "python")]
mod python_materialize;

pub struct BlockTracker {
    stack: Vec<Uuid>,
    map: HashMap<Slice, Uuid>,
}

impl Default for BlockTracker {
    fn default() -> Self {
        Self::new()
    }
}

impl BlockTracker {
    /// Create a new `BlockTracker`.
    pub fn new() -> Self {
        Self {
            stack: Vec::new(),
            map: HashMap::new(),
        }
    }

    /// Enter a block given a source slice (start, end).
    pub fn enter(&mut self, src_slice: Slice) {
        let uuid = *self.map.entry(src_slice).or_insert_with(Uuid::new_v4);

        log::debug!(
            "       Entering block stack @ {:?}: {} ({})",
            src_slice,
            uuid,
            if self.map.contains_key(&src_slice) {
                "cached"
            } else {
                "fresh"
            }
        );

        self.stack.push(uuid);
    }

    /// Exit the current block, removing it from the stack.
    pub fn exit(&mut self) {
        if let Some(uuid) = self.stack.pop() {
            log::debug!("       Exiting block stack: {}", uuid);
        } else {
            log::warn!("Attempted to exit an empty block stack!");
        }
    }

    /// Get the `Uuid` on top of the stack.
    ///
    /// # Panics
    /// This method panics if the stack is empty.
    pub fn top(&self) -> Uuid {
        *self
            .stack
            .last()
            .expect("Block stack is empty. Cannot get the top block.")
    }
}

#[derive(Debug)]
pub struct TemplateElement {
    pub raw: String,
    pub template_slice: Slice, // Slice equivalent
    pub matcher: LexMatcher,   // Reference to the lexer that matched this element
}

impl Display for TemplateElement {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        write!(
            f,
            "TemplatedElement(raw='{:?}', template_slice={}, matcher={})",
            self.raw, self.template_slice, self.matcher
        )
    }
}

impl TemplateElement {
    // Constructor to create a TemplateElement from a LexedElement and a template slice
    pub fn from_element(element: &LexedElement, template_slice: Slice) -> Self {
        Self {
            raw: element.raw.to_string(),
            template_slice,
            matcher: element.matcher.clone(),
        }
    }

    // Method to convert the TemplateElement to a RawSegment
    pub fn to_token<R>(&self, pos_marker: PositionMarker, subslice: Option<R>) -> Token
    where
        R: RangeBounds<usize>,
    {
        let raw_subslice = match subslice {
            Some(range) => {
                let start = match range.start_bound() {
                    Bound::Included(&start) => start,
                    Bound::Excluded(&start) => start + 1,
                    Bound::Unbounded => 0,
                };

                let end = match range.end_bound() {
                    Bound::Included(&end) => end + 1,
                    Bound::Excluded(&end) => end,
                    Bound::Unbounded => self.raw.len(),
                };

                &self.raw[start..end]
            }
            None => &self.raw,
        };
        self.matcher.construct_token(raw_subslice, pos_marker)
    }
}

#[derive(Debug, Clone)]
pub struct SQLLexError {
    pub description: Option<String>,
    pub line_no: usize,
    pub line_pos: usize,
    pub ignore: bool,
    pub warning: bool,
    pub fatal: bool,
    #[cfg(feature = "python")]
    code: Option<String>,
    #[cfg(feature = "python")]
    name: Option<String>,
    #[cfg(feature = "python")]
    identifier: String,
}

impl SQLLexError {
    fn new(
        msg: Option<String>,
        pos: Option<PositionMarker>,
        line_no: Option<usize>,
        line_pos: Option<usize>,
        ignore: Option<bool>,
        fatal: Option<bool>,
        warning: Option<bool>,
    ) -> Self {
        Self {
            description: msg,
            line_no: pos.as_ref().map(|pm| pm.line_no()).or(line_no).unwrap_or(0),
            line_pos: pos
                .as_ref()
                .map(|pm| pm.line_pos())
                .or(line_pos)
                .unwrap_or(0),
            ignore: ignore.unwrap_or(false),
            warning: warning.unwrap_or(false),
            fatal: fatal.unwrap_or(false),
            #[cfg(feature = "python")]
            code: Some("LXR".to_string()),
            #[cfg(feature = "python")]
            name: None,
            #[cfg(feature = "python")]
            identifier: "lexing".to_string(),
        }
    }

    #[cfg(feature = "python")]
    fn source_signature(&self) -> ((String, usize, usize), String) {
        (
            self.check_tuple(),
            self.description
                .clone()
                .unwrap_or_else(|| "No description".to_string()),
        )
    }

    #[cfg(feature = "python")]
    fn check_tuple(&self) -> (String, usize, usize) {
        (self.rule_code(), self.line_no, self.line_pos)
    }

    #[cfg(feature = "python")]
    fn rule_code(&self) -> String {
        self.code.clone().unwrap_or("????".to_string())
    }

    #[cfg(feature = "python")]
    fn rule_name(&self) -> String {
        self.name.clone().unwrap_or("????".to_string())
    }

    #[cfg(feature = "python")]
    fn ignore_if_in(&mut self, ignore_iterable: &[String]) {
        self.ignore = ignore_iterable.contains(&self.identifier);
    }

    #[cfg(feature = "python")]
    fn warning_if_in(&mut self, warning_iterable: &[String]) {
        self.warning = warning_iterable.contains(&self.rule_code())
            || warning_iterable.contains(&self.rule_name());
    }
}

/// The universal ASCII bracket pairs every dialect has (round/square/curly),
/// used unless a dialect-specific set is supplied via [`Lexer::with_bracket_pairs`].
/// PYTHON PARITY: matches `Dialect`'s base `bracket_pairs` set (dialect_ansi.py)
/// before any dialect-specific additions. `persists` is whether the matched
/// span is kept as a structured `BracketedSegment` node vs flattened inline.
const DEFAULT_BRACKET_PAIRS: &[BracketPairEntry] = &[
    BracketPairEntry {
        open: "(",
        close: ")",
        start_type: "start_bracket",
        end_type: "end_bracket",
        persists: true,
    },
    BracketPairEntry {
        open: "[",
        close: "]",
        start_type: "start_square_bracket",
        end_type: "end_square_bracket",
        persists: false,
    },
    BracketPairEntry {
        open: "{",
        close: "}",
        start_type: "start_curly_bracket",
        end_type: "end_curly_bracket",
        persists: false,
    },
];

/// Flat first-byte dispatch table over a dialect's [`LexMatcher`] list.
///
/// Maps each leading ASCII byte `0..128` (plus a single fallback bucket for
/// non-ASCII UTF-8 leading bytes `>= 128`) to a contiguous slice of matcher
/// indices in priority order, skipping all matchers that cannot start with
/// that byte in O(1).
#[derive(Clone)]
struct FirstByteDispatch {
    indices: Vec<u16>,
    ascii_ranges: [(u32, u32); 128],
    non_ascii_range: (u32, u32),
}

impl FirstByteDispatch {
    fn from_matchers(matchers: &[LexMatcher]) -> Self {
        assert!(
            matchers.len() <= u16::MAX as usize,
            "Too many lex matchers for u16 dispatch index: {}",
            matchers.len()
        );
        let mut indices = Vec::new();
        let mut ascii_ranges = [(0u32, 0u32); 128];

        for (byte, range_slot) in ascii_ranges.iter_mut().enumerate() {
            let start = indices.len() as u32;
            let b = byte as u8;
            for (idx, matcher) in matchers.iter().enumerate() {
                if matcher.first_bytes.contains_ascii(b) {
                    indices.push(idx as u16);
                }
            }
            *range_slot = (start, indices.len() as u32);
        }

        let na_start = indices.len() as u32;
        for (idx, matcher) in matchers.iter().enumerate() {
            if matcher.first_bytes.non_ascii {
                indices.push(idx as u16);
            }
        }
        let non_ascii_range = (na_start, indices.len() as u32);

        Self {
            indices,
            ascii_ranges,
            non_ascii_range,
        }
    }

    #[inline]
    fn candidates(&self, first_byte: u8) -> &[u16] {
        let (start, end) = if first_byte < 128 {
            self.ascii_ranges[first_byte as usize]
        } else {
            self.non_ascii_range
        };
        &self.indices[start as usize..end as usize]
    }
}

#[derive(Clone)]
pub struct Lexer {
    last_resort_lexer: LexMatcher,
    matchers: Vec<LexMatcher>,
    dispatch: FirstByteDispatch,
    bracket_pairs: BracketPairSet,
    /// Set for a dialect whose scripts run through a command-line client,
    /// which is then lexed with the client's state (see `client_script`).
    client_commands: Option<&'static ClientCommandRules>,
}

static DEFAULT_LAST_RESORT_LEXER: LazyLock<LexMatcher> = LazyLock::new(|| {
    LexMatcher::regex_lexer(
        // dialect,
        "<unlexable>",
        r#"[^\t\n\ ]*"#,
        Token::unlexable_token,
        None,
        FirstByteSet::ANY,
        LexMatcherConfig::default(),
    )
});

static DIALECT_LEXERS: LazyLock<RwLock<HashMap<Dialect, Arc<Lexer>>>> =
    LazyLock::new(|| RwLock::new(HashMap::new()));

impl Lexer {
    pub fn new(last_resort_lexer: Option<LexMatcher>, matchers: Vec<LexMatcher>) -> Self {
        let last_resort_lexer =
            last_resort_lexer.unwrap_or_else(|| DEFAULT_LAST_RESORT_LEXER.clone());
        let dispatch = FirstByteDispatch::from_matchers(&matchers);
        Self {
            last_resort_lexer,
            matchers,
            dispatch,
            bracket_pairs: BracketPairSet(DEFAULT_BRACKET_PAIRS.to_vec()),
            client_commands: None,
        }
    }

    /// The lexer for a dialect: its matchers, its bracket pairs, and its
    /// client command rules if it has any.
    #[must_use]
    pub fn for_dialect(dialect: Dialect) -> Self {
        Self::new(None, dialect.get_lexers().clone())
            .with_bracket_pairs(dialect.get_bracket_pairs().clone())
            .with_client_commands(dialect.get_client_commands())
    }

    /// Return a process-wide cached `Arc<Lexer>` for `dialect`, avoiding
    /// per-file cloning of the dialect matcher table.
    #[must_use]
    pub fn cached_for_dialect(dialect: Dialect) -> Arc<Self> {
        if let Some(cached) = DIALECT_LEXERS
            .read()
            .unwrap_or_else(|e| e.into_inner())
            .get(&dialect)
            .cloned()
        {
            return cached;
        }
        let mut cache = DIALECT_LEXERS.write().unwrap_or_else(|e| e.into_inner());
        cache
            .entry(dialect)
            .or_insert_with(|| Arc::new(Self::for_dialect(dialect)))
            .clone()
    }

    /// Override the bracket-pairs set used for `matching_bracket_idx`
    /// pre-computation, e.g. with a dialect's full `bracket_pairs` set
    /// (round/square/curly plus any dialect-specific additions).
    pub fn with_bracket_pairs(mut self, bracket_pairs: BracketPairSet) -> Self {
        self.bracket_pairs = bracket_pairs;
        self
    }

    /// Lex with a command-line client's state, for scripts the client runs.
    #[must_use]
    pub fn with_client_commands(
        mut self,
        client_commands: Option<&'static ClientCommandRules>,
    ) -> Self {
        self.client_commands = client_commands;
        self
    }

    pub fn lex_string<'a>(&'a self, mut input: &'a str) -> Vec<LexedElement<'a>> {
        if let Some(rules) = self.client_commands {
            return ClientScriptLexer::new(self, rules, input).lex();
        }

        let mut element_buffer = Vec::with_capacity(input.len());

        while !input.is_empty() {
            if let Some((elements, match_length)) = self
                .lex_match(input)
                .or_else(|| self.last_resort_lexer.scan_match(input))
            {
                element_buffer.extend(elements);
                input = &input[match_length..];
            } else {
                panic!(
                    "Fatal. Unable to lex characters: {}",
                    &input[..input.chars().take(10).count()]
                );
            };
        }

        element_buffer
    }

    #[inline]
    pub fn lex_match<'a>(&'a self, input: &'a str) -> Option<(Vec<LexedElement<'a>>, usize)> {
        let first = *input.as_bytes().first()?;
        for &idx in self.dispatch.candidates(first) {
            if let Some(matched) = self.matchers[idx as usize].scan_match(input) {
                return Some(matched);
            }
        }
        None
    }

    fn map_template_slices(
        &self,
        elements: &[LexedElement],
        template: &TemplatedFile,
    ) -> Vec<TemplateElement> {
        let mut idx = 0;
        let mut templated_buff = Vec::new();
        // Advance once per element rather than restarting from 0 each time,
        // keeping the validation O(n) in total file size.
        let mut template_chars = template.templated_str.chars();

        for element in elements {
            let element_len = element.raw.chars().count();
            let template_slice = Slice::from(idx..idx + element_len);
            idx += element_len;

            let templated_substr: String = template_chars.by_ref().take(element_len).collect();
            if *templated_substr != *element.raw {
                panic!(
                    "Template and lexed elements do not match. This should never happen  {:?} != {:?}",
                    &element.raw, &templated_substr
                )
            }

            let templated_element = TemplateElement::from_element(element, template_slice);
            templated_buff.push(templated_element);
        }

        templated_buff
    }

    fn elements_to_tokens(
        &self,
        elements: &[TemplateElement],
        templated_file: &Arc<TemplatedFile>,
        template_blocks_indent: bool,
    ) -> Vec<Token> {
        log::info!("Elements to Segments.");

        // Convert elements into segments using an iterator
        let mut segment_buffer: Vec<Token> =
            iter_tokens(elements, templated_file, template_blocks_indent);

        // Add an EndOfFile marker
        let eof_marker = if let Some(last_segment) = segment_buffer.last() {
            Token::end_of_file_token(
                last_segment
                    .pos_marker
                    .clone()
                    .expect("PositionMarker unset")
                    .end_point_marker(),
                false,
                None,
                HashSet::new(),
            )
        } else {
            Token::end_of_file_token(
                PositionMarker::from_point(0, 0, templated_file, None, None),
                false,
                None,
                HashSet::new(),
            )
        };
        segment_buffer.push(eof_marker);

        segment_buffer
    }

    pub fn lex(
        &self,
        raw: LexInput,
        template_blocks_indent: bool,
    ) -> (Vec<Token>, Vec<SQLLexError>) {
        let (template, str_buff) = match raw {
            LexInput::String(raw_str) => {
                let template = TemplatedFile::from(raw_str.clone());
                (Arc::new(template), raw_str)
            }
            LexInput::TemplatedFile(template_file) => {
                let str_buff = template_file.to_string();
                (template_file, str_buff)
            }
        };

        let lexed_elements = self.lex_string(&str_buff);
        let templated_buffer = self.map_template_slices(&lexed_elements, &template);
        let mut tokens =
            self.elements_to_tokens(&templated_buffer, &template, template_blocks_indent);

        // OPTIMIZATION: Pre-compute bracket pairs for O(1) lookup during parsing
        self.compute_bracket_pairs(&mut tokens);

        let violations = Lexer::violations_from_tokens(&tokens);
        (tokens, violations)
    }

    /// Pre-compute matching bracket indices for all bracket tokens, for O(1)
    /// lookup during parsing instead of O(n) scanning. Bracket identity is by
    /// raw text against `self.bracket_pairs` (a dialect's full set - see
    /// `Dialect::get_bracket_pairs` - not a hardcoded ASCII trio).
    fn compute_bracket_pairs(&self, tokens: &mut [Token]) {
        self.bracket_pairs.compute_matching_indices(tokens);
    }

    fn violations_from_tokens(tokens: &[Token]) -> Vec<SQLLexError> {
        tokens
            .iter()
            .filter(|t| t.token_type == "unlexable")
            .map(|token| {
                SQLLexError::new(
                    Some(format!(
                        "Unable to lex characters: {}",
                        python_repr(&truncate_like_python(token.raw()))
                    )),
                    token.pos_marker.clone(),
                    None,
                    None,
                    None,
                    None,
                    None,
                )
            })
            .collect()
    }
}

/// Truncates to match Python's `segment.raw[:10] + "..." if
/// len(segment.raw) > 9 else segment.raw` (lexer.py's
/// `violations_from_segments`), counting and slicing by Unicode codepoint
/// so multi-byte characters truncate the same way Python's `len` and
/// slicing do.
fn truncate_like_python(raw: &str) -> String {
    // lexer.py keeps 10 codepoints once the raw is longer than 9.
    sqlfluffrs_types::string::ellipsize(raw, 10, 9)
}

fn iter_tokens(
    lexed_elements: &[TemplateElement],
    templated_file: &Arc<TemplatedFile>,
    add_indents: bool,
) -> Vec<Token> {
    let mut tfs_idx = 0;
    let mut block_stack = BlockTracker::new();
    let mut templated_file_slices = multipeek(templated_file.sliced_file.iter().peekable());

    let mut yielded_elements: Vec<Token> = lexed_elements
        .iter()
        .enumerate()
        .flat_map(|(idx, element)| -> std::vec::IntoIter<Token> {
            log::debug!("  {}: {}. [tfs_idx = {}]", idx, element, tfs_idx);
            let mut consumed_length = 0;
            let mut stashed_source_idx = None;
            let mut segments = Vec::new();

            while let Some(tfs) = templated_file_slices.peek().cloned() {
                log::debug!("      {}: {:?}", tfs_idx, tfs);

                if is_zero_slice(&tfs.templated_codepoint_slice) {
                    let next_tfs = templated_file_slices.clone().peek().cloned();
                    segments.extend(handle_zero_length_slice(
                        tfs,
                        next_tfs.as_ref(),
                        &mut block_stack,
                        templated_file,
                        add_indents,
                    ));
                    tfs_idx += 1;
                    templated_file_slices.next();
                    continue;
                }

                match tfs.slice_type.as_str() {
                    "literal" => {
                        let tfs_offset = tfs.source_codepoint_slice.start as isize - tfs.templated_codepoint_slice.start as isize;

                        if element.template_slice.stop <= tfs.templated_codepoint_slice.stop {
                            debug!(
                                "     Consuming whole from literal. Existing Consumed: {}",
                                consumed_length
                            );
                            let slice_start = stashed_source_idx.unwrap_or_else(|| {
                                (element.template_slice.start as isize + consumed_length as isize + tfs_offset) as usize
                            });

                            segments.push(element.to_token(
                                PositionMarker::new(
                                    Slice::from(
                                        slice_start..(element.template_slice.stop as isize + tfs_offset) as usize,
                                    ),
                                    element.template_slice,
                                    templated_file,
                                    None,
                                    None,
                                ),
                                Some(consumed_length..),
                            ));

                            if element.template_slice.stop == tfs.templated_codepoint_slice.stop {
                                tfs_idx += 1;
                                templated_file_slices.next();
                            }
                            templated_file_slices.reset_peek();
                            break;
                        } else if element.template_slice.start == tfs.templated_codepoint_slice.stop {
                            debug!("     NOTE: Missed Skip");
                            tfs_idx += 1;
                            templated_file_slices.next();
                            continue;
                        } else {
                            debug!("     Consuming whole spanning literal");
                            if element.matcher.name == "whitespace" {
                                debug!(
                                    "     Consuming split whitespace from literal. Existing Consumed: {}",
                                    consumed_length,
                                );
                                let incremental_length =
                                    tfs.templated_codepoint_slice.stop - element.template_slice.start;
                                segments.push(element.to_token(
                                    PositionMarker::new(
                                        Slice::from(
                                            (element.template_slice.start as isize
                                                + consumed_length as isize
                                                + tfs_offset) as usize
                                                ..(tfs.templated_codepoint_slice.stop as isize + tfs_offset) as usize,
                                        ),
                                        element.template_slice,
                                        templated_file,
                                        None,
                                        None,
                                    ),
                                    Some(consumed_length..(consumed_length + incremental_length)),
                                ));
                                consumed_length += incremental_length;
                                tfs_idx += 1;
                                templated_file_slices.next();
                                continue;
                            } else {
                                debug!("     Spilling over literal slice.");
                                if stashed_source_idx.is_none() {
                                    stashed_source_idx =
                                        Some((element.template_slice.start as isize + tfs_offset) as usize);
                                        debug!(
                                            "     Stashing a source start. {:?}", stashed_source_idx
                                        );
                                }
                                tfs_idx += 1;
                                templated_file_slices.next();
                                continue;
                            }
                        }
                    }
                    "templated" | "block_start" | "escaped" => {
                        if !is_zero_slice(&tfs.templated_codepoint_slice) {
                            if tfs.slice_type == "block_start" {
                                block_stack.enter(tfs.source_codepoint_slice);
                            }

                            if element.template_slice.stop <= tfs.templated_codepoint_slice.stop {
                                let slice_start = stashed_source_idx
                                    .unwrap_or(tfs.source_codepoint_slice.start + consumed_length);
                                segments.push(element.to_token(
                                    PositionMarker::new(
                                        Slice::from(slice_start..tfs.source_codepoint_slice.stop),
                                        element.template_slice,
                                        templated_file,
                                        None,
                                        None,
                                    ),
                                    Some(consumed_length..),
                                ));

                                if element.template_slice.stop == tfs.templated_codepoint_slice.stop {
                                    tfs_idx += 1;
                                    templated_file_slices.next();
                                }
                                templated_file_slices.reset_peek();
                                break;
                            } else {
                                if stashed_source_idx.is_none() {
                                    stashed_source_idx = Some(tfs.source_codepoint_slice.start);
                                }
                                tfs_idx += 1;
                                templated_file_slices.next();
                                continue;
                            }
                        }
                    }
                    _ => panic!("Unexpected slice type: {}", tfs.slice_type),
                }
            }

            segments.into_iter()
        })
        .collect();

    while let Some(tfs) = templated_file_slices.next().cloned() {
        let next_tfs = templated_file_slices.peek().cloned();
        yielded_elements.extend(handle_zero_length_slice(
            &tfs,
            next_tfs.as_ref(),
            &mut block_stack,
            templated_file,
            add_indents,
        ));
    }

    yielded_elements
}

fn handle_zero_length_slice(
    tfs: &TemplatedFileSlice,
    next_tfs: Option<&&TemplatedFileSlice>,
    block_stack: &mut BlockTracker,
    templated_file: &Arc<TemplatedFile>,
    add_indents: bool,
) -> impl Iterator<Item = Token> {
    let mut segments = Vec::new();
    assert!(is_zero_slice(&tfs.templated_codepoint_slice));

    // Backward jump detection
    if let Some(peek) = next_tfs {
        if tfs.slice_type.starts_with("block")
            && peek.source_codepoint_slice.start < tfs.source_codepoint_slice.start
        {
            log::debug!("      Backward jump detected. Inserting Loop Marker");
            let pos_marker = PositionMarker::from_point(
                tfs.source_codepoint_slice.start,
                tfs.templated_codepoint_slice.start,
                templated_file,
                None,
                None,
            );

            if add_indents {
                segments.push(Token::dedent_token(
                    pos_marker.clone(),
                    true,
                    None,
                    HashSet::new(),
                ));
            }

            segments.push(Token::template_loop_token(
                pos_marker.clone(),
                Some(block_stack.top()),
                HashSet::new(),
            ));

            if add_indents {
                segments.push(Token::indent_token(
                    pos_marker.clone(),
                    true,
                    None,
                    HashSet::new(),
                ));
            }

            return segments.into_iter();
        }
    }

    // Block handling
    if tfs.slice_type.starts_with("block") {
        if tfs.slice_type == "block_start" {
            block_stack.enter(tfs.source_codepoint_slice);
        } else if add_indents && (tfs.slice_type == "block_end" || tfs.slice_type == "block_mid") {
            let pos_marker = PositionMarker::from_point(
                tfs.source_codepoint_slice.start,
                tfs.templated_codepoint_slice.start,
                templated_file,
                None,
                None,
            );
            segments.push(Token::dedent_token(
                pos_marker,
                true,
                Some(block_stack.top()),
                HashSet::new(),
            ));
        }

        segments.push(Token::template_placeholder_token_from_slice(
            tfs.source_codepoint_slice,
            tfs.templated_codepoint_slice,
            tfs.slice_type.clone(),
            templated_file,
            Some(block_stack.top()),
            HashSet::new(),
        ));

        if tfs.slice_type == "block_end" {
            block_stack.exit();
        } else if add_indents && (tfs.slice_type == "block_start" || tfs.slice_type == "block_mid")
        {
            let pos_marker = PositionMarker::from_point(
                tfs.source_codepoint_slice.stop,
                tfs.templated_codepoint_slice.stop,
                templated_file,
                None,
                None,
            );
            segments.push(Token::indent_token(
                pos_marker,
                true,
                Some(block_stack.top()),
                HashSet::new(),
            ));
        }

        // Forward jump detection
        if let Some(peek) = next_tfs {
            if peek.source_codepoint_slice.start > tfs.source_codepoint_slice.stop {
                let mut placeholder_str = templated_file
                    .source_str
                    .chars()
                    .skip(tfs.source_codepoint_slice.stop)
                    .take(peek.source_codepoint_slice.start - tfs.source_codepoint_slice.stop)
                    .collect::<String>();
                if placeholder_str.chars().count() >= 20 {
                    placeholder_str = format!(
                        "... [{} unused template characters] ...",
                        placeholder_str.chars().count()
                    );
                }
                log::debug!("      Forward jump detected. Inserting placeholder");
                let pos_marker = PositionMarker::new(
                    Slice::from(tfs.source_codepoint_slice.stop..peek.source_codepoint_slice.start),
                    tfs.templated_codepoint_slice,
                    templated_file,
                    None,
                    None,
                );
                segments.push(Token::template_placeholder_token(
                    pos_marker,
                    placeholder_str,
                    "skipped_source".to_string(),
                    None,
                    HashSet::new(),
                ));
            }
        }

        return segments.into_iter();
    }

    // Default zero-length slice handling
    segments.push(Token::template_placeholder_token_from_slice(
        tfs.source_codepoint_slice,
        tfs.templated_codepoint_slice,
        tfs.slice_type.clone(),
        templated_file,
        None,
        HashSet::new(),
    ));

    segments.into_iter()
}

pub fn is_zero_slice(s: &Slice) -> bool {
    s.start == s.stop
}

pub enum LexInput {
    String(String),
    TemplatedFile(Arc<TemplatedFile>),
}

#[cfg(feature = "python")]
pub mod python {
    use std::str::FromStr;
    use std::sync::Arc;

    use super::{LexInput, Lexer, SQLLexError};
    use pyo3::{
        prelude::*,
        types::{PyDict, PyList, PyTuple},
    };
    use sqlfluffrs_dialects::Dialect;
    use sqlfluffrs_python::config::PyFluffConfig;
    use sqlfluffrs_python::marker::PyPositionMarker;
    use sqlfluffrs_python::templater::templatefile::{PySqlFluffTemplatedFile, PyTemplatedFile};
    use sqlfluffrs_python::token::PyToken;

    #[derive(FromPyObject)]
    pub enum PyLexInput {
        #[pyo3(transparent, annotation = "str")]
        String(String),
        #[pyo3(transparent, annotation = "TemplatedFile")]
        PySqlFluffTemplatedFile(PySqlFluffTemplatedFile),
        #[pyo3(transparent, annotation = "TemplatedFile")]
        PyTemplatedFile(PyTemplatedFile),
    }

    impl From<PyLexInput> for LexInput {
        fn from(value: PyLexInput) -> Self {
            match value {
                PyLexInput::String(s) => LexInput::String(s),
                PyLexInput::PySqlFluffTemplatedFile(py_sql_fluff_templated_file) => {
                    LexInput::TemplatedFile(py_sql_fluff_templated_file.into())
                }
                PyLexInput::PyTemplatedFile(py_templated_file) => {
                    LexInput::TemplatedFile(py_templated_file.into())
                }
            }
        }
    }

    #[pyclass(name = "RsSQLLexerError", module = "sqlfluffrs")]
    #[repr(transparent)]
    pub struct PySQLLexError(SQLLexError);

    #[pymethods]
    impl PySQLLexError {
        #[new]
        fn new(
            description: Option<String>,
            pos: Option<PyPositionMarker>,
            line_no: Option<usize>,
            line_pos: Option<usize>,
            ignore: Option<bool>,
            fatal: Option<bool>,
            warning: Option<bool>,
        ) -> Self {
            Self(SQLLexError::new(
                description,
                pos.map(Into::into),
                line_no,
                line_pos,
                ignore,
                fatal,
                warning,
            ))
        }

        #[getter]
        fn desc(&self) -> Option<String> {
            self.0.description.clone()
        }

        #[getter]
        fn line_pos(&self) -> usize {
            self.0.line_pos
        }

        #[getter]
        fn line_no(&self) -> usize {
            self.0.line_no
        }

        #[getter]
        fn ignore(&self) -> bool {
            self.0.ignore
        }

        #[getter]
        fn warning(&self) -> bool {
            self.0.warning
        }

        #[getter]
        fn fatal(&self) -> bool {
            self.0.fatal
        }

        fn source_signature(&self) -> ((String, usize, usize), String) {
            self.0.source_signature()
        }

        fn ignore_if_in(&mut self, ignore_iterable: Vec<String>) {
            self.0.ignore_if_in(&ignore_iterable)
        }

        fn warning_if_in(&mut self, ignore_iterable: Vec<String>) {
            self.0.warning_if_in(&ignore_iterable)
        }

        fn rule_code(&self) -> String {
            self.0.rule_code()
        }

        fn rule_name(&self) -> String {
            self.0.rule_name()
        }

        fn to_dict<'py>(&self, py: Python<'py>) -> Bound<'py, PyDict> {
            let dict = PyDict::new(py);
            dict.set_item("start_line_no", self.line_no()).unwrap();
            dict.set_item("start_line_pos", self.line_pos()).unwrap();
            dict.set_item("code", self.rule_code()).unwrap();
            dict.set_item("description", self.desc()).unwrap();
            dict.set_item("name", self.rule_name()).unwrap();
            dict.set_item("warning", self.warning()).unwrap();
            dict
        }
    }

    // impl Into<SQLLexError> for PySQLLexError {
    //     fn into(self) -> SQLLexError {
    //         self.0
    //     }
    // }

    impl From<SQLLexError> for PySQLLexError {
        fn from(value: SQLLexError) -> Self {
            Self(value)
        }
    }

    #[pyclass(name = "RsLexer", subclass, module = "sqlfluffrs", from_py_object)]
    #[repr(transparent)]
    #[derive(Clone)]
    pub struct PyLexer(pub Arc<Lexer>);

    #[pymethods]
    impl PyLexer {
        #[new]
        #[pyo3(signature = (config=None, last_resort_lexer=None, dialect=None))]
        pub fn new(
            config: Option<PyFluffConfig>,
            last_resort_lexer: Option<&Bound<'_, PyDict>>,
            dialect: Option<&str>,
        ) -> Self {
            let _last_resort_lexer = last_resort_lexer;
            let cfg_dialect = config
                .and_then(|cfg| cfg.0.dialect.map(|d| Dialect::from_str(&d).ok()))
                .flatten();
            let in_dialect = dialect.and_then(|d| Dialect::from_str(d).ok());
            if cfg_dialect.is_some() && in_dialect.is_some() {
                panic!("Lexer does not support setting both `config` and `dialect`.")
            }
            let dialect = cfg_dialect.unwrap_or_else(|| in_dialect.expect("Dialect not defined"));
            Self(Lexer::cached_for_dialect(dialect))
        }

        #[pyo3(signature = (input, template_blocks_indent = true))]
        pub fn _lex<'py>(
            &self,
            py: Python<'py>,
            input: PyLexInput,
            template_blocks_indent: bool,
        ) -> Result<Bound<'py, PyTuple>, PyErr> {
            let (tokens, violations) = self.0.lex(input.into(), template_blocks_indent);

            let token_tuple = PyTuple::new(
                py,
                tokens.into_iter().map(Into::into).collect::<Vec<PyToken>>(),
            )?;
            let violation_list = PyList::new(
                py,
                violations
                    .into_iter()
                    .map(Into::into)
                    .collect::<Vec<PySQLLexError>>(),
            )?;

            let obj = (token_tuple, violation_list);
            obj.into_pyobject(py)
        }

        #[staticmethod]
        pub fn tokens_to_segments<'py>(
            py: Python<'py>,
            tokens: &Bound<'py, PyAny>,
            py_template: &Bound<'py, PyAny>,
            segment_type_entries: &Bound<'py, PyDict>,
            default_raw_cls: &Bound<'py, PyAny>,
            pos_marker_cls: &Bound<'py, PyAny>,
            obj_new: &Bound<'py, PyAny>,
        ) -> PyResult<Py<PyTuple>> {
            super::python_materialize::tokens_to_segments_impl(
                py,
                tokens,
                py_template,
                segment_type_entries,
                default_raw_cls,
                pos_marker_cls,
                obj_new,
            )
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn first_byte_dispatch_preserves_priority_and_filters() {
        let matchers = vec![
            LexMatcher::string_lexer(
                "double_equals",
                "==",
                Token::symbol_token,
                LexMatcherConfig::default(),
            ),
            LexMatcher::string_lexer(
                "equals",
                "=",
                Token::symbol_token,
                LexMatcherConfig::default(),
            ),
            LexMatcher::emitted("emitted_only", Token::symbol_token),
            LexMatcher::regex_lexer(
                "word",
                r"[a-z]+",
                Token::word_token,
                None,
                FirstByteSet::new(0, 0x07ff_fffe_0000_0000, false),
                LexMatcherConfig::default(),
            ),
        ];

        let dispatch = FirstByteDispatch::from_matchers(&matchers);
        assert_eq!(dispatch.candidates(b'='), &[0, 1]);
        assert_eq!(dispatch.candidates(b'a'), &[3]);
        assert_eq!(dispatch.candidates(b'9'), &[] as &[u16]);
        assert_eq!(dispatch.candidates(0xC3), &[] as &[u16]);

        let lexer = Lexer::new(None, matchers);
        let (elems, len) = lexer.lex_match("==x").expect("should match ==");
        assert_eq!(len, 2);
        assert_eq!(elems[0].matcher.name, "double_equals");
    }
}
