use sqlfluffrs_types::{GrammarId, GrammarVariant, ParseMode};
use std::sync::Arc;

use crate::parser::{FrameContext, FrameState, MatchResult};

/// Result of frame processing - either finished or needs to push frame back
// `Push(TableParseFrame)` is constructed and matched on every main-loop step of
// the iterative parser; boxing it to shrink the enum would trade that for a heap
// allocation per push on this hot path, which isn't worth it just to silence the
// size lint.
#[allow(clippy::large_enum_variant)]
pub enum TableFrameResult {
    /// Frame processing is complete, don't push back
    Done,
    /// Frame needs to be pushed back with updated state
    Push(TableParseFrame),
}

/// Stack structure for managing ParseFrames and related state
pub struct TableParseFrameStack {
    stack: Vec<TableParseFrame>,
    /// Single pending result slot: `(frame_id, result, end_pos)`.
    ///
    /// At most one child result is in-flight at any time because the stack
    /// processes frames sequentially and each parent consumes its child's result
    /// before any new result is written. Replacing the HashMap with an Option
    /// eliminates all hash-map overhead on the hot child-to-parent hand-off path.
    ///
    /// - `end_pos`: token position just past the child's match.
    results: Option<(usize, Arc<MatchResult>, usize)>,
    pub frame_id_counter: usize,
    /// Shared empty results, direct-mapped by position (see [`Self::empty_result_at`]).
    empties: [Option<Arc<MatchResult>>; 8],
}

impl Default for TableParseFrameStack {
    fn default() -> Self {
        Self::new()
    }
}

impl TableParseFrameStack {
    pub fn new() -> Self {
        Self::with_stack(Vec::new())
    }

    /// Build on a (cleared) reusable buffer; see [`Self::into_stack`].
    pub fn with_stack(stack: Vec<TableParseFrame>) -> Self {
        debug_assert!(stack.is_empty());
        TableParseFrameStack {
            stack,
            results: None,
            frame_id_counter: 0,
            empties: Default::default(),
        }
    }

    /// A shared `Arc` of `MatchResult::empty_at(pos)`.
    #[inline]
    pub(crate) fn empty_result_at(&mut self, pos: usize) -> Arc<MatchResult> {
        let slot = &mut self.empties[pos % 8];
        match slot {
            Some(e) if e.matched_slice.start == pos => Arc::clone(e),
            _ => Arc::clone(slot.insert(Arc::new(MatchResult::empty_at(pos)))),
        }
    }

    /// `Arc` a result, reusing the shared empty when it is exactly
    /// `MatchResult::empty_at(pos)` (a failed match).
    #[inline]
    pub(crate) fn share_result(&mut self, mr: MatchResult) -> Arc<MatchResult> {
        let start = mr.matched_slice.start;
        if start == mr.matched_slice.end
            && mr.matched_class.is_none()
            && mr.insert_segments.is_empty()
            && mr.child_matches.is_empty()
        {
            self.empty_result_at(start)
        } else {
            Arc::new(mr)
        }
    }

    /// Hand back the frame buffer for reuse (emptied, capacity kept).
    pub fn into_stack(mut self) -> Vec<TableParseFrame> {
        self.stack.clear();
        self.stack
    }

    /// Take a pending result for `frame_id`. Returns `None` if no result is
    /// pending or the stored frame id does not match.
    #[inline]
    pub fn take_pending(&mut self, frame_id: usize) -> Option<(Arc<MatchResult>, usize)> {
        self.results
            .take_if(|(stored_id, ..)| *stored_id == frame_id)
            .map(|(_, result, end_pos)| (result, end_pos))
    }

    #[inline]
    pub fn result_pending(&self) -> bool {
        self.results.is_some()
    }

    pub fn push(&mut self, frame: TableParseFrame) {
        self.stack.push(frame);
    }

    pub fn pop(&mut self) -> Option<TableParseFrame> {
        self.stack.pop()
    }

    pub fn len(&self) -> usize {
        self.stack.len()
    }

    pub fn is_empty(&self) -> bool {
        self.stack.is_empty()
    }

    pub fn last_mut(&mut self) -> Option<&mut TableParseFrame> {
        self.stack.last_mut()
    }

    pub fn iter(&'_ self) -> std::slice::Iter<'_, TableParseFrame> {
        self.stack.iter()
    }

    pub fn increment_frame_id_counter(&mut self) {
        self.frame_id_counter += 1;
    }

    #[inline]
    pub(crate) fn insert_empty_result(&mut self, frame_id: usize, pos: usize) {
        debug_assert!(self.results.is_none());
        let empty = self.empty_result_at(pos);
        self.results = Some((frame_id, empty, pos));
    }

    #[inline]
    pub(crate) fn insert_result(
        &mut self,
        frame_id: usize,
        match_result: MatchResult,
        end_pos: usize,
    ) {
        debug_assert!(self.results.is_none());
        let result = self.share_result(match_result);
        self.results = Some((frame_id, result, end_pos));
    }

    #[inline]
    pub(crate) fn insert_arc_result(
        &mut self,
        frame_id: usize,
        match_result: Arc<MatchResult>,
        end_pos: usize,
    ) {
        debug_assert!(self.results.is_none());
        self.results = Some((frame_id, match_result, end_pos));
    }

    /// Push child frame and update parent to wait for it
    #[inline]
    pub(crate) fn push_child_and_wait(
        &mut self,
        mut parent: TableParseFrame,
        child: TableParseFrame,
        child_index: usize,
    ) -> TableFrameResult {
        parent.state = FrameState::WaitingForChild { child_index };
        self.push(parent);
        self.push(child);
        self.increment_frame_id_counter();
        TableFrameResult::Done
    }

    #[inline]
    pub(crate) fn transition_to_combining(
        &mut self,
        mut frame: TableParseFrame,
        end_pos: Option<usize>,
    ) -> TableFrameResult {
        frame.transition_to_combining(end_pos);
        TableFrameResult::Push(frame)
    }

    /// Complete a frame; the main loop commits it (see `settle_frame`).
    #[inline]
    pub(crate) fn complete_frame(
        &mut self,
        mut frame: TableParseFrame,
        result: Arc<MatchResult>,
    ) -> TableFrameResult {
        let pos = result.end();
        frame.end_pos = Some(pos);
        frame.state = FrameState::Complete(result);
        TableFrameResult::Push(frame)
    }

    /// Complete a frame with empty result
    #[inline]
    pub(crate) fn complete_frame_empty(&mut self, frame: &TableParseFrame) -> TableFrameResult {
        self.insert_empty_result(frame.frame_id, frame.pos);
        TableFrameResult::Done
    }

    /// Complete a frame with empty result
    #[inline]
    pub(crate) fn complete_frame_empty_at_pos(
        &mut self,
        frame: &TableParseFrame,
        pos: usize,
    ) -> TableFrameResult {
        self.insert_empty_result(frame.frame_id, pos);
        TableFrameResult::Done
    }

    /// Update the last_child_frame_id for the parent frame on the stack
    /// Returns true if the update succeeded, false if parent wasn't found or had wrong context type
    pub fn update_parent_last_child_id(
        &mut self,
        context_type: GrammarVariant,
        child_frame_id: usize,
    ) -> bool {
        match self.last_mut() {
            Some(parent_frame) => parent_frame
                .context
                .set_last_child_id(context_type, child_frame_id),
            None => false,
        }
    }

    /// Push a child frame onto the stack and update parent's last_child_frame_id
    /// Also pushes the parent frame back onto the stack first (for use in WaitingForChild handlers)
    /// Returns the new frame_id_counter value
    pub fn push_child_and_update_parent(
        &mut self,
        mut parent_frame: TableParseFrame,
        child_frame: TableParseFrame,
        parent_context_type: GrammarVariant,
    ) {
        let child_id = child_frame.frame_id;

        // Update parent's last_child_frame_id BEFORE pushing
        parent_frame
            .context
            .set_last_child_id(parent_context_type, child_id);

        // Push parent and child
        self.push(parent_frame);
        self.increment_frame_id_counter();
        self.push(child_frame);
    }

    /// Specialized version for Sequence that also updates current_element_idx
    pub fn push_sequence_child_and_update_parent(
        &mut self,
        mut parent_frame: TableParseFrame,
        child_frame: TableParseFrame,
        next_element_idx: usize,
    ) {
        let child_id = child_frame.frame_id;

        // Update parent's last_child_frame_id AND current_element_idx BEFORE pushing
        #[cfg(feature = "verbose-debug")]
        let parent_id = parent_frame.frame_id;
        if let FrameContext::Sequence(state) = &mut parent_frame.context {
            vdebug!("DEBUG: push_sequence_child_and_update_parent (table) - parent {}, child {}, setting last_child_frame_id to {}",
                parent_id, child_id, child_id);
            state.last_child_frame_id = Some(child_id);
            state.current_element_idx = next_element_idx;
        }

        // Push parent and child
        self.push(parent_frame);
        self.increment_frame_id_counter();
        self.push(child_frame);
    }

    /// Update Sequence parent on stack and push child (for WaitingForChild state)
    /// Assumes parent is already on the stack
    pub fn update_sequence_parent_and_push_child(
        &mut self,
        child_frame: TableParseFrame,
        next_element_idx: usize,
    ) -> TableFrameResult {
        let child_id = child_frame.frame_id;

        // Update parent's last_child_frame_id, current_element_idx, AND state
        if let Some(parent_frame) = self.last_mut() {
            if let FrameContext::Sequence(state) = &mut parent_frame.context {
                state.last_child_frame_id = Some(child_id);
                state.current_element_idx = next_element_idx;
            }
            // CRITICAL: Set parent state to WaitingForChild so it knows to process child result
            parent_frame.state = FrameState::WaitingForChild {
                child_index: next_element_idx,
            };
        }

        // Increment counter and push child
        self.increment_frame_id_counter();
        self.push(child_frame);
        TableFrameResult::Done
    }

    // Add more helper methods as needed for dispatch or state management
}

/// A parse frame represents a single parsing task in the iterative parser.
///
/// Instead of using recursion, the parser maintains a stack of frames,
/// where each frame represents parsing a particular grammar element at a
/// specific position in the token stream.
#[derive(Debug, Clone)]
pub struct TableParseFrame {
    /// Unique ID for this frame
    pub frame_id: usize,
    /// Table-driven grammar ID (for gradual migration to table-based parsing)
    pub grammar_id: GrammarId,
    /// Position in token stream
    pub pos: usize,
    /// Terminators in effect for this frame. Shared (`Arc`) because children
    /// mostly inherit their parent's set verbatim, so passing it down is a
    /// refcount bump rather than a copy.
    pub table_terminators: Arc<[GrammarId]>,
    /// Current state of this frame
    pub state: FrameState,
    /// Additional context depending on grammar type
    pub context: FrameContext,
    /// The ceiling inherited from the parent (simulates Python's
    /// `segments[:max_idx]` slicing): if `Some(n)`, this frame may not match
    /// past `n`. This is the *input* bound, set when the frame is created.
    pub parent_max_idx: Option<usize>,
    /// The frame's *own* effective ceiling, computed in `Initial` from its
    /// terminators, parse mode, and `parent_max_idx` (see
    /// [`crate::parser::helpers::Parser::calculate_max_idx`]).
    /// `None` until the handler computes it. This — not `parent_max_idx` — is
    /// the authoritative bound used during matching and as part of the cache
    /// key, so cache checks and stores stay consistent.
    pub calculated_max_idx: Option<usize>,
    /// Where this frame's match ended, set when transitioning to `Complete`.
    /// Authoritative result extent; mirrored into the `results` map's `end_pos`.
    pub end_pos: Option<usize>,
    /// Parse mode override for this frame. When Some, this overrides the grammar's native parse_mode.
    /// Used by Bracketed to force content to use GREEDY mode when the Bracketed itself is GREEDY.
    /// This matches Python behavior where Bracketed(parse_mode=GREEDY) inherits from Sequence
    /// and passes its parse_mode to all content elements.
    pub parse_mode_override: Option<ParseMode>,
    /// Python-parity parse depth at entry to this frame's `match()`
    /// (mirrors `ParseContext.match_depth` before entering the grammar's own
    /// `deeper_match`).
    pub depth: usize,
    /// True only for a synthetic `OneOf` created by codegen to wrap multiple
    /// elements inside a `Delimited` grammar (Python's `Delimited` matches its
    /// elements directly without an extra `OneOf` depth level).
    pub skip_own_depth: bool,
}

impl TableParseFrame {
    /// Create a new table-driven child frame
    pub fn new_child(
        frame_id: usize,
        grammar_id: GrammarId,
        pos: usize,
        table_terminators: &Arc<[GrammarId]>,
        parent_max_idx: Option<usize>,
        depth: usize,
    ) -> Self {
        TableParseFrame {
            frame_id,
            grammar_id,
            pos,
            table_terminators: Arc::clone(table_terminators),
            state: FrameState::Initial,
            context: FrameContext::None,
            parent_max_idx,
            calculated_max_idx: None,
            end_pos: None,
            parse_mode_override: None,
            depth,
            skip_own_depth: false,
        }
    }

    fn transition_to_combining(&mut self, end_pos: Option<usize>) {
        if let Some(pos) = end_pos {
            self.end_pos = Some(pos);
        }
        self.state = FrameState::Combining;
    }
}
