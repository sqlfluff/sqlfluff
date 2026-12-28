"""Implementation of Rule ST06."""

from collections.abc import Iterator
from typing import Optional

from sqlfluff.core.parser import BaseSegment
from sqlfluff.core.rules import (
    BaseRule,
    EvalResultType,
    LintFix,
    LintResult,
    RuleContext,
)
from sqlfluff.core.rules.crawlers import SegmentSeekerCrawler

_ORDER_SENSITIVE_PARENT_TYPES = frozenset(
    {
        "insert_statement",
        "set_expression",
        "create_table_statement",
        "create_table_as_statement",
        "merge_statement",
        "copy_into_table_statement",
        # Setting columns or variables, e.g. `SET (a, b) = (SELECT ...)`.
        "set_clause",
        "set_segment",
        "set_statement",
        "set_variable_statement",
    }
)
_SELECT_STATEMENT_TYPES = frozenset(
    {
        "select_statement",
        "unordered_select_statement_segment",
    }
)
_VIEW_EXPLICIT_COLUMN_DESCENDANT_TYPES = frozenset(
    {
        "column_reference",
        "index_column_definition",
        "column_definition",
    }
)
_VIEW_EXPLICIT_COLUMN_DIRECT_TYPES = frozenset(
    {
        "naked_identifier",
        "quoted_identifier",
    }
)
_COLUMN_LIST_PASSTHROUGH_TYPES = frozenset(
    {
        "bracketed",
        "table_expression",
        "with_compound_statement",
        "set_expression",
    }
)
_SIMPLE_DIRECT_TYPES = frozenset(
    {
        "object_reference",
        "literal",
        "cast_expression",
    }
)
_SIMPLE_EXPR_TYPES = frozenset(
    {
        "column_reference",
        "object_reference",
        "literal",
    }
)
_IMPLICIT_REF_IGNORE_TYPES = frozenset(
    {
        "withingroup_clause",
        "window_specification",
    }
)
_IMPLICIT_REF_CLAUSE_TYPES = frozenset(
    {
        "groupby_clause",
        "orderby_clause",
    }
)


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

    @staticmethod
    def _is_view_with_explicit_columns(create_view: BaseSegment) -> bool:
        """Check if a CREATE VIEW statement has an explicit column list.

        Args:
            create_view: The ``create_view_statement`` ancestor segment.

        Returns:
            True if this CREATE VIEW declares explicit output columns.
        """
        # Look for a bracketed segment containing column references.
        for child in create_view.segments:
            if "bracketed" in child.class_types:
                # ANSI-based dialects (Snowflake, PostgreSQL, etc.) use
                # column_reference; T-SQL uses index_column_definition;
                # BigQuery uses column_definition.
                if not child.descendant_type_set.isdisjoint(
                    _VIEW_EXPLICIT_COLUMN_DESCENDANT_TYPES
                ):
                    return True
                # ClickHouse lists the columns as bare identifiers directly in
                # the brackets. Only the column list holds them at the top
                # level -- a parenthesized `AS (SELECT ...)` body wraps them in
                # a select_statement instead -- so check the bracket's direct
                # children.
                if any(
                    not seg.class_types.isdisjoint(_VIEW_EXPLICIT_COLUMN_DIRECT_TYPES)
                    for seg in child.segments
                ):
                    return True
        # Found a CREATE VIEW but no explicit column list.
        return False

    @staticmethod
    def _has_direct_column_list(parent_stack: tuple[BaseSegment, ...]) -> bool:
        """Check the output's owner without crossing another SELECT or CTE."""
        # parent_stack[-1] is the select_statement owning context.segment;
        # walk its ancestors from innermost to outermost.
        for ancestor in reversed(parent_stack[:-1]):
            ctypes = ancestor.class_types
            if "common_table_expression" in ctypes:
                return ancestor.get_child("cte_column_list") is not None
            if "from_expression_element" in ctypes:
                alias = ancestor.get_child("alias_expression")
                return alias is not None and alias.get_child("bracketed") is not None
            if ctypes.isdisjoint(_COLUMN_LIST_PASSTHROUGH_TYPES):
                return False
        return False  # pragma: no cover

    @staticmethod
    def _get_positional_table_refs(
        with_compound_statement: BaseSegment,
    ) -> frozenset[str]:
        """Return uppercase names of tables whose column order is relied upon.

        A CTE is order-sensitive when all of its columns are passed on by
        position, i.e. a ``SELECT *`` or ``TABLE x`` reading it sits in a set
        expression, ``INSERT``, ``CREATE TABLE AS`` or similar. That also
        applies to a CTE read by ``SELECT *`` in such a CTE. Computing this once
        per ``with_compound_statement`` (and caching it in ``context.memory``)
        avoids O(N^2) tree crawls on queries with many CTEs.
        """
        desc_types = with_compound_statement.descendant_type_set
        if desc_types.isdisjoint(
            _ORDER_SENSITIVE_PARENT_TYPES
        ) or desc_types.isdisjoint({"wildcard_expression", "explicit_table"}):
            return frozenset()

        def _refs(root: BaseSegment, ordered: bool) -> set[str]:
            found: set[str] = set()
            # Stack items: (segment, order_matters, passes_all_columns).
            stack: list[tuple[BaseSegment, bool, bool]] = [(root, ordered, False)]
            while stack:
                seg, in_ordered, in_all_columns = stack.pop()
                ctypes = seg.class_types
                if in_ordered and in_all_columns and "table_reference" in ctypes:
                    found.add(seg.raw_upper)
                if not seg.segments or "table_reference" not in seg.descendant_type_set:
                    continue
                in_ordered = in_ordered or not ctypes.isdisjoint(
                    _ORDER_SENSITIVE_PARENT_TYPES
                )
                in_all_columns = (
                    in_all_columns
                    or "explicit_table" in ctypes
                    or (
                        not ctypes.isdisjoint(_SELECT_STATEMENT_TYPES)
                        and "wildcard_expression" in seg.descendant_type_set
                    )
                )
                for child in seg.segments:
                    stack.append((child, in_ordered, in_all_columns))
            return found

        ctes: dict[str, BaseSegment] = {}
        for seg in with_compound_statement.segments:
            if "common_table_expression" in seg.class_types:
                identifier = seg.get_child("identifier")
                assert identifier is not None
                ctes[identifier.raw_upper] = seg

        result = _refs(with_compound_statement, False)
        pending = list(result)
        while pending:
            cte = ctes.get(pending.pop())
            if cte is not None:
                new_refs = _refs(cte, True) - result
                result |= new_refs
                pending.extend(new_refs)
        return frozenset(result)

    def _has_comments(self, context: RuleContext, moved_target_ids: set[int]) -> bool:
        """Check for comments attached to select targets that would move.

        Comments are siblings of the ``select_clause_element`` segments rather
        than children of them, so reordering the elements on their own leaves
        the comments behind and silently attaches each one to a different
        column.

        Args:
            context: The rule context, anchored on the select clause
            moved_target_ids: ``id()`` values of select targets whose positions
                would change

        Returns:
            True if a comment would be displaced by reordering the targets
        """
        # Nested comments move with their target. Only inspect direct siblings.
        previous_target = None
        segments = context.segment.segments
        for index, seg in enumerate(segments):
            if "select_clause_element" in seg.class_types:
                previous_target = seg
            elif "comment" in seg.class_types:
                next_target = next(
                    (
                        target
                        for target in segments[index + 1 :]
                        if "select_clause_element" in target.class_types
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
                        if id(previous_target) in moved_target_ids:
                            return True
                        # A trailing line comment belongs to the previous target.
                        # A block comment can also annotate the next target if
                        # both are on the same line, so check that case below.
                        if "inline_comment" in seg.class_types or next_target is None:
                            continue
                        assert next_target.pos_marker
                        if (
                            seg.pos_marker.working_loc_after(seg.raw)[0]
                            < next_target.pos_marker.working_line_no
                        ):
                            continue
                # A standalone comment may describe either adjacent target.
                if (
                    id(previous_target) in moved_target_ids
                    or id(next_target) in moved_target_ids
                ):
                    return True
        if id(previous_target) not in moved_target_ids:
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
                if "newline" in seg.class_types or seg.is_code:
                    # This includes closing brackets, so comments on the
                    # enclosing expression cannot affect a nested SELECT.
                    return False
                if "comment" in seg.class_types:
                    return True
            child = parent
        return False

    @classmethod
    def _is_simple_function(cls, segment: BaseSegment) -> bool:
        """Return whether a function segment is considered simple."""
        function_name = next(
            (
                child
                for child in segment.segments
                if "function_name" in child.class_types
            ),
            None,
        )
        return function_name is not None and function_name.raw_upper == "CAST"

    @classmethod
    def _is_simple_cast_expression(cls, segment: BaseSegment) -> bool:
        """Return whether a cast expression wraps a simple expression."""
        if "cast_expression" not in segment.class_types:
            return False
        return cls._is_simple_expression_segment(segment.segments[0])

    @classmethod
    def _is_simple_expression_segment(cls, segment: BaseSegment) -> bool:
        """Return whether a segment should be treated as a simple expression."""
        ctypes = segment.class_types
        if not ctypes.isdisjoint(_SIMPLE_EXPR_TYPES):
            return True
        if "function" in ctypes:
            return cls._is_simple_function(segment)
        if "cast_expression" in ctypes:
            return cls._is_simple_cast_expression(segment)
        return False

    @classmethod
    def _is_simple_expression(cls, segment: BaseSegment, child_type: str) -> bool:
        """Return whether an expression child should be treated as simple."""
        if (
            len(segment.segments) not in (1, 2)
            or "expression" not in segment.class_types
            or not any(child_type in child.class_types for child in segment.segments)
        ):
            return False
        return cls._is_simple_expression_segment(segment.segments[0])

    @classmethod
    def _classify_select_target(cls, segment: BaseSegment) -> int:
        """Classify a ``select_clause_element`` into an ordering band.

        Returns:
            0 for ``wildcard_expression``,
            1 for simple targets (object/column references, literals, simple
            casts, ``CAST(...)`` functions, or simple cast expressions),
            2 for all other (complex) targets.
        """
        for child in segment.segments:
            ctypes = child.class_types
            if "wildcard_expression" in ctypes:
                return 0
            if not ctypes.isdisjoint(_SIMPLE_DIRECT_TYPES):
                if "cast_expression" not in ctypes or cls._is_simple_cast_expression(
                    child
                ):
                    return 1
            elif "function" in ctypes:
                if cls._is_simple_function(child):
                    return 1
            elif "expression" in ctypes:
                if cls._is_simple_expression(child, "cast_expression"):
                    return 1
        return 2

    def _eval(self, context: RuleContext) -> EvalResultType:
        select_clause_segment = context.segment
        assert select_clause_segment.is_type("select_clause")

        # Check target ordering before inspecting ancestors, CTEs, or views:
        # already-ordered (or single-target) SELECT clauses can never violate
        # ST06 regardless of surrounding context.
        select_target_elements = [
            child
            for child in select_clause_segment.segments
            if "select_clause_element" in child.class_types
        ]
        if len(select_target_elements) <= 1:
            return None

        violation_exists = False
        max_band = -1
        target_bands: list[int] = []
        classify = self._classify_select_target
        for target in select_target_elements:
            band = classify(target)
            if band < max_band:
                violation_exists = True
            elif band > max_band:
                max_band = band
            target_bands.append(band)

        if not violation_exists:
            return None

        # A violation exists; now verify that target order is not constrained
        # by the enclosing statement, CTE usage, view column list, or derived
        # table column list.
        parent_stack = context.parent_stack
        ctes: list[tuple[int, BaseSegment]] = []
        create_view: Optional[BaseSegment] = None
        for idx, seg in enumerate(parent_stack):
            ctypes = seg.class_types
            # insert, merge, create table, union, set are order-sensitive
            if not ctypes.isdisjoint(_ORDER_SENSITIVE_PARENT_TYPES):
                return None
            if "common_table_expression" in ctypes:
                ctes.append((idx, seg))
            elif "create_view_statement" in ctypes and create_view is None:
                create_view = seg

        # CTE is order-sensitive only if all its columns are used by position
        if ctes:
            cte_refs_cache: dict[int, frozenset[str]] = context.memory.setdefault(
                "st06_positional_refs", {}
            )
            for idx, cte in reversed(ctes):
                if idx == 0:
                    break  # pragma: no cover
                with_compound_statement = parent_stack[idx - 1]
                cte_identifier = cte.get_child("identifier")
                assert cte_identifier is not None
                wcs_id = id(with_compound_statement)
                positional_refs = cte_refs_cache.get(wcs_id)
                if positional_refs is None:
                    positional_refs = self._get_positional_table_refs(
                        with_compound_statement
                    )
                    cte_refs_cache[wcs_id] = positional_refs
                if cte_identifier.raw_upper in positional_refs:
                    return None

        # Skip reordering for CREATE VIEW with explicit column list
        if create_view is not None and self._is_view_with_explicit_columns(create_view):
            return None

        # Explicit output names bind directly to this query's target positions.
        if parent_stack and self._has_direct_column_list(parent_stack):
            return None

        # A row comparison binds this query's output columns by position.
        if parent_stack and _is_row_comparison_subquery(parent_stack[-1]):
            return None

        if parent_stack and any(self._implicit_column_references(parent_stack[-1])):
            # If there are implicit column references (i.e. column
            # numbers), warn but don't fix, because it's much more
            # complicated to autofix.
            return LintResult(anchor=select_clause_segment, memory=context.memory)
        # Create a list of all the edit fixes
        # We have to do this at the end of iterating through all the
        # select_target_elements to get the order correct. This means we can't
        # add a lint fix to each individual LintResult as we go
        seen_band_elements: tuple[
            list[BaseSegment], list[BaseSegment], list[BaseSegment]
        ] = ([], [], [])
        for target, band in zip(select_target_elements, target_bands):
            seen_band_elements[band].append(target)
        ordered_select_target_elements = [
            segment for band_segments in seen_band_elements for segment in band_segments
        ]
        moved_target_ids = {
            id(original)
            for original, replacement in zip(
                select_target_elements, ordered_select_target_elements
            )
            if original is not replacement
        }
        if self._has_comments(context, moved_target_ids):
            # Warn but don't detach comments from targets that would move.
            return LintResult(anchor=select_clause_segment, memory=context.memory)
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
        return LintResult(
            anchor=select_clause_segment, fixes=fixes, memory=context.memory
        )

    @classmethod
    def _implicit_column_references(cls, segment: BaseSegment) -> Iterator[BaseSegment]:
        """Yield any implicit ORDER BY or GROUP BY column references.

        This function was adapted from similar code in AM06.
        """
        ctypes = segment.class_types
        if ctypes.isdisjoint(_IMPLICIT_REF_IGNORE_TYPES):  # Ignore Windowing clauses
            if not ctypes.isdisjoint(_IMPLICIT_REF_CLAUSE_TYPES):
                for seg in segment.segments:
                    if "numeric_literal" in seg.class_types:
                        yield segment
            elif segment.segments:
                desc_types = segment.descendant_type_set
                if "numeric_literal" in desc_types and not desc_types.isdisjoint(
                    _IMPLICIT_REF_CLAUSE_TYPES
                ):
                    for seg in segment.segments:
                        yield from cls._implicit_column_references(seg)
