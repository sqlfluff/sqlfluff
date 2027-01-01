use std::collections::{HashMap, HashSet};

fn split_exclusions(s: &str) -> Vec<String> {
    s.split(',')
        .map(|s| s.trim().to_string())
        .filter(|s| !s.is_empty())
        .collect()
}

/// `[sqlfluff:layout:type:<type>]` for one segment type.
#[derive(Default, Clone)]
pub(crate) struct ReflowTypeConfig {
    pub spacing_before: Option<String>,
    pub spacing_after: Option<String>,
    pub spacing_within: Option<String>,
    pub line_position: Option<String>,
    pub keyword_line_position: Option<String>,
    pub keyword_line_position_exclusions: Option<Vec<String>>,
}

/// Rust representation of Python's `ReflowConfig`.
pub(crate) struct ReflowConfig {
    pub(crate) types: HashMap<String, ReflowTypeConfig>,
    pub(crate) tab_space_size: usize,
    pub(crate) indent_unit: String,
    pub(crate) max_line_length: isize,
    pub(crate) implicit_indents: String,
    pub(crate) trailing_comments: String,
    pub(crate) list_wrapping: String,
    pub(crate) ignore_comment_lines: bool,
    pub(crate) skip_indentation_in: HashSet<String>,
    pub(crate) skip_implicit_indents_in: HashSet<String>,
}

impl Default for ReflowConfig {
    fn default() -> Self {
        Self {
            types: HashMap::new(),
            tab_space_size: 4,
            indent_unit: "space".into(),
            max_line_length: 80,
            implicit_indents: "forbid".into(),
            trailing_comments: "before".into(),
            list_wrapping: "one_per_line".into(),
            ignore_comment_lines: false,
            skip_indentation_in: HashSet::new(),
            skip_implicit_indents_in: HashSet::new(),
        }
    }
}

impl ReflowConfig {
    #[cfg_attr(not(test), allow(dead_code))]
    pub(crate) fn from_layout(layout: HashMap<String, HashMap<String, String>>) -> Self {
        let types = layout
            .into_iter()
            .map(|(seg_type, mut cfg)| {
                let mut take = |k: &str| cfg.remove(k).filter(|v| !v.is_empty());
                let tc = ReflowTypeConfig {
                    spacing_before: take("spacing_before"),
                    spacing_after: take("spacing_after"),
                    spacing_within: take("spacing_within"),
                    line_position: take("line_position"),
                    keyword_line_position: take("keyword_line_position"),
                    keyword_line_position_exclusions: take("keyword_line_position_exclusions")
                        .map(|v| split_exclusions(&v)),
                };
                (seg_type, tc)
            })
            .collect();
        ReflowConfig {
            types,
            ..Default::default()
        }
    }

    /// `reindent.construct_single_indent`. Returns `None` on invalid `indent_unit`.
    pub(crate) fn construct_single_indent(&self) -> Option<String> {
        match self.indent_unit.as_str() {
            "tab" => Some("\t".to_string()),
            "space" => Some(" ".repeat(self.tab_space_size)),
            _ => None,
        }
    }

    /// Derive `indentation_align_following` for `comma` / `binary_operator`,
    /// mirroring `ReflowSequence.reindent()`. Returns `None` if an unsupported
    /// `spacing_after` value is configured (so Python raises `NotImplementedError`).
    pub(crate) fn indentation_align_following(&self) -> Option<HashMap<String, usize>> {
        let mut align = HashMap::new();
        for seg_type in ["comma", "binary_operator"] {
            let mut block_cfg = ReflowBlockConfig::default();
            if let Some(tc) = self.types.get(seg_type) {
                block_cfg.incorporate(tc);
            }
            if block_cfg.line_position.as_deref() == Some("leading:align-following") {
                let spaces_after = match block_cfg.spacing_after.as_str() {
                    "single" => 1,
                    "touch" | "touch:leading" => 0,
                    _ => return None,
                };
                align.insert(seg_type.to_string(), spaces_after);
            }
        }
        Some(align)
    }
}

/// Python's `BlockConfig`.
#[derive(Clone)]
pub(crate) struct ReflowBlockConfig {
    pub(crate) spacing_before: String,
    pub(crate) spacing_after: String,
    pub(crate) spacing_within: Option<String>,
    pub(crate) line_position: Option<String>,
    pub(crate) keyword_line_position: Option<String>,
    pub(crate) keyword_line_position_exclusions: Vec<String>,
}

impl Default for ReflowBlockConfig {
    fn default() -> Self {
        ReflowBlockConfig {
            spacing_before: "single".into(),
            spacing_after: "single".into(),
            spacing_within: None,
            line_position: None,
            keyword_line_position: None,
            keyword_line_position_exclusions: Vec::new(),
        }
    }
}

impl ReflowBlockConfig {
    /// `BlockConfig.incorporate(config=...)`.
    pub(super) fn incorporate(&mut self, c: &ReflowTypeConfig) {
        if let Some(v) = &c.spacing_before {
            self.spacing_before.clone_from(v);
        }
        if let Some(v) = &c.spacing_after {
            self.spacing_after.clone_from(v);
        }
        if c.spacing_within.is_some() {
            self.spacing_within.clone_from(&c.spacing_within);
        }
        if c.line_position.is_some() {
            self.line_position.clone_from(&c.line_position);
        }
        if c.keyword_line_position.is_some() {
            self.keyword_line_position
                .clone_from(&c.keyword_line_position);
        }
        if let Some(v) = c
            .keyword_line_position_exclusions
            .as_ref()
            .filter(|v| !v.is_empty())
        {
            self.keyword_line_position_exclusions.clone_from(v);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn empty_exclusions_preserve_existing_values() {
        let mut block = ReflowBlockConfig::default();
        block.incorporate(&ReflowTypeConfig {
            keyword_line_position_exclusions: Some(vec!["from_clause".to_string()]),
            ..Default::default()
        });
        block.incorporate(&ReflowTypeConfig {
            keyword_line_position_exclusions: Some(Vec::new()),
            ..Default::default()
        });

        assert_eq!(block.keyword_line_position_exclusions, vec!["from_clause"]);
    }
}
