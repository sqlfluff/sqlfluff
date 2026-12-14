"""Implementation of Rule LT16."""

from typing import Optional

from sqlfluff.core.parser import BaseSegment, NewlineSegment
from sqlfluff.core.rules import BaseRule, LintFix, LintResult, RuleContext
from sqlfluff.core.rules.crawlers import SegmentSeekerCrawler
from sqlfluff.utils.functional import Segments, sp


class Rule_LT16(BaseRule):
    """Multiple ``GROUP BY`` / ``ORDER BY`` targets should each be on a new line.

    This applies the layout of :sqlfluff:ref:`LT09` to the targets of
    ``GROUP BY`` and ``ORDER BY`` clauses, so that every list of targets in a
    query is laid out consistently.

    This would change the layout of many existing queries, so this rule is
    **disabled by default**. It can be enabled with the ``force_enable = True``
    flag:

    .. code-block:: cfg

        [sqlfluff:rules:layout.group_order_targets]
        force_enable = True

    .. note::
       An ``ORDER BY`` which is part of a larger expression (e.g. a window
       ``OVER (ORDER BY ...)`` or ``WITHIN GROUP (ORDER BY ...)``) is not
       affected by this rule.

    **Anti-pattern**

    Multiple targets on the same line.

    .. code-block:: sql

        select
            a,
            b
        from foo
        group by a, b
        order by a, b desc;

    **Best practice**

    Multiple targets each on their own line. A single target may stay on the
    same line as the keyword.

    .. code-block:: sql

        select
            a,
            b
        from foo
        group by
            a,
            b
        order by a;

    """

    name = "layout.group_order_targets"
    aliases = ()
    groups = ("all", "layout")
    config_keywords = ["force_enable"]
    crawl_behaviour = SegmentSeekerCrawler(
        {"groupby_clause", "orderby_clause", "group_and_orderby_clause"}
    )
    is_fix_compatible = True

    def _eval(self, context: RuleContext) -> Optional[LintResult]:
        """Each target of a multi-target clause should start on a new line."""
        # Config type hints
        self.force_enable: bool

        # This layout is opinionated, so the rule only runs when enabled.
        if not self.force_enable:
            return None

        # A clause directly inside brackets or a window belongs to a larger
        # expression (e.g. `OVER (ORDER BY a, b)`), so it stays inline.
        if context.parent_stack and context.parent_stack[-1].is_type(
            "bracketed", "window_specification", "aggregate_order_by"
        ):
            return None

        clause = context.segment
        children = clause.segments
        target_idxs = self._target_idxs(clause)
        # A single target may stay on the same line as the keyword.
        if len(target_idxs) < 2:
            return None

        fixes: list[LintFix] = []
        for target_idx in target_idxs:
            target = children[target_idx]
            previous_end = self._previous_code(children, target_idx).raw_segments[-1]
            assert target.pos_marker and previous_end.pos_marker
            # Only move a target which starts on the line where the previous
            # target (or the keyword) ends.
            if (
                target.pos_marker.working_line_no
                != previous_end.pos_marker.working_line_no
            ):
                continue
            # Swap any whitespace before the target for a newline. LT02 will
            # then indent it.
            preceding = Segments(*children[:target_idx]).reversed()
            fixes.extend(
                LintFix.delete(whitespace)
                for whitespace in preceding.select(
                    sp.is_type("whitespace"),
                    loop_while=sp.or_(sp.is_type("whitespace"), sp.is_meta()),
                )
            )
            fixes.append(LintFix.create_before(target, [NewlineSegment()]))

        if fixes:
            return LintResult(anchor=clause, fixes=fixes)
        return None

    @staticmethod
    def _target_idxs(clause: BaseSegment) -> list[int]:
        """Get the indices of the children which start each target.

        Targets follow the ``BY`` keyword and are separated by commas. Only
        the clause's own commas count, so ``ROLLUP(a, b)`` is a single target.
        """
        target_idxs = []
        expecting_target = False
        for idx, child in enumerate(clause.segments):
            if child.is_type("comma") or (
                child.is_type("keyword") and child.raw_upper == "BY"
            ):
                expecting_target = True
            elif expecting_target and child.is_code:
                target_idxs.append(idx)
                expecting_target = False
        return target_idxs

    @staticmethod
    def _previous_code(
        children: tuple[BaseSegment, ...], target_idx: int
    ) -> BaseSegment:
        """Get the code before a target, skipping commas.

        Commas are skipped so that leading comma layouts are left alone.
        """
        for child in reversed(children[:target_idx]):
            if child.is_code and not child.is_type("comma"):
                return child
        raise ValueError("A target must follow the BY keyword.")  # pragma: no cover
