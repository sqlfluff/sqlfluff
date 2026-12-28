//! Pure-Rust rule registry and batch evaluator over [`sqlfluffrs_parser::Arena`].
//!
//! This module has no PyO3 dependency so the same compiled rule specifications
//! and batch evaluator serve both the Python `Linter` bridge (`RsRuleBatch`)
//! and the pure-Rust `sqlfluffrs_engine` pipeline.

use std::collections::HashSet;
use std::time::{Duration, Instant};

use sqlfluffrs_parser::Arena;

pub use crate::reflow::{ReflowConfig, ReflowSequence, ReflowTypeConfig};
use crate::result::RuleViolation;

/// Identifier for a rule implemented natively in Rust over [`Arena`].
#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
pub enum RustRuleId {
    Cp01,
    Cp02,
    Cp03,
    Cp04,
    Cp05,
    Cv02,
    Lt01,
    Lt02,
    Lt05,
}

impl RustRuleId {
    /// Canonical SQLFluff rule code (e.g. `"CP01"`, `"LT05"`).
    pub fn code(self) -> &'static str {
        match self {
            Self::Cp01 => "CP01",
            Self::Cp02 => "CP02",
            Self::Cp03 => "CP03",
            Self::Cp04 => "CP04",
            Self::Cp05 => "CP05",
            Self::Cv02 => "CV02",
            Self::Lt01 => "LT01",
            Self::Lt02 => "LT02",
            Self::Lt05 => "LT05",
        }
    }

    /// Whether this rule evaluates against a shared [`ReflowSequence`].
    pub fn needs_reflow(self) -> bool {
        matches!(self, Self::Lt01 | Self::Lt02 | Self::Lt05)
    }
}

/// Pre-parsed, owned configuration for one Rust-native rule.
///
/// Built once per `(RulePack, config)` (for example, constructing
/// `ignore_words` [`HashSet`]s once instead of per file) and reused across
/// arenas and passes.
#[derive(Clone, Debug)]
pub enum RustRuleSpec {
    Cp01 {
        policy: String,
        ignore_words: HashSet<String>,
        ignore_templated: bool,
    },
    Cp02 {
        policy: String,
        unquoted_identifiers_policy: String,
        dialect: String,
        ignore_words: HashSet<String>,
    },
    Cp03 {
        policy: String,
        dialect: String,
        ignore_words: HashSet<String>,
        ignore_templated: bool,
    },
    Cp04 {
        policy: String,
        ignore_words: HashSet<String>,
        ignore_templated: bool,
    },
    Cp05 {
        policy: String,
        dialect: String,
        ignore_words: HashSet<String>,
        ignore_templated: bool,
    },
    Cv02,
    Lt01,
    Lt02,
    Lt05 {
        ignore_comment_lines: bool,
        ignore_comment_clauses: bool,
        ignore_url_comment_lines: bool,
    },
}

impl RustRuleSpec {
    /// Return the [`RustRuleId`] for this rule specification.
    pub fn id(&self) -> RustRuleId {
        match self {
            Self::Cp01 { .. } => RustRuleId::Cp01,
            Self::Cp02 { .. } => RustRuleId::Cp02,
            Self::Cp03 { .. } => RustRuleId::Cp03,
            Self::Cp04 { .. } => RustRuleId::Cp04,
            Self::Cp05 { .. } => RustRuleId::Cp05,
            Self::Cv02 => RustRuleId::Cv02,
            Self::Lt01 => RustRuleId::Lt01,
            Self::Lt02 => RustRuleId::Lt02,
            Self::Lt05 { .. } => RustRuleId::Lt05,
        }
    }

    /// Canonical SQLFluff rule code (e.g. `"CP01"`, `"LT05"`).
    pub fn code(&self) -> &'static str {
        self.id().code()
    }

    /// Whether this rule evaluates against a shared [`ReflowSequence`].
    pub fn needs_reflow(&self) -> bool {
        self.id().needs_reflow()
    }
}

/// Outcome of evaluating one [`RustRuleSpec`] against an [`Arena`].
#[derive(Clone, Debug, PartialEq, Eq)]
pub enum RuleEvalOutcome {
    /// Rule declined native evaluation (e.g. `LT02` on templated SQL, `CP02`
    /// on a partly templated identifier, `LT05` with `ignore_url_comment_lines`
    /// on commented SQL) — caller should fall back to Python.
    Declined,
    /// Pure leaf text replacements `(leaf_index, fixed_raw, description)`.
    LeafEdits(Vec<(usize, String, String)>),
    /// General structural violations using the unified [`RuleViolation`] IR.
    Violations(Vec<RuleViolation>),
}

impl RuleEvalOutcome {
    /// True when this outcome either declined or produced at least one finding.
    pub fn is_non_empty_or_declined(&self) -> bool {
        match self {
            Self::Declined => true,
            Self::LeafEdits(v) => !v.is_empty(),
            Self::Violations(v) => !v.is_empty(),
        }
    }
}

/// Per-rule evaluation record returned by [`eval_rules_on_arena`].
#[derive(Clone, Debug)]
pub struct RuleEvalResult {
    /// Index of the evaluated rule in the input `rules` slice.
    pub slot_idx: usize,
    /// Evaluation outcome.
    pub outcome: RuleEvalOutcome,
    /// Wall-clock duration spent evaluating this rule.
    pub elapsed: Duration,
}

fn format_capitalisation_description(elem: &str, policy: &str, concrete: &str) -> String {
    let consistency = if policy == "consistent" {
        "consistently "
    } else {
        ""
    };
    if concrete == "capitalise" {
        format!("{elem} must be {consistency}capitalised.")
    } else {
        format!("{elem} must be {consistency}{concrete} case.")
    }
}

fn format_capitalisation_edits(
    elem: &str,
    policy: &str,
    raw_violations: Vec<(usize, String, String)>,
) -> Vec<(usize, String, String)> {
    raw_violations
        .into_iter()
        .map(|(leaf_idx, fixed_raw, concrete)| {
            let desc = format_capitalisation_description(elem, policy, &concrete);
            (leaf_idx, fixed_raw, desc)
        })
        .collect()
}

fn eval_one_rule(
    arena: &Arena,
    reflow_config: Option<&ReflowConfig>,
    shared_seq: &mut Option<ReflowSequence>,
    spec: &RustRuleSpec,
) -> RuleEvalOutcome {
    match spec {
        RustRuleSpec::Cp01 {
            policy,
            ignore_words,
            ignore_templated,
        } => {
            let vs = crate::cp01::cp01_violations(arena, policy, ignore_words, *ignore_templated);
            RuleEvalOutcome::LeafEdits(format_capitalisation_edits("Keywords", policy, vs))
        }
        RustRuleSpec::Cp02 {
            policy,
            unquoted_identifiers_policy,
            dialect,
            ignore_words,
        } => match crate::cp02::cp02_violations(
            arena,
            policy,
            unquoted_identifiers_policy,
            dialect,
            ignore_words,
        ) {
            Some(vs) => RuleEvalOutcome::LeafEdits(format_capitalisation_edits(
                "Unquoted identifiers",
                policy,
                vs,
            )),
            None => RuleEvalOutcome::Declined,
        },
        RustRuleSpec::Cp03 {
            policy,
            dialect,
            ignore_words,
            ignore_templated,
        } => {
            if dialect == "clickhouse" {
                return RuleEvalOutcome::LeafEdits(Vec::new());
            }
            let vs = crate::cp03::cp03_violations(arena, policy, ignore_words, *ignore_templated);
            RuleEvalOutcome::LeafEdits(format_capitalisation_edits("Function names", policy, vs))
        }
        RustRuleSpec::Cp04 {
            policy,
            ignore_words,
            ignore_templated,
        } => {
            let vs = crate::cp04::cp04_violations(arena, policy, ignore_words, *ignore_templated);
            RuleEvalOutcome::LeafEdits(format_capitalisation_edits(
                "Boolean/null literals",
                policy,
                vs,
            ))
        }
        RustRuleSpec::Cp05 {
            policy,
            dialect,
            ignore_words,
            ignore_templated,
        } => {
            if dialect == "clickhouse" {
                return RuleEvalOutcome::LeafEdits(Vec::new());
            }
            let vs = crate::cp05::cp05_violations(arena, policy, ignore_words, *ignore_templated);
            RuleEvalOutcome::LeafEdits(format_capitalisation_edits("Datatypes", policy, vs))
        }
        RustRuleSpec::Cv02 => match crate::cv02::cv02_rule_violations(arena) {
            Some(vs) => RuleEvalOutcome::Violations(vs),
            None => RuleEvalOutcome::Declined,
        },
        RustRuleSpec::Lt01 => {
            let Some(cfg) = reflow_config else {
                return RuleEvalOutcome::Declined;
            };
            let seq = shared_seq.get_or_insert_with(|| crate::reflow::build(arena, cfg));
            match crate::reflow::respace(arena, cfg, seq) {
                Some(vs) => RuleEvalOutcome::Violations(vs),
                None => RuleEvalOutcome::Declined,
            }
        }
        RustRuleSpec::Lt02 => {
            let Some(cfg) = reflow_config else {
                return RuleEvalOutcome::Declined;
            };
            let seq = shared_seq.get_or_insert_with(|| crate::reflow::build(arena, cfg));
            match crate::reflow::reindent(arena, cfg, seq) {
                Some(vs) => RuleEvalOutcome::Violations(vs),
                None => RuleEvalOutcome::Declined,
            }
        }
        RustRuleSpec::Lt05 {
            ignore_comment_lines,
            ignore_comment_clauses,
            ignore_url_comment_lines,
        } => {
            let Some(cfg) = reflow_config else {
                return RuleEvalOutcome::Declined;
            };
            let seq = shared_seq.get_or_insert_with(|| crate::reflow::build(arena, cfg));
            match crate::reflow::break_long_lines(
                arena,
                cfg,
                seq,
                *ignore_comment_lines,
                *ignore_url_comment_lines,
                *ignore_comment_clauses,
            ) {
                Some(vs) => RuleEvalOutcome::Violations(vs),
                None => RuleEvalOutcome::Declined,
            }
        }
    }
}

/// Evaluate a slice of [`RustRuleSpec`]s against an immutable [`Arena`].
///
/// - Lazily builds [`ReflowSequence`] **at most once** on the first reflow
///   rule that executes, sharing `&ReflowSequence` across all subsequent
///   reflow rules (`LT01`, `LT02`, `LT05`, ...).
/// - Starts at `start_idx` (returning an empty `Vec` if `start_idx >= rules.len()`).
/// - When `stop_on_non_empty` is `true` (used by `fix=True` loops), stops
///   immediately after the first rule that produces non-empty findings or
///   [`RuleEvalOutcome::Declined`].
/// - When `stop_on_non_empty` is `false` (used by `fix=False` lint), runs all
///   rules from `start_idx..rules.len()` in one pass.
pub fn eval_rules_on_arena(
    arena: &Arena,
    reflow_config: Option<&ReflowConfig>,
    rules: &[RustRuleSpec],
    start_idx: usize,
    stop_on_non_empty: bool,
) -> (Vec<RuleEvalResult>, Option<ReflowSequence>) {
    if start_idx >= rules.len() {
        return (Vec::new(), None);
    }

    let mut results = Vec::with_capacity(rules.len() - start_idx);
    let mut shared_seq: Option<ReflowSequence> = None;

    for (slot_idx, spec) in rules.iter().enumerate().skip(start_idx) {
        let t0 = Instant::now();
        let outcome = eval_one_rule(arena, reflow_config, &mut shared_seq, spec);
        let should_stop = stop_on_non_empty && outcome.is_non_empty_or_declined();
        results.push(RuleEvalResult {
            slot_idx,
            outcome,
            elapsed: t0.elapsed(),
        });
        if should_stop {
            break;
        }
    }

    (results, shared_seq)
}

#[cfg(test)]
mod tests {
    use std::sync::Arc;

    use super::*;
    use sqlfluffrs_parser::parser::{Node, RawSegmentKwargs};
    use sqlfluffrs_types::{PositionMarker, Slice, TemplatedFile};

    fn raw(seg_type: &str, text: &str, extra_types: &[&str]) -> Node {
        let mut class_types = vec![seg_type.to_string(), "raw".to_string()];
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

    fn raw_with_pos(seg_type: &str, text: &str, extra_types: &[&str], pm: PositionMarker) -> Node {
        let mut class_types = vec![seg_type.to_string(), "raw".to_string()];
        class_types.extend(extra_types.iter().map(|t| (*t).to_string()));
        Node::new_raw(
            format!("{seg_type}Segment"),
            seg_type.to_string(),
            text.to_string(),
            Some(pm),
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

    fn positioned_arena(parts: &[(&str, &str, &[&str])]) -> Arena {
        let full: String = parts.iter().map(|(_, text, _)| *text).collect();
        let tf = Arc::new(TemplatedFile::new(
            full,
            "<string>".to_string(),
            None,
            None,
            None,
        ));
        let mut offset = 0usize;
        let mut line_no = 1usize;
        let mut line_pos = 1usize;
        let mut children = Vec::with_capacity(parts.len());
        for (seg_type, text, extra) in parts {
            let char_len = text.chars().count();
            let pm = PositionMarker::new(
                Slice::from(offset..offset + char_len),
                Slice::from(offset..offset + char_len),
                &tf,
                Some(line_no),
                Some(line_pos),
            );
            children.push(raw_with_pos(seg_type, text, extra, pm));
            for ch in text.chars() {
                if ch == '\n' {
                    line_no += 1;
                    line_pos = 1;
                } else {
                    line_pos += 1;
                }
            }
            offset += char_len;
        }
        let root = container("file", children);
        Arena::from_node(&root)
    }

    #[test]
    fn rule_id_metadata_and_needs_reflow() {
        assert_eq!(RustRuleId::Cp01.code(), "CP01");
        assert_eq!(RustRuleId::Cp02.code(), "CP02");
        assert_eq!(RustRuleId::Cp03.code(), "CP03");
        assert_eq!(RustRuleId::Cp04.code(), "CP04");
        assert_eq!(RustRuleId::Cp05.code(), "CP05");
        assert_eq!(RustRuleId::Cv02.code(), "CV02");
        assert_eq!(RustRuleId::Lt01.code(), "LT01");
        assert_eq!(RustRuleId::Lt02.code(), "LT02");
        assert_eq!(RustRuleId::Lt05.code(), "LT05");

        assert!(!RustRuleId::Cp01.needs_reflow());
        assert!(!RustRuleId::Cv02.needs_reflow());
        assert!(RustRuleId::Lt01.needs_reflow());
        assert!(RustRuleId::Lt02.needs_reflow());
        assert!(RustRuleId::Lt05.needs_reflow());
    }

    #[test]
    fn evaluates_all_capitalisation_and_cv02_rules_without_building_reflow() {
        let tree = container(
            "file",
            vec![
                raw("keyword", "select", &["word", "code"]),
                raw("naked_identifier", "BadCol", &["identifier", "code"]),
                container(
                    "function",
                    vec![container(
                        "function_name",
                        vec![raw("function_name_identifier", "ifnull", &["word", "code"])],
                    )],
                ),
                raw("boolean_literal", "true", &["keyword", "literal", "code"]),
                container(
                    "data_type",
                    vec![raw("data_type_identifier", "varchar", &["word", "code"])],
                ),
            ],
        );
        let arena = Arena::from_node(&tree);
        let specs = vec![
            RustRuleSpec::Cp01 {
                policy: "upper".to_string(),
                ignore_words: HashSet::new(),
                ignore_templated: false,
            },
            RustRuleSpec::Cp02 {
                policy: "lower".to_string(),
                unquoted_identifiers_policy: "all".to_string(),
                dialect: "ansi".to_string(),
                ignore_words: HashSet::new(),
            },
            RustRuleSpec::Cp03 {
                policy: "upper".to_string(),
                dialect: "ansi".to_string(),
                ignore_words: HashSet::new(),
                ignore_templated: false,
            },
            RustRuleSpec::Cp04 {
                policy: "upper".to_string(),
                ignore_words: HashSet::new(),
                ignore_templated: false,
            },
            RustRuleSpec::Cp05 {
                policy: "upper".to_string(),
                dialect: "ansi".to_string(),
                ignore_words: HashSet::new(),
                ignore_templated: false,
            },
            RustRuleSpec::Cv02,
        ];

        let (results, seq) = eval_rules_on_arena(&arena, None, &specs, 0, false);
        assert!(
            seq.is_none(),
            "ReflowSequence must not be built when no reflow rules run"
        );
        assert_eq!(results.len(), 6);

        assert_eq!(
            results[0].outcome,
            RuleEvalOutcome::LeafEdits(vec![(
                0,
                "SELECT".to_string(),
                "Keywords must be upper case.".to_string(),
            )])
        );
        assert_eq!(
            results[1].outcome,
            RuleEvalOutcome::LeafEdits(vec![(
                1,
                "badcol".to_string(),
                "Unquoted identifiers must be lower case.".to_string(),
            )])
        );
        assert_eq!(
            results[2].outcome,
            RuleEvalOutcome::LeafEdits(vec![(
                2,
                "IFNULL".to_string(),
                "Function names must be upper case.".to_string(),
            )])
        );
        assert_eq!(
            results[3].outcome,
            RuleEvalOutcome::LeafEdits(vec![(
                3,
                "TRUE".to_string(),
                "Boolean/null literals must be upper case.".to_string(),
            )])
        );
        assert_eq!(
            results[4].outcome,
            RuleEvalOutcome::LeafEdits(vec![(
                4,
                "VARCHAR".to_string(),
                "Datatypes must be upper case.".to_string(),
            )])
        );
        match &results[5].outcome {
            RuleEvalOutcome::Violations(vs) => {
                assert_eq!(vs.len(), 1);
                assert_eq!(vs[0].description, "Use 'COALESCE' instead of 'IFNULL'.");
            }
            other => panic!("expected CV02 Violations, got {other:?}"),
        }
    }

    #[test]
    fn shares_single_reflow_sequence_across_lt01_lt02_lt05() {
        let arena = positioned_arena(&[
            ("keyword", "SELECT", &["word", "code"]),
            ("whitespace", "  ", &[]),
            ("naked_identifier", "very_long_identifier_name", &["code"]),
            ("newline", "\n", &[]),
            ("end_of_file", "", &["meta"]),
        ]);
        let cfg = ReflowConfig {
            max_line_length: 15,
            ..Default::default()
        };

        let specs = vec![
            RustRuleSpec::Lt01,
            RustRuleSpec::Lt02,
            RustRuleSpec::Lt05 {
                ignore_comment_lines: false,
                ignore_comment_clauses: false,
                ignore_url_comment_lines: false,
            },
        ];

        let (results, seq) = eval_rules_on_arena(&arena, Some(&cfg), &specs, 0, false);
        assert!(seq.is_some());
        assert_eq!(results.len(), 3);
        // LT01 flags the double space.
        assert!(matches!(
            &results[0].outcome,
            RuleEvalOutcome::Violations(vs) if !vs.is_empty()
        ));
        // LT02 runs cleanly on the same ReflowSequence.
        assert!(matches!(
            &results[1].outcome,
            RuleEvalOutcome::Violations(vs) if vs.is_empty()
        ));
        // LT05 flags the line exceeding 15 chars on the same ReflowSequence.
        assert!(matches!(
            &results[2].outcome,
            RuleEvalOutcome::Violations(vs) if !vs.is_empty()
        ));
    }

    #[test]
    fn stop_on_non_empty_halts_immediately_and_resumes_from_start_idx() {
        let arena = positioned_arena(&[
            ("keyword", "SELECT", &["word", "code"]),
            ("whitespace", "  ", &[]),
            ("naked_identifier", "badCol", &["identifier", "code"]),
            ("newline", "\n", &[]),
        ]);
        let cfg = ReflowConfig::default();
        let specs = vec![
            RustRuleSpec::Cp01 {
                policy: "upper".to_string(),
                ignore_words: HashSet::new(),
                ignore_templated: false,
            },
            RustRuleSpec::Cp02 {
                policy: "lower".to_string(),
                unquoted_identifiers_policy: "all".to_string(),
                dialect: "ansi".to_string(),
                ignore_words: HashSet::new(),
            },
            RustRuleSpec::Lt01,
            RustRuleSpec::Lt02,
        ];

        // Start at 0: CP01 is clean, CP02 has a violation -> stops at slot 1
        // WITHOUT building ReflowSequence or running LT01/LT02.
        let (first_run, seq1) = eval_rules_on_arena(&arena, Some(&cfg), &specs, 0, true);
        assert!(seq1.is_none());
        assert_eq!(first_run.len(), 2);
        assert_eq!(first_run[0].slot_idx, 0);
        assert_eq!(first_run[0].outcome, RuleEvalOutcome::LeafEdits(vec![]));
        assert_eq!(first_run[1].slot_idx, 1);
        assert!(first_run[1].outcome.is_non_empty_or_declined());

        // Resume at start_idx = 2: LT01 has a violation -> stops at slot 2 without running LT02.
        let (second_run, seq2) = eval_rules_on_arena(&arena, Some(&cfg), &specs, 2, true);
        assert!(seq2.is_some());
        assert_eq!(second_run.len(), 1);
        assert_eq!(second_run[0].slot_idx, 2);
        assert!(second_run[0].outcome.is_non_empty_or_declined());
    }

    #[test]
    fn lt05_handles_ignore_url_comment_lines_natively_in_registry() {
        let full = "-- https://example.com/a/very/long/url\nSELECT 1\n".to_string();
        let tf = Arc::new(TemplatedFile::new(
            full,
            "<string>".to_string(),
            None,
            None,
            None,
        ));
        let comment_text = "-- https://example.com/a/very/long/url";
        let comment_len = comment_text.len();
        let comment_node = Node::new_raw(
            "CommentSegment".to_string(),
            "inline_comment".to_string(),
            comment_text.to_string(),
            Some(PositionMarker::new(
                Slice::from(0..comment_len),
                Slice::from(0..comment_len),
                &tf,
                Some(1),
                Some(1),
            )),
            vec!["inline_comment".to_string(), "comment".to_string()],
            RawSegmentKwargs {
                trim_start: Some(Arc::new(vec!["--".to_string()])),
                ..Default::default()
            },
        );
        let parts = [
            ("newline", "\n", &[][..], comment_len, 1, comment_len + 1),
            (
                "keyword",
                "SELECT",
                &["word", "code"][..],
                comment_len + 1,
                2,
                1,
            ),
            ("whitespace", " ", &[][..], comment_len + 7, 2, 7),
            ("literal", "1", &["code"][..], comment_len + 8, 2, 8),
            ("newline", "\n", &[][..], comment_len + 9, 2, 9),
        ];
        let mut children = vec![comment_node];
        for (seg_type, text, extra, start, line_no, line_pos) in parts {
            let pm = PositionMarker::new(
                Slice::from(start..start + text.len()),
                Slice::from(start..start + text.len()),
                &tf,
                Some(line_no),
                Some(line_pos),
            );
            children.push(raw_with_pos(seg_type, text, extra, pm));
        }
        let arena = Arena::from_node(&container("file", children));
        assert!(arena.has_comments());

        let cfg = ReflowConfig {
            max_line_length: 20,
            ..Default::default()
        };
        let specs_ignore = vec![RustRuleSpec::Lt05 {
            ignore_comment_lines: false,
            ignore_comment_clauses: false,
            ignore_url_comment_lines: true,
        }];
        let (results_ignore, seq) =
            eval_rules_on_arena(&arena, Some(&cfg), &specs_ignore, 0, false);
        assert!(seq.is_some());
        assert_eq!(results_ignore.len(), 1);
        assert!(matches!(
            &results_ignore[0].outcome,
            RuleEvalOutcome::Violations(vs) if vs.is_empty()
        ));

        let specs_report = vec![RustRuleSpec::Lt05 {
            ignore_comment_lines: false,
            ignore_comment_clauses: false,
            ignore_url_comment_lines: false,
        }];
        let (results_report, _) = eval_rules_on_arena(&arena, Some(&cfg), &specs_report, 0, false);
        assert_eq!(results_report.len(), 1);
        assert!(matches!(
            &results_report[0].outcome,
            RuleEvalOutcome::Violations(vs) if vs.len() == 1
        ));
    }

    #[test]
    fn clickhouse_skips_cp02_cp03_cp05() {
        let tree = container(
            "file",
            vec![
                raw("naked_identifier", "BadCol", &["identifier", "code"]),
                container(
                    "function",
                    vec![container(
                        "function_name",
                        vec![raw("function_name_identifier", "myFunc", &["word", "code"])],
                    )],
                ),
                container(
                    "data_type",
                    vec![raw("data_type_identifier", "String", &["word", "code"])],
                ),
            ],
        );
        let arena = Arena::from_node(&tree);
        let specs = vec![
            RustRuleSpec::Cp02 {
                policy: "lower".to_string(),
                unquoted_identifiers_policy: "all".to_string(),
                dialect: "clickhouse".to_string(),
                ignore_words: HashSet::new(),
            },
            RustRuleSpec::Cp03 {
                policy: "lower".to_string(),
                dialect: "clickhouse".to_string(),
                ignore_words: HashSet::new(),
                ignore_templated: false,
            },
            RustRuleSpec::Cp05 {
                policy: "lower".to_string(),
                dialect: "clickhouse".to_string(),
                ignore_words: HashSet::new(),
                ignore_templated: false,
            },
        ];

        let (results, _) = eval_rules_on_arena(&arena, None, &specs, 0, false);
        assert_eq!(results.len(), 3);
        for r in results {
            assert_eq!(r.outcome, RuleEvalOutcome::LeafEdits(vec![]));
        }
    }
}
