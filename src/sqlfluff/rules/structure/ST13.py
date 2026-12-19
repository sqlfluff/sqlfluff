"""Implementation of Rule ST13."""

from collections.abc import Iterable
from typing import Optional, cast

from sqlfluff.core.dialects.common import iter_raw_references
from sqlfluff.core.parser.segments import BaseSegment
from sqlfluff.core.rules import BaseRule, LintResult, RuleContext
from sqlfluff.core.rules.crawlers import SegmentSeekerCrawler
from sqlfluff.dialects.dialect_ansi import ObjectReferenceSegment


class Rule_ST13(BaseRule):
    """Avoid filtering unmatched rows from a left outer join in ``WHERE``.

    A predicate on a table introduced by a ``LEFT JOIN`` normally rejects the
    ``NULL``-extended rows produced when no match exists. This makes the outer
    join behave like an inner join, which is often unintended. Put the predicate
    in the ``ON`` clause when unmatched rows should be retained.

    This rule is deliberately conservative. It only checks qualified references
    in simple, null-rejecting predicates, and skips a ``WHERE`` clause containing
    ``OR``, functions, or ``CASE`` expressions. It is disabled by default and can
    be enabled with ``force_enable = True``.

    **Anti-pattern**

    .. code-block:: sql

        SELECT u.id
        FROM users AS u
        LEFT JOIN orders AS o ON u.id = o.user_id
        WHERE o.status = 'paid'

    **Best practice**

    .. code-block:: sql

        SELECT u.id
        FROM users AS u
        LEFT JOIN orders AS o
            ON u.id = o.user_id
            AND o.status = 'paid'

    """

    name = "structure.outer_join_where"
    aliases = ()
    groups: tuple[str, ...] = ("all", "structure")
    config_keywords = ["force_enable"]
    crawl_behaviour = SegmentSeekerCrawler({"select_statement"})
    is_fix_compatible = False

    def _joined_table_name(self, segment: BaseSegment) -> str:
        """Return a join alias, or the final part of its unaliased table name."""
        alias_expression = segment.get_child("alias_expression")
        if alias_expression:
            alias_identifier = alias_expression.get_child("identifier")
            if alias_identifier:
                return alias_identifier.raw_normalized(casefold=False).upper()
        for table_reference in segment.recursive_crawl(
            "table_reference", no_recursive_seg_type="select_statement"
        ):
            return table_reference.segments[-1].raw_normalized(casefold=False).upper()
        return ""

    def _left_joined_tables(self, segment: BaseSegment) -> set[str]:
        """Return aliases or names of directly left-joined tables."""
        from_clause = segment.get_child("from_clause")
        if not from_clause:
            return set()
        tables = set()
        for from_expression in from_clause.get_children("from_expression"):
            for join_clause in from_expression.get_children("join_clause"):
                keywords = {
                    keyword.raw_upper for keyword in join_clause.get_children("keyword")
                }
                if "LEFT" not in keywords or keywords.intersection({"ANTI", "SEMI"}):
                    continue
                for element in join_clause.get_children("from_expression_element"):
                    if table_name := self._joined_table_name(element):
                        tables.add(table_name)
        return tables

    @staticmethod
    def _split_and_conditions(expression: BaseSegment) -> list[list[BaseSegment]]:
        """Split a flat expression on logical ``AND``, preserving ``BETWEEN``."""
        conditions: list[list[BaseSegment]] = [[]]
        between_pending = False
        for child in expression.segments:
            if child.is_type("keyword") and child.raw_upper in {"BETWEEN", "NOT"}:
                between_pending = between_pending or child.raw_upper == "BETWEEN"
            if child.is_type("binary_operator") and child.raw_upper == "AND":
                if between_pending:
                    between_pending = False
                else:
                    conditions.append([])
                    continue
            conditions[-1].append(child)
        return conditions

    @staticmethod
    def _walk(segments: Iterable[BaseSegment]) -> Iterable[BaseSegment]:
        """Yield segments without crossing into a nested SELECT scope."""
        for segment in segments:
            yield segment
            if segment.is_type("select_statement"):
                continue
            yield from Rule_ST13._walk(segment.segments)

    def _find_joined_reference(
        self,
        segments: Iterable[BaseSegment],
        joined_tables: set[str],
        dialect_name: str,
    ) -> Optional[BaseSegment]:
        """Find a qualified column reference belonging to a left-joined table."""
        for segment in self._walk(segments):
            if not segment.is_type("column_reference"):
                continue
            obj_ref = cast(ObjectReferenceSegment, segment)
            parts = list(iter_raw_references(obj_ref, dialect_name))
            if len(parts) < 2:
                continue
            qualifiers = {
                parts[0].part.upper().strip("\"'`[]"),
                parts[-2].part.upper().strip("\"'`[]"),
            }
            if qualifiers.intersection(joined_tables):
                return segment
        return None

    def _condition_is_null_rejecting(self, segments: Iterable[BaseSegment]) -> bool:
        """Return whether a simple condition uses a null-rejecting operator."""
        condition_segments = list(self._walk(segments))
        tokens = [
            segment.raw_upper
            for segment in condition_segments
            if not segment.is_type("whitespace", "newline")
        ]
        raw = " ".join(tokens)
        compact = "".join(tokens)
        if "ISDISTINCTFROM" in compact or "ISNOTDISTINCTFROM" in compact:
            return False
        if "ISNOTNULL" in compact:
            return True
        if any(
            token in f" {raw} "
            for token in (
                " NOT LIKE ",
                " NOT IN ",
                " NOT BETWEEN ",
                " LIKE ",
                " IN ",
                " BETWEEN ",
            )
        ):
            return True
        return any(
            segment.is_type("comparison_operator") for segment in condition_segments
        )

    def _eval(self, context: RuleContext) -> Optional[list[LintResult]]:
        """Detect left-joined table filters that discard unmatched rows."""
        self.force_enable: bool
        if not self.force_enable:
            return None

        joined_tables = self._left_joined_tables(context.segment)
        where_clause = context.segment.get_child("where_clause")
        if not joined_tables or not where_clause:
            return None

        where_segments = list(self._walk(where_clause.segments))
        if any(
            segment.is_type("binary_operator") and segment.raw_upper == "OR"
            for segment in where_segments
        ) or any(
            segment.is_type("function", "case_expression") for segment in where_segments
        ):
            return None

        results = []
        expressions = list(where_clause.get_children("expression"))
        if not expressions:
            for bracketed in where_clause.get_children("bracketed"):
                expressions.extend(bracketed.get_children("expression"))
        for expression in expressions:
            for condition in self._split_and_conditions(expression):
                reference = self._find_joined_reference(
                    condition, joined_tables, context.dialect.name
                )
                if reference is not None and self._condition_is_null_rejecting(
                    condition
                ):
                    results.append(LintResult(anchor=reference))
        return results or None
