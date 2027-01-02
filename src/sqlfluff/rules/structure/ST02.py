"""Implementation of Rule ST02."""

from typing import Optional

from sqlfluff.core.parser import (
    BracketedSegment,
    KeywordSegment,
    NewlineSegment,
    SymbolSegment,
    WhitespaceSegment,
    WordSegment,
)
from sqlfluff.core.parser.segments.base import BaseSegment
from sqlfluff.core.rules import BaseRule, LintFix, LintResult, RuleContext
from sqlfluff.core.rules.crawlers import SegmentSeekerCrawler
from sqlfluff.utils.functional import FunctionalContext, Segments, sp


class FunctionNameSegment(BaseSegment):
    """Function name, including any prefix bits, e.g. project or schema.

    NOTE: This is a minimal segment definition to allow appropriate fixing.
    """

    type = "function_name"


class FunctionContentsSegment(BaseSegment):
    """Function Contents.

    NOTE: This is a minimal segment definition to allow appropriate fixing.
    """

    type = "function_contents"


def _indent(context: RuleContext) -> list[BaseSegment]:
    """Whitespace up to the column where the CASE expression starts."""
    assert context.segment.pos_marker
    line_no, line_pos = context.segment.pos_marker.working_loc
    line = context.parent_stack[0].raw.split("\n")[line_no - 1]
    before = line[: line_pos - 1]
    if not before:
        return []
    return [WhitespaceSegment(before if before.isspace() else " " * len(before))]


class Rule_ST02(BaseRule):
    """Unnecessary ``CASE`` statement.

    **Anti-pattern**

    ``CASE`` statement returns booleans. In SQLite, a numeric condition
    such as ``WHEN qty`` must still convert nonzero values to true.

    .. code-block:: sql
        :force:

        select
            case
                when fab > 0 then true
                else false
            end as is_fab
        from fancy_table

        -- This rule can also simplify CASE statements
        -- that aim to fill NULL values.

        select
            case
                when fab is null then 0
                else fab
            end as fab_clean
        from fancy_table

        -- This also covers where the case statement
        -- replaces NULL values with NULL values.

        select
            case
                when fab is null then null
                else fab
            end as fab_clean
        from fancy_table

    **Best practice**

    Reduce to ``WHEN`` condition within ``COALESCE`` function.

    .. code-block:: sql
        :force:

        select
            coalesce(fab > 0, false) as is_fab
        from fancy_table

        -- To fill NULL values.

        select
            coalesce(fab, 0) as fab_clean
        from fancy_table

        -- NULL filling NULL.

        select fab as fab_clean
        from fancy_table


    """

    name = "structure.simple_case"
    aliases = ("L043",)
    groups: tuple[str, ...] = ("all", "structure")
    crawl_behaviour = SegmentSeekerCrawler({"case_expression"})
    is_fix_compatible = True

    @staticmethod
    def _is_sqlite_boolean(expression: BaseSegment) -> bool:
        """Recognize conditions that already yield 0, 1 or NULL in SQLite."""
        parts = [s for s in expression.segments if s.is_code]
        if not parts:
            return False
        if len(parts) == 1:
            part = parts[0]
            if part.is_type("bracketed") and (inner := part.get_child("expression")):
                return Rule_ST02._is_sqlite_boolean(inner)
            return part.is_type("boolean_literal", "null_literal") or (
                part.is_type("numeric_literal") and part.raw in {"0", "1"}
            )

        # Logical operators bind more loosely than arithmetic and comparisons.
        if parts[0].raw_upper == "NOT" or any(
            s.is_type("binary_operator") and s.raw_upper in {"AND", "OR"} for s in parts
        ):
            return True
        if len(parts) == 2 and parts[0].raw_upper == "EXISTS":
            return True

        # SQLFluff stores these predicates as a flat sequence. Work backwards:
        # in "qty > 0 IN (1) + 8", IN consumes the comparison and the sum
        # is numeric. A further comparison would make it boolean again.
        for i in reversed(range(len(parts))):
            part = parts[i]
            if part.is_type("comparison_operator"):
                return True
            if not part.is_type("keyword"):
                continue
            if part.raw_upper in {"IS", "BETWEEN", "GLOB", "LIKE"}:
                return True
            if part.raw_upper == "IN":
                return i == len(parts) - 2
            if part.raw_upper in {"ISNULL", "NOTNULL"} or (
                part.raw_upper == "NULL" and i > 0 and parts[i - 1].raw_upper == "NOT"
            ):
                return i == len(parts) - 1
        return False

    @staticmethod
    def _coalesce_fix_list(
        context: RuleContext,
        coalesce_arg_1: BaseSegment,
        coalesce_arg_2: BaseSegment,
        preceding_not: bool = False,
    ) -> list[LintFix]:
        """Generate list of fixes to convert CASE statement to COALESCE function."""
        # Add coalesce and opening parenthesis.
        edits = [
            FunctionNameSegment(
                segments=(WordSegment("coalesce", type="function_name_identifier"),)
            ),
            FunctionContentsSegment(
                segments=(
                    SymbolSegment("(", type="start_bracket"),
                    coalesce_arg_1,
                    SymbolSegment(",", type="comma"),
                    WhitespaceSegment(),
                    coalesce_arg_2,
                    SymbolSegment(")", type="end_bracket"),
                )
            ),
        ]

        if preceding_not:
            not_edits: list[BaseSegment] = [
                KeywordSegment("not"),
                WhitespaceSegment(),
            ]
            edits = not_edits + edits
            # Keep NOT local to the CASE when other expression operands follow.
            if sum(s.is_code for s in context.parent_stack[-1].segments) > 1:
                start = SymbolSegment("(", type="start_bracket")
                end = SymbolSegment(")", type="end_bracket")
                edits = [
                    BracketedSegment(
                        segments=(start, *edits, end),
                        start_bracket=(start,),
                        end_bracket=(end,),
                    )
                ]

        fixes = [
            LintFix.replace(
                context.segment,
                edits,
            )
        ]
        return fixes

    @staticmethod
    def _column_only_fix_list(
        context: RuleContext,
        replacement_segment: BaseSegment,
    ) -> list[LintFix]:
        """Generate fixes to reduce CASE to the complete matched expression."""
        fixes = [
            LintFix.replace(
                context.segment,
                [replacement_segment],
            )
        ]
        return fixes

    @staticmethod
    def _segment_identity(segment: BaseSegment) -> tuple[object, ...]:
        """Build a dialect-aware identity while preserving segment boundaries."""
        if segment.segments:
            return (
                segment.get_type(),
                tuple(
                    Rule_ST02._segment_identity(child)
                    for child in segment.segments
                    if not child.is_whitespace and not child.is_meta
                ),
            )
        return segment.get_type(), segment.raw_normalized()

    @staticmethod
    def _expression_identity(
        expression: BaseSegment,
    ) -> tuple[tuple[object, ...], ...]:
        """Build identity for an expression's non-whitespace top-level segments."""
        return tuple(
            Rule_ST02._segment_identity(segment)
            for segment in expression.segments
            if not segment.is_whitespace and not segment.is_meta
        )

    def _eval(self, context: RuleContext) -> Optional[LintResult]:
        """Unnecessary CASE statement."""
        result = self._find_unnecessary_case(context)
        if result and result.fixes:
            result.fixes = [self._keep_comments(context, result.fixes[0])]
        return result

    @staticmethod
    def _keep_comments(context: RuleContext, fix: LintFix) -> LintFix:
        """Put the comments of the CASE that the fix drops before its edit.

        The fix replaces the whole CASE expression, so a comment that isn't
        inside one of the parts it reuses, like the condition, would be lost.
        """
        assert fix.edit is not None
        case_expression = context.segment
        # The fix holds copies of the parts it reuses, which keep the source
        # positions of what's inside them.
        kept = {
            raw.pos_marker.source_slice.start
            for segment in fix.edit
            for raw in segment.raw_segments
            if raw.is_comment and raw.pos_marker
        }
        comments: list[BaseSegment] = []
        # Whether we're inside a block comment over several lines, which comes
        # as several pieces, with the newlines between them.
        in_block = False
        for raw in case_expression.raw_segments:
            assert raw.pos_marker
            if in_block:
                comments.append(raw)
                if raw.is_comment and raw.raw.endswith("*/"):
                    in_block = False
                    comments.append(WhitespaceSegment())
            elif raw.is_comment and raw.pos_marker.source_slice.start not in kept:
                comments.append(raw)
                if raw.is_type("block_comment") and not raw.raw.endswith("*/"):
                    in_block = True
                # A line comment ends at the end of its line, so the CASE's
                # replacement goes on the next line, where the CASE started.
                elif raw.is_type("inline_comment"):
                    comments += [NewlineSegment(), *_indent(context)]
                else:
                    comments.append(WhitespaceSegment())
        if not comments:
            return fix
        return LintFix.replace(fix.anchor, comments + fix.edit)

    def _find_unnecessary_case(self, context: RuleContext) -> Optional[LintResult]:
        """Find an unnecessary CASE expression, and the fix to remove it."""
        # Look for CASE expression.
        if context.segment.segments[0].raw_upper == "CASE":
            # Find all 'WHEN' clauses and the optional 'ELSE' clause.
            children = FunctionalContext(context).segment.children()
            when_clauses = children.select(sp.is_type("when_clause"))
            else_clauses = children.select(sp.is_type("else_clause"))

            # Guard clause: Skip Simple CASE statements (CASE x WHEN y THEN...)
            # Only Searched CASE statements (CASE WHEN x=y THEN...) can be simplified.
            for child in children:
                # if we find an expression before the first WHEN clause, abort
                if child.is_type("when_clause"):
                    break
                if child.is_type("expression"):
                    return None

            # Can't fix if there is not exactly one WHEN clause.
            if len(when_clauses) != 1:
                return None

            # Find condition, then, and optional else expressions. Procedural
            # CASE statements (e.g. Oracle PL/SQL) contain statements rather
            # than expressions in WHEN/ELSE clauses and cannot be reduced.
            when_expressions = when_clauses.children(sp.is_type("expression"))
            else_expressions = (
                else_clauses.children(sp.is_type("expression"))
                if else_clauses
                else None
            )
            if len(when_expressions) < 2 or (
                else_expressions is not None and not else_expressions
            ):
                return None
            condition_expression = when_expressions[0]
            then_expression = when_expressions[1]
            else_expression: Optional[BaseSegment] = (
                else_expressions[0] if else_expressions else None
            )

            # Method 1: Check if THEN/ELSE expressions are both Boolean and can
            # therefore be reduced.
            if else_expression is not None:
                upper_bools = ["TRUE", "FALSE"]
                if (
                    (then_expression.raw_upper in upper_bools)
                    and (else_expression.raw_upper in upper_bools)
                    and (then_expression.raw_upper != else_expression.raw_upper)
                ):
                    coalesce_arg_1: BaseSegment = condition_expression
                    coalesce_arg_2: BaseSegment = KeywordSegment("false")
                    preceding_not = then_expression.raw_upper == "FALSE"

                    # SQLite treats nonzero numbers as true, but COALESCE keeps
                    # their value. A leading NOT already converts it to 0 or 1.
                    if (
                        context.dialect.name == "sqlite"
                        and not preceding_not
                        and not self._is_sqlite_boolean(condition_expression)
                    ):
                        return None

                    fixes = self._coalesce_fix_list(
                        context,
                        coalesce_arg_1,
                        coalesce_arg_2,
                        preceding_not,
                    )

                    return LintResult(
                        anchor=condition_expression,
                        fixes=fixes,
                        description="Unnecessary CASE statement. "
                        "Use COALESCE function instead.",
                    )

            # Method 2: Check if the condition expression is comparing a column
            # reference to NULL and whether that column reference is also in either the
            # THEN/ELSE expression. We can only apply this method when there is only
            # one condition in the condition expression.
            condition_expression_segments_raw = {
                segment.raw_upper for segment in condition_expression.segments
            }
            if {"IS", "NULL"}.issubset(condition_expression_segments_raw) and (
                not condition_expression_segments_raw.intersection({"AND", "OR"})
            ):
                # Check if the comparison is to NULL or NOT NULL.
                is_not_prefix = "NOT" in condition_expression_segments_raw

                # Locate column reference in condition expression.
                column_reference_segment = (
                    Segments(condition_expression)
                    .children(sp.is_type("column_reference"))
                    .get()
                )
                # Return None if none found (this condition does not apply to functions)
                if not column_reference_segment:
                    return None

                is_segment_index = next(
                    index
                    for index, segment in enumerate(condition_expression.segments)
                    if segment.raw_upper == "IS"
                )
                condition_operand_segments = tuple(
                    segment
                    for segment in condition_expression.segments[:is_segment_index]
                    if not segment.is_whitespace and not segment.is_meta
                )
                if not condition_operand_segments or any(
                    not segment.is_type("column_reference", "array_accessor")
                    for segment in condition_operand_segments
                ):
                    return None

                comparison_segments = tuple(
                    segment
                    for segment in condition_expression.segments[is_segment_index + 1 :]
                    if not segment.is_whitespace and not segment.is_meta
                )
                if (
                    len(comparison_segments) == 1
                    and comparison_segments[0].raw_upper == "NULL"
                ):
                    is_not_prefix = False
                elif (
                    len(comparison_segments) == 2
                    and comparison_segments[0].raw_upper == "NOT"
                    and comparison_segments[1].raw_upper == "NULL"
                ):
                    is_not_prefix = True
                else:
                    return None

                if any(
                    child.is_code
                    and (
                        child.is_type("parameter")
                        or not child.is_type("array_accessor", "symbol", "literal")
                    )
                    for segment in condition_operand_segments
                    if segment.is_type("array_accessor")
                    for child in segment.recursive_crawl_all()
                ):
                    return None

                condition_operand_identity = tuple(
                    self._segment_identity(segment)
                    for segment in condition_operand_segments
                )

                if else_expression is not None:
                    # Check if we can reduce the CASE expression to a single coalesce
                    # function.
                    if (
                        not is_not_prefix
                        and condition_operand_identity
                        == self._expression_identity(else_expression)
                    ):
                        coalesce_arg_1 = else_expression
                        coalesce_arg_2 = then_expression
                    elif (
                        is_not_prefix
                        and condition_operand_identity
                        == self._expression_identity(then_expression)
                    ):
                        coalesce_arg_1 = then_expression
                        coalesce_arg_2 = else_expression
                    else:
                        return None

                    if coalesce_arg_2.raw_upper == "NULL":
                        # Can just specify the column on it's own
                        # rather than using a COALESCE function.
                        return LintResult(
                            anchor=condition_expression,
                            fixes=self._column_only_fix_list(
                                context,
                                coalesce_arg_1,
                            ),
                            description="Unnecessary CASE statement. "
                            f"Just use column '{column_reference_segment.raw}'.",
                        )

                    return LintResult(
                        anchor=condition_expression,
                        fixes=self._coalesce_fix_list(
                            context,
                            coalesce_arg_1,
                            coalesce_arg_2,
                        ),
                        description="Unnecessary CASE statement. "
                        "Use COALESCE function instead.",
                    )
                elif (
                    is_not_prefix
                    and condition_operand_identity
                    == self._expression_identity(then_expression)
                ):
                    # Can just specify the column on it's own
                    # rather than using a COALESCE function.
                    # In this case no ELSE statement is equivalent to ELSE NULL.
                    return LintResult(
                        anchor=condition_expression,
                        fixes=self._column_only_fix_list(
                            context,
                            then_expression,
                        ),
                        description="Unnecessary CASE statement. "
                        f"Just use column '{column_reference_segment.raw}'.",
                    )

        return None
