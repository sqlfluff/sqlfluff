//! CP05 (datatype capitalisation) detection over the parse arena.
//!
//! Mirrors `Rule_CP05._eval` over [`sqlfluffrs_parser::Arena`] while reusing
//! the shared refute/resolve/apply state machine from [`crate::capitalisation`].
//!
//! Unlike CP01/CP03/CP04, CP05 uses a container-scanning crawl shape:
//! - For every `primitive_type`, `datetime_type_identifier`, or `data_type`
//!   segment encountered in pre-order, it evaluates each direct `raw` child
//!   that is not a `symbol`, `identifier`, or `quoted_literal` *before*
//!   recursing into nested segments.
//! - For any `data_type_identifier` whose parent is not one of those three
//!   container types, it evaluates that segment directly.
//!
//! Because `SegmentSeekerCrawler` skips `unparsable` subtrees by default
//! (`works_on_unparsable = False`), the walk does not enter `unparsable` nodes.
//!
//! Like CP03, CP05 reads `extended_capitalisation_policy`, so `policy` may
//! additionally be `pascal`, `camel`, or `snake`.

use std::collections::{HashMap, HashSet};

use sqlfluffrs_parser::{Arena, NodeId};

use crate::capitalisation::evaluate_node;

const CONTAINER_TYPES: [&str; 3] = ["primitive_type", "datetime_type_identifier", "data_type"];
const EXCLUDE_CHILD_TYPES: [&str; 3] = ["symbol", "identifier", "quoted_literal"];

fn is_container_target(arena: &Arena, id: NodeId) -> bool {
    CONTAINER_TYPES.iter().any(|t| arena.is_type(id, t))
}

fn is_excluded_child(arena: &Arena, id: NodeId) -> bool {
    EXCLUDE_CHILD_TYPES.iter().any(|t| arena.is_type(id, t))
}

#[allow(clippy::too_many_arguments)]
fn walk(
    arena: &Arena,
    id: NodeId,
    parent: Option<NodeId>,
    policy: &str,
    ignore_words: &HashSet<String>,
    ignore_templated: bool,
    refuted: &mut HashSet<&'static str>,
    latest_possible: &mut Option<&'static str>,
    hits: &mut Vec<(NodeId, String, String)>,
) {
    // Mirrors `SegmentSeekerCrawler.passes_filter` (`works_on_unparsable = False`).
    if arena.is_type(id, "unparsable") {
        return;
    }

    if is_container_target(arena, id) {
        for &child in arena.children(id) {
            if is_excluded_child(arena, child) || !arena.is_type(child, "raw") {
                continue;
            }
            if let Some((fixed, concrete)) = evaluate_node(
                arena,
                child,
                policy,
                ignore_words,
                ignore_templated,
                refuted,
                latest_possible,
            ) {
                hits.push((child, fixed, concrete));
            }
        }
    }

    if arena.is_type(id, "data_type_identifier")
        && parent.is_some_and(|p| !is_container_target(arena, p))
    {
        if let Some((fixed, concrete)) = evaluate_node(
            arena,
            id,
            policy,
            ignore_words,
            ignore_templated,
            refuted,
            latest_possible,
        ) {
            hits.push((id, fixed, concrete));
        }
    }

    for &child in arena.children(id) {
        walk(
            arena,
            child,
            Some(id),
            policy,
            ignore_words,
            ignore_templated,
            refuted,
            latest_possible,
            hits,
        );
    }
}

/// Detect CP05 violations on a parsed arena.
///
/// Returns `(leaf_index, fixed_raw, concrete_policy)` for every datatype leaf
/// that needs a capitalisation fix. `leaf_index` is the position in the
/// arena's depth-first leaf order, which matches Python's `raw_segments`, so the
/// caller anchors via `raw_segments[leaf_index]`.
/// `concrete_policy` is the policy `consistent` resolved to, or the configured
/// policy otherwise.
pub fn cp05_violations(
    arena: &Arena,
    policy: &str,
    ignore_words: &HashSet<String>,
    ignore_templated: bool,
) -> Vec<(usize, String, String)> {
    let mut hits = Vec::new();
    let mut refuted: HashSet<&'static str> = HashSet::new();
    let mut latest_possible: Option<&'static str> = None;

    walk(
        arena,
        arena.root(),
        None,
        policy,
        ignore_words,
        ignore_templated,
        &mut refuted,
        &mut latest_possible,
        &mut hits,
    );

    if hits.is_empty() {
        return Vec::new();
    }

    let leaf_idx: HashMap<NodeId, usize> = arena
        .raw_segments(arena.root())
        .into_iter()
        .enumerate()
        .map(|(i, id)| (id, i))
        .collect();

    hits.into_iter()
        .filter_map(|(id, fixed, concrete)| leaf_idx.get(&id).map(|&idx| (idx, fixed, concrete)))
        .collect()
}

#[cfg(test)]
mod tests {
    use super::*;
    use sqlfluffrs_parser::parser::{Node, RawSegmentKwargs};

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
    fn scans_datatype_containers_and_skips_excluded_children() {
        // Leaves:
        // 0: "int" (data_type_identifier inside data_type) -> evaluated
        // 1: "(" (symbol inside data_type) -> skipped
        // 2: "MY_ID" (identifier inside data_type) -> skipped
        // 3: "'STR'" (quoted_literal inside data_type) -> skipped
        // 4: "VARCHAR" (data_type_identifier inside primitive_type) -> fixed to "varchar"
        // 5: "TIME" (keyword inside datetime_type_identifier) -> fixed to "time"
        let dt = container(
            "data_type",
            vec![
                raw("data_type_identifier", "int", &["word"]),
                raw("symbol", "(", &[]),
                raw("naked_identifier", "MY_ID", &["identifier"]),
                raw("quoted_literal", "'STR'", &[]),
            ],
        );
        let prim = container(
            "primitive_type",
            vec![raw("data_type_identifier", "VARCHAR", &["word"])],
        );
        let dti = container(
            "datetime_type_identifier",
            vec![raw("keyword", "TIME", &["word"])],
        );
        let tree = container("file", vec![dt, prim, dti]);
        let arena = Arena::from_node(&tree);

        let violations = cp05_violations(&arena, "consistent", &HashSet::new(), false);
        assert_eq!(
            violations,
            vec![
                (4, "varchar".to_string(), "lower".to_string()),
                (5, "time".to_string(), "lower".to_string()),
            ]
        );
    }

    #[test]
    fn handles_standalone_data_type_identifier_without_double_eval() {
        // Leaf 0: standalone data_type_identifier under create_type_statement ("mood")
        // Leaf 1: data_type_identifier under data_type ("MOOD") -> fixed once to "mood"
        let create_type = container(
            "create_type_statement",
            vec![raw("data_type_identifier", "mood", &["word"])],
        );
        let dt = container(
            "data_type",
            vec![raw("data_type_identifier", "MOOD", &["word"])],
        );
        let tree = container("file", vec![create_type, dt]);
        let arena = Arena::from_node(&tree);

        let violations = cp05_violations(&arena, "consistent", &HashSet::new(), false);
        assert_eq!(
            violations,
            vec![(1, "mood".to_string(), "lower".to_string())]
        );
    }

    #[test]
    fn evaluates_container_direct_children_before_nested_containers() {
        // Outer data_type has direct child 0 ("array"), nested data_type with leaf 1 ("STRING"),
        // and direct child 2 ("UNSIGNED").
        // Pre-order container scan evaluates leaf 0 ("array" -> lower) and leaf 2 ("UNSIGNED" ->
        // fixed to "unsigned") before recursing into nested data_type leaf 1 ("STRING" -> fixed
        // to "string").
        let nested = container(
            "data_type",
            vec![raw("data_type_identifier", "STRING", &["word"])],
        );
        let outer = container(
            "data_type",
            vec![
                raw("data_type_identifier", "array", &["word"]),
                nested,
                raw("keyword", "UNSIGNED", &["word"]),
            ],
        );
        let tree = container("file", vec![outer]);
        let arena = Arena::from_node(&tree);

        let violations = cp05_violations(&arena, "consistent", &HashSet::new(), false);
        assert_eq!(
            violations,
            vec![
                (2, "unsigned".to_string(), "lower".to_string()),
                (1, "string".to_string(), "lower".to_string()),
            ]
        );
    }

    #[test]
    fn skips_unparsable_and_preserves_subsequent_leaf_indices() {
        // Leaves 0..1 live inside an unparsable node and must not be evaluated,
        // while leaf 2 ("bigint") must keep leaf_index == 2.
        let unparsable = Node::Unparsable {
            expected: "statement".to_string(),
            pos_marker: None,
            children: vec![
                raw("data_type_identifier", "bad", &["word"]),
                raw("whitespace", " ", &[]),
            ],
        };
        let dt = container(
            "data_type",
            vec![raw("data_type_identifier", "bigint", &["word"])],
        );
        let tree = container("file", vec![unparsable, dt]);
        let arena = Arena::from_node(&tree);

        let violations = cp05_violations(&arena, "upper", &HashSet::new(), false);
        assert_eq!(
            violations,
            vec![(2, "BIGINT".to_string(), "upper".to_string())]
        );
    }

    #[test]
    fn respects_ignore_words_and_extended_policies() {
        let dt1 = container(
            "data_type",
            vec![raw("data_type_identifier", "varChar", &["word"])],
        );
        let dt2 = container(
            "data_type",
            vec![raw("data_type_identifier", "bigInt", &["word"])],
        );
        let tree = container("file", vec![dt1, dt2]);
        let arena = Arena::from_node(&tree);

        let mut ignore = HashSet::new();
        ignore.insert("varchar".to_string());

        let violations = cp05_violations(&arena, "snake", &ignore, false);
        assert_eq!(
            violations,
            vec![(1, "big_int".to_string(), "snake".to_string())]
        );
    }
}
