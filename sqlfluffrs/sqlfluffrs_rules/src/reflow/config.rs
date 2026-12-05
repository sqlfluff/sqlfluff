use std::collections::HashMap;

/// `[sqlfluff:layout:type:<type>]` for one segment type.
#[derive(Default, Clone)]
pub(crate) struct ReflowTypeConfig {
    pub spacing_before: Option<String>,
    pub spacing_after: Option<String>,
    pub spacing_within: Option<String>,
    pub line_position: Option<String>,
    pub keyword_line_position: Option<String>,
    pub keyword_line_position_exclusions: Option<String>,
}

pub(crate) struct ReflowConfig {
    pub(crate) types: HashMap<String, ReflowTypeConfig>,
}

impl ReflowConfig {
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
                    keyword_line_position_exclusions: take("keyword_line_position_exclusions"),
                };
                (seg_type, tc)
            })
            .collect();
        ReflowConfig { types }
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
        if let Some(v) = &c.keyword_line_position_exclusions {
            self.keyword_line_position_exclusions = v
                .split(',')
                .map(|s| s.trim().to_string())
                .filter(|s| !s.is_empty())
                .collect();
        }
    }
}
