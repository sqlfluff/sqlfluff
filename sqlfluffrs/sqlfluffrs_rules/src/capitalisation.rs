//! Shared detection logic for the capitalisation rule bundle (CP01–CP05).
//!
//! All five rules subclass `Rule_CP01` in Python and share its `_handle_segment`
//! state machine: refute capitalisation cases inconsistent with what's been
//! seen so far, resolve a concrete policy under `consistent`, apply it, and
//! compare. This module holds that state machine once; CP01/CP03/CP04 share
//! [`detect`], while CP02 (ancestor-based policy applicability and templated
//! fallback) and CP05 (container-scanning crawl shape) use `evaluate_node`
//! directly.

use std::collections::HashSet;

use sqlfluffrs_parser::{Arena, NodeId};

/// `capitalisation_policy`/`extended_capitalisation_policy` options minus
/// "consistent", in validation order. Only these three are ever inferred under
/// `consistent` — pascal/camel/snake are refuted unconditionally in the Python
/// rule (`refuted_cases.update(["camel", "pascal", "snake"])`) and so are only
/// reachable via an explicit (non-"consistent") policy.
const POLICY_OPTS: [&str; 3] = ["upper", "lower", "capitalise"];

// The capitalisation rules change the case of ASCII letters only, like
// `Rule_CP01` in Python. Databases such as PostgreSQL, SQLite and DuckDB fold
// only ASCII letters in unquoted names, so changing the case of any other
// letter would rename it: LÄNGE isn't länge there, and "ß" upper-cases to "SS".

fn is_capitalizable(c: char) -> bool {
    c.is_ascii_alphabetic()
}

/// Upper-case the first character and lower-case the rest (ASCII letters only).
fn to_capitalise(raw: &str) -> String {
    let mut chars = raw.chars();
    match chars.next() {
        None => String::new(),
        Some(first) => {
            first.to_ascii_uppercase().to_string() + &chars.as_str().to_ascii_lowercase()
        }
    }
}

/// Shared shape of Python's Pascal/Camel regexes: split on runs of non-alnum
/// (ASCII `[a-zA-Z0-9]`, matching the Python character class exactly) chars,
/// and transform only the first alnum char of each run — the rest of the run
/// is left untouched (so `PascalCase` isn't "corrected", and `under_score`
/// only gets its per-word first letters cased).
fn to_word_case(raw: &str, upper_first: bool) -> String {
    let mut out = String::with_capacity(raw.len());
    let mut prev_alnum = false;
    for c in raw.chars() {
        let is_alnum = c.is_ascii_alphanumeric();
        if is_alnum && !prev_alnum {
            if upper_first {
                out.extend(c.to_uppercase());
            } else {
                out.extend(c.to_lowercase());
            }
        } else {
            out.push(c);
        }
        prev_alnum = is_alnum;
    }
    out
}

/// True only if there's at least one upper-case ASCII letter and no lower-case
/// one (so e.g. "123" is *not* upper).
fn is_upper(raw: &str) -> bool {
    raw.chars().any(|c| c.is_ascii_uppercase()) && !raw.chars().any(|c| c.is_ascii_lowercase())
}

fn to_snake(raw: &str) -> String {
    if is_upper(raw) {
        return raw.to_ascii_lowercase();
    }
    let chars: Vec<char> = raw.chars().collect();
    let mut out = String::with_capacity(raw.len() + 4);
    for (i, &c) in chars.iter().enumerate() {
        if i > 0 {
            let prev = chars[i - 1];
            let insert_underscore = (c.is_ascii_uppercase()
                && (prev.is_ascii_lowercase() || prev.is_ascii_digit()))
                || (c.is_ascii_digit() && prev.is_ascii_alphabetic())
                || (c.is_ascii_alphabetic() && prev.is_ascii_digit());
            if insert_underscore {
                out.push('_');
            }
        }
        out.push(c);
    }
    out.to_ascii_lowercase()
}

fn apply_policy(raw: &str, policy: &str) -> String {
    match policy {
        "upper" => raw.to_ascii_uppercase(),
        "lower" => raw.to_ascii_lowercase(),
        "capitalise" => to_capitalise(raw),
        "pascal" => to_word_case(raw, true),
        "camel" => to_word_case(raw, false),
        "snake" => to_snake(raw),
        _ => raw.to_string(),
    }
}

/// Refute cases inconsistent with `raw`, resolve a concrete policy, and apply
/// it. Returns `Some((fixed_raw, concrete_policy))` when a fix is needed,
/// `None` otherwise (mirrors `Rule_CP01._handle_segment`'s per-segment control
/// flow). The concrete policy is what `consistent` resolved to, for the
/// violation description.
///
/// `camel`/`pascal`/`snake` bypass the refutation check entirely — in Python
/// they're always present in `refuted_cases` (added unconditionally), so
/// `cap_policy not in refuted_cases` is always false and the policy is always
/// applied; whether a fix is emitted depends only on whether the transform
/// changes the raw text.
fn evaluate(
    raw: &str,
    policy: &str,
    refuted: &mut HashSet<&'static str>,
    latest_possible: &mut Option<&'static str>,
) -> Option<(String, String)> {
    // A name with no ASCII letter, like `_1` or `москва`, fits every case, so
    // it says nothing about the case used, and there's nothing to change.
    if !raw.chars().any(is_capitalizable) {
        return None;
    }
    let first_lower = raw
        .chars()
        .find(|c| is_capitalizable(*c))
        .is_some_and(|c| c.is_ascii_lowercase());
    if first_lower {
        refuted.insert("upper");
        refuted.insert("capitalise");
        if raw != raw.to_ascii_lowercase() {
            refuted.insert("lower");
        }
    } else {
        refuted.insert("lower");
        if raw != raw.to_ascii_uppercase() {
            refuted.insert("upper");
        }
        if raw != to_capitalise(raw) {
            refuted.insert("capitalise");
        }
    }

    let concrete: &str = match policy {
        "consistent" => {
            let possible: Vec<&'static str> = POLICY_OPTS
                .into_iter()
                .filter(|c| !refuted.contains(c))
                .collect();
            if let Some(first) = possible.first() {
                *latest_possible = Some(first);
                return None; // still consistent so far
            }
            latest_possible.unwrap_or("upper")
        }
        "camel" | "pascal" | "snake" => policy,
        _ => {
            if !refuted.contains(policy) {
                return None; // already conforms
            }
            policy
        }
    };

    let fixed = apply_policy(raw, concrete);
    if fixed != raw {
        Some((fixed, concrete.to_string()))
    } else {
        None
    }
}

/// Evaluate a single candidate node against the capitalisation state machine.
///
/// Applies the skip checks that must not influence `consistent`-policy
/// inference (`raw.is_empty()`, `ignore_words`, `ignore_templated`), then
/// updates `refuted`/`latest_possible` and returns `Some((fixed_raw,
/// concrete_policy))` when a fix is needed.
pub(crate) fn evaluate_node(
    arena: &Arena,
    id: NodeId,
    policy: &str,
    ignore_words: &HashSet<String>,
    ignore_templated: bool,
    refuted: &mut HashSet<&'static str>,
    latest_possible: &mut Option<&'static str>,
) -> Option<(String, String)> {
    let raw = arena.raw_cow(id);

    // Skips that must NOT influence the consistent-policy inference.
    if raw.is_empty()
        || (!ignore_words.is_empty() && ignore_words.contains(&raw.to_lowercase()))
        || (ignore_templated && arena.is_templated(id))
    {
        return None;
    }

    evaluate(&raw, policy, refuted, latest_possible)
}

/// Mirrors `Rule_CP01._eval`'s parent-type exclusion plus the qualified
/// function-name check (used by CP03: multi-part function names are likely
/// case-sensitive UDFs) — the latter is hardcoded in the Python `_eval`, not
/// gated by `_exclude_parent_types`, so it applies unconditionally here too.
pub(crate) fn is_excluded_parent(
    arena: &Arena,
    parent: Option<NodeId>,
    exclude_parent_types: &[&str],
) -> bool {
    let Some(parent) = parent else {
        return false;
    };
    if exclude_parent_types
        .iter()
        .any(|t| arena.is_type(parent, t))
    {
        return true;
    }
    arena.get_type(parent) == "function_name" && arena.children(parent).len() != 1
}

#[allow(clippy::too_many_arguments)]
fn walk(
    arena: &Arena,
    id: NodeId,
    parent: Option<NodeId>,
    target_types: &[&str],
    exclude_types: &[&str],
    exclude_parent_types: &[&str],
    policy: &str,
    ignore_words: &HashSet<String>,
    ignore_templated: bool,
    leaf_idx: &mut usize,
    refuted: &mut HashSet<&'static str>,
    latest_possible: &mut Option<&'static str>,
    out: &mut Vec<(usize, String, String)>,
) {
    // Containers (and unparsables): recurse into children. Targets are leaves.
    let children = arena.children(id);
    if !children.is_empty() {
        for &child in children {
            walk(
                arena,
                child,
                Some(id),
                target_types,
                exclude_types,
                exclude_parent_types,
                policy,
                ignore_words,
                ignore_templated,
                leaf_idx,
                refuted,
                latest_possible,
                out,
            );
        }
        return;
    }

    // A childless node is one leaf in `raw_segments` order (raw/meta/empty).
    // Take the index *before* any early return so it stays aligned regardless
    // of whether this leaf is a target.
    let this_leaf = *leaf_idx;
    *leaf_idx += 1;

    // Non-cloning `is_type` membership checks — `class_types(id)` would clone
    // a Vec<String> per leaf, which dominates detection time on large files.
    let is_target = target_types.iter().any(|t| arena.is_type(id, t))
        && !exclude_types.iter().any(|t| arena.is_type(id, t));
    if !is_target || is_excluded_parent(arena, parent, exclude_parent_types) {
        return;
    }

    if let Some((fixed, concrete)) = evaluate_node(
        arena,
        id,
        policy,
        ignore_words,
        ignore_templated,
        refuted,
        latest_possible,
    ) {
        out.push((this_leaf, fixed, concrete));
    }
}

/// Detect capitalisation violations on a parsed arena for a given target/
/// exclude configuration. `leaf_index` is the position in the arena's
/// depth-first leaf order, matching Python's `raw_segments`, so the caller
/// anchors via `raw_segments[leaf_index]`.
pub fn detect(
    arena: &Arena,
    target_types: &[&str],
    exclude_types: &[&str],
    exclude_parent_types: &[&str],
    policy: &str,
    ignore_words: &HashSet<String>,
    ignore_templated: bool,
) -> Vec<(usize, String, String)> {
    let mut out = Vec::new();
    let mut leaf_idx = 0usize;
    let mut refuted: HashSet<&'static str> = HashSet::new();
    let mut latest_possible: Option<&'static str> = None;
    walk(
        arena,
        arena.root(),
        None,
        target_types,
        exclude_types,
        exclude_parent_types,
        policy,
        ignore_words,
        ignore_templated,
        &mut leaf_idx,
        &mut refuted,
        &mut latest_possible,
        &mut out,
    );
    out
}
