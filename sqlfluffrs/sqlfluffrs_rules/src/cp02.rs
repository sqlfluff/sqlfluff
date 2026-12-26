//! CP02 (unquoted identifier capitalisation) detection over the parse arena.
//!
//! Mirrors `Rule_CP02._eval` (and its inherited `Rule_CP01._eval` exclusions)
//! over [`sqlfluffrs_parser::Arena`] while reusing the shared refute/resolve/
//! apply state machine from [`crate::capitalisation`].
//!
//! Key CP02-specific behaviors:
//! - Disabled for the `clickhouse` dialect (case-sensitive identifiers).
//! - Skips `enableChangeDataFeed` under a `property_name_identifier` parent in
//!   `databricks` and `sparksql` (Delta Change Data Feed property).
//! - Applies `unquoted_identifiers_policy` (`all`, `none`, `aliases`,
//!   `column_aliases`, `table_aliases`), mirroring
//!   `sqlfluff.utils.identifers.identifiers_policy_applicable` via parent
//!   traversal.
//! - Applies the exclusions inherited from `Rule_CP01`: skips segments of type
//!   `literal`, immediate parents of type `datetime_type_identifier` /
//!   `primitive_type`, and multi-part
//!   `function_name` parents.
//! - Skips `unparsable` subtrees (`SegmentSeekerCrawler` default
//!   `works_on_unparsable = False`).
//! - Skips entirely templated identifiers (zero literal source spans, e.g.,
//!   dbt `{{ ref('...') }}` / `{{ source(...) }}`), mirroring Python's
//!   `Rule_CP02._eval`. Returns `None` only when an applicable target
//!   identifier is *partly* templated (has at least one literal source span,
//!   e.g., `{{ env }}_MY_DB`), so Python's `_literal_spans` / `SourceFix`
//!   logic handles it.
//!
//! Like CP03 and CP05, CP02 reads `extended_capitalisation_policy`, so
//! `policy` may additionally be `pascal`, `camel`, or `snake`.

use std::collections::{HashMap, HashSet};

use sqlfluffrs_parser::{Arena, NodeId};

use crate::capitalisation::{evaluate_node, is_excluded_parent};

const TARGET_TYPES: [&str; 2] = ["naked_identifier", "properties_naked_identifier"];
// Inherited from Rule_CP01.
const EXCLUDE_TYPES: [&str; 1] = ["literal"];
// CP02 also evaluates identifiers under data_type (e.g. PostgreSQL user types).
const EXCLUDE_PARENT_TYPES: [&str; 2] = ["datetime_type_identifier", "primitive_type"];
const ALIAS_PARENT_TYPES: [&str; 3] = [
    "alias_expression",
    "column_definition",
    "with_compound_statement",
];

fn is_alias_parent(arena: &Arena, id: NodeId) -> bool {
    ALIAS_PARENT_TYPES.iter().any(|t| arena.is_type(id, t))
}

/// Mirrors `sqlfluff.utils.identifers.identifiers_policy_applicable`.
fn identifiers_policy_applicable(arena: &Arena, policy: &str, parent: Option<NodeId>) -> bool {
    match policy {
        "all" => true,
        "none" => false,
        "aliases" => parent.is_some_and(|p| is_alias_parent(arena, p)),
        "column_aliases" | "table_aliases" => {
            let Some(p) = parent else {
                return false;
            };
            if !is_alias_parent(arena, p) {
                return false;
            }
            // Walk outward from the immediate parent looking for the nearest of
            // `select_clause` or `from_clause` so a column alias inside a
            // derived table (`FROM (SELECT 1 AS x) sub`) stays scoped to its
            // inner `select_clause`.
            let mut is_inside_from = false;
            let mut cur = Some(p);
            while let Some(ancestor) = cur {
                if arena.is_type(ancestor, "select_clause") {
                    break;
                }
                if arena.is_type(ancestor, "from_clause") {
                    is_inside_from = true;
                    break;
                }
                cur = arena.parent(ancestor);
            }
            if policy == "column_aliases" {
                !is_inside_from
            } else {
                is_inside_from
            }
        }
        _ => false,
    }
}

/// Mirror Python's `bool(Rule_CP02._literal_spans(segment))` without
/// allocating. Returns `true` when any literal `RawFileSlice` overlaps
/// `source_slice` with positive codepoint width (partly templated identifier
/// needing Python's `_literal_spans` / `SourceFix` path), and `false` when the
/// identifier is entirely templated.
fn has_literal_source_span(arena: &Arena, id: NodeId) -> bool {
    let Some(pm) = arena.pos_marker_ref(id) else {
        return false;
    };
    let source_slice = pm.source_slice;
    if source_slice.stop <= source_slice.start {
        return false;
    }
    let raw_sliced = &pm.templated_file.raw_sliced;
    if raw_sliced.is_empty() {
        return false;
    }
    let start_idx = raw_sliced
        .partition_point(|rs| rs.source_idx <= source_slice.start)
        .saturating_sub(1);
    for rs in &raw_sliced[start_idx..] {
        if rs.source_idx >= source_slice.stop {
            break;
        }
        if rs.slice_type == "literal" {
            let start = rs.source_idx.max(source_slice.start);
            let stop = rs.end_source_idx().min(source_slice.stop);
            if stop > start {
                return true;
            }
        }
    }
    false
}

#[allow(clippy::too_many_arguments)]
fn walk(
    arena: &Arena,
    id: NodeId,
    parent: Option<NodeId>,
    policy: &str,
    unquoted_identifiers_policy: &str,
    dialect: &str,
    ignore_words: &HashSet<String>,
    refuted: &mut HashSet<&'static str>,
    latest_possible: &mut Option<&'static str>,
    hits: &mut Vec<(NodeId, String, String)>,
) -> Result<(), ()> {
    // Mirrors `SegmentSeekerCrawler.passes_filter` (`works_on_unparsable = False`).
    if arena.is_type(id, "unparsable") {
        return Ok(());
    }

    let children = arena.children(id);
    if !children.is_empty() {
        for &child in children {
            walk(
                arena,
                child,
                Some(id),
                policy,
                unquoted_identifiers_policy,
                dialect,
                ignore_words,
                refuted,
                latest_possible,
                hits,
            )?;
        }
        return Ok(());
    }

    if !TARGET_TYPES.iter().any(|t| arena.is_type(id, t)) {
        return Ok(());
    }

    // Databricks / SparkSQL case-sensitive Delta Change Data Feed property.
    if matches!(dialect, "databricks" | "sparksql")
        && parent.is_some_and(|p| arena.class_type(p) == "property_name_identifier")
        && arena.raw_cow(id) == "enableChangeDataFeed"
    {
        return Ok(());
    }

    if !identifiers_policy_applicable(arena, unquoted_identifiers_policy, parent) {
        return Ok(());
    }

    if EXCLUDE_TYPES.iter().any(|t| arena.is_type(id, t))
        || is_excluded_parent(arena, parent, &EXCLUDE_PARENT_TYPES)
    {
        return Ok(());
    }

    // Entirely templated identifiers are skipped (mirroring Python's
    // `not self._literal_spans(segment)`). Partly templated ones need Python's
    // `_literal_spans` / `SourceFix` handling, so signal fallback for this file.
    if arena.is_templated(id) {
        if has_literal_source_span(arena, id) {
            return Err(());
        }
        return Ok(());
    }

    if let Some((fixed, concrete)) = evaluate_node(
        arena,
        id,
        policy,
        ignore_words,
        false,
        refuted,
        latest_possible,
    ) {
        hits.push((id, fixed, concrete));
    }
    Ok(())
}

/// Detect CP02 violations on a parsed arena.
///
/// Returns `Some(violations)` where each entry is
/// `(leaf_index, fixed_raw, concrete_policy)` for every unquoted identifier
/// leaf that needs a capitalisation fix, or `None` if an applicable target
/// identifier is partly templated (contains at least one literal source span,
/// so the caller falls back to Python's `_literal_spans` / `SourceFix`
/// handling). Entirely templated identifiers are skipped in Rust.
///
/// `leaf_index` is the position in the arena's depth-first leaf order, which
/// matches Python's `raw_segments`, so the caller anchors via
/// `raw_segments[leaf_index]`. `concrete_policy` is the policy `consistent`
/// resolved to, or the configured policy otherwise.
pub fn cp02_violations(
    arena: &Arena,
    policy: &str,
    unquoted_identifiers_policy: &str,
    dialect: &str,
    ignore_words: &HashSet<String>,
) -> Option<Vec<(usize, String, String)>> {
    if dialect == "clickhouse" || unquoted_identifiers_policy == "none" {
        return Some(Vec::new());
    }

    let mut hits = Vec::new();
    let mut refuted: HashSet<&'static str> = HashSet::new();
    let mut latest_possible: Option<&'static str> = None;

    if walk(
        arena,
        arena.root(),
        None,
        policy,
        unquoted_identifiers_policy,
        dialect,
        ignore_words,
        &mut refuted,
        &mut latest_possible,
        &mut hits,
    )
    .is_err()
    {
        return None;
    }

    if hits.is_empty() {
        return Some(Vec::new());
    }

    let leaf_idx: HashMap<NodeId, usize> = arena
        .raw_segments(arena.root())
        .into_iter()
        .enumerate()
        .map(|(i, id)| (id, i))
        .collect();

    Some(
        hits.into_iter()
            .filter_map(|(id, fixed, concrete)| {
                leaf_idx.get(&id).map(|&idx| (idx, fixed, concrete))
            })
            .collect(),
    )
}

#[cfg(test)]
mod tests {
    use std::sync::Arc;

    use super::*;
    use sqlfluffrs_parser::parser::{Node, RawSegmentKwargs};
    use sqlfluffrs_types::{
        PositionMarker, RawFileSlice, Slice, TemplatedFile, TemplatedFileSlice,
    };

    fn raw(seg_type: &str, text: &str, extra_types: &[&str]) -> Node {
        let mut class_types = vec![seg_type.to_string()];
        class_types.extend(extra_types.iter().map(|t| (*t).to_string()));
        Node::new_raw(
            format!("{seg_type}Segment"),
            seg_type.to_string(),
            text.to_string(),
            None,
            class_types,
            RawSegmentKwargs::default(),
        )
    }

    fn raw_with_pos(
        seg_type: &str,
        text: &str,
        extra_types: &[&str],
        pos_marker: PositionMarker,
    ) -> Node {
        let mut class_types = vec![seg_type.to_string()];
        class_types.extend(extra_types.iter().map(|t| (*t).to_string()));
        Node::new_raw(
            format!("{seg_type}Segment"),
            seg_type.to_string(),
            text.to_string(),
            Some(pos_marker),
            class_types,
            RawSegmentKwargs::default(),
        )
    }

    fn container(seg_type: &str, children: Vec<Node>) -> Node {
        Node::Segment {
            segment_class: seg_type.to_string().into(),
            segment_type: Some(seg_type.to_string().into()),
            pos_marker: None,
            class_types: vec![seg_type.to_string()],
            children,
        }
    }

    #[test]
    fn detects_naked_and_properties_naked_identifiers_consistent() {
        // Leaves:
        // 0: "a" (naked_identifier) -> sets consistent=lower
        // 1: "B" (naked_identifier) -> fixed to "b"
        // 2: "PROP" (properties_naked_identifier) -> fixed to "prop"
        // 3: "SELECT" (keyword, not target) -> skipped
        let root = container(
            "file",
            vec![
                raw("naked_identifier", "a", &["identifier"]),
                raw("naked_identifier", "B", &["identifier"]),
                raw("properties_naked_identifier", "PROP", &["identifier"]),
                raw("keyword", "SELECT", &[]),
            ],
        );
        let arena = Arena::from_node(&root);
        let violations = cp02_violations(&arena, "consistent", "all", "ansi", &HashSet::new());
        assert_eq!(
            violations,
            Some(vec![
                (1, "b".to_string(), "lower".to_string()),
                (2, "prop".to_string(), "lower".to_string()),
            ])
        );
    }

    #[test]
    fn unquoted_identifiers_policy_filters_aliases_and_scopes_derived_tables() {
        // Mirrors:
        //   WITH cte AS (SELECT 1)
        //   SELECT col_ref AS col_alias
        //   FROM (SELECT inner_ref AS inner_alias) table_alias
        // plus a CREATE TABLE column_definition `col_def`.
        // Every identifier is lowercase so under `upper`, EVERY skipped one
        // would violate if its guard failed (non-vacuous).
        // Leaves:
        // 0: "cte"         (parent: with_compound_statement) -> alias, not inside from
        // 1: "col_ref"     (parent: column_reference inside select_clause) -> NOT alias
        // 2: "col_alias"   (parent: alias_expression inside select_clause) -> column alias
        // 3: "inner_ref"   (parent: column_reference inside inner select_clause) -> NOT alias
        // 4: "inner_alias" (parent: alias_expression inside inner select_clause inside from_clause) -> column alias!
        // 5: "table_alias" (parent: alias_expression inside from_clause) -> table alias!
        // 6: "col_def"     (parent: column_definition) -> alias, not inside from
        let root = container(
            "file",
            vec![
                container(
                    "with_compound_statement",
                    vec![raw("naked_identifier", "cte", &[])],
                ),
                container(
                    "select_clause",
                    vec![
                        container(
                            "column_reference",
                            vec![raw("naked_identifier", "col_ref", &[])],
                        ),
                        container(
                            "alias_expression",
                            vec![raw("naked_identifier", "col_alias", &[])],
                        ),
                    ],
                ),
                container(
                    "from_clause",
                    vec![
                        container(
                            "select_clause",
                            vec![
                                container(
                                    "column_reference",
                                    vec![raw("naked_identifier", "inner_ref", &[])],
                                ),
                                container(
                                    "alias_expression",
                                    vec![raw("naked_identifier", "inner_alias", &[])],
                                ),
                            ],
                        ),
                        container(
                            "alias_expression",
                            vec![raw("naked_identifier", "table_alias", &[])],
                        ),
                    ],
                ),
                container(
                    "column_definition",
                    vec![raw("naked_identifier", "col_def", &[])],
                ),
            ],
        );
        let arena = Arena::from_node(&root);
        let empty = HashSet::new();

        assert_eq!(
            cp02_violations(&arena, "upper", "none", "ansi", &empty),
            Some(vec![])
        );

        let all_ids: Vec<usize> = cp02_violations(&arena, "upper", "all", "ansi", &empty)
            .unwrap()
            .into_iter()
            .map(|(i, _, _)| i)
            .collect();
        assert_eq!(all_ids, vec![0, 1, 2, 3, 4, 5, 6]);

        let alias_ids: Vec<usize> = cp02_violations(&arena, "upper", "aliases", "ansi", &empty)
            .unwrap()
            .into_iter()
            .map(|(i, _, _)| i)
            .collect();
        assert_eq!(alias_ids, vec![0, 2, 4, 5, 6]);

        let col_alias_ids: Vec<usize> =
            cp02_violations(&arena, "upper", "column_aliases", "ansi", &empty)
                .unwrap()
                .into_iter()
                .map(|(i, _, _)| i)
                .collect();
        assert_eq!(col_alias_ids, vec![0, 2, 4, 6]);

        let tbl_alias_ids: Vec<usize> =
            cp02_violations(&arena, "upper", "table_aliases", "ansi", &empty)
                .unwrap()
                .into_iter()
                .map(|(i, _, _)| i)
                .collect();
        assert_eq!(tbl_alias_ids, vec![5]);
    }

    #[test]
    fn clickhouse_dialect_skips_all_identifiers() {
        let root = container(
            "file",
            vec![raw("naked_identifier", "badLower", &["identifier"])],
        );
        let arena = Arena::from_node(&root);
        assert_eq!(
            cp02_violations(&arena, "upper", "all", "clickhouse", &HashSet::new()),
            Some(vec![])
        );
    }

    #[test]
    fn databricks_and_sparksql_skip_enable_change_data_feed_only() {
        // Leaves:
        // 0: "enableChangeDataFeed" under property_name_identifier -> skipped in databricks/sparksql
        // 1: "otherProp" under property_name_identifier -> flagged (lower)
        // 2: "enableChangeDataFeed" under column_reference -> flagged even in databricks
        let root = container(
            "file",
            vec![
                container(
                    "property_name_identifier",
                    vec![
                        raw("properties_naked_identifier", "enableChangeDataFeed", &[]),
                        raw("properties_naked_identifier", "otherProp", &[]),
                    ],
                ),
                container(
                    "column_reference",
                    vec![raw("naked_identifier", "enableChangeDataFeed", &[])],
                ),
            ],
        );
        let arena = Arena::from_node(&root);
        let empty = HashSet::new();

        for dialect in ["databricks", "sparksql"] {
            assert_eq!(
                cp02_violations(&arena, "lower", "all", dialect, &empty),
                Some(vec![
                    (1, "otherprop".to_string(), "lower".to_string()),
                    (2, "enablechangedatafeed".to_string(), "lower".to_string()),
                ])
            );
        }
        // Other dialects do NOT exempt enableChangeDataFeed.
        assert_eq!(
            cp02_violations(&arena, "lower", "all", "ansi", &empty),
            Some(vec![
                (0, "enablechangedatafeed".to_string(), "lower".to_string()),
                (1, "otherprop".to_string(), "lower".to_string()),
                (2, "enablechangedatafeed".to_string(), "lower".to_string()),
            ])
        );
    }

    #[test]
    fn identifiers_in_data_types_are_checked_with_other_exclusions_preserved() {
        // Every skipped leaf is lowercase under `upper` so the test is non-vacuous.
        // Leaves:
        // 0: "bad_lit" (naked_identifier + literal) -> excluded by _exclude_types
        // 1: "bad_dt"  (parent: data_type) -> evaluated & fixed
        // 2: "bad_pt"  (parent: primitive_type) -> excluded by _exclude_parent_types
        // 3: "bad_dti" (parent: datetime_type_identifier) -> excluded by _exclude_parent_types
        // 4: "schema"  (parent: multi-part function_name) -> excluded
        // 5: "."       (symbol in multi-part function_name) -> not target
        // 6: "myfunc"  (parent: multi-part function_name) -> excluded
        // 7: "single"  (parent: single-child function_name) -> evaluated & fixed!
        let root = container(
            "file",
            vec![
                raw("naked_identifier", "bad_lit", &["literal"]),
                container("data_type", vec![raw("naked_identifier", "bad_dt", &[])]),
                container(
                    "primitive_type",
                    vec![raw("naked_identifier", "bad_pt", &[])],
                ),
                container(
                    "datetime_type_identifier",
                    vec![raw("naked_identifier", "bad_dti", &[])],
                ),
                container(
                    "function_name",
                    vec![
                        raw("naked_identifier", "schema", &[]),
                        raw("symbol", ".", &[]),
                        raw("naked_identifier", "myfunc", &[]),
                    ],
                ),
                container(
                    "function_name",
                    vec![raw("naked_identifier", "single", &[])],
                ),
            ],
        );
        let arena = Arena::from_node(&root);
        assert_eq!(
            cp02_violations(&arena, "upper", "all", "ansi", &HashSet::new()),
            Some(vec![
                (1, "BAD_DT".to_string(), "upper".to_string()),
                (7, "SINGLE".to_string(), "upper".to_string()),
            ])
        );
    }

    #[test]
    fn skips_unparsable_subtree_and_preserves_leaf_indices() {
        // Leaves:
        // 0: "broken" (inside unparsable) -> skipped (would violate upper)
        // 1: "after"  (outside unparsable) -> fixed at leaf index 1
        let root = container(
            "file",
            vec![
                Node::Unparsable {
                    expected: "something".to_string(),
                    pos_marker: None,
                    children: vec![raw("naked_identifier", "broken", &[])],
                },
                raw("naked_identifier", "after", &[]),
            ],
        );
        let arena = Arena::from_node(&root);
        assert_eq!(
            cp02_violations(&arena, "upper", "all", "ansi", &HashSet::new()),
            Some(vec![(1, "AFTER".to_string(), "upper".to_string())])
        );
    }

    #[test]
    fn supports_extended_policies_and_ignore_words() {
        // Leaves:
        // 0: "skipMe"  -> ignored via ignore_words (must not set consistent or trigger snake)
        // 1: "myCol1"  -> fixed under snake to "my_col_1"
        let root = container(
            "file",
            vec![
                raw("naked_identifier", "skipMe", &[]),
                raw("naked_identifier", "myCol1", &[]),
            ],
        );
        let arena = Arena::from_node(&root);
        let ignore: HashSet<String> = ["skipme".to_string()].into_iter().collect();
        assert_eq!(
            cp02_violations(&arena, "snake", "all", "ansi", &ignore),
            Some(vec![(1, "my_col_1".to_string(), "snake".to_string())])
        );
    }

    #[test]
    fn templated_applicable_target_triggers_python_fallback_while_skipped_does_not() {
        let tf = Arc::new(TemplatedFile::new(
            "{{ env }}_MY_DB".to_string(),
            "test.sql".to_string(),
            Some("DEV_MY_DB".to_string()),
            Some(vec![
                TemplatedFileSlice::new(
                    "templated".to_string(),
                    Slice::from(0..9),
                    Slice::from(0..3),
                ),
                TemplatedFileSlice::new(
                    "literal".to_string(),
                    Slice::from(9..15),
                    Slice::from(3..9),
                ),
            ]),
            Some(vec![
                RawFileSlice::new(
                    "{{ env }}".to_string(),
                    "templated".to_string(),
                    0,
                    None,
                    None,
                ),
                RawFileSlice::new("_MY_DB".to_string(), "literal".to_string(), 9, None, None),
            ]),
        ));
        let templated_pm =
            PositionMarker::new(Slice::from(0..15), Slice::from(0..9), &tf, None, None);

        // Non-alias templated identifier + non-templated violating alias.
        // Leaves:
        // 0: "DEV_MY_DB" (templated, parent: column_reference — NOT an alias)
        // 1: "bad_alias" (literal/no pos_marker, parent: alias_expression)
        let root = container(
            "file",
            vec![
                container(
                    "column_reference",
                    vec![raw_with_pos(
                        "naked_identifier",
                        "DEV_MY_DB",
                        &[],
                        templated_pm,
                    )],
                ),
                container(
                    "alias_expression",
                    vec![raw("naked_identifier", "bad_alias", &[])],
                ),
            ],
        );
        let arena = Arena::from_node(&root);
        let empty = HashSet::new();

        // Under "all", the templated identifier is applicable -> returns None (Python fallback).
        assert_eq!(
            cp02_violations(&arena, "lower", "all", "ansi", &empty),
            None
        );

        // Under "aliases", the templated non-alias is skipped before the templated
        // check, so Rust handles the alias natively without unnecessary fallback.
        assert_eq!(
            cp02_violations(&arena, "upper", "aliases", "ansi", &empty),
            Some(vec![(1, "BAD_ALIAS".to_string(), "upper".to_string())])
        );
    }

    #[test]
    fn fully_templated_identifier_is_skipped_in_rust_without_fallback() {
        // Mirror dbt `SELECT a, B FROM {{ ref('MY_TABLE') }}` with multi-byte
        // UTF-8 literal text ahead of the template slice to verify codepoint
        // indexing in `has_literal_source_span`.
        let src = "-- café\nSELECT a, B FROM {{ ref('MY_TABLE') }}";
        let prefix = "-- café\nSELECT a, B FROM ";
        let prefix_chars = prefix.chars().count();
        let tmpl_src = "{{ ref('MY_TABLE') }}";
        let tmpl_chars = tmpl_src.chars().count();
        let rendered = format!("{prefix}MY_TABLE");
        let rendered_chars = rendered.chars().count();

        let tf = Arc::new(TemplatedFile::new(
            src.to_string(),
            "test.sql".to_string(),
            Some(rendered),
            Some(vec![
                TemplatedFileSlice::new(
                    "literal".to_string(),
                    Slice::from(0..prefix_chars),
                    Slice::from(0..prefix_chars),
                ),
                TemplatedFileSlice::new(
                    "templated".to_string(),
                    Slice::from(prefix_chars..prefix_chars + tmpl_chars),
                    Slice::from(prefix_chars..rendered_chars),
                ),
            ]),
            Some(vec![
                RawFileSlice::new(prefix.to_string(), "literal".to_string(), 0, None, None),
                RawFileSlice::new(
                    tmpl_src.to_string(),
                    "templated".to_string(),
                    prefix_chars,
                    None,
                    None,
                ),
            ]),
        ));
        let fully_templated_pm = PositionMarker::new(
            Slice::from(prefix_chars..prefix_chars + tmpl_chars),
            Slice::from(prefix_chars..rendered_chars),
            &tf,
            None,
            None,
        );

        // Put the fully templated uppercase identifier at leaf 0 (before "a"
        // and "B") so the `consistent` assertion also verifies it does not
        // establish an "upper" policy before literal identifiers are seen.
        // Leaves:
        // 0: "MY_TABLE" -> fully templated -> skipped in Rust (no fallback, no violation)
        // 1: "a"        -> sets consistent=lower
        // 2: "B"        -> fixed to "b"
        let root = container(
            "file",
            vec![
                raw_with_pos(
                    "naked_identifier",
                    "MY_TABLE",
                    &["identifier"],
                    fully_templated_pm,
                ),
                raw("naked_identifier", "a", &["identifier"]),
                raw("naked_identifier", "B", &["identifier"]),
            ],
        );
        let arena = Arena::from_node(&root);
        let empty = HashSet::new();

        assert_eq!(
            cp02_violations(&arena, "consistent", "all", "ansi", &empty),
            Some(vec![(2, "b".to_string(), "lower".to_string())])
        );
        assert_eq!(
            cp02_violations(&arena, "lower", "all", "ansi", &empty),
            Some(vec![(2, "b".to_string(), "lower".to_string())])
        );
    }
}
