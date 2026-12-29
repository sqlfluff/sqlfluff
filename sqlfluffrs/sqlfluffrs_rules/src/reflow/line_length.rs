//! LT05 (`layout.long_lines`) — Rust-native line-length linting & reflow.
//!
//! Mirrors `lint_line_length` in `src/sqlfluff/utils/reflow/reindent.py` and the
//! post-filters (`ignore_url_comment_lines`, `ignore_comment_lines`,
//! `ignore_comment_clauses`) in `src/sqlfluff/rules/layout/LT05.py`. Supports
//! both plain and templated SQL.

use std::borrow::Cow;
use std::collections::{BTreeMap, HashMap, HashSet};

use sqlfluffrs_parser::{Arena, NodeId};

use super::config::ReflowConfig;
use super::elements::{IndentStats, ReflowElement};
use super::helpers::{is_literal, EditPiece, FixKind, ReflowFix, ReflowLintResult};
use super::rebreak::{identify_rebreak_spans, RebreakSpan};
use super::reindent::{deduce_line_current_indent, PointSeg, WorkingElement, WorkingPoint};
use super::sequence::ReflowSequence;

/// Sorted, disjoint half-open intervals `[start, stop)` of source character
/// positions already counted by [`source_char_len`].
#[derive(Default)]
struct CoveredIntervals {
    intervals: Vec<(usize, usize)>,
}

impl CoveredIntervals {
    fn uncovered_len(&self, start: usize, stop: usize) -> usize {
        if stop <= start {
            return 0;
        }
        // Fast path for monotonically increasing non-overlapping slices.
        if self
            .intervals
            .last()
            .is_none_or(|&(_, last_end)| start >= last_end)
        {
            return stop - start;
        }
        let mut overlap = 0usize;
        for &(a, b) in &self.intervals {
            if b <= start {
                continue;
            }
            if a >= stop {
                break;
            }
            overlap += b.min(stop) - a.max(start);
        }
        (stop - start) - overlap
    }

    fn mark(&mut self, start: usize, stop: usize) {
        if stop <= start {
            return;
        }
        if let Some(last) = self.intervals.last_mut() {
            if start > last.1 {
                self.intervals.push((start, stop));
                return;
            }
            if start >= last.0 {
                last.1 = last.1.max(stop);
                return;
            }
        } else {
            self.intervals.push((start, stop));
            return;
        }

        let pos = self.intervals.partition_point(|&(a, _)| a < start);
        self.intervals.insert(pos, (start, stop));
        let mut merged: Vec<(usize, usize)> = Vec::with_capacity(self.intervals.len());
        for (a, b) in self.intervals.drain(..) {
            if let Some(prev) = merged.last_mut() {
                if a <= prev.1 {
                    prev.1 = prev.1.max(b);
                    continue;
                }
            }
            merged.push((a, b));
        }
        self.intervals = merged;
    }
}

/// `reindent._source_char_len`.
fn source_char_len(
    arena: &Arena,
    seq: &ReflowSequence,
    elements: &[WorkingElement],
    include_unrendered: bool,
) -> usize {
    let mut char_len = 0usize;
    let mut counted_slices: HashSet<(usize, usize)> = HashSet::new();
    let mut covered = CoveredIntervals::default();

    'outer: for elem in elements {
        let single_seg;
        let segs: &[PointSeg] = match elem {
            WorkingElement::Block(orig_idx) => {
                let Some(seg) = seq.elements[*orig_idx].first_segment() else {
                    continue;
                };
                single_seg = [PointSeg::Existing(seg)];
                &single_seg
            }
            WorkingElement::Point(p) => &p.segs,
        };

        for seg in segs {
            let PointSeg::Existing(id) = *seg else {
                // Synthetic edit/insertion without a pos_marker.
                break 'outer;
            };
            if arena.is_type(id, "indent") {
                continue;
            }
            let Some(pm) = arena.pos_marker_ref(id) else {
                break 'outer;
            };

            let start = pm.source_slice.start;
            let stop = pm.source_slice.stop;
            let is_lit = pm.is_literal();
            let is_placeholder = arena.is_type(id, "placeholder");
            let raw = arena.leaf_raw(id);

            let source_str: Cow<'_, str> = if is_lit && !is_placeholder {
                Cow::Borrowed(raw)
            } else {
                let src = &pm.templated_file.source_str;
                if src.is_ascii() && start <= stop && stop <= src.len() {
                    Cow::Borrowed(&src[start..stop])
                } else {
                    Cow::Owned(pm.source_str())
                }
            };

            if let Some(nl_byte) = source_str.find('\n') {
                let nl_chars = source_str[..nl_byte].chars().count();
                char_len += covered.uncovered_len(start, start + nl_chars);
                break 'outer;
            }

            let slice_len = stop.saturating_sub(start);
            if !counted_slices.contains(&(start, stop)) {
                if !raw.is_empty() && slice_len == 0 {
                    char_len += raw.chars().count();
                } else if slice_len == 0 {
                    continue;
                } else if is_lit && raw.is_empty() {
                    if include_unrendered {
                        char_len += covered.uncovered_len(start, stop);
                        covered.mark(start, stop);
                    }
                    counted_slices.insert((start, stop));
                } else if is_lit {
                    let uncovered = covered.uncovered_len(start, stop);
                    let already_covered = slice_len - uncovered;
                    char_len += raw.chars().count().saturating_sub(already_covered);
                    counted_slices.insert((start, stop));
                    covered.mark(start, stop);
                } else {
                    char_len += covered.uncovered_len(start, stop);
                    counted_slices.insert((start, stop));
                    covered.mark(start, stop);
                }
            }
        }
    }

    char_len
}

/// `reindent._rebreak_priorities`. Returns `None` on unexpected `line_position`.
fn rebreak_priorities(arena: &Arena, spans: &[RebreakSpan]) -> Option<HashMap<usize, i32>> {
    let mut priorities = HashMap::with_capacity(spans.len());
    for span in spans {
        let span_raw = arena.raw_upper(span.target);
        let priority = if span_raw == "," {
            1
        } else if arena.is_type(span.target, "assignment_operator") {
            2
        } else if span_raw == "OR" {
            3
        } else if span_raw == "AND" {
            4
        } else if arena.is_type(span.target, "comparison_operator") {
            5
        } else if matches!(span_raw.as_str(), "*" | "/" | "%") {
            7
        } else {
            6
        };

        match span.line_position.as_str() {
            "leading" => {
                priorities.insert(span.start_idx - 1, priority);
            }
            "trailing" => {
                priorities.insert(span.end_idx + 1, priority);
            }
            "alone" => {
                priorities.insert(span.start_idx - 1, priority);
                priorities.insert(span.end_idx + 1, priority);
            }
            _ => return None,
        }
    }
    Some(priorities)
}

/// `reindent._increment_balance` using scaled integer keys (`balance * 100`).
fn increment_balance(
    input_balance: i32,
    indent_stats: &IndentStats,
    elem_idx: usize,
) -> (i32, Vec<(i32, usize)>) {
    let mut balance = input_balance;
    let mut matched = Vec::new();
    if indent_stats.trough < 0 {
        let mut b = 0;
        while b > indent_stats.trough {
            matched.push(((balance + b) * 100, elem_idx));
            b -= 1;
        }
        balance += indent_stats.impulse;
    } else if indent_stats.impulse > 0 {
        for b in 0..indent_stats.impulse {
            matched.push(((balance + b + 1) * 100, elem_idx));
        }
        balance += indent_stats.impulse;
    }
    (balance, matched)
}

/// `reindent._is_point_before_final_statement_terminator`.
fn is_point_before_final_statement_terminator(
    arena: &Arena,
    seq: &ReflowSequence,
    elements: &[WorkingElement],
    point_idx: usize,
) -> bool {
    let mut found_terminator = false;
    for elem in &elements[point_idx + 1..] {
        match elem {
            WorkingElement::Block(orig_idx) => {
                if let Some(seg) = seq.elements[*orig_idx].first_segment() {
                    if arena.is_type(seg, "statement_terminator") {
                        found_terminator = true;
                    } else if arena.is_type(seg, "newline") {
                        return found_terminator;
                    } else if arena.is_code(seg) {
                        return false;
                    }
                }
            }
            WorkingElement::Point(p) => {
                for seg in &p.segs {
                    match seg {
                        PointSeg::SyntheticNewline => return found_terminator,
                        PointSeg::SyntheticWhitespace(_) => {}
                        PointSeg::Existing(id) => {
                            if arena.is_type(*id, "statement_terminator") {
                                found_terminator = true;
                            } else if arena.is_type(*id, "newline") {
                                return found_terminator;
                            } else if arena.is_code(*id) {
                                return false;
                            }
                        }
                    }
                }
            }
        }
    }
    found_terminator
}

/// `reindent._match_indents`.
/// Keys are scaled by 100: integer indents are `balance * 100`, fractional
/// rebreak points are `balance * 100 + 50 + priority`.
fn match_indents(
    arena: &Arena,
    seq: &ReflowSequence,
    line_elements: &[WorkingElement],
    rebreak_priorities: &HashMap<usize, i32>,
    newline_idx: usize,
    implicit_indents: &str,
) -> BTreeMap<i32, Vec<usize>> {
    let mut balance = 0i32;
    let mut matched_indents: BTreeMap<i32, Vec<usize>> = BTreeMap::new();
    let mut implicit_indent_points: HashSet<usize> = HashSet::new();

    let line_start = newline_idx + 1 - line_elements.len();
    for (idx, elem) in line_elements.iter().enumerate() {
        let WorkingElement::Point(p) = elem else {
            continue;
        };
        let e_idx = line_start + idx;
        if !p.stats.implicit_indents.is_empty() {
            implicit_indent_points.insert(e_idx);
        }
        let (new_balance, nmi) = increment_balance(balance, &p.stats, e_idx);
        balance = new_balance;
        if is_point_before_final_statement_terminator(arena, seq, line_elements, idx) {
            continue;
        }
        for (b, idx_val) in nmi {
            matched_indents.entry(b).or_default().push(idx_val);
        }
        if let Some(&priority) = rebreak_priorities.get(&idx) {
            matched_indents
                .entry(balance * 100 + 50 + priority)
                .or_default()
                .push(e_idx);
        }
    }

    matched_indents.retain(|_, indices| indices.as_slice() != [newline_idx]);

    if implicit_indents != "forbid" {
        matched_indents.retain(|_, indices| {
            indices
                .iter()
                .any(|&idx| idx != newline_idx && !implicit_indent_points.contains(&idx))
        });
    }

    matched_indents
}

/// `reindent._fix_long_line_with_comment`.
#[allow(clippy::too_many_arguments)]
fn fix_long_line_with_comment(
    arena: &Arena,
    seq: &ReflowSequence,
    elem_buffer: &mut [WorkingElement],
    line_start: usize,
    last_elem_idx: usize,
    first_seg: NodeId,
    comment_seg: NodeId,
    current_indent: &str,
    line_length_limit: usize,
    last_indent_idx: Option<usize>,
    trailing_comments: &str,
) -> Option<Vec<ReflowFix>> {
    let comment_raw = arena.leaf_raw(comment_seg);
    if comment_raw.contains("noqa") {
        return Some(Vec::new());
    }
    if comment_raw.chars().count() + current_indent.chars().count() > line_length_limit {
        return Some(Vec::new());
    }
    if trailing_comments != "after" && trailing_comments != "before" {
        return None;
    }
    if !is_literal(arena, comment_seg) {
        return Some(Vec::new());
    }

    if trailing_comments == "after" {
        let WorkingElement::Point(anchor_point) = &elem_buffer[last_elem_idx - 1] else {
            return None;
        };
        let (results, new_point) =
            anchor_point.indent_to(arena, current_indent, Some(comment_seg), None)?;
        elem_buffer[last_elem_idx - 1] = WorkingElement::Point(new_point);
        return Some(results.into_iter().flat_map(|r| r.fixes).collect());
    }

    let mut fixes = vec![ReflowFix {
        kind: FixKind::Delete,
        fix_anchor: comment_seg,
        edits: Vec::new(),
    }];
    let WorkingElement::Point(prev_pt) = &elem_buffer[last_elem_idx - 1] else {
        return None;
    };
    for seg in &prev_pt.segs {
        if seg.is_whitespace(arena) {
            let PointSeg::Existing(ws_id) = *seg else {
                return None;
            };
            fixes.push(ReflowFix {
                kind: FixKind::Delete,
                fix_anchor: ws_id,
                edits: Vec::new(),
            });
        }
    }

    let (new_point, anchor, create_edits) = if let Some(li) = last_indent_idx {
        let mut new_segs = vec![PointSeg::SyntheticNewline];
        let mut edits = vec![EditPiece::Existing(comment_seg), EditPiece::NewNewline];
        if !current_indent.is_empty() {
            new_segs.push(PointSeg::SyntheticWhitespace(current_indent.to_string()));
            edits.push(EditPiece::NewWhitespace(current_indent.to_string()));
        }
        let anchor = elem_buffer.get(li + 1)?.first_existing_segment(seq)?;
        (
            WorkingPoint {
                segs: new_segs,
                stats: IndentStats::default(),
            },
            anchor,
            edits,
        )
    } else {
        (
            WorkingPoint {
                segs: vec![PointSeg::SyntheticNewline],
                stats: IndentStats::default(),
            },
            first_seg,
            vec![EditPiece::Existing(comment_seg), EditPiece::NewNewline],
        )
    };

    fixes.push(ReflowFix {
        kind: FixKind::CreateBefore,
        fix_anchor: anchor,
        edits: create_edits,
    });

    // Reorder `elem_buffer[line_start..=last_elem_idx]` to match Python:
    // `[comment_block, new_point] + line_buffer[:-2]`.
    let comment_elem = elem_buffer[last_elem_idx].clone();
    let kept_prefix: Vec<WorkingElement> = elem_buffer[line_start..last_elem_idx - 1].to_vec();
    elem_buffer[line_start] = comment_elem;
    elem_buffer[line_start + 1] = WorkingElement::Point(new_point);
    for (offset, elem) in kept_prefix.into_iter().enumerate() {
        elem_buffer[line_start + 2 + offset] = elem;
    }

    Some(fixes)
}

/// `reindent._is_comma_break`.
fn is_comma_break(
    arena: &Arena,
    seq: &ReflowSequence,
    elements: &[WorkingElement],
    e_idx: usize,
) -> bool {
    elements[e_idx - 1].is_type(arena, seq, "comma")
        || elements[e_idx + 1].is_type(arena, seq, "comma")
}

/// `reindent._fill_breaks`.
#[allow(clippy::too_many_arguments)]
fn fill_breaks(
    arena: &Arena,
    seq: &ReflowSequence,
    elements: &[WorkingElement],
    target_breaks: &[usize],
    line_start: usize,
    line_end: usize,
    first_indent: &str,
    next_indent: &str,
    line_length_limit: usize,
) -> Vec<usize> {
    let mut chosen = Vec::new();
    let mut start_idx = line_start;
    let mut indent_len = first_indent.chars().count();
    let mut idx = 0usize;
    while idx < target_breaks.len() {
        let group_len =
            if idx + 1 < target_breaks.len() && target_breaks[idx + 1] == target_breaks[idx] + 2 {
                2
            } else {
                1
            };
        let group = &target_breaks[idx..idx + group_len];
        idx += group_len;
        let next_idx = if idx < target_breaks.len() {
            target_breaks[idx]
        } else {
            line_end
        };
        if indent_len + source_char_len(arena, seq, &elements[start_idx..next_idx], false)
            > line_length_limit
        {
            chosen.extend_from_slice(group);
            start_idx = group[group.len() - 1] + 1;
            indent_len = next_indent.chars().count();
        }
    }
    chosen
}

/// `reindent._fix_long_line_with_fractional_targets`.
fn fix_long_line_with_fractional_targets(
    arena: &Arena,
    seq: &ReflowSequence,
    elem_buffer: &mut [WorkingElement],
    target_breaks: &[usize],
    desired_indent: &str,
) -> Option<Vec<ReflowFix>> {
    let mut fixes = Vec::new();
    for &e_idx in target_breaks {
        let after = elem_buffer[e_idx - 1].last_existing_segment(seq)?;
        let before = elem_buffer[e_idx + 1].first_existing_segment(seq)?;
        let WorkingElement::Point(pt) = &elem_buffer[e_idx] else {
            return None;
        };
        let (new_results, new_point) =
            pt.indent_to(arena, desired_indent, Some(before), Some(after))?;
        elem_buffer[e_idx] = WorkingElement::Point(new_point);
        for res in new_results {
            fixes.extend(res.fixes);
        }
    }
    Some(fixes)
}

/// `reindent._fix_long_line_with_integer_targets`.
fn fix_long_line_with_integer_targets(
    arena: &Arena,
    seq: &ReflowSequence,
    elem_buffer: &mut [WorkingElement],
    target_breaks: &[usize],
    line_length_limit: usize,
    inner_indent: &str,
    outer_indent: &str,
) -> Option<Vec<ReflowFix>> {
    let mut purge_before = 0usize;
    for &e_idx in target_breaks {
        let Some(next_seg) = elem_buffer[e_idx + 1].first_existing_segment(seq) else {
            break;
        };
        let Some(pm) = arena.pos_marker_ref(next_seg) else {
            break;
        };
        if pm.working_line_pos > line_length_limit {
            break;
        }
        let WorkingElement::Point(pt) = &elem_buffer[e_idx] else {
            return None;
        };
        if pt.stats.trough < 0 {
            continue;
        }
        purge_before = e_idx;
    }

    let mut fixes = Vec::new();
    for &e_idx in target_breaks {
        if e_idx < purge_before {
            continue;
        }
        let WorkingElement::Point(pt) = &elem_buffer[e_idx] else {
            return None;
        };
        let indent_stats = pt.stats.clone();
        let new_indent = if indent_stats.impulse < 0 {
            if elem_buffer[e_idx + 1].is_type(arena, seq, "statement_terminator")
                || elem_buffer[e_idx + 1].is_type(arena, seq, "comma")
            {
                break;
            }
            outer_indent
        } else {
            inner_indent
        };

        let after = elem_buffer[e_idx - 1].last_existing_segment(seq)?;
        let before = elem_buffer[e_idx + 1].first_existing_segment(seq)?;
        let WorkingElement::Point(pt) = &elem_buffer[e_idx] else {
            return None;
        };
        let (new_results, new_point) =
            pt.indent_to(arena, new_indent, Some(before), Some(after))?;
        elem_buffer[e_idx] = WorkingElement::Point(new_point);
        for res in new_results {
            fixes.extend(res.fixes);
        }

        if indent_stats.trough < 0 {
            break;
        }
    }

    Some(fixes)
}

/// `reindent._is_templated_safe_break`.
fn is_templated_safe_break(
    arena: &Arena,
    seq: &ReflowSequence,
    elements: &[WorkingElement],
    e_idx: usize,
) -> bool {
    let before_literal = if e_idx > 0 {
        elements[e_idx - 1]
            .last_existing_segment(seq)
            .is_none_or(|seg| is_literal(arena, seg))
    } else {
        true
    };
    let after_literal = if e_idx + 1 < elements.len() {
        elements[e_idx + 1]
            .first_existing_segment(seq)
            .is_none_or(|seg| is_literal(arena, seg))
    } else {
        true
    };
    before_literal || after_literal
}

/// Exact match for Python's `_URL_COMMENT_RE = re.compile(r"[a-z][a-z0-9+.-]*://\S+", re.IGNORECASE)`.
fn is_url_comment(s: &str) -> bool {
    let Some((scheme, rest)) = s.split_once("://") else {
        return false;
    };
    let mut scheme_bytes = scheme.bytes();
    let Some(first) = scheme_bytes.next() else {
        return false;
    };
    if !first.is_ascii_alphabetic() {
        return false;
    }
    if !scheme_bytes.all(|b| b.is_ascii_alphanumeric() || matches!(b, b'+' | b'.' | b'-')) {
        return false;
    }
    !rest.is_empty() && !rest.chars().any(char::is_whitespace)
}

/// `ReflowSequence.break_long_lines()` + `Rule_LT05` post-filters.
/// Returns `None` on unsupported configs or edge cases that require Python.
pub(crate) fn break_long_lines(
    arena: &Arena,
    config: &ReflowConfig,
    seq: &ReflowSequence,
    ignore_comment_lines: bool,
    ignore_url_comment_lines: bool,
    ignore_comment_clauses: bool,
) -> Option<Vec<ReflowLintResult>> {
    if config.max_line_length <= 0 {
        return Some(Vec::new());
    }
    if seq.elements.is_empty() {
        return Some(Vec::new());
    }

    let line_length_limit = config.max_line_length as usize;
    let single_indent = config.construct_single_indent()?;

    let mut elem_buffer: Vec<WorkingElement> = seq
        .elements
        .iter()
        .enumerate()
        .map(|(idx, elem)| match elem {
            ReflowElement::Block(_) => WorkingElement::Block(idx),
            ReflowElement::Point(p) => WorkingElement::Point(WorkingPoint::from_point(p)),
        })
        .collect();

    let mut results: Vec<ReflowLintResult> = Vec::new();
    let mut line_start: Option<usize> = None;
    let mut last_indent_idx: Option<usize> = None;

    for i in 0..elem_buffer.len() {
        let is_line_end = match &elem_buffer[i] {
            WorkingElement::Point(pt) => {
                elem_buffer
                    .get(i + 1)
                    .is_some_and(|next| next.is_type(arena, seq, "end_of_file"))
                    || pt.has_untemplated_newline(arena)
            }
            WorkingElement::Block(_) => false,
        };

        if !is_line_end {
            line_start.get_or_insert(i);
            continue;
        }

        let Some(start) = line_start else {
            // Empty line buffer; matches Python's `if not line_buffer: continue`
            // (notably does NOT update `last_indent_idx`).
            continue;
        };

        let current_indent = if last_indent_idx.is_some() {
            deduce_line_current_indent(arena, &elem_buffer, last_indent_idx)?
        } else {
            String::new()
        };

        let char_len = source_char_len(arena, seq, &elem_buffer[start..i], true);
        let line_len = current_indent.chars().count() + char_len;
        let first_seg = elem_buffer[start].first_existing_segment(seq)?;

        if line_len > line_length_limit {
            let spans = identify_rebreak_spans(arena, seq, &elem_buffer[start..=i + 1]);
            let priorities = rebreak_priorities(arena, &spans)?;
            let matched_indents = match_indents(
                arena,
                seq,
                &elem_buffer[start..=i],
                &priorities,
                i,
                &config.implicit_indents,
            );

            let desc = format!("Line is too long ({line_len} > {line_length_limit}).");
            let mut defer_to_fix = false;

            let rendered_len = current_indent.chars().count()
                + source_char_len(arena, seq, &elem_buffer[start..i], false);

            let fixes = if rendered_len <= line_length_limit {
                defer_to_fix = true;
                Vec::new()
            } else if i - start > 1
                && elem_buffer[i - 1]
                    .last_existing_segment(seq)
                    .is_some_and(|seg| arena.is_type(seg, "inline_comment"))
            {
                let comment_seg = elem_buffer[i - 1].last_existing_segment(seq)?;
                fix_long_line_with_comment(
                    arena,
                    seq,
                    &mut elem_buffer,
                    start,
                    i - 1,
                    first_seg,
                    comment_seg,
                    &current_indent,
                    line_length_limit,
                    last_indent_idx,
                    &config.trailing_comments,
                )?
            } else if matched_indents.is_empty() {
                Vec::new()
            } else {
                let (&target_balance, raw_breaks) = matched_indents.iter().next()?;
                let mut desired_indent = current_indent.clone();
                if target_balance >= 100 {
                    desired_indent.push_str(&single_indent);
                }

                let mut target_breaks: Vec<usize> = raw_breaks
                    .iter()
                    .copied()
                    .filter(|&e_idx| {
                        e_idx != i && is_templated_safe_break(arena, seq, &elem_buffer, e_idx)
                    })
                    .collect();

                if target_breaks.is_empty() {
                    Vec::new()
                } else if target_balance % 100 == 0 {
                    fix_long_line_with_integer_targets(
                        arena,
                        seq,
                        &mut elem_buffer,
                        &target_breaks,
                        line_length_limit,
                        &desired_indent,
                        &current_indent,
                    )?
                } else {
                    if config.list_wrapping == "fill"
                        && target_breaks
                            .iter()
                            .all(|&e_idx| is_comma_break(arena, seq, &elem_buffer, e_idx))
                    {
                        target_breaks = fill_breaks(
                            arena,
                            seq,
                            &elem_buffer,
                            &target_breaks,
                            start,
                            i,
                            &current_indent,
                            &desired_indent,
                            line_length_limit,
                        );
                    }
                    fix_long_line_with_fractional_targets(
                        arena,
                        seq,
                        &mut elem_buffer,
                        &target_breaks,
                        &desired_indent,
                    )?
                }
            };

            results.push(ReflowLintResult {
                anchor: first_seg,
                description: desc,
                fixes,
                defer_to_fix,
            });
        }

        line_start = None;
        last_indent_idx = Some(i);
    }

    if !results.is_empty() && ignore_url_comment_lines {
        if let Some(first_pm) = seq
            .depth_map
            .iter()
            .find_map(|&(id, _)| arena.pos_marker_ref(id))
        {
            let source_lines: Vec<&str> = first_pm.templated_file.source_str.split('\n').collect();
            let templated_lines: Vec<&str> =
                first_pm.templated_file.templated_str.split('\n').collect();
            let mut url_comment_lines: HashSet<usize> = HashSet::new();
            for &(seg, _) in &seq.depth_map {
                if !arena.is_type(seg, "inline_comment") {
                    continue;
                }
                let pm = arena.pos_marker_ref(seg)?;
                if !pm.is_literal() {
                    continue;
                }
                let raw = arena.leaf_raw(seg);
                let mut comment_content = raw;
                if let Some(trim_start) = arena.trim_start_arc(seg) {
                    for prefix in trim_start.iter() {
                        if let Some(stripped) = comment_content.strip_prefix(prefix.as_str()) {
                            comment_content = stripped;
                            break;
                        }
                    }
                }
                let raw_trimmed = raw.trim();
                let (src_line_no, _) = pm.source_position();
                let (tmpl_line_no, _) = pm.templated_position();
                let src_matches = src_line_no
                    .checked_sub(1)
                    .and_then(|idx| source_lines.get(idx))
                    .is_some_and(|line| line.trim() == raw_trimmed);
                let tmpl_matches = tmpl_line_no
                    .checked_sub(1)
                    .and_then(|idx| templated_lines.get(idx))
                    .is_some_and(|line| line.trim() == raw_trimmed);
                if src_matches && tmpl_matches && is_url_comment(comment_content.trim()) {
                    url_comment_lines.insert(pm.working_line_no);
                }
            }
            if !url_comment_lines.is_empty() {
                let mut filtered = Vec::with_capacity(results.len());
                for res in results {
                    let line_no = arena.pos_marker_ref(res.anchor)?.working_line_no;
                    if !url_comment_lines.contains(&line_no) {
                        filtered.push(res);
                    }
                }
                results = filtered;
            }
        }
    }

    if !results.is_empty() && (ignore_comment_lines || ignore_comment_clauses) {
        let leaf_idx = seq.leaf_index_map();

        if ignore_comment_lines {
            let mut filtered = Vec::with_capacity(results.len());
            for res in results {
                if arena.is_type(res.anchor, "comment") {
                    continue;
                }
                let anchor_line = arena.pos_marker_ref(res.anchor)?.working_line_no;
                let &raw_idx = leaf_idx.get(&res.anchor)?;
                let mut has_comment = false;
                for &(seg, _) in &seq.depth_map[raw_idx..] {
                    let seg_line = arena.pos_marker_ref(seg)?.working_line_no;
                    if seg_line != anchor_line {
                        break;
                    }
                    if arena.is_type(seg, "comment")
                        || (arena.is_type(seg, "placeholder")
                            && arena.block_type(seg).as_deref() == Some("comment"))
                    {
                        has_comment = true;
                        break;
                    }
                }
                if !has_comment {
                    filtered.push(res);
                }
            }
            results = filtered;
        }

        if ignore_comment_clauses {
            let mut filtered = Vec::with_capacity(results.len());
            for res in results {
                let anchor_line = arena.pos_marker_ref(res.anchor)?.working_line_no;
                let &raw_idx = leaf_idx.get(&res.anchor)?;
                let mut purge = false;
                'seg_loop: for (seg, depth_info) in &seq.depth_map[raw_idx..] {
                    let seg_line = arena.pos_marker_ref(*seg)?.working_line_no;
                    if seg_line != anchor_line {
                        break;
                    }
                    for &ancestor in depth_info.stack.iter() {
                        if arena.is_type(ancestor, "comment_clause")
                            || arena.is_type(ancestor, "comment_equals_clause")
                        {
                            let line_pos = arena.pos_marker_ref(ancestor)?.working_line_pos;
                            if (line_pos as isize) < config.max_line_length {
                                purge = true;
                                break 'seg_loop;
                            }
                        }
                    }
                }
                if !purge {
                    filtered.push(res);
                }
            }
            results = filtered;
        }
    }

    Some(results)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn is_url_comment_matches_python_regex() {
        assert!(is_url_comment("https://example.com/a/long/path"));
        assert!(is_url_comment("ftp://example.com/a/long/path"));
        assert!(is_url_comment("Git+ssh.v2-test://example.com/repo"));
        assert!(!is_url_comment("See https://example.com/a/long/path"));
        assert!(!is_url_comment("https://example.com/a/long/path docs"));
        assert!(!is_url_comment("https://a.com https://b.com"));
        assert!(!is_url_comment("# https://example.com/a/long/path"));
        assert!(!is_url_comment("mailto:long.address@example.com"));
        assert!(!is_url_comment("://example.com"));
        assert!(!is_url_comment("1http://example.com"));
        assert!(!is_url_comment("https://"));
    }

    #[test]
    fn covered_intervals_handles_overlaps_and_out_of_order_slices() {
        let mut cov = CoveredIntervals::default();
        assert_eq!(cov.uncovered_len(10, 15), 5);
        cov.mark(10, 15);
        // Overlapping outer slice (e.g. Jinja tag inside a comment).
        assert_eq!(cov.uncovered_len(5, 20), 10);
        cov.mark(5, 20);
        assert_eq!(cov.uncovered_len(5, 20), 0);
        assert_eq!(cov.uncovered_len(20, 25), 5);
        cov.mark(20, 25);
        assert_eq!(cov.intervals, vec![(5, 25)]);
    }

    #[test]
    fn increment_balance_matches_python_doctests() {
        // Positive indent: (0, IndentStats(1, 0), 7) -> (1, {1.0: [7]})
        let (bal, matched) = increment_balance(
            0,
            &IndentStats {
                impulse: 1,
                trough: 0,
                implicit_indents: Vec::new(),
            },
            7,
        );
        assert_eq!(bal, 1);
        assert_eq!(matched, vec![(100, 7)]);

        // Negative indent: (3, IndentStats(-1, -1), 11) -> (2, {3.0: [11]})
        let (bal, matched) = increment_balance(
            3,
            &IndentStats {
                impulse: -1,
                trough: -1,
                implicit_indents: Vec::new(),
            },
            11,
        );
        assert_eq!(bal, 2);
        assert_eq!(matched, vec![(300, 11)]);

        // Double negative: (3, IndentStats(-2, -2), 16) -> (1, {3.0: [16], 2.0: [16]})
        let (bal, matched) = increment_balance(
            3,
            &IndentStats {
                impulse: -2,
                trough: -2,
                implicit_indents: Vec::new(),
            },
            16,
        );
        assert_eq!(bal, 1);
        assert_eq!(matched, vec![(300, 16), (200, 16)]);

        // Dip: (3, IndentStats(0, -1), 21) -> (3, {3.0: [21]})
        let (bal, matched) = increment_balance(
            3,
            &IndentStats {
                impulse: 0,
                trough: -1,
                implicit_indents: Vec::new(),
            },
            21,
        );
        assert_eq!(bal, 3);
        assert_eq!(matched, vec![(300, 21)]);
    }
}
