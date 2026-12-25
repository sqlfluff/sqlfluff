"""Implementation of Rule LT11."""

from sqlfluff.core.rules import BaseRule, LintResult, RuleContext
from sqlfluff.core.rules.crawlers import SegmentSeekerCrawler
from sqlfluff.utils.reflow.sequence import ReflowSequence


class Rule_LT11(BaseRule):
    """Set operators should be surrounded by newlines.

    **Anti-pattern**

    In this example, `UNION ALL` is not on a line itself.

    .. code-block:: sql

        SELECT 'a' AS col UNION ALL
        SELECT 'b' AS col

    **Best practice**

    .. code-block:: sql

        SELECT 'a' AS col
        UNION ALL
        SELECT 'b' AS col

    Set operators in pipe syntax (``|> UNION ALL (...)``) are not checked,
    as they belong on the same line as the pipe operator.

    """

    name = "layout.set_operators"
    aliases = ("L065",)
    groups = ("all", "core", "layout")
    is_fix_compatible = True
    crawl_behaviour = SegmentSeekerCrawler({"set_operator"})

    def _eval(self, context: RuleContext) -> list[LintResult]:
        """Set operators should be surrounded by newlines.

        For any set operator we check if there is any NewLineSegment in the non-code
        segments preceding or following it.

        In particular, as part of this rule we allow multiple NewLineSegments.
        """
        # In pipe syntax the operator follows `|>` (e.g. `|> UNION ALL (...)`),
        # so it shouldn't be on a line of its own.
        if context.parent_stack[-1].is_type("set_operator_clause"):
            return []

        return (
            ReflowSequence.from_around_target(
                context.segment,
                root_segment=context.parent_stack[0],
                config=context.config,
            )
            .rebreak()
            .get_results()
        )
