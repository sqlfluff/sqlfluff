//! CV02 (`convention.coalesce`) detection over the parse arena.
//!
//! Mirrors `Rule_CV02._eval` over [`sqlfluffrs_parser::Arena`]:
//! - Walks the arena in pre-order, skipping `unparsable` subtrees (matching
//!   `SegmentSeekerCrawler({"function"})` with `works_on_unparsable = False`).
//! - For every `function` node, inspects its first direct `function_name`
//!   child.
//! - If that `function_name` has exactly one child (unqualified call) and that
//!   child is a `function_name_identifier` whose uppercased raw text is
//!   `"IFNULL"` or `"NVL"`, records its leaf index.

use std::collections::HashMap;

use sqlfluffrs_parser::{Arena, NodeId};

use crate::result::{EditPiece, FixKind, RuleFix, RuleViolation};

fn walk(arena: &Arena, id: NodeId, hits: &mut Vec<NodeId>) -> bool {
    // Mirrors `SegmentSeekerCrawler.passes_filter` (`works_on_unparsable = False`).
    if arena.is_type(id, "unparsable") {
        return true;
    }

    if arena.is_type(id, "function") {
        if let Some(&fn_name) = arena
            .children(id)
            .iter()
            .find(|&&child| arena.is_type(child, "function_name"))
        {
            let fn_children = arena.children(fn_name);
            if fn_children.len() == 1 {
                let identifier = fn_children[0];
                if arena.is_type(identifier, "function_name_identifier") {
                    let upper = arena.raw_upper(identifier);
                    if upper == "IFNULL" || upper == "NVL" {
                        if !arena.is_raw(identifier) {
                            return false;
                        }
                        hits.push(identifier);
                    }
                }
            }
        }
    }

    for &child in arena.children(id) {
        if !walk(arena, child, hits) {
            return false;
        }
    }
    true
}

/// Detect CV02 violations on a parsed arena using the unified [`RuleViolation`] IR.
///
/// Returns `None` if a matching `function_name_identifier` is not a raw leaf
/// segment so the caller can fall back to Python.
pub fn cv02_rule_violations(arena: &Arena) -> Option<Vec<RuleViolation>> {
    let mut hits = Vec::new();
    if !walk(arena, arena.root(), &mut hits) {
        return None;
    }

    Some(
        hits.into_iter()
            .map(|id| {
                let upper = arena.raw_upper(id);
                RuleViolation::new(
                    id,
                    format!("Use 'COALESCE' instead of '{upper}'."),
                    vec![RuleFix {
                        kind: FixKind::Replace,
                        fix_anchor: id,
                        edits: vec![EditPiece::NewLeaf {
                            raw: "COALESCE".to_string(),
                            segment_class: "WordSegment".to_string(),
                            segment_type: "function_name_identifier".to_string(),
                        }],
                    }],
                )
            })
            .collect(),
    )
}

/// Detect CV02 violations on a parsed arena.
///
/// Returns `Some(leaf_indices)` where each `leaf_index` is the position in the
/// arena's depth-first leaf order (1:1 with Python's `raw_segments`), so the
/// caller anchors via `raw_segments[leaf_index]`. Returns `None` if a matching
/// `function_name_identifier` is not a raw leaf segment so the Python rule can
/// handle it.
pub fn cv02_violations(arena: &Arena) -> Option<Vec<usize>> {
    let mut hits = Vec::new();
    if !walk(arena, arena.root(), &mut hits) {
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

    hits.into_iter()
        .map(|id| leaf_idx.get(&id).copied())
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

    fn fn_call(name_children: Vec<Node>, args: Vec<Node>) -> Node {
        let mut children = vec![container("function_name", name_children)];
        if !args.is_empty() {
            children.push(container("bracketed", args));
        }
        container("function", children)
    }

    #[test]
    fn flags_ifnull_and_nvl_case_insensitively_and_ignores_coalesce() {
        // Leaves:
        // 0: "ifnull" -> flagged
        // 1: "NVL" -> flagged
        // 2: "IfNull" -> flagged
        // 3: "coalesce" -> ignored
        let tree = container(
            "file",
            vec![
                fn_call(
                    vec![raw("function_name_identifier", "ifnull", &["word"])],
                    vec![],
                ),
                fn_call(
                    vec![raw("function_name_identifier", "NVL", &["word"])],
                    vec![],
                ),
                fn_call(
                    vec![raw("function_name_identifier", "IfNull", &["word"])],
                    vec![],
                ),
                fn_call(
                    vec![raw("function_name_identifier", "coalesce", &["word"])],
                    vec![],
                ),
            ],
        );
        let arena = Arena::from_node(&tree);

        assert_eq!(cv02_violations(&arena), Some(vec![0, 1, 2]));
    }

    #[test]
    fn ignores_qualified_function_names_and_non_identifier_segments() {
        let qualified = fn_call(
            vec![
                raw("naked_identifier", "myschema", &["identifier"]),
                raw("symbol", ".", &[]),
                raw("function_name_identifier", "nvl", &["word"]),
            ],
            vec![],
        );
        let quoted = fn_call(
            vec![raw("quoted_identifier", "\"ifnull\"", &["identifier"])],
            vec![],
        );
        let tree = container("file", vec![qualified, quoted]);
        let arena = Arena::from_node(&tree);

        assert_eq!(cv02_violations(&arena), Some(vec![]));
    }

    #[test]
    fn ignores_function_name_outside_function_call() {
        // e.g. CREATE FUNCTION ifnull(...)
        let ddl = container(
            "create_function_statement",
            vec![container(
                "function_name",
                vec![raw("function_name_identifier", "ifnull", &["word"])],
            )],
        );
        let tree = container("file", vec![ddl]);
        let arena = Arena::from_node(&tree);

        assert_eq!(cv02_violations(&arena), Some(vec![]));
    }

    #[test]
    fn visits_nested_functions_in_preorder() {
        // ifnull(nvl(a, b), 0)
        // Leaves: 0="ifnull", 1="nvl", 2="a"
        let inner = fn_call(
            vec![raw("function_name_identifier", "nvl", &["word"])],
            vec![raw("naked_identifier", "a", &[])],
        );
        let outer = fn_call(
            vec![raw("function_name_identifier", "ifnull", &["word"])],
            vec![inner],
        );
        let tree = container("file", vec![outer]);
        let arena = Arena::from_node(&tree);

        assert_eq!(cv02_violations(&arena), Some(vec![0, 1]));
    }

    #[test]
    fn skips_unparsable_subtrees() {
        let unparsable = container(
            "unparsable",
            vec![fn_call(
                vec![raw("function_name_identifier", "ifnull", &["word"])],
                vec![],
            )],
        );
        let valid = fn_call(
            vec![raw("function_name_identifier", "nvl", &["word"])],
            vec![],
        );
        let tree = container("file", vec![unparsable, valid]);
        let arena = Arena::from_node(&tree);

        // Leaf 0 is inside unparsable (skipped), leaf 1 is "nvl".
        assert_eq!(cv02_violations(&arena), Some(vec![1]));
    }

    #[test]
    fn returns_none_when_matching_identifier_is_not_raw_leaf() {
        let compound_ident =
            container("function_name_identifier", vec![raw("word", "ifnull", &[])]);
        let tree = container("file", vec![fn_call(vec![compound_ident], vec![])]);
        let arena = Arena::from_node(&tree);

        assert_eq!(cv02_violations(&arena), None);
    }
}
