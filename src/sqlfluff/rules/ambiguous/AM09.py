"""Implementation of Rule AM09."""

from typing import Optional, Tuple

from sqlfluff.core.rules import BaseRule, LintResult, RuleContext
from sqlfluff.core.rules.crawlers import SegmentSeekerCrawler


class Rule_AM09(BaseRule):
    """Use of LIMIT or OFFSET without ORDER BY may lead to non-deterministic results.

    When using ``LIMIT`` or ``OFFSET``, it's generally recommended to include
    an ``ORDER BY`` clause to ensure deterministic results. An ``ORDER BY``
    inside a window function only orders rows within the window.

    **Anti-pattern**

    The following query has LIMIT and OFFSET without ORDER BY, which may return
    different results in successive executions.

    .. code-block:: sql

        SELECT *
        FROM foo
        LIMIT 10 OFFSET 5;

    **Best practice**

    Include an ``ORDER BY`` clause:

    .. code-block:: sql

        SELECT *
        FROM foo
        ORDER BY id
        LIMIT 10 OFFSET 5;
    """

    name = "ambiguous.order_by_limit"
    aliases = ()
    groups: Tuple[str, ...] = ("all", "ambiguous")
    crawl_behaviour = SegmentSeekerCrawler({"select_statement"})

    def _eval(self, context: RuleContext) -> Optional[LintResult]:
        """Check if LIMIT or OFFSET is used without ORDER BY."""
        segment = context.segment

        # Ensure it's a SELECT statement
        if not segment.is_type("select_statement"):
            return None

        limit = segment.get_child("limit_clause")
        offset = segment.get_child("offset_clause")
        anchor = limit or offset
        if not anchor or segment.get_child("orderby_clause"):
            return None

            # Snowflake can parse OFFSET ... FETCH or FETCH alone as a limit_clause.
        keywords = {kw.raw_upper for kw in anchor.get_children("keyword")}
        has_offset = offset is not None or "OFFSET" in keywords
        if "LIMIT" in keywords:
            subject = "LIMIT and OFFSET are" if has_offset else "LIMIT is"
        elif has_offset:
            subject = "OFFSET is"
        else:
            subject = "FETCH is"

        return LintResult(
            anchor=anchor,
            description=(
                f"{subject} used without ORDER BY,"
                " which may lead to non-deterministic results."
            ),
        )
