"""Implementation of Rule ST06."""

from collections.abc import Iterator
from typing import Any, Optional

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
_EXPORT_QUERY_OWNER_TYPES = frozenset(
    {
        "copy_into_location_statement",
        "copy_statement",
        "copy_to_statement",
        "export_statement",
        "unload_statement",
    }
)
_EXPORT_QUERY_PASSTHROUGH_TYPES = frozenset(
    {
        "bracketed",
        "with_compound_statement",
    }
)
_EXPORT_FROM_PASSTHROUGH_TYPES = frozenset(
    {
        "bracketed",
        "from_clause",
        "from_expression",
        "join_clause",
    }
)
_FROM_WALK_STOP_TYPES = frozenset(
    {
        "select_statement",
        "unordered_select_statement_segment",
        "with_compound_statement",
        "join_on_condition",
        "expression",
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


def _select_wildcard_targets(
    select_stmt: BaseSegment,
) -> tuple[bool, frozenset[str]]:
    """Return ``(has_unqualified_star, qualified_prefixes_upper)`` for ``select_stmt``."""
    select_clause = select_stmt.get_child("select_clause")
    if (
        select_clause is None
        or "wildcard_expression" not in select_clause.descendant_type_set
    ):
        return False, frozenset()
    has_unqualified = False
    prefixes: set[str] = set()
    for elem in select_clause.get_children("select_clause_element"):
        wildcard = elem.get_child("wildcard_expression")
        if wildcard is None:
            continue
        wildcard_id = wildcard.get_child("wildcard_identifier")
        if wildcard_id is None:
            continue  # pragma: no cover
        identifiers = list(wildcard_id.get_children("identifier"))
        if not identifiers:
            has_unqualified = True
        else:
            prefixes.add(identifiers[-1].raw_upper)
    return has_unqualified, frozenset(prefixes)


def _from_element_matches_wildcard(
    from_elem: BaseSegment,
    has_unqualified: bool,
    prefixes: frozenset[str],
) -> bool:
    """Return whether ``from_elem``'s columns are expanded by the wildcard."""
    if has_unqualified:
        return True
    if not prefixes:
        return False
    alias = from_elem.get_child("alias_expression")
    if alias is not None:
        ident = alias.get_child("identifier")
        if ident is not None:
            return ident.raw_upper in prefixes
    table_expr = from_elem.get_child("table_expression")
    if table_expr is not None:
        table_ref = table_expr.get_child("table_reference")
        if table_ref is not None:
            return table_ref.raw_upper in prefixes
    return False  # pragma: no cover


def _direct_from_elements(select_stmt: BaseSegment) -> Iterator[BaseSegment]:
    """Yield ``from_expression_element`` segments owned directly by ``select_stmt``."""
    from_clause = select_stmt.get_child("from_clause")
    if from_clause is None:
        return  # pragma: no cover
    stack = list(from_clause.segments)
    while stack:
        seg = stack.pop()
        ctypes = seg.class_types
        if "from_expression_element" in ctypes:
            yield seg
            continue
        if not ctypes.isdisjoint(_FROM_WALK_STOP_TYPES):
            continue
        if seg.segments:
            stack.extend(seg.segments)


def _get_export_wildcard_cte_refs(
    with_compound_statement: BaseSegment,
) -> frozenset[str]:
    """Return uppercase CTE names whose columns pass through wildcards to the output."""
    if "wildcard_expression" not in with_compound_statement.descendant_type_set:
        return frozenset()

    cte_bodies: dict[str, BaseSegment] = {}
    worklist: list[BaseSegment] = []
    query_wrapper_types = _SELECT_STATEMENT_TYPES | {"bracketed", "set_expression"}
    for child in with_compound_statement.segments:
        ctypes = child.class_types
        if "common_table_expression" in ctypes:
            ident = child.get_child("identifier")
            if ident is not None:
                cte_bodies[ident.raw_upper] = child
        elif not ctypes.isdisjoint(query_wrapper_types):
            worklist.append(child)

    exported_ctes: set[str] = set()
    visited_queries: set[int] = set()
    while worklist:
        query = worklist.pop()
        query_id = id(query)
        if query_id in visited_queries:
            continue  # pragma: no cover
        visited_queries.add(query_id)
        ctypes = query.class_types
        if not ctypes.isdisjoint(_SELECT_STATEMENT_TYPES):
            has_unqualified, prefixes = _select_wildcard_targets(query)
            if not has_unqualified and not prefixes:
                continue  # pragma: no cover
            for from_elem in _direct_from_elements(query):
                if not _from_element_matches_wildcard(
                    from_elem, has_unqualified, prefixes
                ):
                    continue  # pragma: no cover
                table_expr = from_elem.get_child("table_expression")
                if table_expr is None:
                    continue  # pragma: no cover
                table_ref = table_expr.get_child("table_reference")
                if table_ref is not None:
                    name = table_ref.raw_upper
                    if name not in exported_ctes and name in cte_bodies:
                        exported_ctes.add(name)
                        worklist.append(cte_bodies[name])
                else:
                    bracket = table_expr.get_child("bracketed")
                    if bracket is not None:
                        worklist.append(bracket)
        else:
            for child in query.segments:
                if "common_table_expression" not in child.class_types and not (
                    child.class_types.isdisjoint(
                        query_wrapper_types | {"with_compound_statement"}
                    )
                ):
                    worklist.append(child)
    return frozenset(exported_ctes)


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
    def _is_export_query(
        parent_stack: tuple[BaseSegment, ...],
        memory: dict[str, Any],
    ) -> bool:
        """Check for a COPY/EXPORT/UNLOAD owner, following wildcard CTEs/subqueries."""
        idx = len(parent_stack) - 2
        while idx >= 0:
            ancestor = parent_stack[idx]
            ctypes = ancestor.class_types
            if not ctypes.isdisjoint(_EXPORT_QUERY_OWNER_TYPES):
                return True
            if not ctypes.isdisjoint(_EXPORT_QUERY_PASSTHROUGH_TYPES):
                idx -= 1
                continue
            if "common_table_expression" in ctypes:
                if idx == 0:
                    return False  # pragma: no cover
                wcs = parent_stack[idx - 1]
                if "with_compound_statement" not in wcs.class_types:
                    return False  # pragma: no cover
                cte_ident = ancestor.get_child("identifier")
                if cte_ident is None:
                    return False  # pragma: no cover
                cache: dict[int, frozenset[str]] = memory.setdefault(
                    "st06_export_wildcard_ctes", {}
                )
                wcs_id = id(wcs)
                exported_ctes = cache.get(wcs_id)
                if exported_ctes is None:
                    exported_ctes = _get_export_wildcard_cte_refs(wcs)
                    cache[wcs_id] = exported_ctes
                if cte_ident.raw_upper not in exported_ctes:
                    return False
                idx -= 2
                continue
            if "table_expression" in ctypes:
                if idx == 0:
                    return False  # pragma: no cover
                from_elem = parent_stack[idx - 1]
                if "from_expression_element" not in from_elem.class_types:
                    return False  # pragma: no cover
                outer_idx = idx - 2
                while outer_idx >= 0 and not parent_stack[
                    outer_idx
                ].class_types.isdisjoint(_EXPORT_FROM_PASSTHROUGH_TYPES):
                    outer_idx -= 1
                if outer_idx < 0 or parent_stack[outer_idx].class_types.isdisjoint(
                    _SELECT_STATEMENT_TYPES
                ):
                    return False  # pragma: no cover
                has_unqualified, prefixes = _select_wildcard_targets(
                    parent_stack[outer_idx]
                )
                if not _from_element_matches_wildcard(
                    from_elem, has_unqualified, prefixes
                ):
                    return False
                idx = outer_idx - 1
                continue
            return False
        return False  # pragma: no cover

    @staticmethod
    def _get_set_wildcard_table_refs(
        with_compound_statement: BaseSegment,
    ) -> frozenset[str]:
        """Return uppercase table_reference names inside set + wildcard selects.

        A CTE is order-sensitive when a ``table_reference`` naming it appears
        within ``with_compound_statement`` under both a ``set_expression`` and
        a ``select_statement`` / ``unordered_select_statement_segment`` that
        contains a ``wildcard_expression``. Computing this once per
        ``with_compound_statement`` (and caching it in ``context.memory``)
        avoids O(N^2) tree crawls on queries with many CTEs.
        """
        desc_types = with_compound_statement.descendant_type_set
        if (
            "set_expression" not in desc_types
            or "wildcard_expression" not in desc_types
        ):
            return frozenset()

        result: set[str] = set()
        # Stack items: (segment, in_set, in_wildcard_select).
        # The booleans track strict ancestors starting from
        # with_compound_statement, matching with_compound_statement.path_to(ref).
        stack: list[tuple[BaseSegment, bool, bool]] = [
            (with_compound_statement, False, False)
        ]
        while stack:
            seg, in_set, in_wildcard_select = stack.pop()
            ctypes = seg.class_types
            if in_set and in_wildcard_select and "table_reference" in ctypes:
                result.add(seg.raw_upper)
            if not seg.segments:
                continue
            seg_desc = seg.descendant_type_set
            if "table_reference" not in seg_desc:
                continue
            next_in_set = in_set or ("set_expression" in ctypes)
            if not next_in_set and "set_expression" not in seg_desc:
                continue
            next_in_wildcard_select = in_wildcard_select or (
                not ctypes.isdisjoint(_SELECT_STATEMENT_TYPES)
                and "wildcard_expression" in seg_desc
            )
            if not next_in_wildcard_select and "wildcard_expression" not in seg_desc:
                continue
            for child in seg.segments:
                stack.append((child, next_in_set, next_in_wildcard_select))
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

        # CTE is order-sensitive only if CTE is referenced as SELECT * in set expression
        if ctes:
            cte_refs_cache: dict[int, frozenset[str]] = context.memory.setdefault(
                "st06_set_wildcard_refs", {}
            )
            for idx, cte in reversed(ctes):
                if idx == 0:
                    break  # pragma: no cover
                with_compound_statement = parent_stack[idx - 1]
                cte_identifier = cte.get_child("identifier")
                assert cte_identifier is not None
                wcs_id = id(with_compound_statement)
                wildcard_refs = cte_refs_cache.get(wcs_id)
                if wildcard_refs is None:
                    wildcard_refs = self._get_set_wildcard_table_refs(
                        with_compound_statement
                    )
                    cte_refs_cache[wcs_id] = wildcard_refs
                if cte_identifier.raw_upper in wildcard_refs:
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

        # COPY, EXPORT, and UNLOAD statements export the outer query's columns
        # by position, including CTEs and FROM subqueries expanded via wildcards.
        if parent_stack and self._is_export_query(parent_stack, context.memory):
            return None

        if parent_stack and any(self._implicit_column_references(parent_stack[-1])):
            # If there are implicit column references (i.e. column
            # numbers or ORDER BY ALL), warn but don't fix, because
            # it's much more complicated to autofix.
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
                    # ORDER BY ALL sorts by the select targets from left to right.
                    # Some dialects parse ALL as a column reference.
                    elif "orderby_clause" in ctypes and seg.raw_upper == "ALL":
                        yield segment
            elif segment.segments:
                desc_types = segment.descendant_type_set
                if not desc_types.isdisjoint(_IMPLICIT_REF_CLAUSE_TYPES):
                    for seg in segment.segments:
                        yield from cls._implicit_column_references(seg)
