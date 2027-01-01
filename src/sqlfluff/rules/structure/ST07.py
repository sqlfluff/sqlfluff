"""Implementation of Rule ST07."""

from typing import Optional

from sqlfluff.core.dialects.common import AliasInfo, iter_raw_references
from sqlfluff.core.parser import (
    BaseSegment,
    IdentifierSegment,
    KeywordSegment,
    SymbolSegment,
    WhitespaceSegment,
)
from sqlfluff.core.rules import BaseRule, LintFix, LintResult, RuleContext
from sqlfluff.core.rules.crawlers import SegmentSeekerCrawler
from sqlfluff.dialects.dialect_ansi import ColumnReferenceSegment
from sqlfluff.utils.analysis.select import get_select_statement_info
from sqlfluff.utils.functional import FunctionalContext, Segments, sp


class Rule_ST07(BaseRule):
    """Prefer specifying join keys instead of using ``USING``.

    .. note::
       This rule was originally taken from the dbt Style Guide.

       In fact dbt removed it from their style guide in February 2022.
       However, some like the rule, so for now we will keep it in
       SQLFluff, but encourage those that do not find value in the
       rule, to turn it off.

    .. note::

       This rule is disabled for ClickHouse as it supports ``USING`` without
       brackets which this rule does not support.

    **Anti-pattern**

    .. code-block:: sql

        SELECT
            table_a.field_1,
            table_b.field_2
        FROM
            table_a
        INNER JOIN table_b USING (id)

    **Best practice**

    Specify the keys directly

    .. code-block:: sql

        SELECT
            table_a.field_1,
            table_b.field_2
        FROM
            table_a
        INNER JOIN table_b
            ON table_a.id = table_b.id

    """

    name = "structure.using"
    aliases = ("L032",)
    groups: tuple[str, ...] = ("all", "structure")
    crawl_behaviour = SegmentSeekerCrawler({"join_clause"})
    is_fix_compatible = True
    _dialects_disabled_by_default = [
        "clickhouse",
    ]

    def _eval(self, context: RuleContext) -> Optional[LintResult]:
        if context.dialect.name in self._dialects_disabled_by_default:
            return LintResult()

        """Look for USING in a join clause."""
        segment = FunctionalContext(context).segment
        parent_stack = FunctionalContext(context).parent_stack
        # We are not concerned with non join clauses
        assert context.segment.is_type("join_clause")

        using_anchor = segment.children(sp.is_keyword("using")).first()
        # If there is no evidence of a USING then we exit
        if len(using_anchor) == 0:
            return None

        anchor = using_anchor.get()
        description = "Found USING statement. Expected only ON statements."
        # All returns from here out will be some form of linting error.
        # we prepare the variable here
        unfixable_result = LintResult(
            anchor=anchor,
            description=description,
        )

        tables_in_join = parent_stack.last().children(
            sp.is_type("join_clause", "from_expression_element")
        )

        # PostgreSQL allows ``USING (...) AS alias``, which has no equivalent
        # once the clause becomes ON. In DuckDB, the last USING column of an
        # ASOF join is an inequality rather than an equality. Flag both but
        # leave them unfixable.
        if segment.children(sp.is_type("alias_expression")) or (
            context.dialect.name == "duckdb" and segment.children(sp.is_keyword("asof"))
        ):
            return unfixable_result

        # We can only safely fix the first join clause
        if segment.get(0) != tables_in_join.get(1):
            return unfixable_result

        parent_select = parent_stack.last(sp.is_type("select_statement")).get()
        if not parent_select:  # pragma: no cover
            return unfixable_result

        select_info = get_select_statement_info(parent_select, context.dialect)
        table_aliases = [
            ta
            for ta in (select_info.table_aliases if select_info else [])
            if ta.ref_str
        ]
        if len(table_aliases) < 2:
            return unfixable_result

        using_col_segments = _extract_cols_from_using(segment, using_anchor)

        # A USING join de-duplicates the join columns, so any reference whose
        # leading identifier is a USING column -- a bare ``field_1`` in the
        # SELECT clause, or a struct access like ``field_1.nested_field`` --
        # relies on that de-duplication. Rewriting to an ON condition would
        # make such references ambiguous and produce invalid SQL, so flag the
        # USING clause but leave it unfixable. Names are compared using the
        # dialect's identifier normalization (which respects quoting and
        # case-folding) rather than a raw upper-case; this also stays
        # conservative when a USING column name happens to match a table
        # alias (a ``field_1.nested_field`` struct access is then still
        # treated as unfixable rather than assumed to be ``table.column``).
        # https://github.com/sqlfluff/sqlfluff/issues/7230
        using_cols_normalized = {seg.raw_normalized() for seg in using_col_segments}
        if select_info:
            for ref in select_info.reference_buffer:
                parts = list(iter_raw_references(ref, context.dialect.name))
                if not parts:  # pragma: no cover
                    continue
                if parts[0].segments[0].raw_normalized() in using_cols_normalized:
                    return unfixable_result

        # A later USING join re-merges its own keys across its whole left flank.
        # Once this join becomes ON, that flank keeps a distinct copy of every
        # key rather than the single merged column, so a later USING on the same
        # key becomes ambiguous and the query stops being valid. Flag the clause
        # but leave it unfixable.
        # https://github.com/sqlfluff/sqlfluff/issues/8950
        join_index = next(
            (
                i
                for i, sibling in enumerate(tables_in_join)
                if sibling is context.segment
            ),
            len(tables_in_join),
        )
        for sibling in list(tables_in_join)[join_index + 1 :]:
            sibling_segments = Segments(sibling)
            sibling_using = sibling_segments.children(sp.is_keyword("using")).first()
            if len(sibling_using) == 0:
                continue
            sibling_cols = _extract_cols_from_using(sibling_segments, sibling_using)
            if {col.raw_normalized() for col in sibling_cols} & using_cols_normalized:
                return unfixable_result

        # An unqualified ``*`` expands to the single merged copy of each USING
        # column, but to one copy per joined table once the clause becomes ON.
        # That changes the result set without raising a parse error, so mapping
        # the clause onto a fix would silently change what the query returns.
        # https://github.com/sqlfluff/sqlfluff/issues/8950
        if _has_unqualified_wildcard(parent_select, using_cols_normalized):
            return unfixable_result

        to_delete, insert_after_anchor = _extract_deletion_sequence_and_anchor(segment)

        # This join connects the base table of its from_expression with the
        # table joined here -- not necessarily the SELECT's first two tables,
        # which diverge when a comma-join precedes this USING join.
        alias_by_element = {
            ta.from_expression_element.uuid: ta
            for ta in table_aliases
            if ta.from_expression_element is not None
        }
        left_element = tables_in_join.get(0)
        right_element = segment.children(sp.is_type("from_expression_element")).get(0)
        table_a = alias_by_element.get(left_element.uuid) if left_element else None
        table_b = alias_by_element.get(right_element.uuid) if right_element else None
        if table_a is None or table_b is None:  # pragma: no cover
            return unfixable_result
        edit_segments: list[BaseSegment] = [
            KeywordSegment(raw="ON"),
            WhitespaceSegment(raw=" "),
        ]
        assert table_a.segment
        assert table_b.segment
        edit_segments += _generate_join_conditions(
            table_a,
            table_b,
            using_col_segments,
        )

        fixes = [
            LintFix.create_before(
                anchor_segment=insert_after_anchor,
                source=[table_a.segment, table_b.segment],
                edit_segments=edit_segments,
            ),
            *[LintFix.delete(seg) for seg in to_delete],
        ]
        return LintResult(
            anchor=anchor,
            description=description,
            fixes=fixes,
        )


def _has_unqualified_wildcard(
    select_statement: BaseSegment, using_cols: set[str]
) -> bool:
    """Return whether the select clause exposes a USING column via a bare ``*``."""
    select_clause = select_statement.get_child("select_clause")
    if not select_clause:  # pragma: no cover
        return False
    for element in select_clause.get_children("select_clause_element"):
        # A wildcard inside a subquery belongs to that query, not to the
        # select clause being widened, so stop at a nested select statement.
        for wildcard in element.recursive_crawl(
            "wildcard_expression", no_recursive_seg_type="select_statement"
        ):
            identifier = wildcard.get_child("wildcard_identifier")
            if identifier is None:  # pragma: no cover
                continue
            # A qualified wildcard (``table.*``) still expands to the columns
            # of a single table, which USING does not change, so only the
            # unqualified ``*`` is a problem.
            if any(
                seg.is_type("symbol") and seg.raw == "." for seg in identifier.segments
            ):
                continue
            # ``* EXCEPT (id)`` never exposes ``id``, so a wildcard whose
            # exclusions cover every USING key expands to the same columns
            # either way and the rewrite stays safe.
            except_clause = wildcard.get_child("select_except_clause")
            if except_clause:
                excluded = {
                    seg.raw_normalized()
                    for seg in except_clause.recursive_crawl(
                        "naked_identifier", "quoted_identifier"
                    )
                }
                if using_cols and using_cols <= excluded:
                    continue
            return True
    return False


def _extract_cols_from_using(join_clause: Segments, using_segs: Segments) -> Segments:
    # First bracket after the USING keyword, then find ids
    return (
        join_clause.children()
        .select(start_seg=using_segs[0], select_if=sp.is_type("bracketed"))
        .first()
        .children(sp.is_type("identifier"))
    )


def _generate_join_conditions(
    table_a: AliasInfo, table_b: AliasInfo, columns: Segments
) -> list[BaseSegment]:
    edit_segments: list[BaseSegment] = []
    for col in columns:
        edit_segments = edit_segments + [
            _create_col_reference(table_a, col),
            WhitespaceSegment(raw=" "),
            SymbolSegment(raw="="),
            WhitespaceSegment(raw=" "),
            _create_col_reference(table_b, col),
            WhitespaceSegment(raw=" "),
            KeywordSegment(raw="AND"),
            WhitespaceSegment(raw=" "),
        ]

    # Trim the " " "AND" " " at the end
    return edit_segments[:-3]


SequenceAndAnchorRes = tuple[list[BaseSegment], BaseSegment]


def _extract_deletion_sequence_and_anchor(
    join_clause: Segments,
) -> SequenceAndAnchorRes:
    insert_anchor: Optional[BaseSegment] = None
    to_delete: list[BaseSegment] = []
    for seg in join_clause.children():
        if seg.raw_upper == "USING":
            # Start collecting once we hit USING
            to_delete.append(seg)
            continue

        if len(to_delete) == 0:
            # Skip if we haven't started collecting
            continue

        if to_delete[-1].is_type("bracketed"):
            # terminate when we hit the brackets
            insert_anchor = seg
            break

        to_delete.append(seg)

    assert insert_anchor, "Insert Anchor must be present at this point"
    return to_delete, insert_anchor


def _create_col_reference(
    table: AliasInfo, column: BaseSegment
) -> ColumnReferenceSegment:
    assert table.segment
    segments = (
        _create_identifier(table.ref_str, table.segment),
        SymbolSegment(raw=".", type="symbol"),
        _create_identifier(column.raw, column),
    )
    return ColumnReferenceSegment(segments=segments, pos_marker=None)


def _create_identifier(name: str, source: BaseSegment) -> IdentifierSegment:
    # A quoted name has to keep its quotes and its lexed type, or it stops
    # parsing (or starts referring to something else). The name of a table is
    # not always the text it came from (e.g. BigQuery
    # ``FROM `project.dataset.table```), so only reuse the text if it matches.
    if source.raw[0] in '"`[' and name in (
        source.raw,
        source.raw[1:-1],
        # The name with any escaped quotes resolved.
        source.raw_normalized(casefold=False),
    ):
        return IdentifierSegment(
            raw=source.raw, instance_types=source.raw_segments[0].instance_types
        )
    return IdentifierSegment(raw=name, type="naked_identifier")
