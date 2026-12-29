"""Implementation of Rule LT05."""

import re
from typing import Optional, cast

from sqlfluff.core.parser.lexer import RegexLexer
from sqlfluff.core.parser.segments import BaseSegment, TemplateSegment
from sqlfluff.core.rules import LintResult, RuleContext
from sqlfluff.core.rules.base import BaseRule
from sqlfluff.core.rules.crawlers import RootOnlyCrawler
from sqlfluff.core.rules.noqa import IgnoreMask
from sqlfluff.utils.reflow.sequence import ReflowSequence

_URL_COMMENT_RE = re.compile(r"[a-z][a-z0-9+.-]*://\S+", re.IGNORECASE)


def _line_raw_index(root: BaseSegment, anchor: BaseSegment) -> Optional[int]:
    """Index of ``anchor`` among the file's raw segments.

    Anchors for source lines that the template did not render are created
    for the report. They are not segments of the parsed tree, so this
    returns None for them.
    """
    try:
        return root.raw_segment_index(anchor)
    except ValueError:
        return None


def _unrendered_line_comment(
    anchor: BaseSegment, inline_comment: Optional[RegexLexer]
) -> Optional[str]:
    """Whether an unrendered source line is a comment line: "url", "comment" or None.

    The line has no segments in the parsed tree, so this reads its source.
    """
    assert anchor.pos_marker
    source = anchor.pos_marker.templated_file.source_str
    start = anchor.pos_marker.source_slice.start
    line = source[start : anchor.pos_marker.source_slice.stop]
    match = inline_comment.search(line) if inline_comment else None
    if match:
        comment = line[match[0] : match[1]].lstrip("-#/").strip()
        if not line[: match[0]].strip() and _URL_COMMENT_RE.fullmatch(comment):
            return "url"
        return "comment"
    for open_mark, close_mark in (("/*", "*/"), ("{#", "#}")):
        if open_mark in line or close_mark in line:
            return "comment"
        # Inside a comment which started on an earlier line.
        if source.rfind(open_mark, 0, start) > source.rfind(close_mark, 0, start):
            return "comment"
    return None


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

        # Source lines the template did not render are not in the parsed
        # tree, so the comment options look at their source text instead.
        if self.ignore_comment_lines or self.ignore_url_comment_lines:
            inline_comment = IgnoreMask._get_inline_comment_matcher(context.dialect)
            for res in results[:]:
                assert res.anchor
                if _line_raw_index(context.segment, res.anchor) is not None:
                    continue
                kind = _unrendered_line_comment(res.anchor, inline_comment)
                if (self.ignore_comment_lines and kind) or (
                    self.ignore_url_comment_lines and kind == "url"
                ):
                    self.logger.debug("Purging result on unrendered comment line.")
                    results.remove(res)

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
                raw_idx = _line_raw_index(context.segment, res.anchor)
                if raw_idx is None:
                    # An unrendered source line, handled above.
                    continue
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
                raw_idx = _line_raw_index(context.segment, res.anchor)
                if raw_idx is None:
                    # A source line which the template did not render has no
                    # parsed clauses to look at. Keep the result.
                    continue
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
