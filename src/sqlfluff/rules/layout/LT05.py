"""Implementation of Rule LT05."""

import re
from typing import Any, Optional, cast

from sqlfluff.core.config import FluffConfig
from sqlfluff.core.parser.segments import TemplateSegment
from sqlfluff.core.rules import LintResult, RuleContext
from sqlfluff.core.rules.base import ArenaRuleResult, BaseRule
from sqlfluff.core.rules.crawlers import RootOnlyCrawler
from sqlfluff.utils.reflow.config import ReflowConfig
from sqlfluff.utils.reflow.helpers import eval_rust_reflow, eval_rust_reflow_raw
from sqlfluff.utils.reflow.sequence import ReflowSequence

_URL_COMMENT_RE = re.compile(r"[a-z][a-z0-9+.-]*://\S+", re.IGNORECASE)

try:
    import sqlfluffrs

    _HAS_RUST_BREAK_LONG_LINES = hasattr(sqlfluffrs, "reflow_break_long_lines")
    _HAS_RUST_RULE_SPEC = hasattr(sqlfluffrs, "RsRuleSpec")
    _ORIG_REFLOW_BREAK_LONG_LINES = getattr(sqlfluffrs, "reflow_break_long_lines", None)
except ImportError:  # pragma: no cover
    _HAS_RUST_BREAK_LONG_LINES = False
    _HAS_RUST_RULE_SPEC = False
    _ORIG_REFLOW_BREAK_LONG_LINES = None


class Rule_LT05(BaseRule):
    """Line is too long."""

    name = "layout.long_lines"
    aliases = ("L016",)
    groups = ("all", "core", "layout")
    crawl_behaviour = RootOnlyCrawler()
    targets_templated = True
    template_safe_fixes = True
    _adjust_anchors = True
    _check_docstring = False
    is_fix_compatible = True

    config_keywords = [
        "ignore_comment_lines",
        "ignore_url_comment_lines",
        "ignore_comment_clauses",
    ]

    def _is_rust_batch_unpatched(self) -> bool:
        return (
            _HAS_RUST_RULE_SPEC
            and sqlfluffrs.reflow_break_long_lines is _ORIG_REFLOW_BREAK_LONG_LINES
            and type(self)._eval_rust_arena is _ORIG_LT05_EVAL_ARENA
            and type(self)._get_or_rebuild_rust_tree
            is BaseRule._get_or_rebuild_rust_tree
        )

    def _rust_rule_spec(
        self,
        dialect: Any,
        config: FluffConfig,
    ) -> Optional[object]:
        if not self._is_rust_batch_unpatched():
            return None
        if self.name != "layout.long_lines":
            return None  # pragma: no cover
        rs_reflow_cfg = ReflowConfig.from_fluff_config(config).get_rust_config()
        return sqlfluffrs.RsRuleSpec.lt05(
            bool(self.ignore_comment_lines),
            bool(self.ignore_comment_clauses),
            bool(self.ignore_url_comment_lines),
            rs_reflow_cfg,
        )

    def _eval_rust_arena(
        self,
        rs_tree: Any,
        dialect: Any,
        config: FluffConfig,
    ) -> Optional[list[ArenaRuleResult]]:
        """Run line-length checks directly on an unmaterialized arena."""
        if not _HAS_RUST_BREAK_LONG_LINES:
            return None  # pragma: no cover
        return eval_rust_reflow_raw(
            rs_tree,
            config,
            sqlfluffrs.reflow_break_long_lines,
            bool(self.ignore_comment_lines),
            bool(self.ignore_url_comment_lines),
            bool(self.ignore_comment_clauses),
        )

    def _eval_rust(self, context: RuleContext) -> Optional[list[LintResult]]:
        """Run line-length checks on the arena, falling back for unsupported cases."""
        if not _HAS_RUST_BREAK_LONG_LINES:
            return None  # pragma: no cover
        return eval_rust_reflow(
            context,
            sqlfluffrs.reflow_break_long_lines,
            bool(self.ignore_comment_lines),
            bool(self.ignore_url_comment_lines),
            bool(self.ignore_comment_clauses),
        )

    def _eval(self, context: RuleContext) -> list[LintResult]:
        """Line is too long."""
        self.ignore_comment_lines: bool
        self.ignore_url_comment_lines: bool
        self.ignore_comment_clauses: bool
        # Reflow and generate fixes.
        results = (
            ReflowSequence.from_root(context.segment, context.config)
            .break_long_lines()
            .get_results()
        )

        # Ignore lines which contain only a URL comment if appropriate.
        if self.ignore_url_comment_lines and results:
            assert context.segment.pos_marker
            templated_file = context.segment.pos_marker.templated_file
            source_lines = templated_file.source_str.split("\n")
            templated_lines = templated_file.templated_str.split("\n")
            url_comment_lines: set[int] = set()
            for seg in context.segment.raw_segments:
                if not seg.is_type("inline_comment"):
                    continue
                assert seg.pos_marker
                comment_content = seg.raw
                for prefix in seg.trim_start or ():
                    if comment_content.startswith(prefix):
                        comment_content = comment_content[len(prefix) :]
                        break
                if (
                    seg.pos_marker.is_literal()
                    and source_lines[seg.pos_marker.source_position()[0] - 1].strip()
                    == seg.raw.strip()
                    and templated_lines[
                        seg.pos_marker.templated_position()[0] - 1
                    ].strip()
                    == seg.raw.strip()
                    and _URL_COMMENT_RE.fullmatch(comment_content.strip())
                ):
                    url_comment_lines.add(seg.pos_marker.working_line_no)
            for res in results[:]:
                assert res.anchor
                assert res.anchor.pos_marker
                if res.anchor.pos_marker.working_line_no in url_comment_lines:
                    self.logger.debug(
                        "Purging result on long line with URL-only comment: %s",
                        res.anchor.pos_marker.working_line_no,
                    )
                    results.remove(res)

        # Ignore any comment line if appropriate.
        if self.ignore_comment_lines:
            raw_segments = context.segment.raw_segments
            for res in results[:]:
                # First handle the easy case that the anchor (i.e. the start
                # of the line is a comment).
                assert res.anchor
                assert res.anchor.pos_marker
                assert res.anchor.is_type("raw"), (
                    "Expected fixes generated by `break_long_lines` to only have "
                    "`RawSegment` anchors."
                )
                if res.anchor.is_type("comment"):
                    self.logger.debug(
                        "Purging result on long line starting with comment: %s",
                        res.anchor.pos_marker.working_line_no,
                    )
                    results.remove(res)
                    continue
                # Then look for comments on the rest of the line:
                assert res.anchor.pos_marker
                raw_idx = context.segment.raw_segment_index_by_id(res.anchor)
                for seg_idx in range(raw_idx, len(raw_segments)):
                    seg = raw_segments[seg_idx]
                    if (
                        seg.pos_marker.working_line_no
                        != res.anchor.pos_marker.working_line_no
                    ):
                        # We've gone past the end of the line. Stop looking.
                        break  # pragma: no cover
                    # Is it a comment?
                    if seg.is_type("comment"):
                        self.logger.debug(
                            "Purging result on long line containing comment: %s",
                            res.anchor.pos_marker.working_line_no,
                        )
                        results.remove(res)
                        break
                    # Is it a template comment?
                    elif (
                        seg.is_type("placeholder")
                        and cast(TemplateSegment, seg).block_type == "comment"
                    ):
                        self.logger.debug(
                            "Purging result with template comment line: %s",
                            res.anchor.pos_marker.working_line_no,
                        )
                        results.remove(res)
                        break

        # Ignore any comment clauses if present.
        if self.ignore_comment_clauses:
            raw_segments = context.segment.raw_segments
            for res in results[:]:
                # The anchor should be the first raw on the line. Work forward
                # until we're not on the line. Check if any have a parent which
                # is a comment_clause.
                assert res.anchor
                assert res.anchor.pos_marker
                assert res.anchor.is_type("raw"), (
                    "Expected fixes generated by `break_long_lines` to only have "
                    "`RawSegment` anchors."
                )
                raw_idx = context.segment.raw_segment_index_by_id(res.anchor)
                for seg_idx in range(raw_idx, len(raw_segments)):
                    seg = raw_segments[seg_idx]
                    if (
                        seg.pos_marker.working_line_no
                        != res.anchor.pos_marker.working_line_no
                    ):
                        # We've gone past the end of the line. Stop looking.
                        break
                    # Look to see if any are in comment clauses
                    for ps in context.segment.path_to(seg):
                        if ps.segment.is_type(
                            "comment_clause", "comment_equals_clause"
                        ):
                            # It IS! Ok, purge this result from results, unless
                            # the line is already too long without the comment.
                            # We'll know that based on the line position of
                            # the comment.
                            # We can fairly confidently assert that the segment
                            # will have a position marker at this stage.
                            assert ps.segment.pos_marker
                            line_pos = ps.segment.pos_marker.working_line_pos
                            if line_pos < context.config.get("max_line_length"):
                                # OK purge it.
                                self.logger.debug(
                                    "Purging result on long line with comment "
                                    "clause: %s",
                                    res.anchor.pos_marker.working_line_no,
                                )
                                results.remove(res)
                                break
                            self.logger.debug(
                                "Keeping result on long line with comment clause. "
                                "Still too long without comment: %s",
                                res.anchor.pos_marker.working_line_no,
                            )
                    # If we finish the loop without breaking, we didn't find a
                    # comment. Keep looking.
                    else:
                        continue
                    # If we did finish with a break, we should break the outer
                    # loop too.
                    break

        return results


_ORIG_LT05_EVAL_ARENA = Rule_LT05._eval_rust_arena
