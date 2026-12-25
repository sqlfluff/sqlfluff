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

        # Some dialects parse OFFSET as a keyword inside the LIMIT clause.
        if not limit:
            subject = "OFFSET is"
        elif offset or any(
            keyword.raw_upper == "OFFSET" for keyword in limit.get_children("keyword")
        ):
            subject = "LIMIT and OFFSET are"
        else:
            subject = "LIMIT is"

        return LintResult(
            anchor=anchor,
            description=(
                f"{subject} used without ORDER BY,"
                " which may lead to non-deterministic results."
            ),
        )
