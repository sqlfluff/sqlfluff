"""Implementation of Rule CV08."""

from typing import Optional

from sqlfluff.core.parser import BaseSegment, KeywordSegment
from sqlfluff.core.rules import BaseRule, LintFix, LintResult, RuleContext
from sqlfluff.core.rules.crawlers import SegmentSeekerCrawler


class Rule_CV08(BaseRule):
    """Use ``LEFT JOIN`` instead of ``RIGHT JOIN``.

    **Anti-pattern**

    ``RIGHT JOIN`` is used.

    .. code-block:: sql
       :force:

        SELECT
            foo.col1,
            bar.col2
        FROM foo
        RIGHT JOIN bar
            ON foo.bar_id = bar.id;

    **Best practice**

    Refactor and use ``LEFT JOIN`` instead.

    The rule fixes the first join of a ``FROM`` expression, by swapping the two
    tables. Other ``RIGHT JOIN`` s are reported but not fixed, as are queries
    using an unqualified ``*``, whose column order would change.

    .. code-block:: sql
       :force:

        SELECT
            foo.col1,
            bar.col2
        FROM bar
        LEFT JOIN foo
            ON foo.bar_id = bar.id;
    """

    name = "convention.left_join"
    aliases = ("L055",)
    groups = ("all", "convention")
    crawl_behaviour = SegmentSeekerCrawler({"join_clause"})
    is_fix_compatible = True

    def _eval(self, context: RuleContext) -> Optional[LintResult]:
        """Use LEFT JOIN instead of RIGHT JOIN."""
        # We are only interested in JOIN clauses.
        assert context.segment.is_type("join_clause")

        # Identify if RIGHT JOIN is present.
        if {"RIGHT", "JOIN"}.issubset(
            {segment.raw_upper for segment in context.segment.segments}
        ):
            return LintResult(
                context.segment.segments[0], fixes=self._swap_fixes(context)
            )

        return None

    def _swap_fixes(self, context: RuleContext) -> list[LintFix]:
        """Fixes turning ``a RIGHT JOIN b`` into ``b LEFT JOIN a``.

        Returns no fixes where the swap might change what the query does.
        """
        join_clause = context.segment
        parents = context.parent_stack
        select, from_clause, from_expression = parents[-3:]
        if not (
            select.is_type("select_statement")
            and from_clause.is_type("from_clause")
            and from_expression.is_type("from_expression")
        ):
            return []
        # Only the first join has a single table on its left hand side.
        if join_clause is not from_expression.get_child("join_clause"):
            return []
        # SQLite reads `x, a RIGHT JOIN b` as `(x, a) RIGHT JOIN b`, so leave
        # comma joins alone.
        if len(from_clause.get_children("from_expression")) > 1:
            return []
        # An unqualified wildcard returns columns in the order of the tables.
        select_clause = select.get_child("select_clause")
        if (
            not select_clause
            or any(
                wildcard.raw.startswith("*")
                for wildcard in select_clause.recursive_crawl("wildcard_expression")
            )
            or any(
                # DuckDB's COLUMNS() expands in the same way as a wildcard.
                name.raw_upper == "COLUMNS"
                for name in select_clause.recursive_crawl("function_name")
            )
        ):
            return []
        # Leave alone anything which isn't a plain join, e.g. partitioned joins.
        expected = {"keyword", "from_expression_element", "join_on_condition"}
        if any(
            not (seg.get_type() in expected or seg.is_type("bracketed"))
            for seg in join_clause.segments
            if seg.is_code
        ):
            return []

        left = from_expression.get_child("from_expression_element")
        right = join_clause.get_child("from_expression_element")
        if not (left and right and self._is_table(left) and self._is_table(right)):
            return []
        # e.g. MySQL parses the `ON` which follows an index hint as part of the
        # table, so moving the table would move the condition too.
        if any(self._holds_join_condition(element) for element in (left, right)):
            return []
        # Leave correlated tables alone, e.g. BigQuery `FROM t RIGHT JOIN t.arr`.
        if self._is_correlated(context.parent_stack[0], left, right):
            return []
        keyword = next(
            seg
            for seg in join_clause.get_children("keyword")
            if seg.raw_upper == "RIGHT"
        )
        if keyword.raw.isupper():
            new_keyword = "LEFT"
        elif keyword.raw.istitle():
            new_keyword = "Left"
        else:
            new_keyword = "left"
        return [
            LintFix.replace(left, [right]),
            LintFix.replace(keyword, [KeywordSegment(new_keyword)]),
            LintFix.replace(right, [left]),
        ]

    @staticmethod
    def _holds_join_condition(element: BaseSegment) -> bool:
        """Is there a join condition outside of the table itself?"""
        return any(
            any(child.recursive_crawl("join_on_condition"))
            for child in element.segments
            if not child.is_type("table_expression")
        )

    @staticmethod
    def _is_correlated(
        root: BaseSegment, left: BaseSegment, right: BaseSegment
    ) -> bool:
        """Does either side of the join refer to an alias defined elsewhere?"""
        aliases = set()
        for alias in root.recursive_crawl("alias_expression"):
            code = [seg for seg in alias.raw_segments if seg.is_code]
            aliases.add(code[-1].raw_upper)
        for element, other in ((left, right), (right, left)):
            names = set(aliases)
            if not other.get_child("alias_expression"):
                names.add(other.raw_upper.split(".")[-1])
            # A path such as `t.arr`, or a subquery mentioning `t.col`.
            table_expression = element.get_child("table_expression")
            assert table_expression
            if table_expression.get_child("table_reference"):
                references = [table_expression.get_child("table_reference")]
            else:
                references = list(
                    table_expression.recursive_crawl(
                        "column_reference", "table_reference"
                    )
                )
                own = {
                    [seg for seg in a.raw_segments if seg.is_code][-1].raw_upper
                    for a in table_expression.recursive_crawl("alias_expression")
                }
                names -= own
            for reference in references:
                assert reference
                parts = reference.raw_upper.split(".")
                if len(parts) > 1 and parts[0] in names:
                    return True
        return False

    @staticmethod
    def _is_table(element: BaseSegment) -> bool:
        """Is this a table or subquery (rather than e.g. a function call)?"""
        table_expression = element.get_child("table_expression")
        return bool(
            table_expression
            and table_expression.get_child("table_reference", "bracketed")
        )
