//! LT02 (`layout.indent`) — Rust-native indentation linting for plain SQL.
//!
//! Mirrors `src/sqlfluff/utils/reflow/reindent.py` (`lint_indent_points`) and
//! `ReflowPoint.indent_to` for untemplated SQL. Templated files (any non-literal
//! `PositionMarker`, `placeholder`, or `template_loop` segment) return `None`
//! so Python's full template-revision passes handle them.

use std::collections::{BTreeSet, HashMap, HashSet};

use sqlfluffrs_parser::{Arena, NodeId};

use super::config::ReflowConfig;
use super::elements::{IndentStats, ReflowBlock, ReflowElement, ReflowPoint};
use super::helpers::{
    consumed_whitespace, has_templated_segments, is_literal, py_repr, EditPiece, FixKind,
    ReflowFix, ReflowLintResult,
};
use super::sequence::ReflowSequence;

/// Segment inside a mutable working `ReflowPoint` during a reflow pass.
#[derive(Clone, Debug)]
pub(super) enum PointSeg {
    Existing(NodeId),
    SyntheticWhitespace(String),
    SyntheticNewline,
}

impl PointSeg {
    pub(super) fn is_whitespace(&self, arena: &Arena) -> bool {
        match self {
            PointSeg::Existing(id) => arena.is_type(*id, "whitespace"),
            PointSeg::SyntheticWhitespace(_) => true,
            PointSeg::SyntheticNewline => false,
        }
    }

    pub(super) fn is_newline(&self, arena: &Arena) -> bool {
        match self {
            PointSeg::Existing(id) => arena.is_type(*id, "newline"),
            PointSeg::SyntheticNewline => true,
            PointSeg::SyntheticWhitespace(_) => false,
        }
    }

    pub(super) fn raw<'a>(&'a self, arena: &'a Arena) -> &'a str {
        match self {
            PointSeg::Existing(id) => arena.leaf_raw(*id),
            PointSeg::SyntheticWhitespace(s) => s.as_str(),
            PointSeg::SyntheticNewline => "\n",
        }
    }
}

/// Mutable working copy of a `ReflowPoint` in `elem_buffer`.
#[derive(Clone)]
pub(super) struct WorkingPoint {
    pub(super) segs: Vec<PointSeg>,
    pub(super) stats: IndentStats,
}

impl WorkingPoint {
    pub(super) fn from_point(p: &ReflowPoint) -> Self {
        Self {
            segs: p.segments.iter().copied().map(PointSeg::Existing).collect(),
            stats: p.indent_stats(),
        }
    }

    pub(super) fn empty() -> Self {
        Self {
            segs: Vec::new(),
            stats: IndentStats::default(),
        }
    }

    pub(super) fn num_newlines(&self, arena: &Arena) -> usize {
        self.segs
            .iter()
            .filter(|s| match s {
                PointSeg::SyntheticNewline => true,
                PointSeg::SyntheticWhitespace(_) => false,
                PointSeg::Existing(id) => {
                    arena.is_type(*id, "newline")
                        || consumed_whitespace(arena, *id).is_some_and(|src| src.contains('\n'))
                }
            })
            .count()
    }

    pub(super) fn has_untemplated_newline(&self, arena: &Arena) -> bool {
        self.segs.iter().any(|s| match s {
            PointSeg::SyntheticNewline => true,
            PointSeg::SyntheticWhitespace(_) => false,
            PointSeg::Existing(id) => {
                (arena.is_type(*id, "newline") && is_literal(arena, *id))
                    || consumed_whitespace(arena, *id).is_some_and(|src| src.contains('\n'))
            }
        })
    }

    /// `ReflowPoint._get_indent_segment` for plain, synthetic, and consumed-placeholder segments.
    /// Returns the index in `self.segs` of the indent segment (if any).
    pub(super) fn get_indent_segment_idx(&self, arena: &Arena) -> Option<usize> {
        let mut indent_idx: Option<usize> = None;
        for (i, seg) in self.segs.iter().enumerate().rev() {
            if let PointSeg::Existing(id) = seg {
                if !is_literal(arena, *id) {
                    continue;
                }
            }
            if seg.is_newline(arena) {
                return indent_idx;
            } else if seg.is_whitespace(arena) {
                indent_idx = Some(i);
            } else if let PointSeg::Existing(id) = seg {
                if consumed_whitespace(arena, *id).is_some_and(|src| src.contains('\n')) {
                    return Some(i);
                }
            }
        }
        None
    }

    /// `ReflowPoint.indent_to` (non-placeholder branches; returns `None` for
    /// placeholder `SourceFix` or unsupported synthetic anchor cases so Python handles them).
    pub(super) fn indent_to(
        &self,
        arena: &Arena,
        desired_indent: &str,
        before: Option<NodeId>,
        after: Option<NodeId>,
    ) -> Option<(Vec<ReflowLintResult>, WorkingPoint)> {
        let indent_idx = self.get_indent_segment_idx(arena);

        if let Some(idx) = indent_idx {
            if let PointSeg::Existing(id) = self.segs[idx] {
                if arena.is_type(id, "placeholder") {
                    // Placeholder SourceFix handling stays in Python.
                    return None;
                }
            }
        }

        if self.num_newlines(arena) > 0 {
            if let Some(idx) = indent_idx {
                let seg = &self.segs[idx];
                if seg.raw(arena) == desired_indent {
                    return Some((Vec::new(), self.clone()));
                }
                let PointSeg::Existing(seg_id) = *seg else {
                    return None;
                };
                if desired_indent.is_empty() {
                    let mut new_segs = self.segs.clone();
                    new_segs.remove(idx);
                    return Some((
                        vec![ReflowLintResult::new(
                            seg_id,
                            "Line should not be indented.".to_string(),
                            vec![ReflowFix {
                                kind: FixKind::Delete,
                                fix_anchor: seg_id,
                                edits: Vec::new(),
                            }],
                        )],
                        WorkingPoint {
                            segs: new_segs,
                            stats: self.stats.clone(),
                        },
                    ));
                }

                let mut new_segs = self.segs.clone();
                new_segs[idx] = PointSeg::SyntheticWhitespace(desired_indent.to_string());
                return Some((
                    vec![ReflowLintResult::new(
                        seg_id,
                        format!("Expected {}.", indent_description(desired_indent)?),
                        vec![ReflowFix {
                            kind: FixKind::Replace,
                            fix_anchor: seg_id,
                            edits: vec![EditPiece::EditTarget(desired_indent.to_string())],
                        }],
                    )],
                    WorkingPoint {
                        segs: new_segs,
                        stats: self.stats.clone(),
                    },
                ));
            } else {
                if desired_indent.is_empty() {
                    return Some((Vec::new(), self.clone()));
                }
                let Some((nl_idx, _)) =
                    self.segs
                        .iter()
                        .enumerate()
                        .rev()
                        .find(|(_, seg)| match seg {
                            PointSeg::Existing(id) => {
                                arena.is_type(*id, "newline") && is_literal(arena, *id)
                            }
                            PointSeg::SyntheticNewline => true,
                            PointSeg::SyntheticWhitespace(_) => false,
                        })
                else {
                    // Every newline is templated, so there's no line start in
                    // the source to indent.
                    return Some((Vec::new(), self.clone()));
                };
                let PointSeg::Existing(nl_id) = self.segs[nl_idx] else {
                    return None;
                };
                let anchor = before.unwrap_or(nl_id);
                let mut new_segs = self.segs.clone();
                new_segs.insert(
                    nl_idx + 1,
                    PointSeg::SyntheticWhitespace(desired_indent.to_string()),
                );
                return Some((
                    vec![ReflowLintResult::new(
                        anchor,
                        format!("Expected {}.", indent_description(desired_indent)?),
                        vec![ReflowFix {
                            kind: FixKind::Replace,
                            fix_anchor: nl_id,
                            edits: vec![
                                EditPiece::Existing(nl_id),
                                EditPiece::NewWhitespace(desired_indent.to_string()),
                            ],
                        }],
                    )],
                    WorkingPoint {
                        segs: new_segs,
                        stats: self.stats.clone(),
                    },
                ));
            }
        }

        // No newline currently in this point.
        // Python iterates `reversed(self.segments)` without breaking, which picks
        // the first whitespace segment in forward order.
        let ws_idx = self
            .segs
            .iter()
            .enumerate()
            .find(|(_, seg)| seg.is_whitespace(arena))
            .map(|(i, _)| i);

        let desc_indent = indent_description(desired_indent)?;
        match ws_idx {
            None => {
                let mut edit_pieces = vec![EditPiece::NewNewline];
                let mut new_segs = vec![PointSeg::SyntheticNewline];
                if !desired_indent.is_empty() {
                    edit_pieces.push(EditPiece::NewWhitespace(desired_indent.to_string()));
                    new_segs.push(PointSeg::SyntheticWhitespace(desired_indent.to_string()));
                }
                let (fix, description, anchor) = if let Some(b) = before {
                    let before_raw = if arena.is_type(b, "placeholder") {
                        arena.source_str(b).unwrap_or("")
                    } else {
                        arena.leaf_raw(b)
                    };
                    (
                        ReflowFix {
                            kind: FixKind::CreateBefore,
                            fix_anchor: b,
                            edits: edit_pieces,
                        },
                        format!(
                            "Expected line break and {} before {}.",
                            desc_indent,
                            py_repr(before_raw)
                        ),
                        b,
                    )
                } else if let Some(a) = after {
                    // Python's indent_to sets anchor = before (which is None here),
                    // so decline to Python if before is missing.
                    let _ = a;
                    return None;
                } else {
                    return None;
                };
                Some((
                    vec![ReflowLintResult::new(anchor, description, vec![fix])],
                    WorkingPoint {
                        segs: new_segs,
                        stats: IndentStats::default(),
                    },
                ))
            }
            Some(idx) => {
                let PointSeg::Existing(ws_id) = self.segs[idx] else {
                    return None;
                };
                let (edit_pieces, replacement_point_segs) = if desired_indent.is_empty() {
                    (
                        vec![EditPiece::NewNewline],
                        vec![PointSeg::SyntheticNewline],
                    )
                } else {
                    (
                        vec![
                            EditPiece::NewNewline,
                            EditPiece::EditTarget(desired_indent.to_string()),
                        ],
                        vec![
                            PointSeg::SyntheticNewline,
                            PointSeg::SyntheticWhitespace(desired_indent.to_string()),
                        ],
                    )
                };
                let description = if let Some(b) = before {
                    format!(
                        "Expected line break and {} before {}.",
                        desc_indent,
                        py_repr(arena.leaf_raw(b))
                    )
                } else if let Some(a) = after {
                    format!(
                        "Expected line break and {} after {}.",
                        desc_indent,
                        py_repr(arena.leaf_raw(a))
                    )
                } else {
                    format!("Expected line break and {desc_indent}.")
                };
                let mut new_segs = Vec::with_capacity(self.segs.len() + 1);
                new_segs.extend_from_slice(&self.segs[..idx]);
                new_segs.extend(replacement_point_segs);
                new_segs.extend_from_slice(&self.segs[idx + 1..]);
                Some((
                    vec![ReflowLintResult::new(
                        ws_id,
                        description,
                        vec![ReflowFix {
                            kind: FixKind::Replace,
                            fix_anchor: ws_id,
                            edits: edit_pieces,
                        }],
                    )],
                    WorkingPoint {
                        segs: new_segs,
                        stats: self.stats.clone(),
                    },
                ))
            }
        }
    }
}

/// `elements._indent_description`.
fn indent_description(indent: &str) -> Option<String> {
    if indent.is_empty() {
        Some("no indent".to_string())
    } else if indent.contains(' ') && indent.contains('\t') {
        Some("mixed indent".to_string())
    } else if indent.starts_with(' ') && indent.bytes().all(|b| b == b' ') {
        Some(format!("indent of {} spaces", indent.len()))
    } else if indent.starts_with('\t') && indent.bytes().all(|b| b == b'\t') {
        Some(format!("indent of {} tabs", indent.len()))
    } else {
        None
    }
}

#[derive(Clone)]
pub(super) enum WorkingElement {
    Block(usize), // index into original `seq.elements`
    Point(WorkingPoint),
}

impl WorkingElement {
    pub(super) fn first_existing_segment(&self, seq: &ReflowSequence) -> Option<NodeId> {
        match self {
            WorkingElement::Block(orig_idx) => seq.elements[*orig_idx].first_segment(),
            WorkingElement::Point(p) => p.segs.first().and_then(|s| match s {
                PointSeg::Existing(id) => Some(*id),
                _ => None,
            }),
        }
    }

    pub(super) fn last_existing_segment(&self, seq: &ReflowSequence) -> Option<NodeId> {
        match self {
            WorkingElement::Block(orig_idx) => seq.elements[*orig_idx].first_segment(),
            WorkingElement::Point(p) => p.segs.last().and_then(|s| match s {
                PointSeg::Existing(id) => Some(*id),
                _ => None,
            }),
        }
    }

    pub(super) fn is_type(&self, arena: &Arena, seq: &ReflowSequence, target: &str) -> bool {
        match self {
            WorkingElement::Block(orig_idx) => seq.elements[*orig_idx].is_type(arena, target),
            WorkingElement::Point(p) => p.segs.iter().any(|s| match s {
                PointSeg::Existing(id) => arena.is_type(*id, target),
                PointSeg::SyntheticWhitespace(_) => target == "whitespace",
                PointSeg::SyntheticNewline => target == "newline",
            }),
        }
    }
}

/// Python's `_IndentPoint`.
#[derive(Clone, Debug)]
struct IndentPoint {
    idx: usize,
    indent_impulse: i32,
    indent_trough: i32,
    initial_indent_balance: i32,
    last_line_break_idx: Option<usize>,
    is_line_break: bool,
    untaken_indents: Vec<i32>,
}

impl IndentPoint {
    fn closing_indent_balance(&self) -> i32 {
        self.initial_indent_balance + self.indent_impulse
    }
}

/// Python's `_IndentLine`.
#[derive(Clone, Debug)]
struct IndentLine {
    initial_indent_balance: i32,
    indent_points: Vec<IndentPoint>,
}

impl IndentLine {
    fn from_points(indent_points: Vec<IndentPoint>) -> Self {
        // Mirrors Python's `if indent_points[-1].last_line_break_idx:`
        // (falsy for both `None` and `Some(0)`).
        let starting_balance = match indent_points.last().and_then(|p| p.last_line_break_idx) {
            Some(i) if i != 0 => indent_points[0].closing_indent_balance(),
            _ => 0,
        };
        Self {
            initial_indent_balance: starting_balance,
            indent_points,
        }
    }

    fn element_range(&self) -> std::ops::Range<usize> {
        let end = self.indent_points.last().map_or(0, |p| p.idx);
        let start = if self
            .indent_points
            .last()
            .is_none_or(|p| p.last_line_break_idx.is_none())
        {
            0
        } else {
            self.indent_points[0].idx
        };
        start..end
    }

    fn iter_blocks<'a>(&self, seq: &'a ReflowSequence) -> impl Iterator<Item = &'a ReflowBlock> {
        seq.elements[self.element_range()]
            .iter()
            .filter_map(|e| match e {
                ReflowElement::Block(b) => Some(&**b),
                ReflowElement::Point(_) => None,
            })
    }

    fn is_all_comments(&self, arena: &Arena, seq: &ReflowSequence) -> bool {
        let mut saw_any = false;
        for block in self.iter_blocks(seq) {
            saw_any = true;
            if !arena.is_type(block.segment, "comment") {
                return false;
            }
        }
        saw_any
    }

    fn desired_indent_units(&self, forced_indents: &[i32]) -> i32 {
        let first = &self.indent_points[0];
        let relevant_untaken_count = if first.indent_trough != 0 {
            let cutoff = self.initial_indent_balance - (first.indent_impulse - first.indent_trough);
            first
                .untaken_indents
                .iter()
                .filter(|&&i| i <= cutoff)
                .count() as i32
        } else {
            first.untaken_indents.len() as i32
        };
        self.initial_indent_balance - relevant_untaken_count + forced_indents.len() as i32
    }

    fn closing_balance(&self) -> i32 {
        self.indent_points
            .last()
            .map_or(0, IndentPoint::closing_indent_balance)
    }

    fn opening_balance(&self) -> i32 {
        if self
            .indent_points
            .last()
            .is_none_or(|p| p.last_line_break_idx.is_none())
        {
            return 0;
        }
        self.indent_points[0].closing_indent_balance()
    }
}

/// `_prune_untaken_indents`.
fn prune_untaken_indents(
    untaken_indents: &[i32],
    incoming_balance: i32,
    stats: &IndentStats,
    has_newline: bool,
) -> Vec<i32> {
    let limit = if stats.trough < stats.impulse {
        incoming_balance + stats.impulse + stats.trough
    } else {
        incoming_balance + stats.impulse
    };
    let mut ui: Vec<i32> = untaken_indents
        .iter()
        .copied()
        .filter(|&x| x <= limit)
        .collect();

    if stats.impulse > stats.trough && !has_newline {
        for i in stats.trough..stats.impulse {
            let indent_val = incoming_balance + i + 1;
            if !stats
                .implicit_indents
                .contains(&(indent_val - incoming_balance))
            {
                ui.push(indent_val);
            }
        }
    }
    ui
}

fn update_crawl_balances(
    untaken_indents: &[i32],
    incoming_balance: i32,
    stats: &IndentStats,
    has_newline: bool,
) -> (i32, Vec<i32>) {
    let new_untaken = prune_untaken_indents(untaken_indents, incoming_balance, stats, has_newline);
    let new_balance = incoming_balance + stats.impulse;
    (new_balance, new_untaken)
}

/// `_crawl_indent_points` (plain-SQL).
fn crawl_indent_points(
    arena: &Arena,
    seq: &ReflowSequence,
    implicit_indents: &str,
) -> Option<Vec<IndentPoint>> {
    let mut out = Vec::new();
    let mut last_line_break_idx: Option<usize> = None;
    let mut indent_balance: i32 = 0;
    let mut untaken_indents: Vec<i32> = Vec::new();
    let mut cached_indent_stats: Option<IndentStats> = None;
    let mut cached_point: Option<IndentPoint> = None;

    for (idx, elem) in seq.elements.iter().enumerate() {
        let ReflowElement::Point(point) = elem else {
            continue;
        };
        let next_elem = seq.elements.get(idx + 1)?;

        let mut indent_stats =
            IndentStats::from_combination(cached_indent_stats.as_ref(), point.indent_stats());

        if !indent_stats.implicit_indents.is_empty() {
            let mut unclosed_bracket = false;
            if implicit_indents != "forbid" && next_elem.is_type(arena, "start_bracket") {
                let ReflowElement::Block(next_block) = next_elem else {
                    return None;
                };
                let depth = next_block.depth_info.stack.len();
                let mut found_close = false;
                for elem_j in &seq.elements[idx + 1..] {
                    match elem_j {
                        ReflowElement::Point(p_j) => {
                            if p_j.num_newlines(arena) > 0 {
                                unclosed_bracket = true;
                                found_close = true;
                                break;
                            }
                        }
                        ReflowElement::Block(b_j) => {
                            if arena.is_type(b_j.segment, "end_bracket")
                                && b_j.depth_info.stack.len() == depth
                            {
                                found_close = true;
                                break;
                            }
                        }
                    }
                }
                if !found_close {
                    unclosed_bracket = true;
                }
            }
            if unclosed_bracket || implicit_indents == "forbid" {
                indent_stats.implicit_indents.clear();
            }
        }

        if cached_indent_stats.is_some() {
            let cp = cached_point.take()?;
            if cp.is_line_break {
                out.push(IndentPoint {
                    idx: cp.idx,
                    indent_impulse: indent_stats.impulse,
                    indent_trough: indent_stats.trough,
                    initial_indent_balance: indent_balance,
                    last_line_break_idx: cp.last_line_break_idx,
                    is_line_break: true,
                    untaken_indents: untaken_indents.clone(),
                });
                (indent_balance, untaken_indents) =
                    update_crawl_balances(&untaken_indents, indent_balance, &indent_stats, true);
                indent_stats = IndentStats {
                    impulse: 0,
                    trough: 0,
                    implicit_indents: indent_stats.implicit_indents,
                };
            } else {
                out.push(IndentPoint {
                    idx: cp.idx,
                    indent_impulse: 0,
                    indent_trough: 0,
                    initial_indent_balance: indent_balance,
                    last_line_break_idx: cp.last_line_break_idx,
                    is_line_break: false,
                    untaken_indents: untaken_indents.clone(),
                });
            }
        }

        cached_indent_stats = None;
        cached_point = None;

        let has_newline = point.has_untemplated_newline(arena) && last_line_break_idx != Some(idx);

        let indent_point = IndentPoint {
            idx,
            indent_impulse: indent_stats.impulse,
            indent_trough: indent_stats.trough,
            initial_indent_balance: indent_balance,
            last_line_break_idx,
            is_line_break: has_newline,
            untaken_indents: untaken_indents.clone(),
        };

        if has_newline {
            last_line_break_idx = Some(idx);
        }

        if next_elem.is_type(arena, "comment") {
            cached_indent_stats = Some(indent_stats);
            cached_point = Some(indent_point);
            continue;
        } else if has_newline
            || indent_stats.impulse != 0
            || indent_stats.trough != 0
            || idx == 0
            || next_elem.is_type(arena, "end_of_file")
        {
            out.push(indent_point);
        }

        (indent_balance, untaken_indents) =
            update_crawl_balances(&untaken_indents, indent_balance, &indent_stats, has_newline);
    }

    Some(out)
}

/// `_map_line_buffers`.
fn map_line_buffers(
    arena: &Arena,
    seq: &ReflowSequence,
    implicit_indents: &str,
) -> Option<(Vec<IndentLine>, Vec<usize>, BTreeSet<usize>)> {
    let mut lines: Vec<IndentLine> = Vec::new();
    let mut point_buffer: Vec<IndentPoint> = Vec::new();
    let mut previous_points: HashMap<usize, IndentPoint> = HashMap::new();
    let mut untaken_indent_locs: HashMap<i32, usize> = HashMap::new();
    let mut imbalanced_locs: Vec<usize> = Vec::new();
    let mut implicit_indent_locs: BTreeSet<usize> = BTreeSet::new();

    for indent_point in crawl_indent_points(arena, seq, implicit_indents)? {
        point_buffer.push(indent_point.clone());
        previous_points.insert(indent_point.idx, indent_point.clone());

        let pt = seq.point(indent_point.idx)?;
        if implicit_indents == "require"
            && !pt.implicit_indents.is_empty()
            && indent_point.is_line_break
        {
            implicit_indent_locs.insert(indent_point.idx);
        }

        if !indent_point.is_line_break {
            if indent_point.indent_impulse > indent_point.indent_trough
                && (implicit_indents == "forbid" || pt.implicit_indents.is_empty())
            {
                untaken_indent_locs.insert(
                    indent_point.initial_indent_balance + indent_point.indent_impulse,
                    indent_point.idx,
                );
            }
            continue;
        }

        lines.push(IndentLine::from_points(point_buffer.clone()));

        let next_elem = seq.elements.get(indent_point.idx + 1)?;
        if indent_point.indent_trough != 0 && !next_elem.is_type(arena, "end_of_file") {
            let start = indent_point.initial_indent_balance;
            let stop = indent_point.initial_indent_balance + indent_point.indent_trough;
            // Python: `reversed(list(range(start, stop, -1)))` == `(stop + 1)..=start`
            for i in (stop + 1)..=start {
                let Some(&loc) = untaken_indent_locs.get(&i) else {
                    break;
                };
                if seq
                    .elements
                    .get(loc + 1)
                    .is_some_and(|e| e.is_type(arena, "start_bracket"))
                {
                    continue;
                }
                // Same-line THEN is a valid CASE layout. See the matching
                // comment in sqlfluff/utils/reflow/reindent.py (#4590).
                if seq.elements.get(loc + 1).is_some_and(|e| {
                    e.first_segment()
                        .is_some_and(|id| arena.raw_upper(id) == "THEN")
                }) {
                    continue;
                }
                if point_buffer.iter().any(|ip| ip.idx == loc) {
                    continue;
                }
                let mut ref_pt: Option<&IndentPoint> = None;
                for j in loc..indent_point.idx {
                    if let Some(p) = previous_points.get(&j) {
                        ref_pt = Some(p);
                        if p.is_line_break {
                            break;
                        }
                    }
                }
                let ref_pt = ref_pt?;
                let mut all_comments = true;
                let mut k = ref_pt.idx + 1;
                while k < indent_point.idx {
                    if !seq.elements[k].is_type(arena, "comment") {
                        all_comments = false;
                        break;
                    }
                    k += 2;
                }
                if all_comments {
                    continue;
                }
                imbalanced_locs.push(loc);
            }
        }

        let cutoff = indent_point.initial_indent_balance + indent_point.indent_trough;
        untaken_indent_locs.retain(|&k, _| k <= cutoff);

        point_buffer = vec![indent_point];
    }

    if point_buffer.len() > 1 {
        lines.push(IndentLine::from_points(point_buffer));
    }

    Some((lines, imbalanced_locs, implicit_indent_locs))
}

/// `_revise_comment_lines`.
fn revise_comment_lines(
    arena: &Arena,
    seq: &ReflowSequence,
    lines: &mut Vec<IndentLine>,
    ignore_comment_lines: bool,
) {
    if ignore_comment_lines {
        lines.retain(|line| !line.is_all_comments(arena, seq));
        return;
    }

    let mut comment_line_buffer: Vec<usize> = Vec::new();
    for idx in 0..lines.len() {
        if lines[idx].is_all_comments(arena, seq) {
            comment_line_buffer.push(idx);
        } else {
            let target_balance = lines[idx].initial_indent_balance;
            for comment_idx in comment_line_buffer.drain(..) {
                lines[comment_idx].initial_indent_balance = target_balance;
            }
        }
    }
    for comment_idx in comment_line_buffer {
        lines[comment_idx].initial_indent_balance = 0;
    }
}

/// `_deduce_line_current_indent`.
/// Returns `None` if an unexpected templated indent is encountered (matching Python's
/// `NotImplementedError` so callers fall back to Python).
pub(super) fn deduce_line_current_indent(
    arena: &Arena,
    elem_buffer: &[WorkingElement],
    last_line_break_idx: Option<usize>,
) -> Option<String> {
    let first_has_segs = match elem_buffer.first()? {
        WorkingElement::Block(_) => true,
        WorkingElement::Point(p) => !p.segs.is_empty(),
    };
    if !first_has_segs {
        return Some(String::new());
    }

    let mut indent_seg: Option<&PointSeg> = None;

    // Mirrors Python's `elif last_line_break_idx:` (falsy for None and Some(0)).
    if let Some(lb_idx) = last_line_break_idx.filter(|&i| i != 0) {
        if let WorkingElement::Point(p) = &elem_buffer[lb_idx] {
            if let Some(indent_idx) = p.get_indent_segment_idx(arena) {
                indent_seg = Some(&p.segs[indent_idx]);
            }
        }
    } else if let WorkingElement::Point(p0) = &elem_buffer[0] {
        let is_start_of_file = match p0.segs.first() {
            Some(PointSeg::Existing(id)) => arena
                .pos_marker_ref(*id)
                .is_some_and(|pm| pm.working_loc() == (1, 1)),
            _ => false,
        };
        if is_start_of_file {
            if let Some(seg0 @ PointSeg::Existing(id0)) = p0.segs.first() {
                if arena.is_type(*id0, "placeholder") {
                    if arena
                        .source_str(*id0)
                        .is_some_and(|s| s.starts_with([' ', '\t']))
                    {
                        indent_seg = Some(seg0);
                    }
                } else {
                    for seg in p0.segs.iter().rev() {
                        indent_seg = Some(seg);
                        let is_templated = match seg {
                            PointSeg::Existing(id) => arena.is_templated(*id),
                            _ => false,
                        };
                        if seg.is_whitespace(arena) && !is_templated {
                            break;
                        }
                    }
                    if let Some(seg) = indent_seg {
                        if !seg.is_whitespace(arena) {
                            indent_seg = None;
                        }
                    }
                }
            }
        }
    }

    let Some(seg) = indent_seg else {
        return Some(String::new());
    };

    match seg {
        PointSeg::Existing(id) if arena.is_type(*id, "placeholder") => {
            let src = arena.source_str(*id).unwrap_or("");
            Some(src.rsplit('\n').next().unwrap_or("").to_string())
        }
        PointSeg::Existing(id) => {
            if arena.pos_marker_ref(*id).is_some() && arena.is_templated(*id) {
                return None;
            }
            let raw = arena.leaf_raw(*id);
            if raw.contains('\n') {
                return None;
            }
            Some(raw.to_string())
        }
        PointSeg::SyntheticWhitespace(s) => {
            if s.contains('\n') {
                return None;
            }
            Some(s.clone())
        }
        PointSeg::SyntheticNewline => None,
    }
}

/// `_calculate_desired_starting_indent`.
fn calculate_desired_starting_indent(
    desired_indent_units: i32,
    single_indent: &str,
    starting_indent_compensation_spaces: i32,
) -> String {
    let unaligned = single_indent.repeat(desired_indent_units.max(0) as usize);
    if starting_indent_compensation_spaces == 0 || desired_indent_units == 0 {
        return unaligned;
    }
    let abs_comp = starting_indent_compensation_spaces.unsigned_abs() as usize;
    let char_len = unaligned.chars().count();
    if char_len < abs_comp {
        return unaligned;
    }
    if starting_indent_compensation_spaces < 0 {
        unaligned.chars().take(char_len - abs_comp).collect()
    } else {
        unaligned.chars().take(abs_comp).collect()
    }
}

/// `_calculate_indent_compensation`.
fn calculate_indent_compensation(
    arena: &Arena,
    seq: &ReflowSequence,
    line: &IndentLine,
    indentation_align_following: &HashMap<String, usize>,
) -> i32 {
    if let Some(block) = line.iter_blocks(seq).next() {
        let seg = block.segment;
        if !arena.is_type(seg, "whitespace") {
            let seg_type = arena.get_type(seg);
            if let Some(&space_after) = indentation_align_following.get(seg_type) {
                let compensation = arena.leaf_raw(seg).chars().count() + space_after;
                return -(compensation as i32);
            }
        }
    }
    0
}

/// `_lint_line_starting_indent`.
fn lint_line_starting_indent(
    arena: &Arena,
    seq: &ReflowSequence,
    elem_buffer: &mut [WorkingElement],
    indent_line: &IndentLine,
    single_indent: &str,
    forced_indents: &[i32],
    starting_indent_compensation_spaces: i32,
) -> Option<Vec<ReflowLintResult>> {
    let indent_points = &indent_line.indent_points;
    let initial_point_idx = indent_points[0].idx;
    let before_anchor = elem_buffer
        .get(initial_point_idx + 1)?
        .first_existing_segment(seq)?;

    let current_indent = deduce_line_current_indent(
        arena,
        elem_buffer,
        indent_points.last()?.last_line_break_idx,
    )?;
    let desired_indent_units = indent_line.desired_indent_units(forced_indents);
    let desired_starting_indent = calculate_desired_starting_indent(
        desired_indent_units,
        single_indent,
        starting_indent_compensation_spaces,
    );

    if current_indent == desired_starting_indent {
        return Some(Vec::new());
    }

    if initial_point_idx > 0 && initial_point_idx < elem_buffer.len() - 1 {
        if elem_buffer[initial_point_idx + 1].is_type(arena, seq, "comment") {
            let last_indent = deduce_line_current_indent(
                arena,
                elem_buffer,
                indent_points[0].last_line_break_idx,
            )?;
            if current_indent.chars().count() == last_indent.chars().count() {
                return Some(Vec::new());
            }
        }
        if elem_buffer[initial_point_idx - 1].is_type(arena, seq, "block_comment")
            && elem_buffer[initial_point_idx + 1].is_type(arena, seq, "block_comment")
            && current_indent.chars().count() > desired_starting_indent.chars().count()
        {
            return Some(Vec::new());
        }
    }

    let WorkingElement::Point(initial_point) = &elem_buffer[initial_point_idx] else {
        return None;
    };

    if initial_point_idx == 0 && !indent_points[0].is_line_break {
        let mut fixes = Vec::with_capacity(initial_point.segs.len());
        let mut first_anchor = None;
        for seg in &initial_point.segs {
            let PointSeg::Existing(id) = *seg else {
                return None;
            };
            first_anchor.get_or_insert(id);
            fixes.push(ReflowFix {
                kind: FixKind::Delete,
                fix_anchor: id,
                edits: Vec::new(),
            });
        }
        let anchor = first_anchor?;
        elem_buffer[initial_point_idx] = WorkingElement::Point(WorkingPoint::empty());
        return Some(vec![ReflowLintResult::new(
            anchor,
            "First line should not be indented.".to_string(),
            fixes,
        )]);
    }

    let (new_results, new_point) =
        initial_point.indent_to(arena, &desired_starting_indent, Some(before_anchor), None)?;
    elem_buffer[initial_point_idx] = WorkingElement::Point(new_point);
    Some(new_results)
}

/// `_lint_line_untaken_positive_indents`.
fn lint_line_untaken_positive_indents(
    arena: &Arena,
    seq: &ReflowSequence,
    elem_buffer: &mut [WorkingElement],
    indent_line: &IndentLine,
    single_indent: &str,
    imbalanced_indent_locs: &[usize],
    implicit_indent_locs: &BTreeSet<usize>,
) -> Option<(Vec<ReflowLintResult>, Vec<i32>)> {
    let mut imbalanced_results: Vec<ReflowLintResult> = Vec::new();
    let mut imbalanced_forced: Vec<i32> = Vec::new();

    for ip in &indent_line.indent_points {
        if imbalanced_indent_locs.contains(&ip.idx) && !implicit_indent_locs.contains(&ip.idx) {
            let remaining_untaken: HashSet<i32> = ip
                .untaken_indents
                .iter()
                .copied()
                .filter(|x| !imbalanced_forced.contains(x))
                .collect();
            let units = ip.closing_indent_balance() - remaining_untaken.len() as i32;
            let desired_indent = single_indent.repeat(units.max(0) as usize);
            let before = elem_buffer.get(ip.idx + 1)?.first_existing_segment(seq)?;
            let WorkingElement::Point(target_point) = &elem_buffer[ip.idx] else {
                return None;
            };
            let (results, new_point) =
                target_point.indent_to(arena, &desired_indent, Some(before), None)?;
            elem_buffer[ip.idx] = WorkingElement::Point(new_point);
            imbalanced_results.extend(results);
            imbalanced_forced.push(ip.closing_indent_balance());
        }
    }
    if !imbalanced_forced.is_empty() {
        return Some((imbalanced_results, imbalanced_forced));
    }

    let starting_balance = indent_line.opening_balance();
    let last_ip = indent_line.indent_points.last()?;
    if last_ip.initial_indent_balance + last_ip.indent_trough <= starting_balance {
        return Some((Vec::new(), Vec::new()));
    }

    let mut closing_trough = last_ip.initial_indent_balance
        + if last_ip.indent_trough != 0 {
            last_ip.indent_trough
        } else {
            last_ip.indent_impulse
        };

    let mut bal = 0;
    for elem in &elem_buffer[last_ip.idx + 1..] {
        match elem {
            WorkingElement::Block(_) => {
                if !elem.is_type(arena, seq, "comment") {
                    break;
                }
            }
            WorkingElement::Point(p) => {
                if p.stats.impulse > 0 {
                    break;
                }
                closing_trough = bal + p.stats.trough;
                bal += p.stats.impulse;
            }
        }
    }

    if !last_ip.untaken_indents.contains(&closing_trough) {
        return Some((Vec::new(), Vec::new()));
    }

    let target_ip = indent_line
        .indent_points
        .iter()
        .find(|ip| ip.closing_indent_balance() == closing_trough)?;
    let target_point_idx = target_ip.idx;
    let units = target_ip.closing_indent_balance() - target_ip.untaken_indents.len() as i32;
    let desired_indent = single_indent.repeat(units.max(0) as usize);
    let before = elem_buffer
        .get(target_point_idx + 1)?
        .first_existing_segment(seq)?;
    let WorkingElement::Point(target_point) = &elem_buffer[target_point_idx] else {
        return None;
    };
    let (results, new_point) =
        target_point.indent_to(arena, &desired_indent, Some(before), None)?;
    elem_buffer[target_point_idx] = WorkingElement::Point(new_point);
    Some((results, vec![closing_trough]))
}

/// Match a CTE query bracket reached by LT07's WITH statement crawler
/// (`reindent._is_cte_query_end_bracket`).
fn is_cte_query_end_bracket(
    arena: &Arena,
    seq: &ReflowSequence,
    elem_buffer: &[WorkingElement],
    block_idx: usize,
) -> bool {
    let Some(WorkingElement::Block(orig_idx)) = elem_buffer.get(block_idx) else {
        return false;
    };
    let Some(block) = seq.block(*orig_idx) else {
        return false;
    };
    let depth = &block.depth_info;
    let stack_depth = depth.stack.len();
    if !arena.is_type(block.segment, "end_bracket")
        || stack_depth < 3
        || !arena.is_type(depth.stack[stack_depth - 2], "common_table_expression")
        // Pipe WITH clauses contain CTEs too, but LT07 does not visit them.
        || !arena.is_type(depth.stack[stack_depth - 3], "with_compound_statement")
    {
        return false;
    }

    let cte_depth = stack_depth - 2;
    let cte_node = depth.stack[cte_depth];
    let bracket_node = depth.stack[stack_depth - 1];
    // DuckDB's USING KEY (...) is also a direct bracketed child of the CTE.
    // Only the last such child is the query. Do not rely on it being the last
    // code child: PostgreSQL SEARCH/CYCLE clauses can follow the query.
    for elem in elem_buffer.iter().skip(block_idx + 2).step_by(2) {
        let WorkingElement::Block(next_orig_idx) = *elem else {
            continue;
        };
        let Some(following_block) = seq.block(next_orig_idx) else {
            break;
        };
        let following = &following_block.depth_info;
        if !following.stack.contains(&cte_node) {
            break;
        }
        if following.stack.len() > cte_depth + 1
            && arena.is_type(following.stack[cte_depth + 1], "bracketed")
            && following.stack[cte_depth + 1] != bracket_node
        {
            return false;
        }
    }
    true
}

/// `_lint_line_untaken_negative_indents`.
fn lint_line_untaken_negative_indents(
    arena: &Arena,
    seq: &ReflowSequence,
    elem_buffer: &mut [WorkingElement],
    indent_line: &IndentLine,
    single_indent: &str,
    forced_indents: &[i32],
) -> Option<Vec<ReflowLintResult>> {
    if indent_line.closing_balance() >= indent_line.opening_balance() {
        return Some(Vec::new());
    }

    let mut results: Vec<ReflowLintResult> = Vec::new();
    let len = indent_line.indent_points.len();
    for ip in &indent_line.indent_points[..len.saturating_sub(1)] {
        if ip.is_line_break || ip.indent_impulse >= 0 {
            continue;
        }
        if ip.initial_indent_balance + ip.indent_trough >= indent_line.opening_balance() {
            continue;
        }

        let start = ip.initial_indent_balance;
        let stop = ip.initial_indent_balance + ip.indent_trough;
        let untaken: HashSet<i32> = ip
            .untaken_indents
            .iter()
            .copied()
            .filter(|x| !forced_indents.contains(x))
            .collect();
        if ((stop + 1)..=start).all(|v| untaken.contains(&v)) {
            continue;
        }

        // LT07 owns line breaks before CTE query closing brackets. Nested
        // subqueries and CTE column lists still need normal dedent handling.
        if is_cte_query_end_bracket(arena, seq, elem_buffer, ip.idx + 1) {
            continue;
        }

        if let Some(next_elem) = elem_buffer.get(ip.idx + 1) {
            if next_elem.is_type(arena, seq, "statement_terminator")
                || next_elem.is_type(arena, seq, "comma")
            {
                continue;
            }
        }

        let units = ip.closing_indent_balance() - ip.untaken_indents.len() as i32
            + forced_indents.len() as i32;
        let desired_indent = single_indent.repeat(units.max(0) as usize);
        let before = elem_buffer.get(ip.idx + 1)?.first_existing_segment(seq)?;
        let WorkingElement::Point(target_point) = &elem_buffer[ip.idx] else {
            return None;
        };
        let (new_results, new_point) =
            target_point.indent_to(arena, &desired_indent, Some(before), None)?;
        elem_buffer[ip.idx] = WorkingElement::Point(new_point);
        results.extend(new_results);
    }

    Some(results)
}

/// `_lint_line_buffer_indents`.
#[allow(clippy::too_many_arguments)]
fn lint_line_buffer_indents(
    arena: &Arena,
    seq: &ReflowSequence,
    elem_buffer: &mut [WorkingElement],
    indent_line: &IndentLine,
    single_indent: &str,
    forced_indents: &mut Vec<i32>,
    imbalanced_indent_locs: &[usize],
    starting_indent_compensation_spaces: i32,
    implicit_indent_locs: &BTreeSet<usize>,
) -> Option<Vec<ReflowLintResult>> {
    let mut results = lint_line_starting_indent(
        arena,
        seq,
        elem_buffer,
        indent_line,
        single_indent,
        forced_indents,
        starting_indent_compensation_spaces,
    )?;

    let (pos_results, new_indents) = lint_line_untaken_positive_indents(
        arena,
        seq,
        elem_buffer,
        indent_line,
        single_indent,
        imbalanced_indent_locs,
        implicit_indent_locs,
    )?;
    if !new_indents.is_empty() {
        results.extend(pos_results);
        forced_indents.extend(new_indents);
        return Some(results);
    }

    let neg_results = lint_line_untaken_negative_indents(
        arena,
        seq,
        elem_buffer,
        indent_line,
        single_indent,
        forced_indents,
    )?;
    results.extend(neg_results);

    let closing = indent_line.closing_balance();
    forced_indents.retain(|&i| i <= closing);

    Some(results)
}

/// `_convert_newlines_to_spaces`.
fn convert_newlines_to_spaces(
    arena: &Arena,
    seq: &ReflowSequence,
    implicit_indent_locs: &BTreeSet<usize>,
) -> Vec<ReflowLintResult> {
    let mut results = Vec::new();
    for &i in implicit_indent_locs {
        let Some(point) = seq.point(i) else {
            continue;
        };
        if point.num_newlines(arena) == 0 || point.segments.is_empty() {
            continue;
        }
        // Keep the newline that terminates an inline comment.
        if i > 0 && seq.elements[i - 1].is_type(arena, "inline_comment") {
            continue;
        }
        let mut replacement_edits: Vec<EditPiece> = point
            .segments
            .iter()
            .copied()
            .filter(|&seg| arena.is_type(seg, "indent") && arena.is_implicit(seg) == Some(true))
            .map(EditPiece::Existing)
            .collect();
        replacement_edits.push(EditPiece::NewWhitespace(" ".to_string()));

        let first = point.segments[0];
        let mut fixes = Vec::with_capacity(point.segments.len());
        fixes.push(ReflowFix {
            kind: FixKind::Replace,
            fix_anchor: first,
            edits: replacement_edits,
        });
        for &seg in &point.segments[1..] {
            fixes.push(ReflowFix {
                kind: FixKind::Delete,
                fix_anchor: seg,
                edits: Vec::new(),
            });
        }
        results.push(ReflowLintResult::new(
            first,
            "Removed line break in favor of implicit indentation.".to_string(),
            fixes,
        ));
    }
    results
}

/// `ReflowSequence.reindent()`. Returns `None` for templated files or unsupported
/// configuration so the caller falls back to Python.
pub(crate) fn reindent(
    arena: &Arena,
    config: &ReflowConfig,
    seq: &ReflowSequence,
) -> Option<Vec<ReflowLintResult>> {
    if seq.elements.is_empty() {
        return Some(Vec::new());
    }
    if has_templated_segments(arena, seq) {
        return None;
    }

    let single_indent = config.construct_single_indent()?;
    let indentation_align_following = config.indentation_align_following()?;

    let (mut lines, imbalanced_indent_locs, mut implicit_indent_locs) =
        map_line_buffers(arena, seq, &config.implicit_indents)?;

    revise_comment_lines(arena, seq, &mut lines, config.ignore_comment_lines);

    if !config.skip_indentation_in.is_empty() {
        lines.retain(|line| {
            !line.iter_blocks(seq).any(|block| {
                block
                    .depth_info
                    .stack_class_types
                    .iter()
                    .any(|types| types.iter().any(|t| config.skip_indentation_in.contains(t)))
            })
        });
    }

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
    let mut forced_indents: Vec<i32> = Vec::new();

    for line in &lines {
        let compensate_spaces = if !indentation_align_following.is_empty() {
            calculate_indent_compensation(arena, seq, line, &indentation_align_following)
        } else {
            0
        };
        let line_results = lint_line_buffer_indents(
            arena,
            seq,
            &mut elem_buffer,
            line,
            &single_indent,
            &mut forced_indents,
            &imbalanced_indent_locs,
            compensate_spaces,
            &implicit_indent_locs,
        )?;
        results.extend(line_results);
    }

    if config.implicit_indents == "require" && !implicit_indent_locs.is_empty() {
        if !config.skip_implicit_indents_in.is_empty() {
            implicit_indent_locs.retain(|&i| {
                let Some(next_block) = seq.block(i + 1) else {
                    return true;
                };
                !next_block.depth_info.stack_class_types.iter().any(|types| {
                    types
                        .iter()
                        .any(|t| config.skip_implicit_indents_in.contains(t))
                })
            });
        }
        if !implicit_indent_locs.is_empty() {
            let mut implicit_results =
                convert_newlines_to_spaces(arena, seq, &implicit_indent_locs);
            let collapsed_anchors: HashSet<NodeId> = implicit_results
                .iter()
                .flat_map(|r| r.fixes.iter().map(|f| f.fix_anchor))
                .collect();
            results.retain(|r| {
                !r.fixes
                    .iter()
                    .any(|f| collapsed_anchors.contains(&f.fix_anchor))
            });
            implicit_results.extend(results);
            results = implicit_results;
        }
    }

    Some(results)
}
