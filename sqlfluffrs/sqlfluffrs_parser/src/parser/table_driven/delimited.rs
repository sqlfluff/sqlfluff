use sqlfluffrs_types::{GrammarId, GrammarVariant};
use std::sync::Arc;

use crate::parser::{
    table_driven::frame::{TableFrameResult, TableParseFrame, TableParseFrameStack},
    table_driven::parity,
    DelimitedPhase, DelimitedState, FrameContext, FrameState, MatchResult, ParseError, Parser,
};

impl Parser<'_> {
    // ========================================================================
    // Table-Driven Delimited Handlers
    // ========================================================================

    /// Handle Delimited Initial state using table-driven approach
    ///
    /// Structure after code generator change:
    /// - Child 0: OneOf(elements) if multiple elements, or single element directly
    /// - Child 1: delimiter
    pub(crate) fn handle_delimited_initial(
        &mut self,
        mut frame: TableParseFrame,
        stack: &mut TableParseFrameStack,
    ) -> Result<TableFrameResult, ParseError> {
        self.pos = frame.pos;
        let grammar_id = frame.grammar_id;
        let inst = self.grammar_ctx.inst(grammar_id);
        let start_pos = frame.pos;

        vdebug!(
            "Delimited[table] Initial: frame_id={}, pos={}, grammar_id={}, children={}",
            frame.frame_id,
            start_pos,
            grammar_id.0,
            inst.child_count
        );

        // Get children: [elements_or_oneof, delimiter]
        let all_children: &[GrammarId] = self.grammar_ctx.children_ids_slice(grammar_id);
        if all_children.len() != 2 {
            vdebug!(
                "Delimited[table]: Expected exactly 2 children (elements + delimiter), got {}",
                all_children.len()
            );
            return Ok(stack.complete_frame_empty(&frame));
        }

        // Child 0 is elements (either single element or OneOf wrapping multiple)
        // Child 1 is delimiter
        let elements_id = all_children[0];
        let delimiter_id = all_children[1];

        // Get min_delimiters from aux_data
        let (_delimiter_child_idx, _min_delimiters) = self.grammar_ctx.delimited_config(grammar_id);

        vdebug!(
            "Delimited[table] elements_id={}, delimiter_id={}, min_delimiters={}",
            elements_id.0,
            delimiter_id.0,
            _min_delimiters
        );

        // CRITICAL: Filter delimiter from terminators to prevent infinite loops!
        // We must filter by grammar NAME, not just GrammarId, because the same logical
        // grammar (e.g., "CommaSegment") can have multiple GrammarIds if it's referenced
        // in different contexts. Without this, a parent's "CommaSegment" terminator
        // could prematurely terminate a child Delimited that uses "CommaSegment" as its
        // delimiter, even though we filtered out the child's specific delimiter GrammarId.
        let delimiter_name = self.grammar_ctx.grammar_id_name(delimiter_id);

        let filtered_parent_terminators: Vec<GrammarId> = frame
            .table_terminators
            .iter()
            .filter(|&term_id| {
                // Filter out ANY grammar with the same name as the delimiter
                self.grammar_ctx.grammar_id_name(*term_id) != delimiter_name
            })
            .copied()
            .collect();

        // Get local terminators (e.g., ObjectReferenceTerminatorGrammar)
        let local_terminators: Vec<GrammarId> = self.grammar_ctx.terminators(grammar_id).collect();
        let filtered_local: Vec<GrammarId> = local_terminators
            .iter()
            .filter(|&term_id| self.grammar_ctx.grammar_id_name(*term_id) != delimiter_name)
            .copied()
            .collect();

        // Two sets of terminators with different purposes:
        // 1. all_terminators: Used for terminator checks at Delimited level (includes local)
        //    Terminators like ObjectReferenceTerminatorGrammar prevent matching past certain
        //    SQL boundaries, ensuring we respect the containing context.
        // 2. child_terminators: Passed to child element matcher (EXCLUDES local, only delimiter + parent)
        //    Local terminators are excluded because they would cause premature termination
        //    within the Delimited's own element candidates. By omitting them, we allow
        //    all element options to be tried before respecting the parent's termination rules.

        // Terminators for Delimited-level checks (includes local)
        let mut all_terminators: Vec<GrammarId> = filtered_local
            .into_iter()
            .chain(filtered_parent_terminators.iter().copied())
            .collect();

        // Terminators for child element matching (EXCLUDES local, only delimiter + parent)
        // Local terminators are filtered out to prevent early termination of element candidates
        let mut child_terminators: Vec<GrammarId> = vec![delimiter_id];
        child_terminators.extend(filtered_parent_terminators);

        // If allow_gaps is false, add a special terminator for noncode tokens.
        if !inst.flags.allow_gaps() {
            all_terminators.push(GrammarId::NONCODE);
            child_terminators.push(GrammarId::NONCODE);
        }

        vdebug!(
            "Delimited[table]: {} all_terminators, {} child_terminators (min_delimiters={})",
            all_terminators.len(),
            child_terminators.len(),
            _min_delimiters
        );

        // Store local terminators for terminator checks at Delimited level
        // Move all_terminators into frame (no clone)
        frame.table_terminators = all_terminators.into();

        // Calculate max_idx with terminators (read from frame)
        let grammar_parse_mode = inst.parse_mode;
        let skip_elements_oneof = inst.flags.synthetic_elements_oneof();
        let max_idx = self.calculate_max_idx(
            start_pos,
            &frame.table_terminators,
            grammar_parse_mode,
            frame.parent_max_idx,
            frame.depth,
        )?;

        // Store calculated max_idx in frame for cache consistency
        frame.calculated_max_idx = Some(max_idx);

        // PYTHON PARITY: Delimited.match enters `deeper_match("Delimited")` (+1)
        // when `working_idx < max_idx`.
        let child_depth = frame.depth + parity::DEPTH_STEP_COMBINATOR;
        if start_pos < max_idx {
            self.check_parse_depth(child_depth, start_pos, Some(grammar_id))?;
        }

        #[cfg(feature = "verbose-debug")]
        {
            vdebug!(
                "Delimited[table]: Trying elements grammar_id={} with {} child_terminators",
                elements_id.0,
                child_terminators.len()
            );
        }

        // Store context for the element/delimiter phase loop.
        frame.context = FrameContext::Delimited(Box::new(DelimitedState {
            grammar_id,
            delimiter_count: 0,
            matched_idx: start_pos,
            working_idx: start_pos,
            max_idx,
            phase: DelimitedPhase::MatchingElement,
            last_child_frame_id: Some(stack.frame_id_counter),
            delimiter_match: None,
            pos_before_delimiter: None,
            child_terminators: child_terminators.into(),
            working_match: Arc::new(MatchResult::empty_at(start_pos)),
        }));

        // Inline fast path: a terminal element (e.g. a Ref to an identifier
        // parser) needs no frame machinery. Feed the result straight into the
        // element-phase handler.
        self.pos = start_pos;
        if let Some(mr) = self.try_terminal_inline(elements_id, Some(max_idx), child_depth)? {
            let end_pos = self.pos;
            let arc = stack.share_result(mr);
            return self.handle_delimited_waiting_for_child(frame, &arc, &end_pos, stack);
        }

        // Pass child_terminators to allow the element matcher to try all candidates
        // without early termination from local terminators (e.g., ObjectReferenceTerminator).
        let mut child_frame = {
            let FrameContext::Delimited(state) = &frame.context else {
                unreachable!("Delimited context was just set");
            };
            TableParseFrame::new_child(
                stack.frame_id_counter,
                elements_id,
                start_pos,
                &state.child_terminators,
                Some(max_idx),
                child_depth,
            )
        };
        child_frame.skip_own_depth = skip_elements_oneof;

        // Push child to match element(s).
        Ok(stack.push_child_and_wait(frame, child_frame, 0))
    }

    /// Handle Delimited WaitingForChild state using table-driven approach
    ///
    /// This matches the Python handler logic:
    /// - MatchingElement: handles termination/end/empty uniformly, then processes match
    /// - MatchingDelimiter: stores delimiter_match (doesn't push immediately), checks termination
    pub(crate) fn handle_delimited_waiting_for_child(
        &mut self,
        frame: TableParseFrame,
        child_match: &Arc<MatchResult>,
        child_end_pos: &usize,
        stack: &mut TableParseFrameStack,
    ) -> Result<TableFrameResult, ParseError> {
        let FrameContext::Delimited(state) = &frame.context else {
            unreachable!("Expected Delimited context");
        };

        vdebug!(
            "Delimited[table] WaitingForChild: frame_id={}, child_empty={}, phase={:?}, delim_count={}",
            frame.frame_id,
            child_match.is_empty(),
            state.phase,
            state.delimiter_count
        );

        match state.phase {
            DelimitedPhase::MatchingElement => {
                self.handle_delimited_element_result(frame, child_match, child_end_pos, stack)
            }
            DelimitedPhase::MatchingDelimiter => {
                self.handle_delimited_delimiter_result(frame, child_match, child_end_pos, stack)
            }
        }
    }

    /// Handle the child result while in [`DelimitedPhase::MatchingElement`]:
    /// fold a matched element (and any held-back delimiter) into the working
    /// match, or finalize the list when the element fails or a terminator hits.
    fn handle_delimited_element_result(
        &mut self,
        mut frame: TableParseFrame,
        child_match: &Arc<MatchResult>,
        child_end_pos: &usize,
        stack: &mut TableParseFrameStack,
    ) -> Result<TableFrameResult, ParseError> {
        let cfg = self.delimited_frame_config(frame.grammar_id);
        let (allow_gaps, allow_trailing) = (cfg.allow_gaps, cfg.allow_trailing);
        let (min_delimiters, delimiter_id) = (cfg.min_delimiters, cfg.delimiter_id);
        let FrameContext::Delimited(boxed) = &mut frame.context else {
            unreachable!("Expected Delimited context");
        };
        let DelimitedState {
            delimiter_count,
            matched_idx,
            working_idx,
            max_idx,
            phase: delim_state,
            delimiter_match,
            pos_before_delimiter,
            working_match,
            ..
        } = &mut **boxed;
        // If allow_gaps, skip non-code tokens before processing
        *working_idx = self.skip_to_code_if_gaps(*working_idx, *max_idx, allow_gaps);
        self.pos = *working_idx;

        let child_depth = frame.depth + parity::DEPTH_STEP_COMBINATOR;

        // Check for terminators BEFORE processing the child match result.
        // The terminator check happens at working_idx, which is positioned AFTER
        // the previous delimiter (if any was matched). This ensures we properly
        // detect terminators that may appear between delimiters and elements.
        // PYTHON PARITY: `Delimited.match` checks terminators inside
        // `deeper_match("Delimited-Term")` (+1).
        let is_terminated = self.is_terminated_at_depth(&frame.table_terminators, child_depth)?;

        // Handle termination or end of input
        if self.is_at_end() || is_terminated {
            vdebug!(
                "Delimited[table]: terminator/end at pos {}, matched_idx={}, delimiter_match={}",
                self.pos,
                matched_idx,
                delimiter_match.is_some()
            );

            // Determine final position - if we have pending delimiter, use pos before it
            let final_pos = match (delimiter_match, pos_before_delimiter, allow_trailing) {
                (Some(delimiter_match), _, true) => {
                    // Include trailing delimiter
                    MatchResult::append_into(working_match, delimiter_match.clone());
                    *delimiter_count += 1;
                    *matched_idx
                }
                (Some(_), Some(pos_before_delimiter), _) => {
                    // Don't include trailing delimiter - backtrack
                    *pos_before_delimiter
                }
                _ => *matched_idx,
            };

            self.pos = final_pos;
            // CRITICAL: Update matched_idx so Combining uses the correct position
            *matched_idx = final_pos;

            // Check min_delimiters requirement
            if *delimiter_count < min_delimiters {
                frame.end_pos = Some(frame.pos);
                frame.state = FrameState::Combining;
                return Ok(TableFrameResult::Push(frame));
            }

            frame.end_pos = Some(final_pos);
            frame.state = FrameState::Combining;
            return Ok(TableFrameResult::Push(frame));
        }

        // Handle element match failure
        // With the new structure, OneOf handles trying multiple element candidates,
        // so if child_match is empty, all element options have failed
        if child_match.is_empty() {
            vdebug!(
                    "Delimited[table]: element match failed (all candidates exhausted by OneOf), finalizing at pos {}",
                    matched_idx
                );

            // Determine final position
            let final_pos = if allow_trailing && delimiter_match.is_some() {
                MatchResult::append_into(working_match, delimiter_match.take().unwrap());
                *delimiter_count += 1;
                *matched_idx
            } else if delimiter_match.is_some() && pos_before_delimiter.is_some() {
                pos_before_delimiter.unwrap()
            } else {
                *matched_idx
            };

            self.pos = final_pos;
            // Update matched_idx so Combining uses the correct position
            *matched_idx = final_pos;

            if *delimiter_count < min_delimiters {
                frame.end_pos = Some(frame.pos);
                frame.state = FrameState::Combining;
                return Ok(TableFrameResult::Push(frame));
            }

            frame.end_pos = Some(final_pos);
            frame.state = FrameState::Combining;
            return Ok(TableFrameResult::Push(frame));
        }

        // Element matched - process it
        vdebug!(
            "Delimited[table]: element matched pos {} -> {}",
            frame.pos,
            child_end_pos
        );

        // Add the pending delimiter (if any) BEFORE the element.
        // This maintains correct match ordering: delimiter → element → delimiter → ...
        // The delimiter is only added when the next element successfully matches,
        // preventing accumulation of trailing delimiters.
        if let Some(dm) = delimiter_match.take() {
            MatchResult::append_into(working_match, dm);
            *delimiter_count += 1;
        }

        // Add the matched element
        MatchResult::append_into(working_match, Arc::clone(child_match));
        *matched_idx = *child_end_pos;
        *working_idx = *matched_idx;

        // If child consumed past max_idx, update it
        if *matched_idx > *max_idx {
            vdebug!(
                "Delimited[table]: Child consumed past max_idx ({}->{}), updating",
                *max_idx,
                *matched_idx
            );
            *max_idx = *matched_idx;
        }

        // Skip to next code position if allow_gaps
        *working_idx = self.skip_to_code_if_gaps(*working_idx, *max_idx, allow_gaps);
        self.pos = *working_idx;

        // PYTHON PARITY: respect the hard `max_idx` boundary before matching a
        // delimiter (Python matches against `segments[:max_idx]`). Once the next
        // code position reaches `max_idx`, the list is complete; otherwise a
        // delimiter landing exactly on a parent's trimmed boundary would be
        // consumed and the list would expand past it.
        if *working_idx >= *max_idx {
            vdebug!(
                "Delimited[table]: reached max_idx ({}) after element, finalizing without delimiter",
                *max_idx
            );
            let final_pos = *matched_idx;
            self.pos = final_pos;
            if *delimiter_count < min_delimiters {
                frame.end_pos = Some(frame.pos);
            } else {
                frame.end_pos = Some(final_pos);
            }
            frame.state = FrameState::Combining;
            return Ok(TableFrameResult::Push(frame));
        }

        // Transition to MatchingDelimiter
        *delim_state = DelimitedPhase::MatchingDelimiter;
        let delimiter_pos = *working_idx;

        frame.state = FrameState::WaitingForChild { child_index: 0 };

        // Inline fast path: comma-style delimiters are terminal parsers
        // (usually a Ref to a StringParser) and need no frame machinery.
        // Feed the result straight into the delimiter-phase handler; that
        // handler always pushes a frame or finalizes, so recursion depth
        // stays bounded.
        self.pos = delimiter_pos;
        if let Some(mr) = self.try_terminal_inline(delimiter_id, None, child_depth)? {
            let end_pos = self.pos;
            let arc = stack.share_result(mr);
            return self.handle_delimited_delimiter_result(frame, &arc, &end_pos, stack);
        }

        // IMPORTANT: Don't pass max_idx to delimiter frame!
        // The delimiter should be matchable at the current position even if
        // max_idx was computed based on terminators. The delimiter itself
        // is filtered from terminators, so it should always be matchable.
        let delimiter_frame = TableParseFrame::new_child(
            stack.frame_id_counter,
            delimiter_id,
            delimiter_pos,
            &frame.table_terminators,
            None, // Don't constrain delimiter by max_idx
            child_depth,
        );

        stack.push_child_and_update_parent(frame, delimiter_frame, GrammarVariant::Delimited);
        Ok(TableFrameResult::Done)
    }

    /// Handle the child result while in [`DelimitedPhase::MatchingDelimiter`]:
    /// hold a matched delimiter back until the next element confirms it, retry
    /// the element on an optional-delimiter miss, or finalize the list.
    fn handle_delimited_delimiter_result(
        &mut self,
        mut frame: TableParseFrame,
        child_match: &Arc<MatchResult>,
        child_end_pos: &usize,
        stack: &mut TableParseFrameStack,
    ) -> Result<TableFrameResult, ParseError> {
        let cfg = self.delimited_frame_config(frame.grammar_id);
        let skip_elements_oneof = self
            .grammar_ctx
            .inst(frame.grammar_id)
            .flags
            .synthetic_elements_oneof();
        let child_depth = frame.depth + parity::DEPTH_STEP_COMBINATOR;
        let (allow_gaps, allow_trailing) = (cfg.allow_gaps, cfg.allow_trailing);
        let (min_delimiters, optional_delimiter) = (cfg.min_delimiters, cfg.optional_delimiter);
        let (elements_id, delimiter_id) = (cfg.elements_id, cfg.delimiter_id);
        let FrameContext::Delimited(boxed) = &mut frame.context else {
            unreachable!("Expected Delimited context");
        };
        let DelimitedState {
            delimiter_count,
            matched_idx,
            working_idx,
            max_idx,
            phase: delim_state,
            delimiter_match,
            pos_before_delimiter,
            child_terminators,
            working_match,
            ..
        } = &mut **boxed;
        // Clone so the borrow of `frame.context` can end before `frame` is
        // moved into the push helpers; also preserves the terminators for
        // subsequent WaitingForChild iterations.
        let child_terminators_clone = child_terminators.clone();
        if child_match.is_empty() {
            // Delimiter failed to match
            if optional_delimiter {
                // If delimiter is optional and failed, loop again to try matching
                // another element without requiring delimiter
                vdebug!("Delimited[table]: optional delimiter failed, trying another element");
                *delim_state = DelimitedPhase::MatchingElement;

                // With new structure, elements_id (child 0) is the element grammar
                // Just push it to try matching elements again
                let current_max_idx = *max_idx;

                // Use child_terminators (excludes local terminators)
                let mut element_frame = TableParseFrame::new_child(
                    stack.frame_id_counter,
                    elements_id,
                    *working_idx,
                    &child_terminators_clone,
                    Some(current_max_idx),
                    child_depth,
                );
                element_frame.skip_own_depth = skip_elements_oneof;

                frame.state = FrameState::WaitingForChild { child_index: 0 };

                stack.push_child_and_update_parent(frame, element_frame, GrammarVariant::Delimited);
                return Ok(TableFrameResult::Done);
            }

            // Not optional - finalize
            vdebug!("Delimited[table]: delimiter failed, finalizing");

            if *delimiter_count < min_delimiters {
                self.pos = frame.pos;
                frame.end_pos = Some(frame.pos);
                frame.state = FrameState::Combining;
                return Ok(TableFrameResult::Push(frame));
            }
            // Handle trailing delimiter if allowed and present
            if allow_trailing {
                if let Some(dm) = delimiter_match.take() {
                    MatchResult::append_into(working_match, dm);
                    *delimiter_count += 1;
                }
            }
            self.pos = *matched_idx;
            frame.end_pos = Some(*matched_idx);
            frame.state = FrameState::Combining;
            return Ok(TableFrameResult::Push(frame));
        }

        // Delimiter matched - store it (don't push to accumulated yet!)
        vdebug!(
            "Delimited[table]: delimiter matched pos {} -> {}",
            working_idx,
            child_end_pos
        );

        // NOTE: The delimiter is stored but not yet appended to working_match.
        // It will be appended only if the next element successfully matches,
        // ensuring correct ordering: element → delimiter → next_element.
        // This deferred append strategy prevents delimiter accumulation if matching
        // terminates before the next element.

        // Store delimiter match for later (will be added when next element matches)
        *delimiter_match = Some(Arc::clone(child_match));
        *pos_before_delimiter = Some(*matched_idx);
        *matched_idx = *child_end_pos;
        *working_idx = *matched_idx;
        self.pos = *matched_idx;

        // If child consumed past max_idx, update it
        if *matched_idx > *max_idx {
            vdebug!(
                "Delimited[table]: Delimiter consumed past max_idx ({}->{}), updating",
                *max_idx,
                *matched_idx
            );
            *max_idx = *matched_idx;
        }

        // Check termination from BEFORE delimiter position to handle terminators
        // like `Sequence(CommaSegment, TABLE)` that start with the delimiter
        let saved_pos = self.pos;
        let check_pos_1 = pos_before_delimiter.unwrap();
        self.pos = check_pos_1;
        let is_terminated = self.is_terminated_at_depth(&frame.table_terminators, child_depth)?;
        self.pos = saved_pos;

        if is_terminated {
            vdebug!("Delimited[table]: terminated after delimiter");

            if allow_trailing {
                // Include the trailing delimiter
                if let Some(dm) = delimiter_match.take() {
                    MatchResult::append_into(working_match, dm);
                    *delimiter_count += 1;
                }
            } else {
                // Backtrack to before delimiter
                *matched_idx = pos_before_delimiter.unwrap();
                *delimiter_match = None;
            }

            if *delimiter_count < min_delimiters {
                frame.end_pos = Some(frame.pos);
                frame.state = FrameState::Combining;
                return Ok(TableFrameResult::Push(frame));
            }

            frame.end_pos = Some(*matched_idx);
            frame.state = FrameState::Combining;
            return Ok(TableFrameResult::Push(frame));
        }

        // Transition to MatchingElement
        *delim_state = DelimitedPhase::MatchingElement;

        // DON'T push the delimiter yet - we need to check for termination first.
        // The delimiter will be pushed only if we're NOT terminated.

        // Skip transparent tokens (whitespace, newlines, comments) after delimiter if allow_gaps.
        // NOTE: Don't constrain by max_idx
        *working_idx = self.skip_to_code_if_gaps(*working_idx, self.tokens.len(), allow_gaps);
        self.pos = *working_idx;

        // Delimiter matched and not a terminator: keep it in `delimiter_match`
        // (it will be appended only if the next element succeeds).
        // PYTHON PARITY: Never expand max_idx beyond parent_max_idx after a delimiter.
        // In Python, Delimited receives sliced segments (parent only passes what's allowed),
        // so it can never "escape" the parent's boundary. In Rust, always cap at
        // parent_max_idx. If parent_limit <= working_idx, the element frame will see
        // 0 tokens and return empty — correctly triggering allow_trailing logic.
        //
        // EXCEPTION: If parent_max_idx was AT the delimiter position (parent's trim
        // found the comma as a terminator), the constraint is "stale" after consuming
        // the delimiter. In that case, re-trim from the new position to find the
        // next boundary (e.g. FROM keyword).
        let new_max_idx = if let Some(parent_limit) = frame.parent_max_idx {
            if parent_limit <= *working_idx {
                // Avoid reparsing at parent_limit. We already know exactly where
                // the last delimiter matched from `pos_before_delimiter` +
                // `delimiter_match.matched_slice`, so we can determine if the parent
                // boundary was derived from that delimiter in O(1).
                let mut delimiter_consumed_parent_limit = if let (Some(before_delim), Some(dm)) =
                    (pos_before_delimiter.as_ref(), delimiter_match.as_ref())
                {
                    parent_limit >= *before_delim && parent_limit < dm.end()
                } else {
                    false
                };

                // Fallback for edge cases where match span metadata is not enough
                // to infer whether parent_limit was derived from the consumed
                // delimiter. This preserves the previous behavior that relied on a
                // direct probe at parent_limit.
                if !delimiter_consumed_parent_limit {
                    let saved_pos = self.pos;
                    self.pos = parent_limit;
                    delimiter_consumed_parent_limit = match self
                        .parse_table_iterative_match_result_at_depth(delimiter_id, &[], child_depth)
                    {
                        Ok(r) => !r.is_empty(),
                        Err(e) if e.is_budget_error() => {
                            self.pos = saved_pos;
                            return Err(e);
                        }
                        Err(_) => false,
                    };
                    self.pos = saved_pos;
                }

                if delimiter_consumed_parent_limit {
                    // Parent's previous boundary was on the delimiter we just consumed.
                    // Re-trim from the new working position.
                    self.trim_to_terminator_at_depth(
                        *working_idx,
                        &frame.table_terminators,
                        frame.depth,
                    )?
                } else {
                    // Genuine parent boundary (e.g., trailing comma with
                    // newline before FROM). Cap to trigger allow_trailing.
                    parent_limit
                }
            } else {
                parent_limit
            }
        } else {
            self.tokens.len()
        };

        vdebug!(
            "Delimited[table]: Recalculated max_idx from {} to {} at working_idx={}",
            *max_idx,
            new_max_idx,
            *working_idx
        );
        *max_idx = new_max_idx;

        vdebug!(
                "Delimited[table]: After delimiter, trying elements_id={} at pos {}, max_idx={}, working_idx={}",
                elements_id.0,
                *working_idx,
                *max_idx,
                *working_idx
            );

        // Use child_terminators (excludes local terminators)
        let mut element_frame = TableParseFrame::new_child(
            stack.frame_id_counter,
            elements_id,
            *working_idx,
            &child_terminators_clone,
            Some(*max_idx), // Use recalculated max_idx
            child_depth,
        );
        element_frame.skip_own_depth = skip_elements_oneof;

        frame.state = FrameState::WaitingForChild { child_index: 0 };

        stack.push_child_and_update_parent(frame, element_frame, GrammarVariant::Delimited);
        Ok(TableFrameResult::Done)
    }

    /// Handle Delimited Combining state using table-driven approach
    pub(crate) fn handle_delimited_combining(
        &mut self,
        frame: TableParseFrame,
        stack: &mut TableParseFrameStack,
    ) -> Result<TableFrameResult, ParseError> {
        let FrameContext::Delimited(boxed) = &frame.context else {
            return Err(ParseError::new(
                "Expected Delimited context in combining".to_string(),
            ));
        };
        let DelimitedState {
            grammar_id,
            delimiter_count,
            working_match,
            ..
        } = &**boxed;

        vdebug!(
            "Delimited[table] Combining: frame_id={}, accumulated={}, delim_count={}",
            frame.frame_id,
            working_match.len(),
            delimiter_count
        );

        // Get min_delimiters from aux_data
        let (_delimiter_child_idx, min_delimiters) = self.grammar_ctx.delimited_config(*grammar_id);

        // Build final result
        let result_match = if working_match.is_empty() {
            // No matches
            Arc::new(MatchResult::empty_at(frame.pos))
        } else if *delimiter_count < min_delimiters {
            // Not enough delimiters - fail
            vdebug!(
                "Delimited[table]: Failed - only {} delimiters, need {}",
                delimiter_count,
                min_delimiters
            );
            Arc::new(MatchResult::empty_at(frame.pos))
        } else {
            // Success - use lazy evaluation - store child_matches
            working_match.clone()
        };

        Ok(stack.complete_frame(frame, result_match))
    }

    /// Resolve the per-frame configuration shared by the Delimited phase
    /// handlers — fresh, cheap table lookups on each resume.
    ///
    /// Layout contract: a Delimited grammar has exactly 2 children,
    /// `[elements_or_oneof, delimiter]`.
    fn delimited_frame_config(&self, grammar_id: GrammarId) -> DelimitedFrameConfig {
        let all_children: &[GrammarId] = self.grammar_ctx.children_ids_slice(grammar_id);
        if all_children.len() != 2 {
            panic!(
                "Delimited[table]: Expected exactly 2 children (elements + delimiter), got {}",
                all_children.len()
            );
        }
        let (_delimiter_child_idx, min_delimiters) = self.grammar_ctx.delimited_config(grammar_id);
        let inst = self.grammar_ctx.inst(grammar_id);
        DelimitedFrameConfig {
            elements_id: all_children[0],
            delimiter_id: all_children[1],
            min_delimiters,
            allow_gaps: inst.flags.allow_gaps(),
            allow_trailing: inst.flags.allow_trailing(),
            optional_delimiter: inst.flags.optional_delimiter(),
        }
    }
}

/// Per-frame Delimited configuration resolved from the grammar tables; see
/// [`Parser::delimited_frame_config`].
struct DelimitedFrameConfig {
    elements_id: GrammarId,
    delimiter_id: GrammarId,
    min_delimiters: usize,
    allow_gaps: bool,
    allow_trailing: bool,
    optional_delimiter: bool,
}
