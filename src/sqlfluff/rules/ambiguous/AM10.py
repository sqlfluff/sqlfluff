"""Implementation of Rule AM10."""

from sqlfluff.core.parser import BaseSegment
from sqlfluff.core.rules import BaseRule, EvalResultType, LintResult, RuleContext
from sqlfluff.core.rules.crawlers import SegmentSeekerCrawler


class Rule_AM10(BaseRule):
    """Specify the frame for ordered window functions that depend on it.

    With an implicit frame, ``LAST_VALUE`` can return the current row's value
    instead of the last value in the partition. The default depends on the
    function and dialect. Choose the frame that matches the intended result.

    This rule checks ``AVG``, ``COUNT``, ``MAX``, ``MIN``, ``SUM``, ``FIRST_VALUE``,
    ``LAST_VALUE`` and ``NTH_VALUE`` when the window includes ``ORDER BY``.
    Enable it with ``force_enable = True`` under
    ``[sqlfluff:rules:ambiguous.window_frame]``.

    **Anti-pattern**

    .. code-block:: sql

        SELECT LAST_VALUE(price) OVER (ORDER BY sold_at) FROM sales;

    **Best practice**

    To get the final price across all sales:

    .. code-block:: sql

        SELECT LAST_VALUE(price) OVER (
            ORDER BY sold_at ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING
        ) FROM sales;
    """

    name = "ambiguous.window_frame"
    groups = ("all", "ambiguous")
    config_keywords = ["force_enable"]
    crawl_behaviour = SegmentSeekerCrawler({"over_clause"})

    @staticmethod
    def _window(context: RuleContext) -> BaseSegment | None:
        """Find the inline specification or the named window in this SELECT."""
        brackets = context.segment.get_child("bracketed")
        if brackets:
            return brackets.get_child("window_specification")

        name = context.segment.get_child("identifier")
        select = next(
            (
                s
                for s in reversed(context.parent_stack)
                if s.is_type("select_statement")
            ),
            None,
        )
        windows = select and select.get_child("named_window")
        if not name or not windows:
            return None
        for window in windows.get_children("named_window_expression"):
            key = window.get_child("identifier")
            if key and key.raw_normalized() == name.raw_normalized():
                brackets = window.get_child("bracketed")
                return brackets and brackets.get_child("window_specification")
        return None

    def _eval(self, context: RuleContext) -> EvalResultType:
        self.force_enable: bool
        if not self.force_enable:
            return None

        # Ranking and offset functions can ignore frames or reject them outright.
        function = context.parent_stack[-1].get_child("function_name")
        if not function or function.raw_upper not in {
            "AVG",
            "COUNT",
            "MAX",
            "MIN",
            "SUM",
            "FIRST_VALUE",
            "LAST_VALUE",
            "NTH_VALUE",
        }:
            return None

        window = self._window(context)
        if (
            window
            and window.get_child("orderby_clause")
            and not window.get_child("frame_clause")
        ):
            return LintResult(anchor=context.segment)
        return None
