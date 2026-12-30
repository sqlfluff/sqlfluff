"""Implementation of Rule LT07."""

from typing import cast

from sqlfluff.core.parser import BaseSegment, NewlineSegment, PositionMarker, RawSegment
from sqlfluff.core.parser.segments import TemplateSegment
from sqlfluff.core.rules import BaseRule, LintFix, LintResult, RuleContext
from sqlfluff.core.rules.crawlers import SegmentSeekerCrawler
from sqlfluff.utils.functional import Segments, sp


class Rule_LT07(BaseRule):
    """``WITH`` clause closing bracket should be on a new line.

    **Anti-pattern**

    In this example, the closing bracket is on the same line as CTE.

    .. code-block:: sql
       :force:

        WITH zoo AS (
            SELECT a FROM foo)

        SELECT * FROM zoo

    **Best practice**

    Move the closing bracket on a new line.

    .. code-block:: sql

        WITH zoo AS (
            SELECT a FROM foo
        )

        SELECT * FROM zoo

    """

    name = "layout.cte_bracket"
    aliases = ("L018",)
    groups = ("all", "core", "layout")
    crawl_behaviour = SegmentSeekerCrawler({"with_compound_statement"})
    is_fix_compatible = True
    targets_templated = True
    template_safe_fixes = True

    def _safe_bracket_positions(
        self, marker: PositionMarker, root: BaseSegment
    ) -> set[int]:
        """Find where a source insertion can safely move all its rendered closers."""
        source_start = marker.source_slice.start
        occurrences = [
            part
            for part in marker.templated_file.sliced_file
            if part.source_slice.start <= source_start < part.source_slice.stop
        ]
        positions = {
            part.templated_slice.start
            + (
                source_start - part.source_slice.start
                if part.slice_type == "literal"
                else 0
            )
            for part in occurrences
        }
        if len(positions) > 1:
            # A loop can render one source location as a bracket on one
            # iteration and SQL string data on another, even across statements.
            # A single-line CTE query closer is also safe to move.
            cte_positions = {
                bracket.pos_marker.templated_slice.start
                for statement in root.recursive_crawl("with_compound_statement")
                for bracket in self._cte_end_brackets(statement, multiline_only=False)
                if bracket.pos_marker
                and bracket.pos_marker.source_slice == marker.source_slice
            }
            if not positions <= cte_positions:
                return set()
        return (
            positions
            if all(
                part.templated_slice.start < part.templated_slice.stop
                and (
                    part.slice_type == "literal"
                    or (
                        part.slice_type == "templated"
                        and part.source_slice == marker.source_slice
                    )
                )
                for part in occurrences
            )
            else set()
        )

    def _cte_end_brackets(
        self, statement: BaseSegment, *, multiline_only: bool
    ) -> set[RawSegment]:
        """Find CTE query closers, optionally restricting them to multiline queries."""
        # Find the end brackets for the CTE *query* (i.e. ignore optional
        # list of CTE columns).
        cte_end_brackets: set[RawSegment] = set()
        for cte in (
            Segments(statement)
            .children(sp.is_type("common_table_expression"))
            .iterate_segments()
        ):
            cte_bracketed = cte.children().last(sp.is_type("bracketed"))
            cte_start_bracket = cte_bracketed.children().first(
                sp.is_type("start_bracket")
            )
            cte_end_bracket = cte_bracketed.children().last(sp.is_type("end_bracket"))
            if cte_start_bracket and cte_end_bracket:
                self.logger.debug(
                    "Found CTE with brackets: %s & %s",
                    cte_start_bracket,
                    cte_end_bracket,
                )
                # NOTE: We deliberately inspect the tree structure for a
                # newline between the brackets rather than comparing the
                # position markers (`line_no`) of the brackets. During an
                # in-progress fix pass another rule may have already inserted
                # newlines into the CTE body without the position markers
                # having been recomputed yet, so `line_no` can still report
                # the brackets as being on the same line. Relying on it left
                # `fix` non-idempotent: a CTE which *became* multi-line was
                # not picked up until a second pass. A structural newline
                # check reflects the current tree immediately.
                if multiline_only and not any(
                    elem.is_type("newline")
                    or (
                        elem.is_type("placeholder")
                        and cast(TemplateSegment, elem).block_type == "literal"
                        and "\n" in cast(TemplateSegment, elem).source_str
                    )
                    for elem in cte_bracketed[0].raw_segments
                ):
                    self.logger.debug("Skipping because on same line.")
                    continue
                # Otherwise add to the ones to check.
                cte_end_brackets.add(cast(RawSegment, cte_end_bracket[0]))

        return cte_end_brackets

    def _eval(self, context: RuleContext) -> list[LintResult]:
        """WITH clause closing bracket should be aligned with WITH keyword."""
        cte_end_brackets = self._cte_end_brackets(context.segment, multiline_only=True)
        results = []
        raw_segments = context.segment.raw_segments
        for seg in cte_end_brackets:
            contains_non_whitespace = False
            seen_template = False
            idx = context.segment.raw_segment_index_by_id(seg)
            self.logger.debug("End bracket %s has idx %s", seg, idx)
            # Search backward through the raw segments from just before
            # the location of the bracket. We index rather than slice, as
            # the search usually stops within a few segments.
            for elem_idx in range(idx - 1, -1, -1):
                elem = raw_segments[elem_idx]
                # If there's a literal newline, stop.
                if elem.is_type("newline"):
                    break
                # ...or a consumed newline in a placeholder.
                elif elem.is_type("placeholder"):
                    placeholder = cast(TemplateSegment, elem)
                    if not seen_template and (
                        placeholder.source_str == "\n"
                        or (
                            placeholder.block_type == "literal"
                            and "\n" in placeholder.source_str
                        )
                    ):
                        break
                    # A newline before a template tag does not separate the
                    # bracket from that tag on its source line.
                    if placeholder.block_type != "literal":
                        seen_template = True
                elif not elem.is_type("indent", "whitespace"):
                    self.logger.debug("Found non-whitespace: %s", elem)
                    contains_non_whitespace = True
                    break

            if not (contains_non_whitespace or seen_template):
                continue

            assert seg.pos_marker
            marker = seg.pos_marker
            is_literal = marker.is_literal()
            if not is_literal or len(marker.templated_file.sliced_file) > 1:
                # A template can repeat literal SQL as string data elsewhere.
                # Check all renderings once per source bracket and tree.
                key = (marker.source_slice.start, marker.source_slice.stop)
                if key not in context.memory:
                    context.memory[key] = self._safe_bracket_positions(
                        marker, context.parent_stack[0]
                    )
                if marker.templated_slice.start not in context.memory[key]:
                    if not is_literal and not context.config.get(
                        "ignore_templated_areas"
                    ):
                        results.append(LintResult(anchor=seg, memory=context.memory))
                    continue

            result = LintResult(
                anchor=seg,
                fixes=[LintFix.create_before(seg, [NewlineSegment()])],
                memory=context.memory,
            )
            if is_literal:
                self.discard_unsafe_fixes(result, context.templated_file)
            results.append(result)

        return results
