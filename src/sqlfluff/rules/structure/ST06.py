"""Implementation of Rule ST06."""

from collections.abc import Iterator
from typing import Optional, Union

from sqlfluff.core.parser import BaseSegment
from sqlfluff.core.rules import (
    BaseRule,
    EvalResultType,
    LintFix,
    LintResult,
    RuleContext,
)
from sqlfluff.core.rules.crawlers import SegmentSeekerCrawler


def _segments_after(parent: BaseSegment, child: BaseSegment) -> Iterator[BaseSegment]:
    """Yield ``parent``'s children that follow ``child``."""
    segments = iter(parent.segments)
    for seg in segments:
        if seg is child:
            break
    yield from segments


# Comparisons that bind a subquery's output columns by position.
_ROW_COMPARISON_OPERATORS = frozenset({"=", "<>", "!=", "<", "<=", ">", ">="})
_ROW_QUANTIFIERS = frozenset({"ANY", "ALL", "SOME"})


def _is_row_constructor(segment: BaseSegment) -> bool:
    """Return whether ``segment`` is a multi-column row value.

    Parenthesised tuples ``(a, b)``, extra parentheses around one, and
    ``ROW(a, b)`` all bind a compared subquery by position.
    """
    if segment.is_type("function"):
        name = segment.get_child("function_name")
        contents = segment.get_child("function_contents")
        bracket = None
        if name is not None and contents is not None and name.raw_upper == "ROW":
            bracket = contents.get_child("bracketed")
        return bracket is not None and bracket.get_child("comma") is not None

    if segment.is_type("bracketed") and segment.get_child("comma") is not None:
        return True

    if segment.is_type("bracketed", "expression"):
        inner = [
            child
            for child in segment.segments
            if child.is_code and not child.is_type("start_bracket", "end_bracket")
        ]
        return len(inner) == 1 and _is_row_constructor(inner[0])
    return False


def _trailing_row_operator_width(code: list[BaseSegment]) -> int:
    """Return how many trailing segments form a positional row operator."""
    last = code[-1]
    if last.is_type("keyword") and last.raw_upper == "IN":
        # Optional ``NOT`` and ClickHouse ``GLOBAL`` prefixes, e.g.
        # ``GLOBAL NOT IN``.
        width = 1
        for prefix in ("NOT", "GLOBAL"):
            if (
                len(code) > width
                and code[-width - 1].is_type("keyword")
                and code[-width - 1].raw_upper == prefix
            ):
                width += 1
        return width
    if (
        last.is_type("comparison_operator")
        and last.raw_upper in _ROW_COMPARISON_OPERATORS
    ):
        return 1
    if (
        len(code) >= 4
        and code[-1].raw_upper == "FROM"
        and code[-2].raw_upper == "DISTINCT"
        and code[-3].raw_upper == "NOT"
        and code[-4].raw_upper == "IS"
    ):
        return 4
    if (
        len(code) >= 3
        and code[-1].raw_upper == "FROM"
        and code[-2].raw_upper == "DISTINCT"
        and code[-3].raw_upper == "IS"
    ):
        return 3
    return 0


def _leading_row_operator_width(code: list[BaseSegment]) -> int:
    """Return how many leading segments form a positional row operator."""
    first = code[0]
    if (
        first.is_type("comparison_operator")
        and first.raw_upper in _ROW_COMPARISON_OPERATORS
    ):
        return 1
    if (
        len(code) >= 4
        and code[0].raw_upper == "IS"
        and code[1].raw_upper == "NOT"
        and code[2].raw_upper == "DISTINCT"
        and code[3].raw_upper == "FROM"
    ):
        return 4
    if (
        len(code) >= 3
        and code[0].raw_upper == "IS"
        and code[1].raw_upper == "DISTINCT"
        and code[2].raw_upper == "FROM"
    ):
        return 3
    return 0


def _operand_before_row_operator(code: list[BaseSegment]) -> Optional[BaseSegment]:
    """Return the value immediately left of a positional row operator."""
    if code and code[-1].is_type("keyword") and code[-1].raw_upper in _ROW_QUANTIFIERS:
        code = code[:-1]
    if not code:
        return None
    width = _trailing_row_operator_width(code)
    if width == 0:
        return None
    code = code[:-width]
    return code[-1] if code else None


def _operand_after_row_operator(code: list[BaseSegment]) -> Optional[BaseSegment]:
    """Return the value immediately right of a positional row operator."""
    if not code:
        return None
    width = _leading_row_operator_width(code)
    if width == 0:
        return None
    code = code[width:]
    return code[0] if code else None


def _is_row_comparison_subquery(select: BaseSegment) -> bool:
    """Return whether ``select`` is compared to a row value by position.

    Walks out through parentheses and ``WITH`` to the expression that consumes
    the query. Stops at any other owner, so a nested projection is still
    ordered on its own.
    """
    while parent_info := select.get_parent():
        parent, index = parent_info
        if parent.is_type("expression"):
            before = [seg for seg in parent.segments[:index] if seg.is_code]
            operand = _operand_before_row_operator(before)
            if operand is not None and _is_row_constructor(operand):
                return True
            after = [seg for seg in parent.segments[index + 1 :] if seg.is_code]
            operand = _operand_after_row_operator(after)
            return operand is not None and _is_row_constructor(operand)
        if not parent.is_type("bracketed", "with_compound_statement"):
            return False
        select = parent
    return False  # pragma: no cover


class Rule_ST06(BaseRule):
    """Select wildcards then simple targets before calculations and aggregates.

    **Anti-pattern**

    .. code-block:: sql

        select
            a,
            *,
            row_number() over (partition by id order by date) as y,
            b
        from x


    **Best practice**

    Order ``select`` targets in ascending complexity

    .. code-block:: sql

        select
            *,
            a,
            b,
            row_number() over (partition by id order by date) as y
        from x

    """

    name = "structure.column_order"
    aliases = ("L034",)
    groups = ("all", "structure")
    crawl_behaviour = SegmentSeekerCrawler({"select_clause"})
    is_fix_compatible = True

    def _is_view_with_explicit_columns(self, context: RuleContext) -> bool:
        """Check if SELECT is in a CREATE VIEW with explicit column list.

        Args:
            context: The rule context containing parent stack

        Returns:
            True if this SELECT is in a CREATE VIEW with explicit columns
        """
        # Traverse parent stack looking for create_view_statement
        for parent in context.parent_stack:
            if parent.is_type("create_view_statement"):
                # Check if the view has an explicit column list
                # Look for a bracketed segment containing column references
                for child in parent.segments:
                    if child.is_type("bracketed"):
                        # Check if this bracketed segment contains column references
                        # ANSI-based dialects (Snowflake, PostgreSQL, etc.)
                        # use column_reference
                        if any(
                            seg.is_type("column_reference")
                            for seg in child.recursive_crawl("column_reference")
                        ):
                            return True
                        # T-SQL dialect uses index_column_definition instead
                        if any(
                            seg.is_type("index_column_definition")
                            for seg in child.recursive_crawl("index_column_definition")
                        ):
                            return True
                        # BigQuery represents the view column list with
                        # column_definition segments instead
                        if any(
                            seg.is_type("column_definition")
                            for seg in child.recursive_crawl("column_definition")
                        ):
                            return True
                        # ClickHouse lists the columns as bare identifiers
                        # directly in the brackets. Only the column list holds
                        # them at the top level -- a parenthesized `AS (SELECT
                        # ...)` body wraps them in a select_statement instead --
                        # so check the bracket's direct children.
                        if any(
                            seg.is_type("naked_identifier", "quoted_identifier")
                            for seg in child.segments
                        ):
                            return True
                # Found a CREATE VIEW but no explicit column list
                return False
        return False

    @staticmethod
    def _has_direct_column_list(select: BaseSegment) -> bool:
        """Check the output's owner without crossing another SELECT or CTE."""
        while parent_info := select.get_parent():
            select, _ = parent_info
            if select.is_type("common_table_expression"):
                return select.get_child("cte_column_list") is not None
            if select.is_type("from_expression_element"):
                alias = select.get_child("alias_expression")
                return alias is not None and alias.get_child("bracketed") is not None
            if not select.is_type(
                "bracketed",
                "table_expression",
                "with_compound_statement",
                "set_expression",
            ):
                return False
        return False  # pragma: no cover

    def _has_comments(
        self, context: RuleContext, moved_targets: set[BaseSegment]
    ) -> bool:
        """Check for comments attached to select targets that would move.

        Comments are siblings of the ``select_clause_element`` segments rather
        than children of them, so reordering the elements on their own leaves
        the comments behind and silently attaches each one to a different
        column.

        Args:
            context: The rule context, anchored on the select clause
            moved_targets: The select targets whose positions would change

        Returns:
            True if a comment would be displaced by reordering the targets
        """
        # Nested comments move with their target. Only inspect direct siblings.
        previous_target = None
        segments = context.segment.segments
        for index, seg in enumerate(segments):
            if seg.is_type("select_clause_element"):
                previous_target = seg
            elif seg.is_type("comment"):
                next_target = next(
                    (
                        target
                        for target in segments[index + 1 :]
                        if target.is_type("select_clause_element")
                    ),
                    None,
                )
                assert seg.pos_marker
                if previous_target:
                    assert previous_target.pos_marker
                    previous_end_line = previous_target.pos_marker.working_loc_after(
                        previous_target.raw
                    )[0]
                    if previous_end_line == seg.pos_marker.working_line_no:
                        if previous_target in moved_targets:
                            return True
                        # A trailing line comment belongs to the previous target.
                        # A block comment can also annotate the next target if
                        # both are on the same line, so check that case below.
                        if seg.is_type("inline_comment") or next_target is None:
                            continue
                        assert next_target.pos_marker
                        if (
                            seg.pos_marker.working_loc_after(seg.raw)[0]
                            < next_target.pos_marker.working_line_no
                        ):
                            continue
                # A standalone comment may describe either adjacent target.
                if previous_target in moved_targets or next_target in moved_targets:
                    return True
        if previous_target not in moved_targets:
            return False
        # A comment trailing the *final* target is outside the select clause,
        # because it follows the clause's closing dedent. How far outside varies:
        # in a plain select it lands in the clause's own parent, but inside a
        # bracketed CTE it sits beside the closing bracket, one or more levels
        # further up. Walk outwards until the line ends, whichever level that
        # happens on.
        child = context.segment
        for parent in reversed(context.parent_stack):
            for seg in _segments_after(parent, child):
                if seg.is_type("newline") or seg.is_code:
                    # This includes closing brackets, so comments on the
                    # enclosing expression cannot affect a nested SELECT.
                    return False
                if seg.is_type("comment"):
                    return True
            child = parent
        return False

    @staticmethod
    def _validate(
        seen_band_elements: list[list[BaseSegment]], i: int, segment: BaseSegment
    ) -> bool:
        """Record `segment` in band `i`; True if a more complex one came first."""
        # Check if we've seen a more complex select target element already, i.e.
        # a simpler element *follows* a more complex element.
        violation = any(seen_band_elements[i + 1 :])
        seen_band_elements[i].append(segment)
        return violation

    @classmethod
    def _is_simple_function(cls, segment: BaseSegment) -> bool:
        """Return whether a function segment is considered simple."""
        function_name = segment.get_child("function_name")
        return bool(function_name and function_name.raw_upper == "CAST")

    @classmethod
    def _is_simple_cast_expression(cls, segment: BaseSegment) -> bool:
        """Return whether a cast expression wraps a simple expression."""
        if not segment.is_type("cast_expression"):
            return False
        return cls._is_simple_expression_segment(segment.segments[0])

    @classmethod
    def _is_simple_expression_segment(cls, segment: BaseSegment) -> bool:
        """Return whether a segment should be treated as a simple expression."""
        if segment.is_type("column_reference", "object_reference", "literal"):
            return True
        if segment.is_type("function"):
            return cls._is_simple_function(segment)
        if segment.is_type("cast_expression"):
            return cls._is_simple_cast_expression(segment)
        return False

    @classmethod
    def _is_simple_expression(cls, segment: BaseSegment, child_type: str) -> bool:
        """Return whether an expression child should be treated as simple."""
        if not segment.is_type("expression") or not segment.get_child(child_type):
            return False
        if len(segment.segments) not in (1, 2):
            return False
        return cls._is_simple_expression_segment(segment.segments[0])

    def _eval(self, context: RuleContext) -> EvalResultType:
        # Locals, not attributes: a rule instance is shared by files linted at
        # the same time.
        violation_exists = False
        # Bands of select targets in order to be enforced
        select_element_order_preference: tuple[
            tuple[Union[str, tuple[str, ...]], ...], ...
        ] = (
            ("wildcard_expression",),
            (
                "object_reference",
                "literal",
                "cast_expression",
                ("function", "cast"),
                ("expression", "cast_expression"),
            ),
        )

        # Track which bands have been seen, with additional empty list for the
        # non-matching elements. If we find a matching target element, we append the
        # element to the corresponding index.
        seen_band_elements: list[list[BaseSegment]] = [
            [] for _ in select_element_order_preference
        ] + [[]]  # type: ignore

        assert context.segment.is_type("select_clause")

        # insert, merge, create table, union are order-sensitive
        for seg in reversed(context.parent_stack):
            if seg.is_type(
                "insert_statement",
                "set_expression",
                "create_table_statement",
                "create_table_as_statement",
                "merge_statement",
            ):
                return None

        # CTE is order-sensitive only if CTE is referenced as SELECT * in set expression
        for seg in reversed(context.parent_stack):
            if seg.is_type("common_table_expression"):
                cte_identifier = seg.get_child("identifier")
                assert cte_identifier is not None
                maybe_with_compound_statement = seg.get_parent()
                if maybe_with_compound_statement is None:
                    break  # pragma: no cover
                with_compound_statement, _ = maybe_with_compound_statement
                for ref in with_compound_statement.recursive_crawl("table_reference"):
                    if ref.raw_upper == cte_identifier.raw_upper:
                        path = with_compound_statement.path_to(ref)
                        if any(
                            path_step.segment.is_type("set_expression")
                            for path_step in path
                        ):
                            select_statements = [
                                path_step.segment
                                for path_step in path
                                if path_step.segment.is_type(
                                    "select_statement",
                                    "unordered_select_statement_segment",
                                )
                            ]
                            if any(
                                "wildcard_expression"
                                in select_statement.descendant_type_set
                                for select_statement in select_statements
                            ):
                                return None

        # Skip reordering for CREATE VIEW with explicit column list
        if self._is_view_with_explicit_columns(context):
            return None

        # Explicit output names bind directly to this query's target positions.
        if self._has_direct_column_list(context.parent_stack[-1]):
            return None

        # A row comparison binds this query's output columns by position.
        if _is_row_comparison_subquery(context.parent_stack[-1]):
            return None

        select_clause_segment = context.segment
        select_target_elements = context.segment.get_children("select_clause_element")
        if not select_target_elements:  # pragma: no cover
            return None

        # Iterate through all the select targets to find any order violations
        for segment in select_target_elements:
            # The band index of the current segment in
            # select_element_order_preference
            current_element_band: Optional[int] = None

            # Compare the segment to the bands in select_element_order_preference
            for i, band in enumerate(select_element_order_preference):
                for e in band:
                    # Identify simple select target
                    if isinstance(e, str) and segment.get_child(e):
                        child = segment.get_child(e)
                        assert child
                        if e != "cast_expression" or self._is_simple_cast_expression(
                            child
                        ):
                            if self._validate(seen_band_elements, i, segment):
                                violation_exists = True
                            current_element_band = i

                    # Identify function
                    elif isinstance(e, tuple) and e[0] == "function":
                        try:
                            _function = segment.get_child("function")
                            assert _function
                            if self._is_simple_function(_function):
                                if self._validate(seen_band_elements, i, segment):
                                    violation_exists = True
                                current_element_band = i
                        except (AttributeError, AssertionError):
                            # If the segment doesn't match
                            pass

                    # Identify simple expression
                    elif isinstance(e, tuple) and e[0] == "expression":
                        try:
                            _expression = segment.get_child("expression")
                            assert _expression

                            if self._is_simple_expression(_expression, e[1]):
                                if self._validate(seen_band_elements, i, segment):
                                    violation_exists = True
                                current_element_band = i
                        except (AttributeError, AssertionError):
                            # If the segment doesn't match
                            pass

            # If the target doesn't exist in select_element_order_preference then it
            # is 'complex' and must go last
            if current_element_band is None:
                seen_band_elements[-1].append(segment)

        if violation_exists:
            if len(context.parent_stack) and any(
                self._implicit_column_references(context.parent_stack[-1])
            ):
                # If there are implicit column references (i.e. column
                # numbers), warn but don't fix, because it's much more
                # complicated to autofix.
                return LintResult(anchor=select_clause_segment)
            # Create a list of all the edit fixes
            # We have to do this at the end of iterating through all the
            # select_target_elements to get the order correct. This means we can't
            # add a lint fix to each individual LintResult as we go
            ordered_select_target_elements = [
                segment for band in seen_band_elements for segment in band
            ]
            moved_targets = {
                original
                for original, replacement in zip(
                    select_target_elements, ordered_select_target_elements
                )
                if original is not replacement
            }
            if self._has_comments(context, moved_targets):
                # Warn but don't detach comments from targets that would move.
                return LintResult(anchor=select_clause_segment)
            # TODO: The "if" in the loop below compares corresponding items
            # to avoid creating "do-nothing" edits. A potentially better
            # approach would leverage difflib.SequenceMatcher.get_opcodes(),
            # which generates a list of edit actions (similar to the
            # command-line "diff" tool in Linux). This is more complex to
            # implement, but minimizing the number of LintFixes makes the
            # final application of patches (in "sqlfluff fix") more robust.
            fixes = [
                LintFix.replace(
                    initial_select_target_element,
                    [replace_select_target_element],
                )
                for initial_select_target_element, replace_select_target_element in zip(
                    select_target_elements, ordered_select_target_elements
                )
                if initial_select_target_element is not replace_select_target_element
            ]
            # Anchoring on the select statement segment ensures that
            # select statements which include macro targets are ignored
            # when ignore_templated_areas is set
            return LintResult(anchor=select_clause_segment, fixes=fixes)

        return None

    @classmethod
    def _implicit_column_references(cls, segment: BaseSegment) -> Iterator[BaseSegment]:
        """Yield any implicit ORDER BY or GROUP BY column references.

        This function was adapted from similar code in AM06.
        """
        _ignore_types: list[str] = ["withingroup_clause", "window_specification"]
        if not segment.is_type(*_ignore_types):  # Ignore Windowing clauses
            if segment.is_type("groupby_clause", "orderby_clause"):
                for seg in segment.segments:
                    if seg.is_type("numeric_literal"):
                        yield segment
            else:
                for seg in segment.segments:
                    yield from cls._implicit_column_references(seg)
