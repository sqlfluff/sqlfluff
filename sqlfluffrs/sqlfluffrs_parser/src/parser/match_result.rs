//! MatchResult type for the parser.
//!
//! This module implements a Python-parity MatchResult approach where match operations
//! return a description of what matched (slices, classes, inserts) rather than
//! eagerly building the AST. The AST is built later via `apply()`.
//!
//! This eliminates the need for global state tracking of collected whitespace positions,
//! and makes the parser more functional and composable.

use std::borrow::Cow;
use std::fmt::Display;
use std::ops::Range;
use std::sync::Arc;

use crate::parser::types::{MetaType, Node, RawSegmentKwargs};
use hashbrown::HashMap;
use sqlfluffrs_types::regex::RegexModeGroup;
use sqlfluffrs_types::token::CaseFold;
use sqlfluffrs_types::{PositionMarker, Token};

/// Optional grammar inserts to omit, keyed by parent class and token range.
pub type MetaSegmentExclusions = HashMap<(String, usize, usize), Vec<(usize, String)>>;

/// Meta-segment types that can be inserted (like Python's Indent/Dedent)
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum MetaSegment {
    Indent { is_implicit: bool },
    Dedent { is_implicit: bool },
}

#[derive(Debug, Clone)]
pub struct SegmentKwargs {
    pub instance_types: Option<Vec<String>>,
    /// Python class hierarchy for this node (equivalent to ``_class_types`` in Python).
    /// For Raw nodes: inherited from ``raw_class`` (e.g. ``SymbolSegment._class_types``).
    /// For Segment nodes: from codegen ``segment_class_types_sparse`` table.
    /// ``None`` means hierarchy unknown; ``is_type()`` falls back to exact match only.
    pub class_types: Option<Vec<String>>,
    pub trim_chars: Option<Vec<String>>,
    pub casefold: CaseFold,
    pub quoted_value: Option<(String, RegexModeGroup)>,
    pub escape_replacements: Option<Arc<Vec<(String, String)>>>,
    pub parse_error: Option<(String, usize)>,
}

impl Default for SegmentKwargs {
    fn default() -> Self {
        SegmentKwargs {
            instance_types: None,
            class_types: None,
            trim_chars: None,
            casefold: CaseFold::None,
            quoted_value: None,
            escape_replacements: None,
            parse_error: None,
        }
    }
}

#[derive(Debug, Clone, Default)]
pub struct MatchedClass {
    pub class_name: Cow<'static, str>,
    pub segment_type: Option<Cow<'static, str>>,
    /// Class-level type (Python `.type`) for a single-token raw match, where an
    /// instance override can make it differ from `segment_type`. `None` falls
    /// back to `segment_type`.
    pub class_type: Option<Cow<'static, str>>,
    pub segment_kwargs: SegmentKwargs,
}

impl MatchedClass {
    pub fn root() -> Self {
        MatchedClass {
            class_name: Cow::Borrowed("Root"),
            segment_type: Some(Cow::Borrowed("file")),
            class_type: None,
            segment_kwargs: SegmentKwargs {
                class_types: Some(vec!["base".to_string(), "file".to_string()]),
                ..Default::default()
            },
        }
    }

    pub fn unparsable(message: &str, error_pos: usize) -> Self {
        MatchedClass {
            class_name: Cow::Borrowed("UnparsableSegment"),
            segment_type: Some(Cow::Borrowed("unparsable")),
            class_type: None,
            segment_kwargs: SegmentKwargs {
                parse_error: Some((message.to_string(), error_pos)),
                class_types: Some(vec!["base".to_string(), "unparsable".to_string()]),
                ..Default::default()
            },
        }
    }

    pub(crate) fn is_unparsable(&self) -> bool {
        self.class_name == "UnparsableSegment"
    }
}

/// A match result describing what was matched and how to construct the AST.
///
/// This is the functional alternative to mutating global state during parsing.
/// Each match operation returns a MatchResult, which can be combined via
/// `append()` and wrapped via `wrap()`. The final AST is built by calling `apply()`.
#[derive(Debug, Clone)]
pub struct MatchResult {
    /// Range in the token array that this match spans [start, end)
    pub matched_slice: Range<usize>,

    /// The class/type of segment to create when applying
    pub matched_class: Option<MatchedClass>,

    /// Meta-segments to insert at specific positions (Indent/Dedent)
    /// Tuple is (position, meta_type, is_implicit)
    pub insert_segments: Vec<(usize, MetaSegment)>,

    /// Child matches (recursive structure using Rc for cheap sharing)
    pub child_matches: Vec<Arc<MatchResult>>,
}

impl Default for MatchResult {
    fn default() -> Self {
        MatchResult {
            matched_slice: 0..0,
            matched_class: None,
            insert_segments: vec![],
            child_matches: vec![],
        }
    }
}

impl Display for MatchResult {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        write!(
            f,
            "Match ({:?}): {:?}, inserts={:?}, children={}",
            self.matched_class.as_ref().map(|c| &c.class_name),
            self.matched_slice,
            self.insert_segments,
            self.child_matches
                .iter()
                .map(|c| format!("\n  {}", c))
                .collect::<Vec<_>>()
                .join("")
        )
    }
}

impl MatchResult {
    /// Find accepted parents without constructing an AST or recursing.
    pub fn matches_with_child_class(&self, name: &str) -> Vec<MatchResult> {
        let mut found = Vec::new();
        let mut pending = vec![self];
        while let Some(node) = pending.pop() {
            if node.child_matches.iter().any(|child| {
                child
                    .matched_class
                    .as_ref()
                    .is_some_and(|class| class.class_name == name)
            }) {
                found.push(node.clone());
            }
            pending.extend(node.child_matches.iter().rev().map(|child| child.as_ref()));
        }
        found
    }

    /// Filter grammar metadata while sharing unchanged children and preserving
    /// the original match for parser caches. Reconstruction is iterative.
    pub fn without_meta_inserts(&self, exclusions: &MetaSegmentExclusions) -> MatchResult {
        if exclusions.is_empty() {
            return self.clone();
        }
        let mut pending = vec![(Arc::new(self.clone()), false)];
        let mut rebuilt: Vec<Arc<MatchResult>> = Vec::new();
        while let Some((node, visited)) = pending.pop() {
            if !visited {
                pending.push((Arc::clone(&node), true));
                pending.extend(
                    node.child_matches
                        .iter()
                        .rev()
                        .map(|child| (Arc::clone(child), false)),
                );
                continue;
            }
            let children = rebuilt.split_off(rebuilt.len() - node.child_matches.len());
            let name = node
                .matched_class
                .as_ref()
                .map_or("", |class| class.class_name.as_ref());
            let key = (
                name.to_string(),
                node.matched_slice.start,
                node.matched_slice.end,
            );
            let filtered = exclusions.get(&key).map(|excluded| {
                let mut remaining = excluded.clone();
                let mut inserts = Vec::new();
                for &(index, meta) in &node.insert_segments {
                    let class = match meta {
                        MetaSegment::Indent { is_implicit: true } => "ImplicitIndent",
                        MetaSegment::Indent { is_implicit: false } => "Indent",
                        MetaSegment::Dedent { .. } => "Dedent",
                    };
                    if let Some(position) = remaining
                        .iter()
                        .position(|item| item.0 == index && item.1 == class)
                    {
                        remaining.swap_remove(position);
                    } else {
                        inserts.push((index, meta));
                    }
                }
                inserts
            });
            let changed = filtered
                .as_ref()
                .is_some_and(|inserts| inserts != &node.insert_segments)
                || children
                    .iter()
                    .zip(&node.child_matches)
                    .any(|(a, b)| !Arc::ptr_eq(a, b));
            if changed {
                let mut updated = (*node).clone();
                updated.child_matches = children;
                if let Some(inserts) = filtered {
                    updated.insert_segments = inserts;
                }
                rebuilt.push(Arc::new(updated));
            } else {
                rebuilt.push(node);
            }
        }
        rebuilt
            .pop()
            .map_or_else(|| self.clone(), |node| (*node).clone())
    }

    /// Create an empty match at a position
    pub fn empty_at(idx: usize) -> Self {
        MatchResult {
            matched_slice: idx..idx,
            ..Default::default()
        }
    }

    /// Create a MatchResult for a Ref with child matches (lazy evaluation)
    pub fn ref_match(
        _name: &'static str,
        matched_class: Option<MatchedClass>,
        start_idx: usize,
        end_idx: usize,
        children: Vec<Arc<MatchResult>>,
    ) -> Self {
        // Only set matched_class if segment_type is explicitly provided from tables
        // Refs without segment_type are grammar-only (not Python segment classes)
        // and should not create a matched_class wrapper

        // PYTHON PARITY: If we have a segment class AND a single grammar wrapper child
        // (matched_class=None with insert_segments), lift insert_segments to the parent
        // and unwrap the child's children. This matches Python's behavior where metas
        // are attached to the segment class, not intermediate grammar wrappers.
        // BUT: Only do this if the child doesn't contain an UnparsableSegment, because
        // unwrapping in that case can cause issues with segment boundaries.
        if matched_class.is_some() && children.len() == 1 {
            let child = &children[0];
            // Don't unwrap if the child contains an unparsable - keep structure intact
            if child.matched_class.is_none()
                && !child.insert_segments.is_empty()
                && !child.contains_unparsable()
            {
                // Try to move data out of the Arc instead of cloning
                let mut children = children;
                let child_arc = children.pop().unwrap();
                match Arc::try_unwrap(child_arc) {
                    Ok(owned) => {
                        return MatchResult {
                            matched_slice: start_idx..end_idx,
                            matched_class,
                            child_matches: owned.child_matches,
                            insert_segments: owned.insert_segments,
                        };
                    }
                    Err(shared) => {
                        return MatchResult {
                            matched_slice: start_idx..end_idx,
                            matched_class,
                            child_matches: shared.child_matches.clone(),
                            insert_segments: shared.insert_segments.clone(),
                        };
                    }
                }
            }
        }

        MatchResult {
            matched_slice: start_idx..end_idx,
            matched_class,
            child_matches: children,
            ..Default::default()
        }
    }

    /// Create a MatchResult for Bracketed with child matches (lazy evaluation)
    /// When bracket_persists is true, wraps in BracketedSegment.
    /// When bracket_persists is false, returns children without wrapper (like Python).
    pub fn bracketed(
        start_idx: usize,
        end_idx: usize,
        children: Vec<Arc<MatchResult>>,
        bracket_persists: bool,
    ) -> Self {
        // Python parity: Insert Indent after opening bracket and Dedent before closing bracket
        // Python code:
        //   insert_segments=(
        //       (start_match.matched_slice.stop, Indent),
        //       (end_match.matched_slice.start, Dedent),
        //   )
        let mut insert_segments = Vec::new();
        if let Some(first_child) = children.first() {
            // Indent after opening bracket
            let indent_pos = first_child.matched_slice.end;
            insert_segments.push((indent_pos, MetaSegment::Indent { is_implicit: false }));
        }
        if let Some(last_child) = children.last() {
            // Dedent before closing bracket
            let dedent_pos = last_child.matched_slice.start;
            insert_segments.push((dedent_pos, MetaSegment::Dedent { is_implicit: false }));
        }

        // Python parity: When bracket_persists is false (e.g., square/curly brackets),
        // don't wrap in BracketedSegment - just return the match with children inline.
        // When bracket_persists is true (parentheses), wrap in BracketedSegment.
        let matched_class = if bracket_persists {
            Some(MatchedClass {
                class_name: Cow::Borrowed("BracketedSegment"),
                segment_type: Some(Cow::Borrowed("bracketed")),
                class_type: None,
                segment_kwargs: SegmentKwargs {
                    class_types: Some(vec!["base".to_string(), "bracketed".to_string()]),
                    ..Default::default()
                },
            })
        } else {
            None
        };

        MatchResult {
            matched_slice: start_idx..end_idx,
            matched_class,
            child_matches: children,
            insert_segments,
        }
    }

    /// Create a MatchResult representing a parse error.
    /// Used when parsing fails and we need to report the error location.
    pub fn with_error(start_idx: usize, end_idx: usize, message: String, error_pos: usize) -> Self {
        let matched_class = Some(MatchedClass::unparsable(&message, error_pos));
        MatchResult {
            matched_slice: start_idx..end_idx,
            matched_class,
            ..Default::default()
        }
    }

    /// Check if this match is empty (no tokens matched and no inserts)
    pub fn is_empty(&self) -> bool {
        self.matched_slice.is_empty()
            && self.insert_segments.is_empty()
            && self.child_matches.is_empty()
    }

    /// Length of the match in tokens
    pub fn len(&self) -> usize {
        self.matched_slice.len()
    }

    /// Start position of the match
    pub fn start(&self) -> usize {
        self.matched_slice.start
    }

    /// End position of the match
    pub fn end(&self) -> usize {
        self.matched_slice.end
    }

    /// Compare two matches - longer is better, ties broken by "cleaner" match
    pub fn is_better_than(&self, other: &MatchResult) -> bool {
        if self.len() != other.len() {
            return self.len() > other.len();
        }
        // For equal length, prefer matches without Unparsable
        let self_clean = !self.contains_unparsable();
        let other_clean = !other.contains_unparsable();
        self_clean && !other_clean
    }

    /// Check if this match or any children contain Unparsable
    pub fn contains_unparsable(&self) -> bool {
        if let Some(ref class) = self.matched_class {
            if class.is_unparsable() {
                return true;
            }
        }
        self.child_matches.iter().any(|c| c.contains_unparsable())
    }

    /// Count the number of materialized nodes implied by this match tree.
    pub fn node_count(&self) -> usize {
        let class_count = usize::from(self.matched_class.is_some());
        let insert_count = self.insert_segments.len();
        class_count
            + insert_count
            + self
                .child_matches
                .iter()
                .map(|child| child.node_count())
                .sum::<usize>()
    }

    /// Combine another sequential match onto this one.
    ///
    /// If either match is empty, returns the other.
    /// The two matches must be sequential (self.end <= other.start).
    /// Gaps between matches are allowed and preserved.
    pub fn append(self: Arc<Self>, other: Arc<MatchResult>) -> Arc<MatchResult> {
        // If current is empty, return other
        if self.is_empty() {
            return other;
        }
        // If other is empty, return self
        if other.is_empty() {
            return self;
        }

        // They should be sequential (gap allowed)
        debug_assert!(
            self.matched_slice.end <= other.matched_slice.start,
            "Matches must be sequential: self ends at {}, other starts at {}",
            self.matched_slice.end,
            other.matched_slice.start
        );

        let new_slice = self.matched_slice.start..other.matched_slice.end;
        let mut insert_segments = vec![];
        let mut child_matches = vec![];

        // Process both matches — use try_unwrap to move data when refcount==1
        // instead of cloning. This is critical for the delimited handler's repeated
        // append pattern: avoids O(n²) child copies over N elements.
        for m in [self, other] {
            if m.matched_class.is_some() {
                // Has a class, add as child match
                child_matches.push(m);
            } else {
                // No class, flatten into parent
                match Arc::try_unwrap(m) {
                    Ok(owned) => {
                        // Refcount was 1 — move data out, no cloning
                        insert_segments.extend(owned.insert_segments);
                        child_matches.extend(owned.child_matches);
                    }
                    Err(shared) => {
                        // Shared — must clone
                        insert_segments.extend(shared.insert_segments.iter().cloned());
                        child_matches.extend(shared.child_matches.iter().cloned());
                    }
                }
            }
        }

        Arc::new(MatchResult {
            matched_slice: new_slice,
            matched_class: None,
            insert_segments,
            child_matches,
        })
    }

    /// In-place append: swaps out the current Arc, giving `append()` sole ownership
    /// so that `Arc::try_unwrap` succeeds and data is moved instead of cloned.
    /// This avoids the O(n²) repeated-clone problem in the old `x = x.clone().append(y)` pattern.
    #[inline]
    pub fn append_into(target: &mut Arc<MatchResult>, other: Arc<MatchResult>) {
        // Swap a temporary empty Arc into the field, giving us sole ownership of the old value.
        let old = std::mem::replace(target, Arc::new(MatchResult::empty_at(0)));
        *target = old.append(other);
    }

    /// Wrap this result with an outer segment class.
    ///
    /// If the match is empty, returns it unchanged (can't wrap empty).
    pub fn wrap(
        self,
        outer_class: MatchedClass,
        insert_segments: Vec<(usize, MetaSegment)>,
    ) -> MatchResult {
        if self.is_empty() {
            if insert_segments.is_empty() {
                return self;
            }
            panic!("Cannot wrap inserts onto an empty MatchResult.");
        }

        if self.matched_class.is_some() {
            // Already has a class — wrap self as a child.
            // Extract matched_slice before moving self into Arc.
            let matched_slice = self.matched_slice.clone();
            MatchResult {
                matched_slice,
                matched_class: Some(outer_class),
                insert_segments,
                child_matches: vec![Arc::new(self)],
            }
        } else {
            // No current class, flatten children into new wrapper.
            // Move fields out of self instead of cloning.
            let mut new_insert_segments = self.insert_segments;
            new_insert_segments.extend(insert_segments);
            MatchResult {
                matched_slice: self.matched_slice,
                matched_class: Some(outer_class),
                insert_segments: new_insert_segments,
                child_matches: self.child_matches,
            }
        }
    }

    /// Apply this match to tokens to create actual AST nodes.
    ///
    /// This is where materialization happens - converting the match description
    /// into the actual nested Node structure.
    pub fn apply(self, tokens: &[Token]) -> Vec<Node> {
        // DEBUG: Log apply() entry for all named segments
        #[cfg(feature = "verbose-debug")]
        if let Some(ref class) = self.matched_class {
            vdebug!(
                "[APPLY-ENTRY] {:?}: matched_slice={:?}, child_matches={}, insert_segments={}",
                class.class_name,
                self.matched_slice,
                self.child_matches.len(),
                self.insert_segments.len(),
            );
        }

        let mut result = vec![];

        // If empty, return Empty node
        if self.matched_slice.is_empty() {
            if let Some(matched_class) = self.matched_class {
                panic!("Tried to apply zero-length MatchResult with matched_class. This MatchResult is invalid. {:?} @{:?}", matched_class, self.matched_slice);
            }
            if !self.child_matches.is_empty() {
                panic!("Tried to apply zero-length MatchResult with child_matches. This MatchResult is invalid. Result: @{:?}", self);
            }
            // Only meta/transparent inserts - create them as children
            for (idx, meta_type) in &self.insert_segments {
                let pos_marker = get_point_pos_at_token_idx(tokens, *idx);
                result.push(meta_to_node(meta_type, pos_marker));
            }
            return result;
        }

        // Build a map of positions to things to insert/apply
        let mut trigger_map: HashMap<usize, Vec<TriggerItem>> = HashMap::new();

        // Add meta segments
        for (idx, meta_type) in &self.insert_segments {
            trigger_map
                .entry(*idx)
                .or_default()
                .push(TriggerItem::Meta(*meta_type));
        }

        // Add child matches — store Arc directly, avoid deep clone
        for child_rc in &self.child_matches {
            trigger_map
                .entry(child_rc.matched_slice.start)
                .or_default()
                .push(TriggerItem::ChildMatch(Arc::clone(child_rc)));
        }

        // Walk through the slice, processing triggers at each position
        let mut result_nodes: Vec<Node> = vec![];
        let mut current_idx = self.matched_slice.start;

        // Get sorted trigger positions
        let mut positions: Vec<usize> = trigger_map.keys().copied().collect();
        positions.sort();

        for pos in positions {
            // PYTHON PARITY: Fill gap with all tokens between child matches.
            // Meta tokens become Node::Meta, non-meta become Node::Raw.
            // This matches Python's `result_segments += segments[max_idx:idx]`
            // which includes ALL segments (including meta) in gap-fill.
            if pos > current_idx {
                for idx in current_idx..pos {
                    if idx < tokens.len() {
                        result_nodes.push(token_to_node(&tokens[idx]));
                    }
                }
                current_idx = pos;
            } else if pos < current_idx {
                panic!(
                    "Trigger position {} is before current_idx {}",
                    pos, current_idx
                );
            }

            // Process triggers at this position — remove from map to take ownership
            if let Some(triggers) = trigger_map.remove(&pos) {
                for trigger in triggers {
                    match trigger {
                        TriggerItem::Meta(meta_type) => {
                            let pos_marker = get_point_pos_at_token_idx(tokens, pos);
                            result_nodes.push(meta_to_node(&meta_type, pos_marker));
                        }
                        TriggerItem::ChildMatch(child_arc) => {
                            let end = child_arc.matched_slice.end;
                            // try_unwrap avoids a deep clone when refcount==1
                            let child_owned =
                                Arc::try_unwrap(child_arc).unwrap_or_else(|arc| (*arc).clone());
                            let child_node = child_owned.apply(tokens);
                            // Only add non-empty nodes
                            result_nodes.extend(child_node);
                            current_idx = end;
                        }
                    }
                }
            }
        }

        // PYTHON PARITY: If we finish processing triggers and there are still tokens
        // left in the matched_slice, add them too (captures trailing whitespace/comments).
        // Include ALL tokens (meta and non-meta) to match Python's gap-fill behavior.
        if current_idx < self.matched_slice.end {
            for idx in current_idx..self.matched_slice.end {
                if idx < tokens.len() {
                    result_nodes.push(token_to_node(&tokens[idx]));
                }
            }
        }

        // self is owned — consume matched_class directly without clone
        if let Some(match_class) = self.matched_class {
            vdebug!(
                "[APPLY-DEBUG] {:?} wrapping {} nodes",
                match_class.class_name,
                result_nodes.len()
            );

            // PYTHON PARITY: Base parser matches (String/Typed/MultiString)
            // produce a RawSegment with parser-provided instance_types.
            // In Rust, those arrive as a single-token match with no child
            // matches/inserts. Retag the raw node directly rather than wrapping
            // it in a synthetic Segment node.
            //
            // This path fires for ALL single-token base parser matches (no
            // hardcoded allowlist) so that every parser-assigned type gets
            // correct class_types from the codegen-provided raw_class hierarchy.
            if self.child_matches.is_empty()
                && self.insert_segments.is_empty()
                && self.matched_slice.end == self.matched_slice.start + 1
                && result_nodes.len() == 1
                && !match_class.is_unparsable()
                && match_class.segment_type.is_some()
            {
                if let Some(Node::Raw {
                    raw, pos_marker, ..
                }) = result_nodes.pop()
                {
                    let mut instance_types = match_class
                        .segment_kwargs
                        .instance_types
                        .unwrap_or_default();
                    if instance_types.is_empty() {
                        if let Some(seg_type) = &match_class.segment_type {
                            instance_types.push(seg_type.to_string());
                        }
                    }

                    let effective_segment_type: Cow<'static, str> = match_class
                        .segment_type
                        .clone()
                        .or_else(|| instance_types.first().map(|s| Cow::Owned(s.clone())))
                        .unwrap_or(Cow::Borrowed("raw"));

                    let class_type = match_class
                        .class_type
                        .unwrap_or_else(|| effective_segment_type.clone());
                    let raw_class_ct = match_class.segment_kwargs.class_types.unwrap_or_default();

                    return vec![Node::new_raw_with_class_types(
                        match_class.class_name,
                        effective_segment_type,
                        class_type,
                        raw,
                        pos_marker,
                        instance_types,
                        &raw_class_ct,
                        RawSegmentKwargs {
                            trim_chars: match_class.segment_kwargs.trim_chars.map(Arc::new),
                            // PYTHON PARITY: parser matches don't inherit trim_start.
                            trim_start: None,
                            quoted_value: quoted_value_str(match_class.segment_kwargs.quoted_value),
                            escape_replacements: match_class.segment_kwargs.escape_replacements,
                            casefold: match_class.segment_kwargs.casefold,
                        },
                    )];
                }
            }

            // PYTHON PARITY: `RawSegment.from_result_segments`. A raw class with
            // its own grammar (sparksql `DIV` binary_operator) is its one raw
            // child retyped, not a container wrapping a keyword.
            if !match_class.is_unparsable()
                && matches!(result_nodes.as_slice(), [Node::Raw { .. }])
                && match_class
                    .segment_kwargs
                    .class_types
                    .as_ref()
                    .is_some_and(|ct| ct.iter().any(|t| t == "raw"))
            {
                if let Some(Node::Raw {
                    raw,
                    pos_marker,
                    segment_kwargs,
                    ..
                }) = result_nodes.pop()
                {
                    let segment_type = match_class.segment_type.unwrap_or(Cow::Borrowed("raw"));
                    return vec![Node::new_raw_with_class_types(
                        match_class.class_name,
                        segment_type.clone(),
                        match_class.class_type.unwrap_or(segment_type),
                        raw,
                        pos_marker,
                        match_class
                            .segment_kwargs
                            .instance_types
                            .unwrap_or_default(),
                        &match_class.segment_kwargs.class_types.unwrap_or_default(),
                        // Python carries only quoted_value, escape_replacements
                        // and casefold over from the child.
                        RawSegmentKwargs {
                            trim_chars: None,
                            trim_start: None,
                            ..segment_kwargs
                        },
                    )];
                }
            }

            // Position marker spans ALL children (mirrors Python's
            // `PositionMarker.from_child_markers`): min source/templated start
            // to max stop. Using only the first child would make a container's
            // position cover just its first token.
            let child_markers: Vec<Option<PositionMarker>> =
                result_nodes.iter().map(node_pos_marker).collect();
            let pos_marker = if child_markers.iter().any(|m| m.is_some()) {
                Some(PositionMarker::from_child_markers(&child_markers))
            } else {
                None
            };

            // Create Segment node — move class_name/segment_type without clone
            vec![Node::Segment {
                segment_class: match_class.class_name,
                segment_type: match_class.segment_type,
                pos_marker,
                class_types: match_class.segment_kwargs.class_types.unwrap_or_default(),
                children: result_nodes,
            }]
        } else {
            // No wrapping class - return children as-is
            result_nodes
        }
    }

    /// Build a root `Node::Segment` (FileSegment) from this match result,
    /// optionally prepending `leading` and appending `trailing` non-code
    /// tokens as direct children of the root.
    ///
    /// This is the single entry-point for constructing the Rust AST node
    /// that is attached to the Python segment tree for Rust-side linting.
    ///
    /// * `tokens` — the code-only token slice that match indices refer to.
    /// * `leading` — non-code tokens before the first code token (e.g.
    ///   leading whitespace/newlines).  Pass `&[]` when there are none.
    /// * `trailing` — non-code tokens after the last code token (e.g.
    ///   trailing newline + end_of_file).  Pass `&[]` when there are none.
    pub fn apply_as_root(self, tokens: &[Token], leading: &[Token], trailing: &[Token]) -> Node {
        let file_mr = MatchResult {
            matched_slice: 0..tokens.len(),
            matched_class: Some(MatchedClass::root()),
            insert_segments: vec![],
            child_matches: vec![Arc::new(self)],
        };
        let root_nodes = file_mr.apply(tokens);
        if root_nodes.len() > 1 {
            panic!(
                "Root apply did not produce a single node, got {} nodes",
                root_nodes.len()
            );
        }
        let mut root = root_nodes.into_iter().next().unwrap_or_default();

        // Prepend leading and append trailing token-derived children.
        if let Node::Segment {
            children,
            pos_marker,
            ..
        } = &mut root
        {
            if !trailing.is_empty() {
                children.extend(trailing.iter().map(token_to_node));
            }
            if !leading.is_empty() {
                let leading_nodes: Vec<Node> = leading.iter().map(token_to_node).collect();
                let mut new_children = leading_nodes;
                new_children.append(children);
                *children = new_children;
            }
            // The original match didn't cover the prepended leading / appended
            // trailing tokens, so recompute the root to span all children
            // (mirroring Python's FileSegment, whose position covers the whole
            // file).
            if !leading.is_empty() || !trailing.is_empty() {
                let child_markers: Vec<Option<PositionMarker>> =
                    children.iter().map(node_pos_marker).collect();
                if child_markers.iter().any(|m| m.is_some()) {
                    *pos_marker = Some(PositionMarker::from_child_markers(&child_markers));
                }
            }
        }

        root
    }

    pub fn stringify(&self, indent: usize) -> String {
        let indent_str = "  ".repeat(indent);
        let mut s = format!(
            "Match ({:?}): {:?}\n  {}-{:?}\n",
            self.matched_class.as_ref().map(|c| &c.class_name),
            self.matched_slice,
            indent_str,
            self.matched_class.as_ref().map(|c| &c.segment_kwargs)
        );
        for (idx, meta) in &self.insert_segments {
            s.push_str(&format!("  {}+{}: {:?}\n", indent_str, idx, meta));
        }
        for child in &self.child_matches {
            s.push_str(&format!("  {}+{}", indent_str, child.stringify(indent + 1)));
        }
        s
    }
}

/// Build a `SegmentKwargs` from a lexer `Token` and an instance token type.
/// This centralizes token-to-segment kwargs mapping used by table-driven parsers.
pub fn segment_kwargs_from_token(
    tok: &Token,
    token_type: &str,
    instance_types: Option<Vec<String>>,
    casefold: Option<CaseFold>,
) -> SegmentKwargs {
    SegmentKwargs {
        instance_types: instance_types.or_else(|| Some(vec![token_type.to_string()])),
        casefold: casefold.unwrap_or_else(|| tok.casefold()),
        // PYTHON PARITY: RawSegment.from_result_segments inherits only
        // quoted_value / escape_replacements / casefold from the source
        // token (_get_raw_segment_kwargs) - NOT trim_chars. A parser match
        // creates a fresh segment, so lexer-level trim_chars must not leak
        // into it; grammar-configured trim_chars are applied by the parser
        // handlers on top of these kwargs where present.
        trim_chars: None,
        escape_replacements: tok.escape_replacements_arc(),
        quoted_value: tok.quoted_value().cloned(),
        ..Default::default()
    }
}

/// Internal enum for tracking what to process at each position
#[derive(Debug)]
enum TriggerItem {
    Meta(MetaSegment),
    ChildMatch(Arc<MatchResult>),
}

/// Get a point position marker at a given token index.
/// Mirrors Python's `_get_point_pos_at_idx`:
/// - If `idx < tokens.len()`: use the start point of `tokens[idx]`
/// - Otherwise: use the end point of `tokens[idx - 1]`
fn get_point_pos_at_token_idx(tokens: &[Token], idx: usize) -> Option<PositionMarker> {
    if idx < tokens.len() {
        tokens[idx]
            .pos_marker
            .as_ref()
            .map(|pm| pm.start_point_marker())
    } else if idx > 0 {
        tokens[idx - 1]
            .pos_marker
            .as_ref()
            .map(|pm| pm.end_point_marker())
    } else {
        None
    }
}

/// Get a node's position marker (if any), regardless of variant.
fn node_pos_marker(node: &Node) -> Option<PositionMarker> {
    match node {
        Node::Raw { pos_marker, .. }
        | Node::Segment { pos_marker, .. }
        | Node::Meta { pos_marker, .. }
        | Node::Unparsable { pos_marker, .. } => pos_marker.clone(),
        Node::Empty => None,
    }
}

/// Convert a single Token into a Node suitable for use as a trailing child.
///
/// Meta tokens (is_meta=true) become `Node::Meta` using the token_type to
/// determine the variant.  All other tokens become `Node::Raw`.
fn token_to_node(tok: &Token) -> Node {
    if tok.is_meta {
        let meta_type = match tok.token_type.as_ref() {
            "end_of_file" => MetaType::EndOfFile,
            "indent" => MetaType::Indent { is_implicit: false },
            "dedent" => MetaType::Dedent { is_implicit: false },
            "template_loop" => MetaType::TemplateLoop,
            _ => MetaType::Template {
                source_str: tok
                    .source_str
                    .clone()
                    .unwrap_or_else(|| tok.raw().to_owned()),
                block_type: tok.block_type().expect("block_type for template"),
            },
        };
        Node::Meta {
            meta_type,
            pos_marker: tok.pos_marker.clone(),
            block_uuid: tok.block_uuid.map(|u| u.as_u128()),
        }
    } else {
        // Populate class_types from the Token's own class_types (from lexer)
        // + instance_types.  This mirrors Python's RawSegment.class_types
        // property which is frozenset(instance_types) | super().class_types.
        let raw_class_ct: Vec<String> = tok.class_types.iter().cloned().collect();
        // PYTHON PARITY: RawSegment.get_type() returns instance_types[0] if
        // instance_types is set, otherwise falls back to the class `type` attr.
        // In Rust, tok.token_type holds the class-level type (e.g. "raw") while
        // tok.instance_types holds the per-instance override (e.g. ["double_quote"]).
        // Use instance_types[0] as the segment_type to match Python's behavior.
        let segment_type: Cow<'static, str> = tok
            .instance_types
            .first()
            .map(|s| Cow::Owned(s.clone()))
            .unwrap_or_else(|| tok.token_type.clone());
        // A gap-filled raw is the lexer segment itself, so it keeps the
        // lexer's class type (`tok.token_type`) and all of its kwargs.
        Node::new_raw_with_class_types(
            tok.class_name.clone(),
            segment_type,
            tok.token_type.clone(),
            tok.raw().to_owned(),
            tok.pos_marker.clone(),
            tok.instance_types.clone(),
            &raw_class_ct,
            RawSegmentKwargs {
                trim_chars: tok.trim_chars.clone().map(Arc::new),
                trim_start: tok.trim_start.clone().map(Arc::new),
                quoted_value: quoted_value_str(tok.quoted_value().cloned()),
                escape_replacements: tok.escape_replacements_arc(),
                casefold: tok.casefold(),
            },
        )
    }
}

/// Convert a meta segment type to a Node with an optional position marker.
fn meta_to_node(meta_type: &MetaSegment, pos_marker: Option<PositionMarker>) -> Node {
    match meta_type {
        MetaSegment::Indent { is_implicit } => Node::Meta {
            meta_type: MetaType::Indent {
                is_implicit: *is_implicit,
            },
            pos_marker,
            block_uuid: None,
        },
        MetaSegment::Dedent { is_implicit } => Node::Meta {
            meta_type: MetaType::Dedent {
                is_implicit: *is_implicit,
            },
            pos_marker,
            block_uuid: None,
        },
    }
}

/// `RawSegmentKwargs` stores the regex group as a string.
pub(crate) fn quoted_value_str(qv: Option<(String, RegexModeGroup)>) -> Option<(String, String)> {
    qv.map(|(pattern, group)| {
        let group = match group {
            RegexModeGroup::Index(idx) => idx.to_string(),
            RegexModeGroup::Name(name) => name,
        };
        (pattern, group)
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_optional_meta_filter_preserves_original_and_implicit_indent() {
        let child = Arc::new(MatchResult {
            matched_slice: 0..1,
            matched_class: Some(MatchedClass {
                class_name: "ChildSegment".into(),
                ..Default::default()
            }),
            ..Default::default()
        });
        let original = MatchResult {
            matched_slice: 0..2,
            matched_class: Some(MatchedClass {
                class_name: "ParentSegment".into(),
                ..Default::default()
            }),
            child_matches: vec![Arc::clone(&child)],
            insert_segments: vec![
                (0, MetaSegment::Indent { is_implicit: true }),
                (0, MetaSegment::Indent { is_implicit: false }),
                (0, MetaSegment::Indent { is_implicit: false }),
                (2, MetaSegment::Dedent { is_implicit: false }),
            ],
        };
        assert_eq!(original.matches_with_child_class("ChildSegment").len(), 1);
        assert!(original.matches_with_child_class("Other").is_empty());
        let mut exclusions = MetaSegmentExclusions::new();
        exclusions.insert(
            ("ParentSegment".to_string(), 0, 2),
            vec![(0, "Indent".to_string()), (2, "Dedent".to_string())],
        );
        let filtered = original.without_meta_inserts(&exclusions);
        assert_eq!(original.insert_segments.len(), 4);
        assert_eq!(filtered.insert_segments.len(), 2);
        assert_eq!(
            filtered.insert_segments[0].1,
            MetaSegment::Indent { is_implicit: true }
        );
        assert!(Arc::ptr_eq(&filtered.child_matches[0], &child));
        assert_eq!(filtered.matched_slice, original.matched_slice);
    }

    #[test]
    fn test_optional_meta_filter_handles_deep_matches_iteratively() {
        let mut original = MatchResult {
            matched_slice: 0..1,
            matched_class: Some(MatchedClass {
                class_name: "ChildSegment".into(),
                ..Default::default()
            }),
            insert_segments: vec![(0, MetaSegment::Indent { is_implicit: false })],
            ..Default::default()
        };
        for _ in 0..1024 {
            original = MatchResult {
                matched_slice: 0..1,
                child_matches: vec![Arc::new(original)],
                ..Default::default()
            };
        }
        let mut exclusions = MetaSegmentExclusions::new();
        exclusions.insert(
            ("ChildSegment".to_string(), 0, 1),
            vec![(0, "Indent".to_string())],
        );
        let filtered = original.without_meta_inserts(&exclusions);
        let mut leaf = &filtered;
        for _ in 0..1024 {
            leaf = &leaf.child_matches[0];
        }
        assert!(leaf.insert_segments.is_empty());
    }

    #[test]
    fn test_empty_at() {
        let m = MatchResult::empty_at(5);
        assert!(m.is_empty());
        assert_eq!(m.len(), 0);
        assert_eq!(m.start(), 5);
        assert_eq!(m.end(), 5);
    }

    #[test]
    fn test_is_better_than() {
        let m1 = MatchResult {
            matched_slice: 0..3,
            ..Default::default()
        };
        let m2 = MatchResult {
            matched_slice: 0..2,
            ..Default::default()
        };

        assert!(m1.is_better_than(&m2));
        assert!(!m2.is_better_than(&m1));
    }

    fn lex(dialect: &str, sql: &str) -> (sqlfluffrs_dialects::Dialect, Vec<Token>) {
        use std::str::FromStr;
        let dialect = sqlfluffrs_dialects::Dialect::from_str(dialect).unwrap();
        let lexer = sqlfluffrs_lexer::Lexer::new(None, dialect.get_lexers().to_vec());
        let (tokens, errors) = lexer.lex(sqlfluffrs_lexer::LexInput::String(sql.into()), true);
        assert!(errors.is_empty(), "{errors:?}");
        (dialect, tokens)
    }

    fn parse(dialect: &str, sql: &str) -> Node {
        let (dialect, tokens) = lex(dialect, sql);
        crate::parser::Parser::new(&tokens, dialect, HashMap::new())
            .call_rule_as_root()
            .unwrap()
            .apply_as_root(&tokens, &[], &[])
    }

    fn find_raw<'a>(node: &'a Node, text: &str) -> &'a Node {
        fn walk<'a>(node: &'a Node, text: &str) -> Option<&'a Node> {
            match node {
                Node::Raw { raw, .. } if raw == text => Some(node),
                Node::Segment { children, .. } | Node::Unparsable { children, .. } => {
                    children.iter().find_map(|c| walk(c, text))
                }
                _ => None,
            }
        }
        walk(node, text).unwrap_or_else(|| panic!("no raw {text:?}"))
    }

    #[test]
    fn token_to_node_keeps_lexer_metadata() {
        let tree = parse("ansi", "SELECT 1 -- note\n");
        let Node::Raw {
            segment_type,
            class_type,
            segment_kwargs,
            ..
        } = find_raw(&tree, "-- note")
        else {
            unreachable!()
        };
        assert_eq!(segment_type, "inline_comment");
        assert_eq!(class_type, "comment");
        assert_eq!(
            segment_kwargs.trim_start.as_deref(),
            Some(&vec!["--".to_string(), "#".to_string()])
        );
    }

    #[test]
    fn token_to_node_keeps_meta_block_uuid() {
        let (_, tokens) = lex("ansi", "SELECT 1");
        let uuid = uuid::Uuid::new_v4();
        let indent = Token::indent_token(
            tokens[0].pos_marker.clone().unwrap(),
            true,
            Some(uuid),
            Default::default(),
        );
        let Node::Meta { block_uuid, .. } = token_to_node(&indent) else {
            unreachable!()
        };
        assert_eq!(block_uuid, Some(uuid.as_u128()));
    }

    #[test]
    fn token_to_node_keeps_placeholder_source_str() {
        let (_, tokens) = lex("ansi", "SELECT 1");
        let tag = Token::template_placeholder_token(
            tokens[0].pos_marker.clone().unwrap(),
            "{% if x %}".to_string(),
            "block_start".to_string(),
            None,
            Default::default(),
        );
        let Node::Meta {
            meta_type: MetaType::Template { source_str, .. },
            ..
        } = token_to_node(&tag)
        else {
            unreachable!()
        };
        assert_eq!(source_str, "{% if x %}");
    }

    #[test]
    fn parser_match_carries_class_type_and_casefold() {
        let tree = parse("ansi", "SELECT 1, a");
        let Node::Raw {
            segment_type,
            class_type,
            ..
        } = find_raw(&tree, "1")
        else {
            unreachable!()
        };
        assert_eq!(
            (segment_type.as_ref(), class_type.as_ref()),
            ("numeric_literal", "literal")
        );

        let Node::Raw { segment_kwargs, .. } = find_raw(&tree, "a") else {
            unreachable!()
        };
        assert_eq!(segment_kwargs.casefold, CaseFold::Upper);
        assert_eq!(segment_kwargs.trim_start, None);
    }

    #[test]
    fn anything_brackets_are_symbols() {
        let tree = parse(
            "bigquery",
            "CREATE FUNCTION f() RETURNS INT64 LANGUAGE js OPTIONS (library=[\"a.js\"]) AS 'return 1;'",
        );
        for text in ["[", "]"] {
            let Node::Raw {
                class_type,
                class_types,
                ..
            } = find_raw(&tree, text)
            else {
                unreachable!()
            };
            assert_eq!(class_type, "symbol");
            assert!(class_types.iter().any(|t| t == "symbol"), "{class_types:?}");
        }
    }

    #[test]
    fn raw_class_grammar_folds_to_one_raw() {
        // DivBinaryOperatorSegment's grammar is Ref.keyword("DIV").
        let tree = parse("sparksql", "SELECT 1 DIV 2");
        let Node::Raw {
            segment_class,
            segment_type,
            class_type,
            class_types,
            ..
        } = find_raw(&tree, "DIV")
        else {
            unreachable!()
        };
        assert_eq!(segment_class, "DivBinaryOperatorSegment");
        assert_eq!(
            (segment_type.as_ref(), class_type.as_ref()),
            ("binary_operator", "binary_operator")
        );
        assert!(
            !class_types.iter().any(|t| t == "keyword"),
            "{class_types:?}"
        );
    }
}
