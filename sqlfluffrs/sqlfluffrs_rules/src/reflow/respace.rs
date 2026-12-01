use std::collections::HashMap;
use std::sync::Arc;

use sqlfluffrs_parser::{Arena, NodeId};

use super::elements::{ReflowBlock, ReflowElement, ReflowPoint};
use super::sequence::ReflowSequence;

pub(crate) enum FixKind {
    Delete,
    Replace,
    CreateAfter,
    CreateBefore,
}

impl FixKind {
    pub fn as_str(self) -> &'static str {
        match self {
            FixKind::Delete => "delete",
            FixKind::Replace => "replace",
            FixKind::CreateAfter => "create_after",
            FixKind::CreateBefore => "create_before",
        }
    }
}

/// One `LintResult` with its single `LintFix`. `edit` is the replacement
/// whitespace for `Replace`; creations always insert one space.
pub(crate) struct RespaceResult {
    pub anchor: NodeId,
    pub description: String,
    pub kind: FixKind,
    pub fix_anchor: NodeId,
    pub edit: String,
}

/// Python's `repr()` of a str.
fn py_repr(s: &str) -> String {
    let quote = if s.contains('\'') && !s.contains('"') {
        '"'
    } else {
        '\''
    };
    let mut out = String::with_capacity(s.len() + 2);
    out.push(quote);
    for c in s.chars() {
        match c {
            '\\' => out.push_str("\\\\"),
            '\n' => out.push_str("\\n"),
            '\r' => out.push_str("\\r"),
            '\t' => out.push_str("\\t"),
            c if c == quote => {
                out.push('\\');
                out.push(c);
            }
            c if (c as u32) < 0x20 || c as u32 == 0x7f => {
                out.push_str(&format!("\\x{:02x}", c as u32));
            }
            c if !c.is_ascii() && (c.is_whitespace() || c.is_control()) => {
                let n = c as u32;
                if n <= 0xff {
                    out.push_str(&format!("\\x{n:02x}"));
                } else if n <= 0xffff {
                    out.push_str(&format!("\\u{n:04x}"));
                } else {
                    out.push_str(&format!("\\U{n:08x}"));
                }
            }
            c => out.push(c),
        }
    }
    out.push(quote);
    out
}

/// `helpers.pretty_segment_name`.
fn pretty_segment_name(arena: &Arena, seg: NodeId) -> String {
    if arena.is_type(seg, "symbol") {
        format!(
            "{} {}",
            arena.get_type(seg).replace('_', " "),
            py_repr(&arena.raw(seg))
        )
    } else if arena.is_type(seg, "keyword") {
        format!("{} keyword", py_repr(&arena.raw(seg)))
    } else {
        arena.get_type(seg).replace('_', " ")
    }
}

fn is_word_char(c: char) -> bool {
    c.is_alphanumeric() || c == '_'
}

fn is_literal(arena: &Arena, seg: NodeId) -> bool {
    arena.pos_marker(seg).is_none_or(|pm| pm.is_literal())
}

const OPERATOR_CHARS: &str = "+-*/<>=~!@#%^&|`?";

fn would_join_words(arena: &Arena, prev: &ReflowBlock, next: &ReflowBlock) -> bool {
    let (p, n) = (arena.raw(prev.segment), arena.raw(next.segment));
    matches!((p.chars().last(), n.chars().next()), (Some(a), Some(b)) if is_word_char(a) && is_word_char(b))
}

fn would_fuse_tokens(
    arena: &Arena,
    prev: Option<&ReflowBlock>,
    next: Option<&ReflowBlock>,
) -> bool {
    let (Some(prev), Some(next)) = (prev, next) else {
        return false;
    };
    let (p, n) = (arena.raw(prev.segment), arena.raw(next.segment));
    let (Some(a), Some(b)) = (p.chars().last(), n.chars().next()) else {
        return false;
    };
    if a == '-' && b == '-' {
        return true;
    }
    (arena.is_type(prev.segment, "sign_indicator") || arena.is_type(prev.segment, "tilde"))
        && OPERATOR_CHARS.contains(b)
}

/// `_unpack_constraint`. `None` for a modifier Python would reject.
fn unpack_constraint<'a>(constraint: &'a str, strip_newlines: &mut bool) -> Option<&'a str> {
    if constraint == "inline" {
        *strip_newlines = true;
        return Some("touch");
    }
    if constraint.starts_with("align") {
        return Some(constraint);
    }
    let (head, modifier) = constraint.split_once(':').unwrap_or((constraint, ""));
    match modifier {
        "" => {}
        "inline" => *strip_newlines = true,
        _ => return None,
    }
    Some(head)
}

fn head(constraint: &str) -> &str {
    constraint.split(':').next().unwrap_or("")
}

/// `determine_constraints`: (pre, post, strip_newlines).
fn determine_constraints<'a>(
    arena: &Arena,
    prev: Option<&'a ReflowBlock>,
    next: Option<&'a ReflowBlock>,
    strip_newlines: bool,
) -> Option<(&'a str, &'a str, bool)> {
    let mut strip = strip_newlines;
    let mut pre = unpack_constraint(
        prev.map_or("single", |b| b.config.spacing_after.as_str()),
        &mut strip,
    )?;
    let mut post = unpack_constraint(
        next.map_or("single", |b| b.config.spacing_before.as_str()),
        &mut strip,
    )?;

    let mut within_spacing = "";
    if let (Some(p), Some(n)) = (prev, next) {
        let (a, b) = (&p.depth_info.stack, &n.depth_info.stack);
        let common = a.iter().zip(b.iter()).take_while(|(x, y)| x == y).count();
        let mut within = p
            .stack_spacing_configs
            .iter()
            .find(|(i, _)| *i as usize + 1 == common)
            .map(|(_, c)| c.as_str());
        if head(within.unwrap_or("")) != "any" {
            for (i, c) in p.stack_spacing_configs.iter().rev() {
                if head(c) == "any" && (*i as usize) < common {
                    within = Some(c.as_str());
                    break;
                }
            }
        }
        if let Some(w) = within {
            within_spacing = unpack_constraint(w, &mut strip)?;
        }
        if arena.is_type(p.segment, "comment") || arena.is_type(n.segment, "comment") {
            strip = false;
        }
    }

    match within_spacing {
        "touch" => {
            if pre != "any" {
                pre = "touch";
            }
            if post != "any" {
                post = "touch";
            }
        }
        "any" => {
            pre = "any";
            post = "any";
        }
        "single" | "" => {}
        _ => return None,
    }

    if pre == "touch" || post == "touch" {
        if let (Some(p), Some(n)) = (prev, next) {
            if would_join_words(arena, p, n) {
                if pre == "touch" {
                    pre = "single";
                }
                if post == "touch" {
                    post = "single";
                }
            }
        }
    }

    if strip
        && (matches!(pre, "touch" | "any") || matches!(post, "touch" | "any"))
        && would_fuse_tokens(arena, prev, next)
    {
        strip = false;
    }
    Some((pre, post, strip))
}

/// `PositionMarker.working_visual_column`: the column `pos` shows at in the
/// rendered file, with tabs running to the next tab stop.
// ponytail: walks the file from its start per call; index line starts if
// tab-aligned files get large.
fn visual_column(templated: &str, pos: usize, tab: usize) -> usize {
    let mut col = 0;
    for c in templated.chars().take(pos) {
        match c {
            '\n' => col = 0,
            '\t' => col = (col / tab + 1) * tab,
            _ => col += 1,
        }
    }
    col
}

/// `_determine_aligned_inline_spacing`: the whitespace which lines `next`
/// up with its siblings, for an `align:...` constraint. `tab` is the tab
/// size when indenting with tabs.
fn aligned_spacing(
    arena: &Arena,
    ws: NodeId,
    next: NodeId,
    constraint: &str,
    tab: Option<usize>,
) -> Option<String> {
    let single = Some(" ".to_string());
    let mut parts = constraint.split(':').skip(1);
    let seg_type = parts.next()?;
    let (within, scope, space) = (parts.next(), parts.next(), parts.next());

    // The outermost `within` above `next`, short of a `scope` boundary.
    let mut parent = None;
    let mut up = arena.parent(next);
    while let Some(id) = up {
        if within.is_some_and(|w| arena.is_type(id, w)) {
            parent = Some(id);
        }
        if scope.is_some_and(|sc| arena.is_type(id, sc)) {
            break;
        }
        up = arena.parent(id);
    }
    let Some(parent) = parent else {
        return single;
    };

    // `_find_alignment_siblings`: what to line up with, in tree order.
    let mut siblings: Vec<NodeId> = Vec::new();
    let mut stack = vec![(parent, false)];
    while let Some((id, blocked)) = stack.pop() {
        if arena.is_type(id, seg_type) && !blocked {
            siblings.push(id);
        }
        if !arena.descendant_type_set(id).contains(seg_type) {
            continue;
        }
        let child_blocked = blocked || scope.is_some_and(|sc| arena.is_type(id, sc));
        stack.extend(arena.children(id).iter().rev().map(|c| (*c, child_blocked)));
    }

    let next_pos = arena.pos_marker(next)?;
    let raws = arena.raw_segments(parent);
    // Source positions where anything is templated, unless told which.
    let use_source = match space {
        Some("source") => true,
        Some("templated") => false,
        _ => {
            !next_pos.is_literal()
                || siblings.iter().any(|s| !is_literal(arena, *s))
                || raws
                    .iter()
                    .any(|r| arena.is_code(*r) && !is_literal(arena, *r))
        }
    };
    let loc = |id: NodeId| -> Option<(usize, usize)> {
        let pm = arena.pos_marker(id)?;
        Some(if use_source {
            pm.source_position()
        } else {
            pm.working_loc()
        })
    };
    // `_pos_col`: the column to compare by, visual when using tabs.
    let col = |id: NodeId| -> Option<usize> {
        let pm = arena.pos_marker(id)?;
        Some(match tab {
            _ if use_source => pm.source_position().1,
            Some(tab) => visual_column(
                &pm.templated_file.templated_str,
                pm.templated_slice.start,
                tab,
            ),
            None => pm.working_loc().1,
        })
    };
    // The visual column a segment ends at.
    let visual_end = |id: NodeId, tab: usize| -> Option<usize> {
        let pm = arena.pos_marker(id)?;
        Some(visual_column(
            &pm.templated_file.templated_str,
            pm.templated_slice.stop,
            tab,
        ))
    };
    // Where a segment ends, in the same coordinates.
    let end_loc = |id: NodeId| -> Option<(usize, usize)> {
        let pm = arena.pos_marker(id)?;
        Some(if use_source {
            pm.templated_file
                .get_line_pos_of_char_pos(pm.source_slice.stop, true)
        } else {
            pm.working_loc_after(&arena.raw(id))
        })
    };

    // `_group_siblings_by_line`: lines in the order first seen, each sorted
    // by column.
    let mut by_line: Vec<(usize, Vec<(usize, NodeId)>)> = Vec::new();
    for &sibling in &siblings {
        let (line, at) = (loc(sibling)?.0, col(sibling)?);
        match by_line.iter_mut().find(|(l, _)| *l == line) {
            Some((_, segs)) => segs.push((at, sibling)),
            None => by_line.push((line, vec![(at, sibling)])),
        }
    }
    for (_, segs) in &mut by_line {
        segs.sort_by_key(|(col, _)| *col);
    }
    let (next_line, next_col) = (loc(next)?.0, col(next)?);
    let Some(target_index) = by_line
        .iter()
        .find(|(l, _)| *l == next_line)
        .and_then(|(_, segs)| segs.iter().position(|(col, _)| *col == next_col))
    else {
        return single;
    };
    // The sibling in that place on each line.
    let column: Vec<NodeId> = by_line
        .iter()
        .filter_map(|(_, segs)| segs.get(target_index).map(|(_, id)| *id))
        .collect();
    if column.len() <= 1 {
        return single;
    }

    // The furthest any of them has code before it on its own line.
    let mut by_working: HashMap<(usize, usize), Vec<NodeId>> = HashMap::new();
    for &sibling in &column {
        by_working
            .entry(arena.pos_marker(sibling)?.working_loc())
            .or_default()
            .push(sibling);
    }
    let mut last_code: Option<NodeId> = None;
    let mut max_pos = 0usize;
    for &raw in &raws {
        if let (Some(pm), Some(code)) = (arena.pos_marker(raw), last_code) {
            for &sibling in by_working.get(&pm.working_loc()).into_iter().flatten() {
                let end = end_loc(code)?;
                if end.0 == loc(sibling)?.0 {
                    max_pos = max_pos.max(match tab {
                        Some(tab) if !use_source => visual_end(code, tab)?,
                        None => end.1,
                        _ => end.1,
                    });
                }
            }
        }
        if arena.is_code(raw) {
            last_code = Some(raw);
        }
    }

    // Where the code before this whitespace, on its line, ends.
    let ws_loc = loc(ws)?;
    let mut code_before: Option<NodeId> = None;
    for &raw in &raws {
        let Some(raw_loc) = loc(raw) else {
            continue;
        };
        if raw_loc >= ws_loc {
            break;
        }
        if arena.is_code(raw) && raw_loc.0 == ws_loc.0 {
            code_before = Some(raw);
        }
    }
    let current = match (code_before, tab) {
        (Some(code), Some(tab)) if !use_source => visual_end(code, tab)?,
        (Some(code), _) => end_loc(code)?.1,
        (None, _) => col(ws)?,
    };
    if let Some(tab) = tab {
        // Tabs to the first tab stop past the widest line.
        let target = (max_pos / tab + 1) * tab;
        let (mut at, mut tabs) = (current, 0);
        while at < target {
            at = (at / tab + 1) * tab;
            tabs += 1;
        }
        return Some("\t".repeat(tabs));
    }
    let pad = (1 + max_pos as i64 - current as i64).max(1);
    Some(" ".repeat(pad as usize))
}

fn delete(seg: NodeId, description: &str) -> RespaceResult {
    RespaceResult {
        anchor: seg,
        description: description.to_string(),
        kind: FixKind::Delete,
        fix_anchor: seg,
        edit: String::new(),
    }
}

/// `ReflowReflowPoint.respace_point` for one point. `None` = leave it to Python.
fn respace_point(
    arena: &Arena,
    point: &ReflowPoint,
    prev: Option<&ReflowBlock>,
    next: Option<&ReflowBlock>,
    tab: Option<usize>,
    results: &mut Vec<RespaceResult>,
) -> Option<()> {
    let (pre, post, strip) = determine_constraints(arena, prev, next, false)?;

    // `process_spacing`.
    let mut removed: Vec<NodeId> = Vec::new();
    let mut last_ws: Vec<NodeId> = Vec::new();
    for &seg in &point.segments {
        if arena.is_type(seg, "whitespace") {
            last_ws.push(seg);
        } else if arena.is_type(seg, "newline") || arena.is_type(seg, "end_of_file") {
            if arena.pos_marker(seg).is_some_and(|pm| !pm.is_literal()) {
                last_ws.clear();
                continue;
            }
            if strip && arena.is_type(seg, "newline") {
                removed.push(seg);
                results.push(delete(seg, "Unexpected line break."));
                continue;
            }
            for &ws in &last_ws {
                removed.push(ws);
                results.push(delete(ws, "Unnecessary trailing whitespace."));
            }
            last_ws.clear();
        }
    }
    for &ws in last_ws.iter().skip(1) {
        removed.push(ws);
        results.push(delete(ws, "Removing duplicate whitespace."));
    }
    let mut last_whitespace = last_ws.first().copied();
    let next_is_eof = next.is_some_and(|b| arena.is_type(b.segment, "end_of_file"));

    if next_is_eof {
        if let Some(ws) = last_whitespace.take() {
            results.push(delete(
                ws,
                "Unnecessary trailing whitespace at end of file.",
            ));
            removed.push(ws);
        }
    }

    let has_newline = point
        .segments
        .iter()
        .any(|s| !removed.contains(s) && arena.is_type(*s, "newline"));
    if (has_newline && !strip) || next_is_eof {
        // Indentation's job, bar one case: whitespace after a newline where
        // the positions imply something was removed between them. That needs
        // the earlier result it belongs to, so hand the file back.
        if let Some(ws) = last_whitespace {
            let ws_idx = point.segments.iter().position(|s| *s == ws)?;
            if ws_idx > 0 {
                let mut prev_seg = point.segments[ws_idx - 1];
                for i in (0..ws_idx).rev() {
                    prev_seg = point.segments[i];
                    if !arena.is_type(prev_seg, "indent") {
                        break;
                    }
                }
                if arena.is_type(prev_seg, "newline") {
                    let end = arena
                        .pos_marker(prev_seg)?
                        .working_loc_after(&arena.raw(prev_seg));
                    let start = arena.pos_marker(ws)?.working_loc();
                    if end < start {
                        return None;
                    }
                }
            }
        }
        return Some(());
    }

    if let Some(ws) = last_whitespace {
        // `handle_respace__inline_with_space`.
        if pre == "any" || post == "any" {
            return Some(());
        }
        if pre == "touch" || post == "touch" {
            if would_fuse_tokens(arena, prev, next) {
                return Some(());
            }
            let description = match next {
                Some(n) => format!(
                    "Unexpected whitespace before {}.",
                    pretty_segment_name(arena, n.segment)
                ),
                None => "Unexpected whitespace".to_string(),
            };
            results.push(delete(ws, &description));
            return Some(());
        }
        let raw = arena.raw(ws);
        if let (true, Some(n)) = (post.starts_with("align"), next) {
            let desired = aligned_spacing(arena, ws, n.segment, post, tab)?;
            if raw != desired {
                let seg_type = post.split(':').nth(1).unwrap_or("");
                results.push(RespaceResult {
                    anchor: ws,
                    description: format!(
                        "{} elements are expected to be aligned. Found incorrect whitespace before {}: {}.",
                        py_repr(seg_type),
                        pretty_segment_name(arena, n.segment),
                        py_repr(&raw)
                    ),
                    kind: FixKind::Replace,
                    fix_anchor: ws,
                    edit: desired,
                });
            }
            return Some(());
        }
        if pre != "single" || post != "single" {
            return None;
        }
        if raw != " " {
            let description = match next {
                Some(n) => format!(
                    "Expected only single space before {}. Found {}.",
                    pretty_segment_name(arena, n.segment),
                    py_repr(&raw)
                ),
                None => format!("Expected only single space. Found {}.", py_repr(&raw)),
            };
            results.push(RespaceResult {
                anchor: ws,
                description,
                kind: FixKind::Replace,
                fix_anchor: ws,
                edit: " ".to_string(),
            });
        }
        return Some(());
    }

    // `handle_respace__inline_without_space`.
    if matches!(pre, "touch" | "any") || matches!(post, "touch" | "any") {
        return Some(());
    }
    // An aligned element with no space yet gets one: a later pass aligns it.
    if !post.starts_with("align") && (pre != "single" || post != "single") {
        return None;
    }
    // A neighbour with no position is itself an insertion; Python folds the
    // new whitespace into that insertion's fix.
    if prev.is_some_and(|b| arena.pos_marker(b.segment).is_none())
        || next.is_some_and(|b| arena.pos_marker(b.segment).is_none())
    {
        return None;
    }
    let description = match (prev, next) {
        (Some(p), Some(n)) => format!(
            "Expected single whitespace between {} and {}.",
            pretty_segment_name(arena, p.segment),
            pretty_segment_name(arena, n.segment)
        ),
        _ => "Expected single whitespace.".to_string(),
    };
    match (prev, next) {
        (Some(p), n) => results.push(RespaceResult {
            anchor: n.map_or(p.segment, |n| n.segment),
            description,
            kind: FixKind::CreateAfter,
            fix_anchor: p.segment,
            edit: " ".to_string(),
        }),
        (None, Some(n)) => results.push(RespaceResult {
            anchor: n.segment,
            description,
            kind: FixKind::CreateBefore,
            fix_anchor: n.segment,
            edit: " ".to_string(),
        }),
        (None, None) => {}
    }
    Some(())
}

/// `ReflowSequence.respace()`. `None` = a case this doesn't cover.
pub(crate) fn respace(
    arena: &Arena,
    seq: &ReflowSequence,
    indent_unit: &str,
    tab_space_size: usize,
) -> Option<Vec<RespaceResult>> {
    // The tab size, when indenting (and so aligning) with tabs.
    let tab = (indent_unit == "tab" && tab_space_size > 0).then_some(tab_space_size);
    let mut results = Vec::new();
    let block = |i: usize| match seq.elements.get(i) {
        Some(ReflowElement::Block(b)) => Some(&**b),
        _ => None,
    };
    for (idx, elem) in seq.elements.iter().enumerate() {
        if let ReflowElement::Point(point) = elem {
            let prev = if idx > 0 { block(idx - 1) } else { None };
            respace_point(arena, point, prev, block(idx + 1), tab, &mut results)?;
        }
    }
    Some(results)
}
