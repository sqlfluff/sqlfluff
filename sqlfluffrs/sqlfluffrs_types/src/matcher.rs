use std::fmt::Display;
use std::sync::Arc;

use fancy_regex::{Regex as FancyRegex, RegexBuilder as FancyRegexBuilder};
use hashbrown::HashSet;
use regex::{Regex, RegexBuilder};

use crate::{token::CaseFold, PositionMarker, RegexModeGroup, Token, TokenConfig};

// use sqlfluffrs_dialects::Dialect;

/// Function pointer type for token generation: one of `Token::{kind}_token`.
pub type TokenGenerator = fn(String, PositionMarker, TokenConfig) -> Token;

/// A single bracket pair recognised by a dialect. See
/// `utils/build_lexers.py::generate_bracket_pairs` for how these are derived.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct BracketPairEntry {
    pub open: &'static str,
    pub close: &'static str,
    pub start_type: &'static str,
    pub end_type: &'static str,
    pub persists: bool,
}

/// A dialect's full set of recognised bracket pairs (round/square/curly plus
/// any dialect-specific additions, e.g. snowflake's exclude `{-`/`-}`).
#[derive(Debug, Clone, Default)]
pub struct BracketPairSet(pub Vec<BracketPairEntry>);

impl BracketPairSet {
    pub fn find_by_open(&self, raw: &str) -> Option<&BracketPairEntry> {
        self.0.iter().find(|p| p.open == raw)
    }

    pub fn is_open(&self, raw: &str) -> bool {
        self.0.iter().any(|p| p.open == raw)
    }

    pub fn is_close(&self, raw: &str) -> bool {
        self.0.iter().any(|p| p.close == raw)
    }

    pub fn position_by_open(&self, raw: &str) -> Option<usize> {
        self.0.iter().position(|p| p.open == raw)
    }

    pub fn position_by_close(&self, raw: &str) -> Option<usize> {
        self.0.iter().position(|p| p.close == raw)
    }

    pub fn iter(&self) -> impl Iterator<Item = &BracketPairEntry> {
        self.0.iter()
    }

    /// Pre-compute `matching_bracket_idx` for every bracket token via LIFO
    /// nesting order (Python parity: `resolve_bracket`, match_algorithms.py).
    /// Only code tokens are considered, so bracket characters inside a
    /// comment can't pair with real brackets in the SQL.
    pub fn compute_matching_indices(&self, tokens: &mut [Token]) {
        let mut bracket_stack: Vec<(usize, usize)> = Vec::new();

        for idx in 0..tokens.len() {
            tokens[idx].matching_bracket_idx = None;

            if !tokens[idx].is_code() {
                continue;
            }

            let raw = tokens[idx].raw();

            if let Some(pair_idx) = self.position_by_open(raw) {
                bracket_stack.push((idx, pair_idx));
            } else if let Some(expected_idx) = self.position_by_close(raw) {
                // Only the most-recently-opened bracket may be closed next
                // (LIFO), matching `resolve_bracket`'s own recursion.
                if let Some(&(open_idx, top_idx)) = bracket_stack.last() {
                    if top_idx == expected_idx {
                        bracket_stack.pop();
                        tokens[open_idx].matching_bracket_idx = Some(idx);
                        tokens[idx].matching_bracket_idx = Some(open_idx);
                    } else {
                        // Type mismatch: unwind the whole stack, as Python's
                        // resolve_bracket does when it raises.
                        bracket_stack.clear();
                    }
                }
                // Empty stack: a stray closer with no open bracket - leave as None.
            }
        }
        // Any remaining openers on the stack are unmatched - leave as None.
    }
}

/// Bitset of leading UTF-8 bytes that a [`LexMatcher`] can match at the start
/// of an input slice.
///
/// ASCII bytes (`0..128`) are stored in two `u64` bitmasks (`ascii_lo` for
/// `0..64`, `ascii_hi` for `64..128`). Multi-byte UTF-8 sequences always start
/// with a byte `>= 128`, represented conservatively by `non_ascii`.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct FirstByteSet {
    pub ascii_lo: u64,
    pub ascii_hi: u64,
    pub non_ascii: bool,
}

impl FirstByteSet {
    pub const ANY: Self = Self {
        ascii_lo: u64::MAX,
        ascii_hi: u64::MAX,
        non_ascii: true,
    };

    pub const EMPTY: Self = Self {
        ascii_lo: 0,
        ascii_hi: 0,
        non_ascii: false,
    };

    pub const NON_ASCII_ONLY: Self = Self {
        ascii_lo: 0,
        ascii_hi: 0,
        non_ascii: true,
    };

    pub const fn new(ascii_lo: u64, ascii_hi: u64, non_ascii: bool) -> Self {
        Self {
            ascii_lo,
            ascii_hi,
            non_ascii,
        }
    }

    pub const fn from_byte(b: u8) -> Self {
        if b < 64 {
            Self::new(1u64 << b, 0, false)
        } else if b < 128 {
            Self::new(0, 1u64 << (b - 64), false)
        } else {
            Self::NON_ASCII_ONLY
        }
    }

    #[inline]
    pub const fn contains_ascii(&self, b: u8) -> bool {
        if b < 64 {
            (self.ascii_lo & (1u64 << b)) != 0
        } else if b < 128 {
            (self.ascii_hi & (1u64 << (b - 64))) != 0
        } else {
            self.non_ascii
        }
    }
}

#[derive(Debug, Clone)]
pub enum LexerMode {
    String(String),         // Match a literal string
    Regex(Regex),           // Match using a regex
    FancyRegex(FancyRegex), // Match using a fancy regex
    Function(fn(&str) -> Option<&str>),
    /// Never matches: a kind of token that a stateful lexer emits itself
    /// (see `sqlfluffrs_lexer`'s `client_script`). It only gives those tokens
    /// their type and token class.
    Emitted,
}

impl Display for LexerMode {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match *self {
            LexerMode::Regex(_) => write!(f, "RegexMatcher"),
            LexerMode::FancyRegex(_) => write!(f, "FancyRegexMatcher"),
            LexerMode::String(_) => write!(f, "StringMatcher"),
            LexerMode::Function(_) => write!(f, "FunctionMatcher"),
            LexerMode::Emitted => write!(f, "EmittedToken"),
        }
    }
}

pub struct LexedElement<'a> {
    pub raw: &'a str,
    pub matcher: &'a LexMatcher,
}

impl<'a> LexedElement<'a> {
    pub fn new(raw: &'a str, matcher: &'a LexMatcher) -> Self {
        Self { raw, matcher }
    }
}

#[derive(Debug, Clone)]
pub struct LexMatcher {
    // pub dialect: Dialect,
    pub name: String,
    pub mode: LexerMode,
    pub first_bytes: FirstByteSet,
    pub token_class_func: TokenGenerator,
    pub subdivider: Option<Box<LexMatcher>>,
    pub trim_post_subdivide: Option<Box<LexMatcher>>,
    pub trim_start: Option<Vec<String>>,
    pub trim_chars: Option<Vec<String>>,
    pub quoted_value: Option<(String, RegexModeGroup)>,
    // Shared via `Arc` so cloning a matcher into a token (`construct_token`,
    // once per lexed token) is a refcount bump rather than a deep copy of the
    // `(pattern, replacement)` pairs.
    pub escape_replacements: Option<Arc<Vec<(String, String)>>>,
    pub casefold: CaseFold,
    pub kwarg_type: Option<String>,
}

/// Grouped optional parameters shared by [`LexMatcher::string_lexer`],
/// [`LexMatcher::regex_lexer`], and [`LexMatcher::regex_subdivider`].
#[derive(Debug, Clone, Default)]
pub struct LexMatcherConfig {
    pub subdivider: Option<Box<LexMatcher>>,
    pub trim_post_subdivide: Option<Box<LexMatcher>>,
    pub trim_start: Option<Vec<String>>,
    pub trim_chars: Option<Vec<String>>,
    pub quoted_value: Option<(String, RegexModeGroup)>,
    pub escape_replacements: Option<Arc<Vec<(String, String)>>>,
    pub casefold: CaseFold,
    pub kwarg_type: Option<String>,
}

impl Display for LexMatcher {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        write!(f, "<{}: {}>", self.mode, self.name)
    }
}

impl LexMatcher {
    pub fn string_lexer(
        // dialect: Dialect,
        name: &str,
        template: &str,
        token_class_func: TokenGenerator,
        config: LexMatcherConfig,
    ) -> Self {
        let first_bytes = template
            .as_bytes()
            .first()
            .map_or(FirstByteSet::ANY, |&b| FirstByteSet::from_byte(b));
        Self {
            // dialect,
            name: name.to_string(),
            mode: LexerMode::String(template.to_string()),
            first_bytes,
            token_class_func,
            subdivider: config.subdivider,
            trim_post_subdivide: config.trim_post_subdivide,
            trim_start: config.trim_start,
            trim_chars: config.trim_chars,
            quoted_value: config.quoted_value,
            escape_replacements: config.escape_replacements,
            casefold: config.casefold,
            kwarg_type: config.kwarg_type,
        }
    }

    fn base_regex_lexer(
        // dialect: Dialect,
        name: &str,
        pattern: &str,
        token_class_func: TokenGenerator,
        fallback_lexer: Option<fn(&str) -> Option<&str>>,
        first_bytes: FirstByteSet,
        config: LexMatcherConfig,
    ) -> Self {
        let mode = match RegexBuilder::new(pattern).build() {
            Ok(regex) => LexerMode::Regex(regex),
            Err(_) => match FancyRegexBuilder::new(pattern).build() {
                Ok(regex) => LexerMode::FancyRegex(regex),
                Err(_) => {
                    if let Some(fallback) = fallback_lexer {
                        LexerMode::Function(fallback)
                    } else {
                        panic!(
                            "Unable to compile regex {} and no fallback function provided",
                            pattern
                        )
                    }
                }
            },
        };

        Self {
            // dialect,
            name: name.to_string(),
            mode,
            first_bytes,
            token_class_func,
            subdivider: config.subdivider,
            trim_post_subdivide: config.trim_post_subdivide,
            trim_start: config.trim_start,
            trim_chars: config.trim_chars,
            quoted_value: config.quoted_value,
            escape_replacements: config.escape_replacements,
            casefold: config.casefold,
            kwarg_type: config.kwarg_type,
        }
    }

    pub fn regex_lexer(
        // dialect: Dialect,
        name: &str,
        template: &str,
        token_class_func: TokenGenerator,
        fallback_lexer: Option<fn(&str) -> Option<&str>>,
        first_bytes: FirstByteSet,
        config: LexMatcherConfig,
    ) -> Self {
        let pattern = format!(r"(?s)\A(?:{})", template);
        Self::base_regex_lexer(
            // dialect,
            name,
            &pattern,
            token_class_func,
            fallback_lexer,
            first_bytes,
            config,
        )
    }

    pub fn regex_subdivider(
        // dialect: Dialect,
        name: &str,
        template: &str,
        token_class_func: TokenGenerator,
        fallback_lexer: Option<fn(&str) -> Option<&str>>,
        config: LexMatcherConfig,
    ) -> Self {
        let pattern = format!(r"(?:{})", template);
        Self::base_regex_lexer(
            // dialect,
            name,
            &pattern,
            token_class_func,
            fallback_lexer,
            FirstByteSet::ANY,
            config,
        )
    }

    /// A kind of token a stateful lexer emits itself, which never matches input.
    pub fn emitted(name: &str, token_class_func: TokenGenerator) -> Self {
        let config = LexMatcherConfig::default();
        Self {
            name: name.to_string(),
            mode: LexerMode::Emitted,
            first_bytes: FirstByteSet::EMPTY,
            token_class_func,
            subdivider: config.subdivider,
            trim_post_subdivide: config.trim_post_subdivide,
            trim_start: config.trim_start,
            trim_chars: config.trim_chars,
            quoted_value: config.quoted_value,
            escape_replacements: config.escape_replacements,
            casefold: config.casefold,
            kwarg_type: config.kwarg_type,
        }
    }

    pub fn scan_match<'a>(&'a self, input: &'a str) -> Option<(Vec<LexedElement<'a>>, usize)> {
        // let t = Instant::now();
        if input.is_empty() {
            panic!("Unexpected empty string!");
        }

        // Match based on the mode
        let matched = match &self.mode {
            LexerMode::String(template) => input
                .starts_with(template)
                .then(|| LexedElement::new(template, self)),
            LexerMode::Regex(regex) => regex
                .find(input)
                .map(|mat| LexedElement::new(mat.as_str(), self)),
            LexerMode::FancyRegex(regex) => regex
                .find(input)
                .ok()
                .flatten()
                .map(|mat| LexedElement::new(mat.as_str(), self)),
            LexerMode::Function(function) => (function)(input).map(|s| LexedElement::new(s, self)),
            LexerMode::Emitted => unreachable!("{self} is emitted, never matched"),
        };

        // Handle subdivision and trimming
        if let Some(matched) = matched {
            let len = matched.raw.len();
            let elements = self.subdivide(matched);
            Some((elements, len))
        } else {
            None
        }
    }

    fn search(&self, input: &str) -> Option<(usize, usize)> {
        match &self.mode {
            LexerMode::String(template) => input.find(template).map(|start| {
                let end = start + template.len();
                (start, end)
            }),
            LexerMode::Regex(regex) => regex.find(input).map(|mat| (mat.start(), mat.end())),
            LexerMode::FancyRegex(regex) => regex
                .find(input)
                .ok()
                .flatten()
                .map(|mat| (mat.start(), mat.end())),
            _ => todo!(),
        }
    }

    fn subdivide<'a>(&'a self, matched: LexedElement<'a>) -> Vec<LexedElement<'a>> {
        if let Some(subdivider) = &self.subdivider {
            let mut elements = Vec::new();
            let mut buffer = matched.raw;
            while !buffer.is_empty() {
                if let Some((start, end)) = subdivider.search(buffer) {
                    let trimmed_elems = self.trim_match(&buffer[..start]);
                    elements.extend(trimmed_elems);
                    elements.push(LexedElement {
                        raw: &buffer[start..end],
                        matcher: subdivider,
                    });
                    buffer = &buffer[end..];
                } else {
                    let trimmed_elems = self.trim_match(buffer);
                    elements.extend(trimmed_elems);
                    break;
                }
            }
            elements
        } else {
            vec![matched]
        }
    }

    fn trim_match<'a>(&'a self, raw: &'a str) -> Vec<LexedElement<'a>> {
        let mut elements = Vec::new();
        let mut buffer = raw;
        let mut content_buffer = 0..0;

        if let Some(trim_post_subdivide) = &self.trim_post_subdivide {
            while !buffer.is_empty() {
                if let Some((start, end)) = trim_post_subdivide.search(buffer) {
                    if start == 0 {
                        // Starting match
                        elements.push(LexedElement {
                            raw: &buffer[..end],
                            matcher: trim_post_subdivide,
                        });
                        buffer = &buffer[end..];
                        content_buffer = end..end;
                    } else if end == buffer.len() {
                        elements.push(LexedElement {
                            raw: &raw[content_buffer.start..content_buffer.end + start],
                            matcher: self,
                        });
                        elements.push(LexedElement {
                            raw: &buffer[start..end],
                            matcher: trim_post_subdivide,
                        });
                        return elements;
                    } else {
                        content_buffer.end += end;
                        buffer = &buffer[end..];
                    }
                } else {
                    break;
                }
            }
        }
        if !content_buffer.is_empty() || !buffer.is_empty() {
            elements.push(LexedElement::new(&raw[content_buffer.start..], self));
        }
        elements
    }

    pub fn construct_token(&self, raw: &str, pos_marker: PositionMarker) -> Token {
        let instance_types = match self.kwarg_type.clone() {
            Some(t) => vec![t],
            None => vec![self.name.clone()],
        };
        (self.token_class_func)(
            raw.to_string(),
            pos_marker,
            TokenConfig {
                class_types: HashSet::new(),
                instance_types,
                trim_start: self.trim_start.clone(),
                trim_chars: self.trim_chars.clone(),
                quoted_value: self.quoted_value.clone(),
                escape_replacements: self.escape_replacements.clone(),
                casefold: self.casefold,
            },
        )
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn first_byte_set_ascii_and_non_ascii() {
        const {
            assert!(FirstByteSet::ANY.contains_ascii(0));
            assert!(FirstByteSet::ANY.contains_ascii(63));
            assert!(FirstByteSet::ANY.contains_ascii(64));
            assert!(FirstByteSet::ANY.contains_ascii(127));
            assert!(FirstByteSet::ANY.non_ascii);

            assert!(!FirstByteSet::EMPTY.contains_ascii(b'a'));
            assert!(!FirstByteSet::EMPTY.non_ascii);
        }

        let lo = FirstByteSet::from_byte(b'\'');
        assert!(lo.contains_ascii(b'\''));
        assert!(!lo.contains_ascii(b'"'));
        assert!(!lo.non_ascii);

        let hi = FirstByteSet::from_byte(b'z');
        assert!(hi.contains_ascii(b'z'));
        assert!(!hi.contains_ascii(b'a'));
        assert!(!hi.non_ascii);

        let na = FirstByteSet::from_byte(0xC3);
        assert!(!na.contains_ascii(b'a'));
        assert!(na.non_ascii);
    }
}
