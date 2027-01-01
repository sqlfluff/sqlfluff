//! Rebreak span identification for reflow (`LT05`, and future `LT03`/`LT04`).
//!
//! Mirrors `identify_rebreak_spans` in `src/sqlfluff/utils/reflow/rebreak.py`.

use sqlfluffrs_parser::{Arena, NodeId};

use super::depthmap::PositionType;
use super::helpers::is_literal;
use super::reindent::WorkingElement;
use super::sequence::ReflowSequence;

/// Python's `_RebreakSpan`.
#[derive(Clone, Debug)]
pub(super) struct RebreakSpan {
    pub(super) target: NodeId,
    pub(super) start_idx: usize,
    pub(super) end_idx: usize,
    pub(super) line_position: String,
    #[allow(dead_code)]
    pub(super) strict: bool,
    #[allow(dead_code)]
    pub(super) attached: bool,
}

/// `rebreak.identify_rebreak_spans`.
pub(super) fn identify_rebreak_spans(
    arena: &Arena,
    seq: &ReflowSequence,
    elements: &[WorkingElement],
) -> Vec<RebreakSpan> {
    let mut spans = Vec::new();
    if elements.len() < 5 {
        return spans;
    }

    for idx in 2..elements.len() - 2 {
        let WorkingElement::Block(orig_idx) = elements[idx] else {
            continue;
        };
        let Some(block) = seq.block(orig_idx) else {
            continue;
        };

        if let Some(lp) = &block.config.line_position {
            if !is_literal(arena, block.segment) {
                continue;
            }
            spans.push(RebreakSpan {
                target: block.segment,
                start_idx: idx,
                end_idx: idx,
                line_position: lp.split(':').next().unwrap_or("").to_string(),
                strict: lp.ends_with("strict"),
                attached: lp.contains("attached"),
            });
        }

        for (stack_idx_u32, lp) in &block.line_position_configs {
            let stack_idx = *stack_idx_u32 as usize;
            if block.depth_info.positions[stack_idx].idx != 0 {
                continue;
            }
            let ancestor = block.depth_info.stack[stack_idx];

            for (end_idx, end_elem) in elements.iter().enumerate().skip(idx) {
                let WorkingElement::Block(end_orig_idx) = *end_elem else {
                    continue;
                };
                let Some(end_block) = seq.block(end_orig_idx) else {
                    continue;
                };

                let final_idx = if end_block.depth_info.stack.get(stack_idx) != Some(&ancestor) {
                    Some(end_idx - 2)
                } else if matches!(
                    end_block.depth_info.positions[stack_idx].ty,
                    PositionType::End | PositionType::Solo
                ) {
                    Some(end_idx)
                } else {
                    None
                };

                if let Some(final_idx) = final_idx {
                    spans.push(RebreakSpan {
                        target: ancestor,
                        start_idx: idx,
                        end_idx: final_idx,
                        line_position: lp.split(':').next().unwrap_or("").to_string(),
                        strict: lp.ends_with("strict"),
                        attached: lp.contains("attached"),
                    });
                    break;
                }
            }
        }
    }

    spans
}
