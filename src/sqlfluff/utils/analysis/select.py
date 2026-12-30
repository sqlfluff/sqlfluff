"""Basic code analysis tools for SELECT statements."""

import weakref
from collections.abc import Iterator
from typing import NamedTuple, Optional, cast

from sqlfluff.core.dialects.base import Dialect
from sqlfluff.core.dialects.common import (
    AliasInfo,
    ColumnAliasInfo,
    get_from_clause_aliases,
    is_qualified,
)
from sqlfluff.core.parser.segments import BaseSegment
from sqlfluff.dialects.dialect_ansi import (
    FromClauseSegment,
    JoinClauseSegment,
    ObjectReferenceSegment,
    SelectClauseElementSegment,
)


class SelectStatementColumnsAndTables(NamedTuple):
    """Structure returned by get_select_statement_info()."""

    select_statement: BaseSegment
    table_aliases: list[AliasInfo]
    standalone_aliases: list[BaseSegment]  # value table function aliases
    reference_buffer: list[ObjectReferenceSegment]
    select_targets: list[SelectClauseElementSegment]
    col_aliases: list[ColumnAliasInfo]
    using_cols: list[BaseSegment]
    table_reference_buffer: list[ObjectReferenceSegment]


def _get_struct_alias_refs(segment: BaseSegment) -> set[int]:
    """Get the ids of object references that are aliases inside STRUCT functions.

    In dialects like Databricks, SparkSQL, and Hive, STRUCT() is parsed as a
    regular function where aliases appear as column_reference segments:
        STRUCT(expr AS alias_name, ...)
    These alias names are not real column references and should be excluded
    from linting rules that check column references.
    """
    struct_alias_ids: set[int] = set()
    for func in segment.recursive_crawl(
        "function",
        no_recursive_seg_type=["select_statement", "merge_statement"],
    ):
        fn = func.get_child("function_name")
        if not fn or fn.raw_upper != "STRUCT":
            continue
        contents = func.get_child("function_contents")
        if not contents:  # pragma: no cover
            continue
        brack = contents.get_child("bracketed")
        if not brack:  # pragma: no cover
            continue
        prev_was_index = False
        for seg in brack.segments:
            if seg.is_type("index_column_definition"):
                prev_was_index = True
            elif prev_was_index and not seg.is_type(
                "whitespace", "newline", "indent", "dedent"
            ):
                # This segment is the alias expression after AS inside STRUCT.
                # Collect all object_reference descendants - they are alias
                # names, not real column references.
                for ref in seg.recursive_crawl("object_reference"):
                    struct_alias_ids.add(ref.uuid)
                prev_was_index = False
    return struct_alias_ids


def _get_select_except_refs(segment: BaseSegment) -> set[int]:
    """Get the ids of object references inside a SELECT * EXCEPT clause.

    Dialects like Databricks, SparkSQL, and ClickHouse support
    ``SELECT t.* EXCEPT (col1, col2)`` where the excluded columns are listed
    inside an ``EXCEPT (...)`` clause. Those columns name what to drop from the
    star expansion, so they don't need to be qualified and shouldn't be treated
    as ordinary column references by rules like RF02.
    See: https://github.com/sqlfluff/sqlfluff/issues/5764
    """
    except_ref_ids: set[int] = set()
    for except_clause in segment.recursive_crawl(
        "select_except_clause",
        no_recursive_seg_type=["select_statement", "merge_statement"],
    ):
        for ref in except_clause.recursive_crawl("object_reference"):
            except_ref_ids.add(ref.uuid)
    return except_ref_ids


def _get_hint_refs(segment: BaseSegment) -> set[int]:
    """Get the ids of object references inside a query hint.

    Dialects like SparkSQL support optimizer hints such as
    ``SELECT /*+ BROADCAST(t1) */ ...`` where the hint arguments name tables or
    aliases for the planner. Those names are not column references in the select
    and shouldn't be treated as ordinary references by rules like RF02.
    See: https://github.com/sqlfluff/sqlfluff/issues/6771
    """
    hint_ref_ids: set[int] = set()
    for hint in segment.recursive_crawl(
        "select_hint",
        no_recursive_seg_type=["select_statement", "merge_statement"],
    ):
        for ref in hint.recursive_crawl("object_reference"):
            hint_ref_ids.add(ref.uuid)
    return hint_ref_ids


def _iter_with_expression_scopes(
    with_expression: BaseSegment,
) -> Iterator[tuple[BaseSegment, frozenset[str]]]:
    """Yield each expression of a WITH expression and the variables it can use.

    BigQuery's ``WITH(a AS 1, b AS a + 1, a + b)`` declares ``a`` and ``b`` in
    place. Each expression can use the variables declared before it, so those
    references name a variable, not a column of a table in the FROM clause.
    See: https://github.com/sqlfluff/sqlfluff/issues/8608
    """
    bracketed = with_expression.get_child("bracketed")
    assert bracketed
    declared: set[str] = set()
    variable: Optional[str] = None
    for child in bracketed.get_children(
        "naked_identifier", "quoted_identifier", "expression"
    ):
        # BigQuery reads `a` and a as the same name.
        if not child.is_type("expression"):
            variable = child.raw_upper.strip("`")
            continue
        yield child, frozenset(declared)
        # A variable is in scope only after its own assignment.
        if variable:
            declared.add(variable)
            variable = None


def _get_enclosing_with_expression_variables(segment: BaseSegment) -> frozenset[str]:
    """Get the variables of the WITH expressions around a select.

    In ``WITH(a AS 1, (SELECT a FROM t1 JOIN t2 ON t1.id = t2.id))`` the
    subquery uses the variable ``a``, which the WITH expression around it
    declares.
    """
    variables: set[str] = set()
    branch: Optional[BaseSegment] = None
    below = segment
    parent = segment.get_parent()
    while parent:
        ancestor = parent[0]
        # The path from a WITH expression to the select goes through its
        # brackets, then through the expression that holds the select.
        if ancestor.is_type("with_expression"):
            for expression, declared in _iter_with_expression_scopes(ancestor):
                if expression is branch:
                    variables |= declared
        branch, below = below, ancestor
        parent = ancestor.get_parent()
    return frozenset(variables)


def _get_with_expression_refs(segment: BaseSegment) -> set[int]:
    """Get the ids of object references to the variables of a WITH expression."""
    with_ref_ids: set[int] = set()
    scopes = [(segment, _get_enclosing_with_expression_variables(segment))]
    for with_expression in segment.recursive_crawl(
        "with_expression",
        no_recursive_seg_type=["select_statement", "merge_statement"],
    ):
        scopes.extend(_iter_with_expression_scopes(with_expression))
    for scope, declared in scopes:
        if not declared:
            continue
        for ref in scope.recursive_crawl(
            "object_reference",
            no_recursive_seg_type=["select_statement", "merge_statement"],
        ):
            name = ref.get_child("naked_identifier", "quoted_identifier")
            if name and name.raw_upper.strip("`") in declared:
                with_ref_ids.add(ref.uuid)
    return with_ref_ids


def _get_object_references(
    segment: BaseSegment,
    # Segment uuids to exclude (hint/struct-alias/except refs).
    exclude_ids: Optional[set[int]] = None,
) -> list[ObjectReferenceSegment]:
    return list(
        cast(ObjectReferenceSegment, _seg)
        for _seg in segment.recursive_crawl(
            "object_reference",
            no_recursive_seg_type=[
                "select_statement",
                "merge_statement",
                # `TABLE t ORDER BY a`, short for `SELECT * FROM t ORDER BY a`.
                "explicit_table",
            ],
        )
        # Exclude collation and model references - they inherit from
        # ObjectReferenceSegment but should not be treated as column/table
        # references for linting purposes
        if not _seg.is_type("collation_reference", "model_reference")
        # Exclude references that are aliases inside STRUCT() functions
        and (exclude_ids is None or _seg.uuid not in exclude_ids)
    )


# Analysis per select segment, shared by every rule which asks for it.
# Segments are immutable, so a result holds while its segment is alive. Keyed
# by id() as segments compare by content; the weakref guards against a reused
# id and evicts the entry. The entry leaves out the select itself, so it
# doesn't keep it alive.
_INFO_CACHE: dict[
    tuple[int, Optional[str]],
    tuple["weakref.ref[BaseSegment]", Optional[tuple[list, ...]]],
] = {}


def get_select_statement_info(
    segment: BaseSegment, dialect: Optional[Dialect], early_exit: bool = True
) -> Optional[SelectStatementColumnsAndTables]:
    """Analyze a select statement: targets, aliases, etc. Return info."""
    key = (id(segment), dialect.name if dialect else None)
    entry = _INFO_CACHE.get(key)
    if entry is None or entry[0]() is not segment:
        info = _get_select_statement_info(segment, dialect)
        entry = (
            weakref.ref(segment, lambda _, key=key: _INFO_CACHE.pop(key, None)),  # type: ignore[misc]
            tuple(info[1:]) if info else None,
        )
        _INFO_CACHE[key] = entry
    fields = entry[1]
    if fields is None:
        return None
    # As _get_select_statement_info() exits early: no table or value table
    # function aliases.
    if early_exit and not fields[0] and not fields[1]:
        return None
    # Fresh lists each time, as callers may extend what they get back.
    return SelectStatementColumnsAndTables(segment, *(list(f) for f in fields))


def _get_select_statement_info(
    segment: BaseSegment, dialect: Optional[Dialect]
) -> Optional[SelectStatementColumnsAndTables]:
    assert segment.is_type("select_statement")
    table_aliases, standalone_aliases = get_aliases_from_select(segment, dialect)

    # Iterate through all the references, both in the select clause, but also
    # potential others.
    sc = segment.get_child("select_clause")
    # Sometimes there is no select clause (e.g. "SELECT *" is a select_clause_element)
    if not sc:  # pragma: no cover
        # TODO: Review whether this clause should be removed. It might only
        # have existed for an old way of structuring the Exasol dialect.
        return None
    # NOTE: In this first crawl, don't crawl inside any sub-selects, that's very
    # important for both isolation and performance reasons.
    # Identify references that are aliases inside STRUCT() functions so we can
    # exclude them. These are alias definitions, not real column references.
    # See: https://github.com/sqlfluff/sqlfluff/issues/6919
    # Also identify columns listed in a SELECT * EXCEPT (...) clause; those name
    # columns to drop from the star expansion and don't need qualification.
    # See: https://github.com/sqlfluff/sqlfluff/issues/5764
    # Also identify object references inside a query hint (e.g.
    # ``/*+ BROADCAST(t1) */``); those name tables/aliases for the planner, not
    # columns in the select. See: https://github.com/sqlfluff/sqlfluff/issues/6771
    exclude_ref_ids = (
        _get_struct_alias_refs(sc) | _get_select_except_refs(sc) | _get_hint_refs(sc)
    )
    reference_buffer = _get_object_references(sc, exclude_ids=exclude_ref_ids)
    table_reference_buffer = []
    for potential_clause in (
        "where_clause",
        "groupby_clause",
        "having_clause",
        "orderby_clause",
        "qualify_clause",
    ):
        clause = segment.get_child(potential_clause)
        if clause:
            reference_buffer += _get_object_references(clause)

    # Get all select targets.
    _select_clause = segment.get_child("select_clause")
    assert _select_clause, "Select statement found without select clause."
    select_targets = cast(
        list[SelectClauseElementSegment],
        _select_clause.get_children("select_clause_element"),
    )

    # Get all column aliases. NOTE: In two steps so mypy can follow.
    _pre_aliases = [s.get_alias() for s in select_targets]
    col_aliases = [_alias for _alias in _pre_aliases if _alias is not None]

    # Get any columns referred to in a using clause, and extract anything
    # from ON clauses.
    using_cols = []
    fc = segment.get_child("from_clause")
    if fc:
        for table_expression in fc.recursive_crawl(
            "table_expression", no_recursive_seg_type="select_statement"
        ):
            _dialect_name = dialect.name if dialect else None
            for seg in table_expression.iter_segments():
                # table references can get tricky with what is a schema, table,
                # project, or column. It may be best for now to use the redshift
                # unnest logic for dialects that support arrays or objects/structs
                # in AL05. However, this solves finding other types of references
                # in functions such as LATERAL FLATTEN.
                if not seg.is_type("table_reference"):
                    for reference in _get_object_references(seg):
                        if reference.is_type("table_reference"):
                            # A table declared inside this expression rather
                            # than beside it: dialects that allow a bracketed
                            # join as a join target (T-SQL's
                            # ``((b JOIN c) JOIN d)``) nest the whole join
                            # under one table_expression, so its tables arrive
                            # here. They are declarations, not columns, and
                            # RF02 reads this buffer as column references.
                            # Route them exactly as a table_reference sitting
                            # directly under the expression is routed below.
                            if is_qualified(reference, _dialect_name):
                                table_reference_buffer.append(reference)
                        else:
                            reference_buffer.append(reference)
                elif is_qualified(seg, _dialect_name):
                    table_reference_buffer += _get_object_references(seg)
        for join_clause in fc.recursive_crawl(
            "join_clause", no_recursive_seg_type="select_statement"
        ):
            seen_using = False
            for seg in join_clause.iter_segments():
                if seg.is_type("keyword") and seg.raw_upper == "USING":
                    seen_using = True
                elif seg.is_type("join_on_condition"):
                    for on_seg in seg.segments:
                        if on_seg.is_type("bracketed", "expression"):
                            # Deal with expressions
                            reference_buffer += _get_object_references(seg)
                elif seen_using and seg.is_type("bracketed"):
                    for subseg in seg.segments:
                        if subseg.is_type("identifier"):
                            using_cols.append(subseg)
                    seen_using = False

    # References to the variables of a BigQuery WITH expression name a variable,
    # not a column, and can appear in any clause. See:
    # https://github.com/sqlfluff/sqlfluff/issues/8608
    with_expression_ref_ids = _get_with_expression_refs(segment)
    # A table_reference (e.g. SQLite's ``x IN tbl``) names a table, not a
    # column, so keep it out of reference_buffer (which column-reference rules
    # like RF01, RF02, and RF03 inspect).
    reference_buffer = [
        ref
        for ref in reference_buffer
        if ref.uuid not in with_expression_ref_ids
        and not ref.is_type("table_reference")
    ]

    return SelectStatementColumnsAndTables(
        select_statement=segment,
        table_aliases=table_aliases or [],
        standalone_aliases=standalone_aliases or [],
        reference_buffer=reference_buffer,
        select_targets=select_targets,
        col_aliases=col_aliases,
        using_cols=using_cols,
        table_reference_buffer=table_reference_buffer,
    )


def get_variable_names(
    parent_stack: tuple[BaseSegment, ...], dialect_name: str
) -> set[str]:
    """Get the names of the variables and parameters which a query can use.

    ``parent_stack`` holds the segments around the query, from the file down. In
    BigQuery, the names include the variables of the ``DECLARE`` statements at the
    top of the file and in the ``BEGIN`` blocks around the query, assuming that a
    variable is declared before it is used. In the body of a function or
    procedure, the variables of the script around it don't count. In Oracle,
    the names include the variables declared in the blocks and subprograms
    around the query, their parameters, and the index or record of a ``FOR``
    loop around it. The names are in lower case and without backticks.
    """
    sql_variables: set[str] = set()

    # Check for bigquery declared variables. These may only exist at the top of
    # the file or at the beginning of a `BEGIN` block, and are only visible within
    # that block, including the blocks nested in it. The body of a function or
    # procedure can't see the variables of the script around it.
    if dialect_name == "bigquery":
        routine = max(
            (
                idx
                for idx, segment in enumerate(parent_stack)
                if segment.is_type(
                    "create_function_statement",
                    "create_procedure_statement",
                    "create_table_function_statement",
                )
            ),
            default=0,
        )
        sql_variables |= {
            identifier.raw.strip("`").lower()
            for block in parent_stack[routine:]
            if block is parent_stack[0] or block.is_type("begin_statement")
            for declare in block.recursive_crawl(
                "declare_segment", no_recursive_seg_type="begin_statement"
            )
            for identifier in declare.get_children("identifier")
        }
        sql_variables |= {
            name.raw.strip("`").lower()
            for name in _iter_bigquery_parameters(parent_stack[routine:])
        }

    elif dialect_name == "oracle":
        sql_variables |= {
            name.raw.strip('"').lower() for name in _iter_oracle_variables(parent_stack)
        }

    # TODO: Add any additional dialect specific variable names

    return sql_variables


def _iter_oracle_variables(
    parent_stack: tuple[BaseSegment, ...],
) -> Iterator[BaseSegment]:
    """Get the PL/SQL variables, parameters and loop variables in scope.

    A query can use the variables declared in each enclosing block or
    subprogram, the parameters of each enclosing subprogram, and the index
    or record of each enclosing ``FOR`` loop. The loop variable is only
    visible within the body of the loop, not in the query which feeds it.
    Names declared outside the file, such as package globals, are not
    included.
    """
    for idx, parent in enumerate(parent_stack):
        # Variables and constants declared in an enclosing block or
        # subprogram. Only the identifiers directly in the declaration
        # section name a variable: a cursor, type or subprogram declared
        # there keeps its name inside its own segment.
        for declare in parent.get_children("declare_segment"):
            yield from declare.get_children("identifier")
        if parent.is_type("create_function_statement", "create_procedure_statement"):
            for parameter_list in parent.get_children("function_parameter_list"):
                for bracketed in parameter_list.get_children("bracketed"):
                    yield from bracketed.get_children("parameter")
        elif parent.is_type("for_loop_statement") and idx + 1 < len(parent_stack):
            # The body of the loop is the next segment around the query.
            if parent_stack[idx + 1].is_type("loop_statement"):
                yield from parent.get_children("identifier")


def _iter_bigquery_parameters(
    parent_stack: tuple[BaseSegment, ...],
) -> Iterator[BaseSegment]:
    """Get the names of the parameters and loop variables visible in a query.

    Parameters are only visible within the function or procedure which defines
    them, and loop variables only within the body of the loop.
    """
    for idx, parent in enumerate(parent_stack):
        if parent.is_type("create_function_statement", "create_procedure_statement"):
            for parameter_list in parent.get_children(
                "function_parameter_list", "procedure_parameter_list"
            ):
                for bracketed in parameter_list.get_children("bracketed"):
                    yield from bracketed.get_children("parameter")
        elif parent.is_type("create_table_function_statement"):
            for bracketed in parent.get_children("bracketed"):
                for definition in bracketed.get_children("column_definition"):
                    yield from definition.get_children("identifier")
        elif parent.is_type("for_in_statements"):
            # The loop itself is the parent of its body.
            yield from parent_stack[idx - 1].get_children("identifier")


def get_aliases_from_select(
    segment: BaseSegment, dialect: Optional[Dialect] = None
) -> tuple[Optional[list[AliasInfo]], Optional[list[BaseSegment]]]:
    """Gets the aliases referred to in the FROM clause.

    Returns a tuple of two lists:
    - Table aliases
    - Value table function aliases
    """
    fc = segment.get_child("from_clause")
    if not fc:
        # If there's no from clause then just abort.
        return None, None
    assert fc.is_type(FromClauseSegment.type, JoinClauseSegment.type)
    dialect_name = dialect.name if dialect else None
    aliases = get_from_clause_aliases(fc, dialect_name)

    # We only want table aliases, so filter out aliases for value table
    # functions, lambda parameters, pivot columns and unpivot output aliases.
    standalone_aliases: list[BaseSegment] = []
    standalone_aliases += _get_pivot_table_aliases(segment, dialect)
    standalone_aliases += _get_lambda_argument_columns(segment, dialect)
    standalone_aliases += _get_unpivot_table_aliases(segment, dialect)
    standalone_aliases += _get_join_using_aliases(fc)

    table_aliases = []
    for table_expr, alias_info in aliases:
        if _has_value_table_function(table_expr, dialect):
            if alias_info.segment and alias_info.segment not in standalone_aliases:
                standalone_aliases.append(alias_info.segment)
        elif alias_info not in table_aliases:
            table_aliases.append(alias_info)

    return table_aliases, standalone_aliases


def is_lateral_element(element: BaseSegment) -> bool:
    """Check whether a FROM expression element is a LATERAL or APPLY join."""
    if any(seg.raw_upper == "LATERAL" for seg in element.get_children("keyword")):
        return True
    parent = element.get_parent()
    return bool(
        parent
        and parent[0].is_type("join_clause")
        and any(seg.raw_upper == "APPLY" for seg in parent[0].get_children("keyword"))
    )


def _has_value_table_function(
    table_expr: BaseSegment, dialect: Optional[Dialect]
) -> bool:
    if not dialect:
        # We need the dialect to get the value table function names. If
        # we don't have it, assume the clause does not have a value table
        # function.
        return False  # pragma: no cover

    for function_name in table_expr.recursive_crawl(
        "function_name", no_recursive_seg_type="select_statement"
    ):
        # Other rules can increase whitespace in the function name, so use strip to
        # remove
        # See: https://github.com/sqlfluff/sqlfluff/issues/1304
        if function_name.raw.upper().strip() in dialect.sets("value_table_functions"):
            return True
    return False


def _get_pivot_table_aliases(
    segment: BaseSegment, dialect: Optional[Dialect]
) -> list[BaseSegment]:
    if not dialect:
        # We need the dialect to get the pivot table column names. If
        # we don't have it, assume the clause does not have a pivot table
        return []  # pragma: no cover

    pivot_table_aliases: list[BaseSegment] = []
    for fc in segment.recursive_crawl("from_pivot_expression"):
        for pivot_table_alias in fc.recursive_crawl(
            "pivot_column_reference", "table_reference"
        ):
            if pivot_table_alias.raw not in [a.raw for a in pivot_table_aliases]:
                pivot_table_aliases.append(pivot_table_alias)

    return pivot_table_aliases


def _get_join_using_aliases(from_clause: BaseSegment) -> list[BaseSegment]:
    """Get the aliases of USING join columns, as in Postgres ``USING (id) AS j``.

    Such an alias names only the join columns, not a table, and the joined
    tables keep their own names, so it is a standalone alias.
    """
    join_using_aliases: list[BaseSegment] = []
    for join_clause in from_clause.recursive_crawl(
        "join_clause",
        no_recursive_seg_type=["select_statement", "merge_statement"],
    ):
        for alias_expression in join_clause.get_children("alias_expression"):
            alias = alias_expression.get_child("identifier")
            if alias and alias.raw not in [a.raw for a in join_using_aliases]:
                join_using_aliases.append(alias)
    return join_using_aliases


def _get_unpivot_table_aliases(
    segment: BaseSegment, dialect: Optional[Dialect]
) -> list[BaseSegment]:
    """Get standalone aliases introduced by UNPIVOT expressions.

    Handles:
    - Redshift ``object_unpivoting``: ``UNPIVOT x.json AS value AT key``
    - Redshift ``array_unnesting``: ``x.array AS value AT key``
        - Redshift ``from_unpivot_expression``:
            ``UNPIVOT (value_col FOR key_col IN (...))``
        - Snowflake/BigQuery (single-column)/DuckDB (single-key)
            ``from_unpivot_expression`` with the same
            ``UNPIVOT (value_col FOR key_col IN (...))`` pattern

    The output aliases (value and key column names) are introduced by the
    UNPIVOT clause and are available as standalone references in the enclosing
    SELECT without needing table qualification.
    """
    if not dialect:
        return []  # pragma: no cover

    unpivot_aliases: list[BaseSegment] = []

    # Handle object_unpivoting (UNPIVOT x.json AS value AT key) and
    # array_unnesting (x.array AS value AT key) - Redshift SUPER type specific.
    # Both segment types introduce output aliases via AS and AT keywords.
    for unpivot_seg in segment.recursive_crawl("object_unpivoting", "array_unnesting"):
        seen_keyword = False
        for seg in unpivot_seg.segments:
            if seg.is_type("keyword") and seg.raw_upper in ("AS", "AT"):
                seen_keyword = True
            elif seen_keyword and not seg.is_type(
                "whitespace", "newline", "indent", "dedent"
            ):
                if seg.raw not in [a.raw for a in unpivot_aliases]:
                    unpivot_aliases.append(seg)
                seen_keyword = False

    # Handle from_unpivot_expression used in Redshift, Snowflake,
    # BigQuery single-column UNPIVOT, and DuckDB single-key UNPIVOT.
    # Pattern: UNPIVOT (value_col FOR key_col IN (...))
    # The value_col (before FOR) and key_col (between FOR and IN) are the output
    # column names introduced by the UNPIVOT and should be standalone aliases.
    for unpivot_seg in segment.recursive_crawl("from_unpivot_expression"):
        for bracketed in unpivot_seg.get_children("bracketed"):
            for seg in bracketed.segments:
                if seg.is_type("keyword") and seg.raw_upper == "IN":
                    # Stop before the IN clause (which lists input columns)
                    break
                if not seg.is_type(
                    "whitespace",
                    "newline",
                    "indent",
                    "dedent",
                    "start_bracket",
                    "end_bracket",
                    "bracketed",
                    "keyword",
                    "comma",
                ) and seg.raw not in [a.raw for a in unpivot_aliases]:
                    unpivot_aliases.append(seg)
            break  # Only process the first bracketed child

    return unpivot_aliases


# Dialects whose grammar has a dedicated lambda function, so that a lambda always
# parses as a "lambda_function". It holds a "lambda_arrow", unless it's written with
# duckdb's `LAMBDA` keyword. In these dialects a plain "->" binary operator is
# something else - duckdb and trino also use it for JSON extraction - and must not
# be read as a lambda.
_LAMBDA_FUNCTION_DIALECTS = ("duckdb", "trino", "snowflake")

# Dialects that parse a lambda as an ordinary expression with a "->" binary operator.
_LAMBDA_EXPRESSION_DIALECTS = ("athena", "sparksql", "databricks")


# Lambda arguments,
# e.g. `x` and `y` in `x -> x is not null` and `(x, y) -> x + y`
# are declared in-place, and are as such standalone – i.e. they do not reference
# identifiers or columns that we should expect to be declared somewhere else.
# These columns are interesting to identify since they can get special
# treatment in some rules.
def _get_lambda_argument_columns(
    segment: BaseSegment, dialect: Optional[Dialect]
) -> list[BaseSegment]:
    if not dialect:
        return []

    if dialect.name in _LAMBDA_FUNCTION_DIALECTS:
        uses_lambda_function = True
        crawl_types: tuple[str, ...] = ("lambda_function",)
    elif dialect.name in _LAMBDA_EXPRESSION_DIALECTS:
        uses_lambda_function = False
        if "binary_operator" not in segment.descendant_type_set:
            return []
        crawl_types = ("expression",)
    else:
        # Dialects without lambda expressions have zero lambda columns.
        return []

    lambda_argument_columns: list[BaseSegment] = []
    for potential_lambda in segment.recursive_crawl(*crawl_types):
        if uses_lambda_function:
            potential_arrow = potential_lambda.get_child("lambda_arrow")
            if not potential_arrow:
                # DuckDB's `LAMBDA x: x + 1` has no arrow.
                lambda_argument_columns += potential_lambda.get_children("parameter")
                continue
        else:
            potential_arrow = potential_lambda.get_child("binary_operator")

        if potential_arrow and potential_arrow.raw == "->":
            arrow_operator = potential_arrow
            # The arguments will be before the arrow operator, so we get anything
            # that is a column reference or a set of bracketed column references before
            # the arrow. There should be exactly one segment matching this, if there are
            # more, this doesn't cleanly match a lambda expression
            argument_segments = potential_lambda.select_children(
                stop_seg=arrow_operator,
                select_if=(
                    lambda x: x.is_type("bracketed", "column_reference", "parameter")
                ),
            )

            if len(argument_segments) != 1:
                # Not a shape we recognise as a lambda parameter list. Contribute
                # no columns rather than crashing the whole analyzer.
                continue
            child_segment = argument_segments[0]

            if child_segment.is_type("bracketed"):
                start_bracket = child_segment.get_child("start_bracket")
                # There will be a start bracket if it's bracketed.
                assert start_bracket
                if start_bracket.raw == "(":
                    bracketed_arguments = child_segment.get_children(
                        "column_reference", "parameter"
                    )
                    raw_arguments = [argument for argument in bracketed_arguments]
                    lambda_argument_columns += raw_arguments

            elif child_segment.is_type("column_reference", "parameter"):
                lambda_argument_columns.append(child_segment)

    return lambda_argument_columns
