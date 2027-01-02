"""The DuckDB dialect.

https://duckdb.org/docs/
"""

from sqlfluff.core.dialects import load_raw_dialect
from sqlfluff.core.parser import (
    AnyNumberOf,
    AnySetOf,
    BaseSegment,
    BinaryOperatorSegment,
    Bracketed,
    CodeSegment,
    ComparisonOperatorSegment,
    Dedent,
    Delimited,
    IdentifierSegment,
    ImplicitIndent,
    Indent,
    LiteralSegment,
    Matchable,
    Nothing,
    OneOf,
    OptionallyBracketed,
    ParseMode,
    Ref,
    RegexLexer,
    RegexParser,
    Sequence,
    StringLexer,
    StringParser,
    SymbolSegment,
    TypedParser,
)
from sqlfluff.dialects import dialect_ansi as ansi
from sqlfluff.dialects import dialect_postgres as postgres

ansi_dialect = load_raw_dialect("ansi")
postgres_dialect = load_raw_dialect("postgres")
duckdb_dialect = postgres_dialect.copy_as(
    "duckdb",
    formatted_name="DuckDB",
    docstring="""**Default Casing**: DuckDB stores all identifiers in the case
they were defined, however all identifier resolution is case-insensitive (when
unquoted, and more unusually, *also when quoted*). See the
`DuckDB Identifiers Documentation`_ for more details.

**Quotes**: String Literals: ``''``, Identifiers: ``""`` or ``''``

The dialect for `DuckDB <https://duckdb.org/>`_.

.. _`DuckDB Identifiers Documentation`: https://duckdb.org/docs/sql/dialect/keywords_and_identifiers
""",
)

duckdb_dialect.sets("reserved_keywords").update(
    [
        "DESCRIBE",
        "LAMBDA",
        "PIVOT",
        "PIVOT_LONGER",
        "PIVOT_WIDER",
        "QUALIFY",
        "SHOW",
        "SUMMARIZE",
        "UNPIVOT",
    ]
)

duckdb_dialect.sets("unreserved_keywords").update(
    [
        "EXTENSIONS",
        "ANTI",
        "APPEND",
        "ASOF",
        "BLOOM_FILTER_FALSE_POSITIVE_RATIO",
        "CHUNK_SIZE",
        "CODEC",
        "COMPRESSION",
        "COMPRESSION_LEVEL",
        "DATABASES",
        "DATA_PAGE_SIZE_LIMIT",
        "DATEFORMAT",
        "DELIM",
        "DICTIONARY_SIZE_LIMIT",
        "EXPORT",
        "FIELD_IDS",
        "FILENAME_PATTERN",
        "FILE_EXTENSION",
        "FILE_SIZE_BYTES",
        "GEOPARQUET_VERSION",
        "GLOB",
        "INSTALL",
        "KV_METADATA",
        "MACRO",
        "MAP",
        "NEW_LINE",
        "NULLSTR",
        "OVERWRITE",
        "OVERWRITE_OR_IGNORE",
        "PARQUET_VERSION",
        "PARTITIONED",
        "PARTITION_BY",
        "PERCENT",
        "PER_THREAD_OUTPUT",
        "PERSISTENT",
        "POSITIONAL",
        "PRAGMA",
        "PREFIX",
        "PRESERVE_ORDER",
        "PROGRAM",
        "RESERVOIR",
        "RETURN_FILES",
        "RETURN_STATS",
        "ROW_GROUPS_PER_FILE",
        "ROW_GROUP_SIZE",
        "ROW_GROUP_SIZE_BYTES",
        "SAMPLE",
        "SECRET",
        "SEMI",
        "SEP",
        "SHREDDING",
        "SORTED",
        "STRUCT",
        "SUFFIX",
        "TIMESTAMPFORMAT",
        "TIMESTAMP_IS_ADJUSTED_TO_UTC",
        "USE_TMP_FILE",
        "VARIABLES",
        "VIRTUAL",
        "WRITE_BLOOM_FILTER",
        "WRITE_PARTITION_COLUMNS",
        "WRITE_TIMESTAMP_AS_INT96",
    ]
)

# Postgres/ANSI don't reserve these, but DuckDB does.
duckdb_dialect.sets("unreserved_keywords").difference_update(
    ["DESCRIBE", "QUALIFY", "SHOW"]
)

# Add plural datetime units for interval expressions
# DuckDB supports both singular and plural forms (e.g., DAY and DAYS)
# Note: ANSI has MILLISECOND (singular), PostgreSQL adds MILLISECONDS and
# MICROSECONDS (both plural). We add the missing MICROSECOND (singular) and
# all other plural forms (DAYS, HOURS, MINUTES, MONTHS, QUARTERS, SECONDS,
# WEEKS, YEARS).
# `OFFSET` is reserved in DuckDB, so it can't name a type. Without this, in
# `LIMIT 10% OFFSET 2` the `%` reads as a modulo of the typed literal `OFFSET 2`.
duckdb_dialect.sets("cannot_be_type_keywords").update(["OFFSET"])

duckdb_dialect.sets("datetime_units").update(
    [
        "DAYS",
        "HOURS",
        "MICROSECOND",  # Singular form missing from ANSI/PostgreSQL
        "MINUTES",
        "MONTHS",
        "QUARTERS",
        "SECONDS",
        "WEEKS",
        "YEARS",
    ]
)

duckdb_dialect.add(
    # The name of a repository can have dots, e.g. aws.amazon.com
    ExtensionRepositoryGrammar=OneOf(
        Delimited(
            Ref("SingleIdentifierGrammar"),
            delimiter=Ref("DotSegment"),
            allow_gaps=False,
        ),
        Ref("QuotedLiteralSegment"),
    ),
    LambdaArrowSegment=StringParser("->", SymbolSegment, type="lambda_arrow"),
    OrIgnoreGrammar=Sequence("OR", "IGNORE"),
    # DuckDB sampling. A percentage (`10%` / `10 PERCENT`) as opposed to a fixed
    # row count (a bare number, or `10 ROWS`). Only reservoir sampling supports a
    # fixed row count; bernoulli and system sampling are percentage-only. Shared
    # by the table-level `TABLESAMPLE` and the query-level `USING SAMPLE` clauses.
    # https://duckdb.org/docs/stable/sql/samples
    SamplePercentageGrammar=Sequence(
        Ref("NumericLiteralSegment"), OneOf(Ref("ModuloSegment"), "PERCENT")
    ),
    SampleRowCountGrammar=Sequence(
        Ref("NumericLiteralSegment"), Ref.keyword("ROWS", optional=True)
    ),
    SampleExpressionGrammar=Sequence(
        OneOf(
            # reservoir takes a percentage or a fixed row count
            Sequence(
                "RESERVOIR",
                Bracketed(
                    OneOf(Ref("SamplePercentageGrammar"), Ref("SampleRowCountGrammar"))
                ),
            ),
            # bernoulli and system are percentage-only
            Sequence(
                OneOf("BERNOULLI", "SYSTEM"),
                Bracketed(Ref("SamplePercentageGrammar")),
            ),
            # a percentage, optionally with any method (and seed)
            Sequence(
                Ref("SamplePercentageGrammar"),
                Bracketed(
                    OneOf("RESERVOIR", "BERNOULLI", "SYSTEM"),
                    Sequence(
                        Ref("CommaSegment"),
                        Ref("NumericLiteralSegment"),
                        optional=True,
                    ),
                    optional=True,
                ),
            ),
            # a fixed row count, optionally with reservoir (and seed)
            Sequence(
                Ref("SampleRowCountGrammar"),
                Bracketed(
                    "RESERVOIR",
                    Sequence(
                        Ref("CommaSegment"),
                        Ref("NumericLiteralSegment"),
                        optional=True,
                    ),
                    optional=True,
                ),
            ),
        ),
        Sequence("REPEATABLE", Bracketed(Ref("NumericLiteralSegment")), optional=True),
    ),
    EqualsSegment_a=StringParser("==", ComparisonOperatorSegment),
    UnpackingOperatorSegment=TypedParser("star", SymbolSegment, "unpacking_operator"),
    # DuckDB math operators
    PowerOperatorSegment=TypedParser(
        "power_operator", SymbolSegment, type="binary_operator"
    ),
    FactorialOperatorSegment=TypedParser(
        "not", SymbolSegment, type="factorial_operator"
    ),
    # What follows `DESCRIBE`, `DESC` or `SHOW`, which DuckDB treats as the
    # same statement. `TABLES`, `DATABASES`, `SCHEMAS` and `VARIABLES` list
    # catalog objects; any other name is a table to describe.
    # https://duckdb.org/docs/stable/guides/meta/describe
    # https://duckdb.org/docs/stable/guides/meta/list_tables
    DescribeTargetGrammar=OneOf(
        Sequence("ALL", Ref.keyword("TABLES", optional=True)),
        Sequence(
            "TABLES",
            Sequence("FROM", Ref("SchemaReferenceSegment"), optional=True),
        ),
        "DATABASES",
        "SCHEMAS",
        "VARIABLES",
        # Before SelectableGrammar, which would also match TABLE tbl.
        Sequence(Ref.keyword("TABLE", optional=True), Ref("TableReferenceSegment")),
        Ref("SelectableGrammar"),
    ),
)

duckdb_dialect.replace(
    FunctionNameIdentifierSegment=OneOf(
        RegexParser(
            r"[A-Za-z_][A-Za-z0-9_$]*",
            CodeSegment,
            type="function_name_identifier",
            anti_template=r"(?i)^(STRUCT|UNION|ENUM)$",
            casefold=str.lower,
            ignore_case=False,
        ),
        RegexParser(
            r"[A-Z_][A-Z0-9_$]*",
            CodeSegment,
            type="function_name_identifier",
            anti_template=r"^(STRUCT|UNION|ENUM)$",
        ),
    ),
    DivideSegment=OneOf(
        StringParser("//", BinaryOperatorSegment),
        StringParser("/", BinaryOperatorSegment),
    ),
    CreateTableAsStatementSegment=Nothing(),
    # `ERROR` stops the MERGE, with an optional message.
    MergeOtherActionGrammar=OneOf(
        Sequence("DO", "NOTHING"),
        Sequence("ERROR", Ref("ExpressionSegment", optional=True)),
    ),
    UnionGrammar=ansi_dialect.get_grammar("UnionGrammar").copy(
        insert=[
            Sequence("BY", "NAME", optional=True),
        ]
    ),
    JoinLikeClauseGrammar=Sequence(
        AnyNumberOf(
            Ref("FromPivotExpressionSegment"),
            Ref("FromUnpivotExpressionSegment"),
            min_times=1,
        ),
        Ref("AliasExpressionSegment", optional=True),
    ),
    NonSetSelectableGrammar=postgres_dialect.get_grammar(
        "NonSetSelectableGrammar"
    ).copy(
        insert=[
            Ref("SimplifiedPivotExpressionSegment"),
            Ref("SimplifiedUnpivotExpressionSegment"),
            # DuckDB can use these wherever a query can go, e.g. as a subquery.
            Ref("DescribeStatementSegment"),
            Ref("ShowStatementSegment"),
            Ref("SummarizeStatementSegment"),
        ],
    ),
    NonStandardJoinTypeKeywordsGrammar=OneOf(
        "ANTI",
        "SEMI",
        Sequence(
            "ASOF",
            OneOf(
                Ref("JoinTypeKeywordsGrammar"),
                "ANTI",
                "SEMI",
                optional=True,
            ),
        ),
    ),
    HorizontalJoinKeywordsGrammar=Ref.keyword("POSITIONAL"),
    FunctionContentsExpressionGrammar=OneOf(
        Ref("LambdaExpressionSegment"),
        Ref("NamedArgumentSegment"),
        Ref("ExpressionSegment"),
    ),
    ColumnsExpressionNameGrammar=Sequence(
        Ref("UnpackingOperatorSegment", optional=True), "COLUMNS"
    ),
    # Uses grammar for LT06 support
    ColumnsExpressionGrammar=Sequence(
        Ref("ColumnsExpressionFunctionNameSegment"),
        Ref("ColumnsExpressionFunctionContentsSegment"),
    ),
    # Matching postgres lower casefold, as it is case-insensitive
    QuotedIdentifierSegment=TypedParser(
        "double_quote", IdentifierSegment, type="quoted_identifier", casefold=str.lower
    ),
    SingleQuotedIdentifierSegment=TypedParser(
        "single_quote", IdentifierSegment, type="quoted_identifier", casefold=str.lower
    ),
    ListComprehensionGrammar=Ref("ListComprehensionExpressionSegment"),
    # non-ANSI IN operator defined for string, list, and map
    # https://duckdb.org/docs/stable/sql/expressions/in
    InOperatorGrammar=Sequence(
        Ref.keyword("NOT", optional=True),
        "IN",
        OneOf(
            Bracketed(
                OneOf(
                    Ref("SelectableGrammar"),
                    Delimited(Ref("Expression_A_Grammar"), allow_trailing=True),
                ),
                parse_mode=ParseMode.GREEDY,
            ),
            Ref("FunctionSegment"),
            Ref("ArrayLiteralSegment"),
            Ref("MapLiteralSegment"),
            Ref("QuotedLiteralSegment"),
            Ref("ColumnReferenceSegment"),
        ),
    ),
    # Add DuckDB math operators
    ArithmeticBinaryOperatorGrammar=postgres_dialect.get_grammar(
        "ArithmeticBinaryOperatorGrammar"
    ).copy(
        insert=[
            Ref("PowerOperatorSegment"),
        ]
    ),
    # The `@` prefix operator for absolute value. Unlike postgres, DuckDB types it
    # as a sign, so LT01 keeps it against its operand.
    AbsoluteValueOperatorSegment=TypedParser(
        "at", SymbolSegment, type="sign_indicator"
    ),
    # Add postfix factorial operator support
    Expression_C_Grammar=Sequence(
        postgres_dialect.get_grammar("Expression_C_Grammar"),
        Ref(
            "FactorialOperatorSegment", exclude=Ref("NotEqualToSegment"), optional=True
        ),
    ),
    ComparisonOperatorGrammar=ansi_dialect.get_grammar(
        "ComparisonOperatorGrammar"
    ).copy(
        insert=[
            Ref("EqualsSegment_a"),
            Ref("GlobOperatorSegment"),
            # `^@` is an alias of starts_with:
            # https://duckdb.org/docs/stable/sql/functions/text#starts_withstring-search_string
            Ref("StartsWithOperatorSegment"),
        ]
    ),
    LikeGrammar=postgres_dialect.get_grammar("LikeGrammar").copy(
        insert=[Ref.keyword("GLOB")],
    ),
    FilterClauseGrammar=Sequence(
        "FILTER",
        Bracketed(
            Sequence(Ref.keyword("WHERE", optional=True), Ref("ExpressionSegment"))
        ),
    ),
    AccessorGrammar=postgres_dialect.get_grammar("AccessorGrammar").copy(
        insert=[
            Ref("ChainedFunctionSegment"),
        ],
        # The semi-structured accessor would match the dot and the name.
        before=Ref("SemiStructuredAccessorSegment"),
    ),
    BaseExpressionElementGrammar=OneOf(
        Ref("MapLiteralSegment"),
        postgres_dialect.get_grammar("BaseExpressionElementGrammar"),
        Ref("ColumnIndexSegment"),
    ),
)

# Patch lexers before adding segments
duckdb_dialect.patch_lexer_matchers(
    [
        # Remove @ from postgis_operator regex since
        # we use it for absolute value
        # Maybe even the postgres version is strange,
        # as postgis operators shouldn't use @ either?
        RegexLexer(
            "postgis_operator",
            r"\&\&\&|\&<\||<<\||\|\&>|\|>>|\~=|<\->|\|=\||<\#>|<<\->>|<<\#>>",
            SymbolSegment,
        ),
    ]
)

duckdb_dialect.insert_lexer_matchers(
    [
        StringLexer("power_operator", "**", CodeSegment),
    ],
    before="star",
)

duckdb_dialect.insert_lexer_matchers(
    [
        StringLexer("double_divide", "//", CodeSegment),
        # Column indexes: #1, #2, etc.
        RegexLexer("column_index", r"#[0-9]+", CodeSegment),
    ],
    before="divide",
)

# Named prepared statement parameters, e.g. `$name`. Inserted before the dollar
# numeric literal, so `$tag$...$tag$` strings still lex as dollar quotes.
# https://duckdb.org/docs/stable/sql/query_syntax/prepared_statements
duckdb_dialect.insert_lexer_matchers(
    [
        RegexLexer(
            "dollar_named_parameter",
            r"\$[A-Za-z_]\w*",
            CodeSegment,
        ),
    ],
    before="dollar_numeric_literal",
)

duckdb_dialect.add(
    QuestionMarkSegment=StringParser("?", SymbolSegment, type="question_mark"),
    DollarNamedParameterSegment=TypedParser(
        "dollar_named_parameter", LiteralSegment, type="dollar_named_parameter"
    ),
)

duckdb_dialect.replace(
    LiteralGrammar=duckdb_dialect.get_grammar("LiteralGrammar").copy(
        insert=[Ref("ParameterizedSegment")]
    ),
)

duckdb_dialect.patch_lexer_matchers(
    [
        # So `#` is an operator only when no column index follows it. `##` always
        # is.
        RegexLexer("hash", r"##|#(?![0-9])", CodeSegment),
        # In DuckDB, a double single/double quote resolves as a single/double quote in
        # the string.
        RegexLexer(
            "single_quote",
            r"'([^']|'')*'",
            CodeSegment,
            segment_kwargs={
                "quoted_value": (r"'((?:[^']|'')*)'", 1),
                "escape_replacements": [(r"''", "'")],
            },
        ),
        RegexLexer(
            "double_quote",
            r'"([^"]|"")*"',
            CodeSegment,
            segment_kwargs={
                "quoted_value": (r'"((?:[^"]|"")*)"', 1),
                "escape_replacements": [(r'""', '"')],
            },
        ),
        RegexLexer("equals", r"==?", CodeSegment),
    ]
)


class SamplingExpressionSegment(ansi.SamplingExpressionSegment):
    """A DuckDB ``TABLESAMPLE`` expression.

    ``TABLESAMPLE`` is the table-level form: it samples an individual table in
    the ``FROM`` clause (before joins). The query-level ``USING SAMPLE`` form is
    handled by ``UsingSampleClauseSegment``.

    https://duckdb.org/docs/stable/sql/samples
    """

    match_grammar: Matchable = Sequence(
        "TABLESAMPLE",
        Ref("SampleExpressionGrammar"),
    )


class UsingSampleClauseSegment(BaseSegment):
    """A DuckDB query-level ``USING SAMPLE`` clause.

    Unlike ``TABLESAMPLE``, ``USING SAMPLE`` samples the result of the whole
    ``FROM`` clause (after joins), so it trails the query rather than attaching
    to a single table.

    https://duckdb.org/docs/stable/sql/samples
    """

    type = "sample_expression"
    match_grammar: Matchable = Sequence(
        "USING",
        "SAMPLE",
        Ref("SampleExpressionGrammar"),
    )


class LimitClauseSegment(ansi.LimitClauseSegment):
    """A `LIMIT` clause like in `SELECT`.

    Overrides the ANSI one because the limit can be a percentage of the rows,
    as in `LIMIT 10%` or `LIMIT 10 PERCENT`.

    https://duckdb.org/docs/stable/sql/query_syntax/limit
    """

    match_grammar: Matchable = Sequence(
        "LIMIT",
        Indent,
        OptionallyBracketed(
            OneOf(
                # Allow a number by itself OR
                Ref("NumericLiteralSegment"),
                # An arbitrary expression
                Ref("ExpressionSegment"),
                "ALL",
            )
        ),
        # A `%` after the value makes it a percentage, as DuckDB reads it: `LIMIT
        # 2 * 5%` is 10% of the rows, while `LIMIT 10 % 3` is 1 row. `PERCENT`
        # isn't in the docs, but DuckDB takes it as well, as in `USING SAMPLE`.
        OneOf(Ref("ModuloSegment"), "PERCENT", optional=True),
        OneOf(
            Sequence(
                "OFFSET",
                OneOf(
                    # Allow a number by itself OR
                    Ref("NumericLiteralSegment"),
                    # An arbitrary expression
                    Ref("ExpressionSegment"),
                ),
            ),
            Sequence(
                Ref("CommaSegment"),
                Ref("NumericLiteralSegment"),
            ),
            optional=True,
        ),
        Dedent,
    )


class IntervalExpressionSegment(BaseSegment):
    """An interval expression segment.

    Extends ANSI to support dynamic intervals with parenthesized expressions.
    https://duckdb.org/docs/stable/sql/data_types/interval
    """

    type = "interval_expression"
    match_grammar: Matchable = Sequence(
        "INTERVAL",
        OneOf(
            # The Numeric Version
            Sequence(
                Ref("NumericLiteralSegment"),
                OneOf(Ref("QuotedLiteralSegment"), Ref("DatetimeUnitSegment")),
            ),
            # The String version
            Ref("QuotedLiteralSegment"),
            # Combine version
            Sequence(
                Ref("QuotedLiteralSegment"),
                OneOf(Ref("QuotedLiteralSegment"), Ref("DatetimeUnitSegment")),
            ),
            # Expression version - for dynamic intervals with parenthesized expressions
            Sequence(
                Ref("ExpressionSegment"),
                Ref("DatetimeUnitSegment"),
            ),
        ),
    )


class ColumnIndexSegment(BaseSegment):
    """Column index reference using positional syntax.

    DuckDB allows referencing columns by their position using #<number> syntax.
    https://duckdb.org/docs/stable/sql/statements/select
    """

    type = "column_index"
    match_grammar = TypedParser(
        "column_index",
        CodeSegment,
        type="column_index",
    )


class StructTypeSegment(ansi.StructTypeSegment):
    """Expression to construct a STRUCT datatype."""

    match_grammar = Sequence(
        "STRUCT",
        Ref("StructTypeSchemaSegment", optional=True),
    )


class StructTypeSchemaSegment(BaseSegment):
    """Expression to construct the schema of a STRUCT datatype."""

    type = "struct_type_schema"
    match_grammar = Bracketed(
        Delimited(  # Comma-separated list of field names/types
            Sequence(
                OneOf(
                    # ParameterNames can look like Datatypes so can't use
                    # Optional=True here and instead do a OneOf in order
                    # with DataType only first, followed by both.
                    Ref("DatatypeSegment"),
                    Sequence(
                        Ref("ParameterNameSegment"),
                        Ref("DatatypeSegment"),
                    ),
                ),
            ),
        ),
    )


class MapTypeSegment(ansi.MapTypeSegment):
    """Expression to construct a MAP datatype."""

    match_grammar = Sequence(
        "MAP",
        Ref("MapTypeSchemaSegment", optional=True),
    )


class MapTypeSchemaSegment(BaseSegment):
    """Expression to construct the schema of a MAP datatype."""

    type = "map_type_schema"
    match_grammar = Bracketed(
        Delimited(
            Ref("DatatypeSegment"),
        ),
    )


class MapLiteralElementSegment(BaseSegment):
    """A map literal element segment.

    e.g. 'key1': 50
    Keys in DuckDB map literals can be any expression.
    """

    type = "map_literal_element"
    match_grammar: Matchable = Sequence(
        Ref("BaseExpressionElementGrammar"),
        Ref("ColonSegment"),
        Ref("BaseExpressionElementGrammar"),
    )


class MapLiteralSegment(BaseSegment):
    """A map literal segment.

    https://duckdb.org/docs/stable/sql/data_types/map
    e.g. MAP {'key1': 50, 'key2': 75}
    """

    type = "map_literal"
    match_grammar: Matchable = Sequence(
        "MAP",
        Bracketed(
            Delimited(
                Ref("MapLiteralElementSegment"),
                optional=True,
                allow_trailing=True,
            ),
            bracket_type="curly",
        ),
    )


class InsertStatementSegment(ansi.InsertStatementSegment):
    """An `INSERT` Statement.

    https://duckdb.org/docs/stable/sql/statements/insert.html
    """

    type = "insert_statement"
    match_grammar: Matchable = Sequence(
        "INSERT",
        OneOf(Ref("OrReplaceGrammar"), Ref("OrIgnoreGrammar"), optional=True),
        "INTO",
        Indent,
        Ref("TableReferenceSegment"),
        Ref("AsAliasExpressionSegment", optional=True),
        OneOf(
            Ref("BracketedColumnReferenceListGrammar"),
            Sequence("BY", "POSITION"),
            Sequence("BY", "NAME"),
            optional=True,
        ),
        Dedent,
        OneOf(
            Sequence("DEFAULT", "VALUES"),
            Ref("SelectableGrammar"),
            Sequence(
                Ref("BracketedColumnReferenceListGrammar", optional=True),
                OneOf(
                    Ref("ValuesClauseSegment"),
                    OptionallyBracketed(Ref("SelectableGrammar")),
                ),
            ),
        ),
        Sequence(
            "ON",
            "CONFLICT",
            Ref("ConflictTargetSegment", optional=True),
            Ref("ConflictActionSegment"),
            optional=True,
        ),
        Sequence(
            "RETURNING",
            Delimited(
                OneOf(
                    Ref("StarSegment"),
                    Sequence(
                        Ref("ExpressionSegment"),
                        Ref("AsAliasExpressionSegment", optional=True),
                    ),
                ),
            ),
            optional=True,
        ),
    )


class MergeStatementSegment(postgres.MergeStatementSegment):
    """A `MERGE` statement.

    Overriding Postgres to allow `USING (col, ...)` in place of the `ON`
    condition, when the source and target share the column names.
    https://duckdb.org/docs/stable/sql/statements/merge_into
    """

    match_grammar = postgres.MergeStatementSegment.match_grammar.copy(
        insert=[
            OneOf(
                Ref("JoinOnConditionSegment"),
                Ref("JoinUsingConditionGrammar"),
            ),
        ],
        before=Ref("JoinOnConditionSegment"),
        remove=[Ref("JoinOnConditionSegment")],
    )


class MergeUpdateClauseSegment(ansi.MergeUpdateClauseSegment):
    """`UPDATE` clause within the `MERGE` statement.

    Overriding ANSI to make the `SET` list optional. A bare `UPDATE` updates
    every column from the source row, as do `UPDATE SET *`, `UPDATE BY NAME`
    and `UPDATE BY POSITION`.
    https://duckdb.org/docs/stable/sql/statements/merge_into
    """

    match_grammar: Matchable = Sequence(
        "UPDATE",
        OneOf(
            Sequence("BY", OneOf("NAME", "POSITION")),
            Sequence("SET", Ref("WildcardExpressionSegment")),
            Sequence(
                Indent,
                Ref("SetClauseListSegment"),
                Dedent,
            ),
            optional=True,
        ),
    )


class MergeInsertClauseSegment(ansi.MergeInsertClauseSegment):
    """`INSERT` clause within the `MERGE` statement.

    Overriding ANSI to allow `INSERT *`, `INSERT BY NAME` and
    `INSERT BY POSITION`, which insert the whole source row and take no column
    list or `VALUES` clause, and `INSERT DEFAULT VALUES`.
    https://duckdb.org/docs/stable/sql/statements/merge_into
    """

    match_grammar: Matchable = Sequence(
        "INSERT",
        OneOf(
            Sequence(
                "BY",
                OneOf("NAME", "POSITION"),
                Ref("WildcardExpressionSegment", optional=True),
            ),
            Ref("WildcardExpressionSegment"),
            Sequence("DEFAULT", "VALUES"),
            Sequence(
                Indent,
                Ref("BracketedColumnReferenceListGrammar"),
                Dedent,
                Ref("ValuesClauseSegment", optional=True),
            ),
            Ref("ValuesClauseSegment"),
            optional=True,
        ),
    )


class ColumnConstraintSegment(ansi.ColumnConstraintSegment):
    """A column option; each CREATE TABLE column can have 0 or more.

    https://duckdb.org/docs/sql/statements/create_table
    https://duckdb.org/docs/sql/statements/alter_table
    """

    # Column constraint from
    # https://duckdb.org/docs/sql/statements/create_table
    match_grammar = Sequence(
        OneOf(
            Sequence(Ref.keyword("NOT", optional=True), "NULL"),  # NOT NULL or NULL
            Sequence(
                "CHECK",
                Bracketed(Ref("ExpressionSegment")),
            ),
            Sequence(  # DEFAULT <value>
                "DEFAULT",
                OneOf(
                    Ref("LiteralGrammar"),
                    Ref("ExpressionSegment"),
                ),
            ),
            "UNIQUE",
            Sequence(
                "PRIMARY",
                "KEY",
            ),
            Ref("ReferenceDefinitionGrammar"),
            Sequence(
                "COLLATE",
                Ref("CollationReferenceSegment"),
            ),
        ),
    )


class CreateTableStatementSegment(ansi.CreateTableStatementSegment):
    """A `CREATE TABLE` statement.

    As specified in https://duckdb.org/docs/sql/statements/create_table.html
    """

    _storage = Sequence(
        AnySetOf(Ref("PartitionedBySegment"), Ref("SortedBySegment")),
        Sequence("WITH", Ref("RelationOptionsSegment"), optional=True),
        optional=True,
    )

    match_grammar = Sequence(
        "CREATE",
        Ref("OrReplaceGrammar", optional=True),
        Ref("TemporaryGrammar", optional=True),
        "TABLE",
        Ref("IfNotExistsGrammar", optional=True),
        Ref("TableReferenceSegment"),
        OneOf(
            Sequence(
                _storage,
                "AS",
                OptionallyBracketed(Ref("SelectableGrammar")),
            ),
            # Columns and comment syntax:
            Sequence(
                Bracketed(
                    Delimited(
                        Sequence(
                            Ref("ColumnReferenceSegment"),
                            OneOf(
                                Sequence(
                                    Ref("DatatypeSegment"),
                                    AnyNumberOf(
                                        OneOf(
                                            Ref("ColumnConstraintSegment"),
                                        ),
                                    ),
                                ),
                                Sequence(
                                    Ref(
                                        "DatatypeSegment",
                                        optional=True,
                                        exclude=Ref.keyword("AS"),
                                    ),
                                    Sequence("GENERATED", "ALWAYS", optional=True),
                                    "AS",
                                    Bracketed(Ref("ExpressionSegment")),
                                    OneOf("STORED", "VIRTUAL", optional=True),
                                ),
                            ),
                        ),
                        Ref("TableConstraintSegment"),
                    )
                ),
                _storage,
            ),
        ),
    )


class PartitionedBySegment(BaseSegment):
    """The `PARTITIONED BY` clause of a table.

    The expressions can be transforms such as `day(ts)`.

    https://duckdb.org/docs/stable/sql/statements/create_table.html
    """

    type = "partitioned_by_clause"
    match_grammar = Sequence(
        "PARTITIONED",
        "BY",
        Bracketed(Delimited(Ref("ExpressionSegment"))),
    )


class SortedBySegment(BaseSegment):
    """The `SORTED BY` clause of a table.

    https://duckdb.org/docs/stable/sql/statements/create_table.html
    """

    type = "sorted_by_clause"
    match_grammar = Sequence(
        "SORTED",
        "BY",
        Bracketed(
            Delimited(
                Sequence(
                    Ref("ExpressionSegment"),
                    # Only `ALTER TABLE` accepts a direction.
                    OneOf("ASC", "DESC", optional=True),
                    Sequence("NULLS", OneOf("FIRST", "LAST"), optional=True),
                ),
            ),
        ),
    )


class RelationOptionSegment(postgres.RelationOptionSegment):
    """An option of a table or an index, whose name can be quoted.

    e.g. `'format-version' = 2`
    """

    match_grammar = Sequence(
        OneOf(
            Ref("QuotedLiteralSegment"),
            Ref("QuotedIdentifierSegment"),
            Delimited(
                Ref("PropertiesNakedIdentifierSegment"),
                delimiter=Ref("DotSegment"),
            ),
        ),
        Sequence(
            Ref("EqualsSegment"),
            OneOf(
                Ref("DefinitionArgumentValueGrammar"),
                Ref("ExpressionSegment"),
            ),
            optional=True,
        ),
    )


class AlterTableActionSegment(postgres.AlterTableActionSegment):
    """An action of an `ALTER TABLE` statement.

    https://duckdb.org/docs/stable/sql/statements/alter_table.html
    """

    match_grammar = postgres.AlterTableActionSegment.match_grammar.copy(
        insert=[
            Sequence(
                "SET",
                OneOf(Ref("PartitionedBySegment"), Ref("SortedBySegment")),
            ),
            Sequence("RESET", OneOf("PARTITIONED", "SORTED"), "BY"),
        ],
    )


class WildcardExcludeExpressionSegment(BaseSegment):
    """An `EXCLUDE` clause within a wildcard expression."""

    type = "wildcard_exclude"
    match_grammar = Sequence(
        "EXCLUDE",
        OneOf(
            Ref("ColumnReferenceSegment"),
            Bracketed(Delimited(Ref("ColumnReferenceSegment"), allow_trailing=True)),
        ),
    )


class WildcardReplaceExpressionSegment(BaseSegment):
    """A `REPLACE` clause within a wildcard expression."""

    type = "wildcard_replace"
    match_grammar = Sequence(
        "REPLACE",
        OneOf(
            Bracketed(
                Delimited(
                    Sequence(
                        Ref("BaseExpressionElementGrammar"),
                        Ref("AliasExpressionSegment", optional=True),
                    ),
                    allow_trailing=True,
                )
            ),
            Sequence(
                Ref("BaseExpressionElementGrammar"),
                Ref(
                    "AliasExpressionSegment",
                    # A following `RENAME` clause isn't an implicit alias.
                    exclude=Ref.keyword("RENAME"),
                    optional=True,
                ),
            ),
        ),
    )


class WildcardRenameExpressionSegment(BaseSegment):
    """A `RENAME` clause within a wildcard expression."""

    type = "wildcard_rename"
    match_grammar = Sequence(
        "RENAME",
        OneOf(
            Bracketed(
                Delimited(
                    Sequence(
                        Ref("BaseExpressionElementGrammar"),
                        Ref("AliasExpressionSegment", optional=True),
                    ),
                    allow_trailing=True,
                )
            ),
            Sequence(
                Ref("BaseExpressionElementGrammar"),
                Ref("AliasExpressionSegment", optional=True),
            ),
        ),
    )


class WildcardPatternMatchingSegment(BaseSegment):
    """A pattern matching operator clause within a wildcard expression."""

    type = "wildcard_pattern_matching"
    match_grammar = OneOf(
        Ref("LikeExpressionGrammar"),
        Sequence(
            OneOf(
                Ref("LikeOperatorSegment"),
                Ref("GlobOperatorSegment"),
            ),
            Ref("QuotedLiteralSegment"),
        ),
    )


class WildcardExpressionSegment(ansi.WildcardExpressionSegment):
    """An extension of the star expression for DuckDB."""

    match_grammar = Sequence(
        # *, blah.*, blah.blah.*, etc.
        Ref("WildcardIdentifierSegment"),
        # Optional EXCLUDE or REPLACE clause
        Ref("WildcardExcludeExpressionSegment", optional=True),
        OneOf(
            Sequence(
                Ref("WildcardReplaceExpressionSegment", optional=True),
                Ref("WildcardRenameExpressionSegment", optional=True),
            ),
            Ref("WildcardPatternMatchingSegment"),
            optional=True,
        ),
    )


class SelectClauseElementSegment(ansi.SelectClauseElementSegment):
    """An element in the targets of a select statement."""

    type = "select_clause_element"

    match_grammar = OneOf(
        Sequence(
            Ref("WildcardExpressionSegment"),
        ),
        Sequence(
            Ref("PrefixAliasExpressionSegment"),
            Ref("BaseExpressionElementGrammar"),
        ),
        Sequence(
            Ref(
                "BaseExpressionElementGrammar",
            ),
            Ref("AliasExpressionSegment", optional=True),
        ),
    )


class ColumnsExpressionFunctionContentsSegment(
    ansi.ColumnsExpressionFunctionContentsSegment
):
    """Columns expression in a select statement.

    https://duckdb.org/docs/sql/expressions/star#columns-expression
    """

    type = "function_contents"
    match_grammar = Sequence(
        Bracketed(
            OneOf(
                Ref("WildcardExpressionSegment"),
                Ref("LambdaExpressionSegment"),
                Ref("BaseExpressionElementGrammar"),
            ),
        ),
    )


class LambdaExpressionSegment(BaseSegment):
    """Lambda function used in a function or columns expression.

    https://duckdb.org/docs/stable/sql/functions/lambda
    https://duckdb.org/docs/sql/expressions/star#columns-lambda-function
    """

    type = "lambda_function"
    match_grammar = OneOf(
        Sequence(
            OneOf(
                Ref("ParameterNameSegment"),
                Bracketed(Delimited(Ref("ParameterNameSegment"))),
            ),
            Ref("LambdaArrowSegment"),
            Ref("ExpressionSegment"),
        ),
        Sequence(
            "LAMBDA",
            OneOf(
                Delimited(Ref("ParameterNameSegment")),
                Bracketed(Delimited(Ref("ParameterNameSegment"))),
            ),
            Ref("ColonSegment"),
            Ref("ExpressionSegment"),
        ),
    )


class ChainedFunctionSegment(BaseSegment):
    """A function called with the dot operator on the value before it.

    https://duckdb.org/docs/stable/sql/functions/overview#function-chaining-via-the-dot-operator
    """

    type = "function"
    match_grammar = Sequence(
        Ref("DotSegment"),
        Ref("ChainedFunctionNameSegment"),
        Ref("FunctionContentsSegment"),
    )


class ChainedFunctionNameSegment(BaseSegment):
    """The name of a chained function, which can't have a schema."""

    type = "function_name"
    match_grammar = OneOf(
        Ref("FunctionNameIdentifierSegment"),
        Ref("QuotedIdentifierSegment"),
    )


class ListComprehensionExpressionSegment(BaseSegment):
    """A list comprehension expression in duckdb.

    https://duckdb.org/docs/sql/functions/list#list-comprehension
    """

    type = "list_comprehension"
    match_grammar = Bracketed(
        Ref("ExpressionSegment"),
        "FOR",
        Ref("ParameterNameSegment"),
        Sequence(
            Ref("CommaSegment"),
            Ref("ParameterNameSegment"),
            optional=True,
        ),
        "IN",
        Ref("ExpressionSegment"),
        Sequence("IF", Ref("ExpressionSegment"), optional=True),
        bracket_type="square",
    )


class UnorderedSelectStatementSegment(ansi.UnorderedSelectStatementSegment):
    """A `SELECT` statement without any ORDER clauses or later.

    This is designed for use in the context of set operations,
    for other use cases, we should use the main
    SelectStatementSegment.
    """

    type = "select_statement"

    match_grammar: Matchable = Sequence(
        OneOf(
            Sequence(
                Ref("SelectClauseSegment"),
                Ref("FromClauseSegment", optional=True),
            ),
            Sequence(
                # From-First Syntax:
                # https://duckdb.org/docs/sql/query_syntax/from
                Ref("FromClauseSegment"),
                Ref("UsingSampleClauseSegment", optional=True),
                Ref("SelectClauseSegment", optional=True),
            ),
        ),
        Ref("WhereClauseSegment", optional=True),
        Ref("GroupByClauseSegment", optional=True),
        Ref("HavingClauseSegment", optional=True),
        Ref("NamedWindowSegment", optional=True),
        Ref("QualifyClauseSegment", optional=True),
        # `USING SAMPLE` is query-level, so it also trails a `SELECT` that is a
        # branch of a set expression (e.g. one side of a `UNION`).
        Ref("UsingSampleClauseSegment", optional=True),
        terminators=[
            Ref("SetOperatorSegment"),
            Ref("OrderByClauseSegment"),
            Ref("LimitClauseSegment"),
            Ref("OffsetClauseSegment"),
            Ref("FetchClauseSegment"),
            Sequence("ON", "CONFLICT"),
            "RETURNING",
        ],
        parse_mode=ParseMode.GREEDY_ONCE_STARTED,
    )


class SelectStatementSegment(ansi.SelectStatementSegment):
    """A duckdb `SELECT` statement including optional Qualify.

    https://duckdb.org/docs/sql/query_syntax/qualify
    """

    type = "select_statement"

    # Inherit from DuckDB's UnorderedSelectStatementSegment so FROM-first
    # queries also support ORDER BY, OFFSET, FETCH, LIMIT, and USING SAMPLE.
    match_grammar = UnorderedSelectStatementSegment.match_grammar.copy(
        insert=[
            Ref("OrderByClauseSegment", optional=True),
            Ref("OffsetClauseSegment", optional=True),
            Ref("FetchClauseSegment", optional=True),
            Ref("LimitClauseSegment", optional=True),
        ],
        before=Ref("UsingSampleClauseSegment", optional=True),
        replace_terminators=True,
        terminators=[
            Ref("SetOperatorSegment"),
            Ref("WithNoSchemaBindingClauseSegment"),
            Ref("WithDataClauseSegment"),
            Sequence("ON", "CONFLICT"),
            "RETURNING",
            Ref("WithCheckOptionSegment"),
            Ref("MetaCommandQueryBufferSegment"),
        ],
    )


class SelectClauseSegment(postgres.SelectClauseSegment):
    """A group of elements in a select target statement.

    Extends Postgres terminators so FROM-first queries (`FROM t SELECT a ...`)
    can terminate the SELECT clause at GROUP BY, HAVING, WINDOW, QUALIFY,
    OFFSET, FETCH, or USING SAMPLE without an intervening FROM.
    """

    match_grammar = postgres.SelectClauseSegment.match_grammar.copy(
        terminators=[
            Sequence("GROUP", "BY"),
            "HAVING",
            "WINDOW",
            "QUALIFY",
            "OFFSET",
            "FETCH",
            Sequence("USING", "SAMPLE"),
        ],
    )


class CTEDefinitionSegment(postgres.CTEDefinitionSegment):
    """A CTE Definition from a WITH statement.

    Adds the `USING KEY` clause of recursive CTEs, whose key list can include
    aggregates over the payload columns:
    https://duckdb.org/docs/stable/sql/query_syntax/with#recursive-ctes-with-using-key
    """

    _using_key = Sequence(
        "USING",
        "KEY",
        Bracketed(
            Delimited(
                OneOf(
                    Ref("FunctionSegment"),
                    Ref("ColumnReferenceSegment"),
                ),
            ),
        ),
    )

    match_grammar = postgres.CTEDefinitionSegment.match_grammar.copy(
        insert=[Sequence(_using_key, optional=True)],
        before=Ref.keyword("AS"),
    )


class SchemaReferenceSegment(ansi.SchemaReferenceSegment):
    """A reference to a schema, with keywords allowed after the catalog."""

    match_grammar: Matchable = postgres.TableReferenceSegment.match_grammar


class DatabaseReferenceSegment(ansi.DatabaseReferenceSegment):
    """A reference to a database, or to one of its schemas in a USE statement."""

    match_grammar: Matchable = postgres.TableReferenceSegment.match_grammar


class TableReferenceSegment(ansi.TableReferenceSegment):
    """A reference to an table, CTE, subquery or alias.

    Overload for DuckDB as only tables can be single quoted identifiers
    when used by the httpfs extension. As in Postgres, keywords are allowed after
    the first part of a qualified name (e.g. ``my_catalog.default.my_table``).
    """

    match_grammar: Matchable = Sequence(
        OneOf(
            Ref("SingleIdentifierGrammar"),
            Ref("SingleQuotedIdentifierSegment"),
        ),
        AnyNumberOf(
            Sequence(
                Ref("ObjectReferenceDelimiterGrammar"),
                OneOf(
                    Ref("SingleIdentifierFullGrammar"),
                    Ref("SingleQuotedIdentifierSegment"),
                ),
                allow_gaps=False,
            ),
        ),
        allow_gaps=False,
    )


class TemporalQuerySegment(ansi.TemporalQuerySegment):
    """An `AT` clause to query an earlier version of a table.

    https://duckdb.org/docs/stable/sql/query_syntax/from#time-travel
    """

    match_grammar: Matchable = Sequence(
        "AT",
        Bracketed(
            OneOf("VERSION", "TIMESTAMP"),
            Ref("RightArrowSegment"),
            Ref("ExpressionSegment"),
        ),
    )


class FromExpressionElementSegment(ansi.FromExpressionElementSegment):
    """A table expression.

    Unlike in other dialects, the time travel clause follows the alias.
    """

    _base_from_expression_element = Sequence(
        Ref("PreTableFunctionKeywordsGrammar", optional=True),
        OptionallyBracketed(Ref("TableExpressionSegment")),
        Ref(
            "AliasExpressionSegment",
            exclude=OneOf(
                Ref("FromClauseTerminatorGrammar"),
                Ref("TemporalQuerySegment"),
                Ref("SamplingExpressionSegment"),
                Ref("JoinLikeClauseGrammar"),
                Ref("JoinClauseSegment"),
            ),
            optional=True,
        ),
        Ref("TemporalQuerySegment", optional=True),
        Ref("SamplingExpressionSegment", optional=True),
    )

    # A prefix alias (`a: tbl`) cannot be combined with a trailing alias.
    _prefix_aliased_from_expression_element = Sequence(
        Ref("PrefixAliasExpressionSegment"),
        Ref("PreTableFunctionKeywordsGrammar", optional=True),
        OptionallyBracketed(Ref("TableExpressionSegment")),
        Ref("TemporalQuerySegment", optional=True),
        Ref("SamplingExpressionSegment", optional=True),
    )

    match_grammar: Matchable = OneOf(
        _prefix_aliased_from_expression_element,
        _base_from_expression_element,
        Bracketed(
            OneOf(
                _prefix_aliased_from_expression_element,
                _base_from_expression_element,
            ),
            AnyNumberOf(Ref("JoinClauseSegment")),
        ),
    )


class PrefixAliasOperatorSegment(ansi.AsAliasOperatorSegment):
    """The colon which follows a prefix alias."""

    match_grammar: Matchable = Ref("ColonSegment")


class PrefixAliasExpressionSegment(BaseSegment):
    """An alias written before the thing it names, e.g. `a: 1`.

    https://duckdb.org/2025/02/25/prefix-aliases-in-sql
    """

    type = "alias_expression"
    match_grammar: Matchable = Sequence(
        Ref("SingleIdentifierGrammar"),
        Ref("PrefixAliasOperatorSegment"),
    )


class AliasExpressionSegment(ansi.AliasExpressionSegment):
    """A reference to an object with an `AS` clause.

    The optional AS keyword allows both implicit and explicit aliasing.
    Inherit from ANSI instead of Postgres.
    """


class OrderByClauseSegment(ansi.OrderByClauseSegment):
    """A `ORDER BY` clause like in `SELECT`."""

    match_grammar: Matchable = Sequence(
        "ORDER",
        "BY",
        Indent,
        Delimited(
            Sequence(
                OneOf(
                    "ALL",
                    Ref("ColumnReferenceSegment"),
                    Ref("NumericLiteralSegment"),
                    Ref("ExpressionSegment"),
                ),
                OneOf("ASC", "DESC", optional=True),
                Sequence("NULLS", OneOf("FIRST", "LAST"), optional=True),
            ),
            allow_trailing=True,
            terminators=[Ref("OrderByClauseTerminators")],
        ),
        Dedent,
    )


class GroupByClauseSegment(ansi.GroupByClauseSegment):
    """A `GROUP BY` clause like in `SELECT`.

    https://duckdb.org/docs/stable/sql/query_syntax/groupby
    https://duckdb.org/docs/stable/sql/query_syntax/grouping_sets
    """

    match_grammar: Matchable = Sequence(
        "GROUP",
        "BY",
        Indent,
        Delimited(
            OneOf(
                "ALL",
                Ref("ColumnReferenceSegment"),
                Ref("NumericLiteralSegment"),
                Ref("CubeRollupClauseSegment"),
                Ref("GroupingSetsClauseSegment"),
                Ref("ExpressionSegment"),
                # Empty grouping set: `GROUP BY ()`
                Bracketed(),
            ),
            allow_trailing=True,
            terminators=[Ref("GroupByClauseTerminatorGrammar")],
        ),
        Dedent,
    )


class QualifyClauseSegment(BaseSegment):
    """A `QUALIFY` clause like in `SELECT`.

    https://duckdb.org/docs/sql/query_syntax/qualify.html
    """

    type = "qualify_clause"
    match_grammar = Sequence(
        "QUALIFY",
        ImplicitIndent,
        OptionallyBracketed(Ref("ExpressionSegment")),
        Dedent,
    )


class ObjectLiteralElementSegment(ansi.ObjectLiteralElementSegment):
    """An object literal element segment."""

    match_grammar: Matchable = Sequence(
        OneOf(
            Ref("SingleIdentifierGrammar"),
            Ref("QuotedLiteralSegment"),
        ),
        Ref("ColonSegment"),
        Ref("BaseExpressionElementGrammar"),
    )


class InstallStatementSegment(BaseSegment):
    """An `INSTALL` or `INSTALL AND LOAD` statement.

    https://duckdb.org/docs/stable/sql/statements/load_and_install
    """

    type = "install_statement"
    match_grammar = Sequence(
        Ref.keyword("FORCE", optional=True),
        "INSTALL",
        Sequence("AND", "LOAD", optional=True),
        OneOf(Ref("SingleIdentifierGrammar"), Ref("QuotedLiteralSegment")),
        Sequence("FROM", Ref("ExtensionRepositoryGrammar"), optional=True),
        Sequence(
            "VERSION",
            OneOf(Ref("SingleIdentifierGrammar"), Ref("QuotedLiteralSegment")),
            optional=True,
        ),
    )


class ParameterizedSegment(BaseSegment):
    """An auto-incremented (`?`) or named (`$name`) statement parameter.

    Positional parameters (`$1`) are inherited from PostgreSQL.
    https://duckdb.org/docs/stable/sql/query_syntax/prepared_statements
    """

    type = "parameterized_expression"
    match_grammar = OneOf(
        Ref("QuestionMarkSegment"),
        Ref("DollarNamedParameterSegment"),
    )


class ExecuteStatementSegment(postgres.ExecuteStatementSegment):
    """An `EXECUTE` statement, which may pass named parameters.

    https://duckdb.org/docs/stable/sql/query_syntax/prepared_statements
    """

    match_grammar = Sequence(
        "EXECUTE",
        Ref("ObjectReferenceSegment"),
        Bracketed(Delimited(Ref("FunctionContentsExpressionGrammar")), optional=True),
    )


class UpdateExtensionsStatementSegment(BaseSegment):
    """An `UPDATE EXTENSIONS` statement.

    https://duckdb.org/docs/stable/sql/statements/update_extensions
    """

    type = "update_extensions_statement"
    match_grammar = Sequence(
        "UPDATE",
        "EXTENSIONS",
        Bracketed(Delimited(Ref("SingleIdentifierGrammar")), optional=True),
    )


class LoadStatementSegment(postgres.LoadStatementSegment):
    """A `LOAD` statement.

    DuckDB names the extension, where Postgres takes a quoted file name.
    https://duckdb.org/docs/stable/sql/statements/load_and_install
    """

    match_grammar = Sequence(
        "LOAD",
        OneOf(Ref("SingleIdentifierGrammar"), Ref("QuotedLiteralSegment")),
        Sequence("FROM", Ref("ExtensionRepositoryGrammar"), optional=True),
    )


class AttachStatementSegment(BaseSegment):
    """An `ATTACH` statement.

    `OR REPLACE` and `IF NOT EXISTS` are each optional and can be combined, in
    that order. Option values can be arbitrary expressions.

    https://duckdb.org/docs/stable/sql/statements/attach.html
    """

    type = "attach_statement"
    match_grammar = Sequence(
        "ATTACH",
        Ref("OrReplaceGrammar", optional=True),
        Ref("IfNotExistsGrammar", optional=True),
        Ref.keyword("DATABASE", optional=True),
        # The path can be any expression that evaluates to a string, e.g.
        # getenv('DATABASE_PATH') or a concatenation.
        Ref("ExpressionSegment"),
        Sequence("AS", Ref("SingleIdentifierGrammar"), optional=True),
        Bracketed(
            Delimited(
                Sequence(
                    Ref("ParameterNameSegment"),
                    # A bare option name (e.g. READ_ONLY) means true.
                    Ref("ExpressionSegment", optional=True),
                ),
            ),
            optional=True,
        ),
    )


class DetachStatementSegment(BaseSegment):
    """A `DETACH` statement.

    https://duckdb.org/docs/stable/sql/statements/attach.html
    """

    type = "detach_statement"
    match_grammar = Sequence(
        "DETACH",
        Ref.keyword("DATABASE", optional=True),
        Ref("IfExistsGrammar", optional=True),
        Ref("SingleIdentifierGrammar"),
    )


class CheckpointStatementSegment(BaseSegment):
    """A `CHECKPOINT` statement.

    https://duckdb.org/docs/stable/sql/statements/checkpoint
    """

    type = "checkpoint_statement"
    match_grammar = Sequence(
        Ref.keyword("FORCE", optional=True),
        "CHECKPOINT",
        Ref("SingleIdentifierGrammar", optional=True),
    )


class PragmaReferenceSegment(ansi.ObjectReferenceSegment):
    """A Pragma object."""

    type = "pragma_reference"


class PragmaStatementSegment(BaseSegment):
    """A `PRAGMA` statement.

    https://duckdb.org/docs/stable/configuration/pragmas
    """

    type = "pragma_statement"
    match_grammar = Sequence(
        "PRAGMA",
        Ref("PragmaReferenceSegment"),
        Bracketed(
            Delimited(
                OneOf(
                    # Named arguments, e.g. `stemmer = 'porter'` for
                    # `create_fts_index`.
                    Sequence(
                        Ref("ParameterNameSegment"),
                        Ref("EqualsSegment"),
                        Ref("ExpressionSegment"),
                    ),
                    Ref("ExpressionSegment"),
                ),
                optional=True,
            ),
            optional=True,
        ),
        Sequence(Ref("EqualsSegment"), Ref("ExpressionSegment"), optional=True),
    )


class DescribeStatementSegment(ansi.DescribeStatementSegment):
    """A `DESCRIBE` statement.

    DuckDB accepts `DESCRIBE`, `DESC` and `SHOW` interchangeably, followed by
    a table, a query, `ALL TABLES` or `TABLES FROM`, or by nothing at all.
    https://duckdb.org/docs/stable/guides/meta/describe
    """

    match_grammar = Sequence(
        OneOf("DESCRIBE", "DESC"),
        Ref("DescribeTargetGrammar", optional=True),
    )


class ShowStatementSegment(postgres.ShowStatementSegment):
    """A `SHOW` statement.

    In DuckDB this is an alias of `DESCRIBE`, so it takes the same targets and
    `SHOW tbl` describes the table `tbl` rather than a setting.
    https://duckdb.org/docs/stable/guides/meta/list_tables
    """

    match_grammar = Sequence(
        "SHOW",
        Ref("DescribeTargetGrammar", optional=True),
    )


class SummarizeStatementSegment(BaseSegment):
    """A `SUMMARIZE` statement.

    Computes aggregates over every column of a table or query.
    https://duckdb.org/docs/stable/guides/meta/summarize
    """

    type = "summarize_statement"
    match_grammar = Sequence(
        "SUMMARIZE",
        OneOf(
            # Before SelectableGrammar, which would also match TABLE tbl.
            Sequence(Ref.keyword("TABLE", optional=True), Ref("TableReferenceSegment")),
            Ref("SelectableGrammar"),
        ),
    )


class StatementSegment(postgres.StatementSegment):
    """An element in the targets of a select statement."""

    match_grammar = postgres.StatementSegment.match_grammar.copy(
        insert=[
            Ref("SimplifiedPivotExpressionSegment"),
            Ref("SimplifiedUnpivotExpressionSegment"),
            Ref("SummarizeStatementSegment"),
            Ref("InstallStatementSegment"),
            Ref("PragmaStatementSegment"),
            Ref("ExportStatementSegment"),
            Ref("ImportStatementSegment"),
            Ref("CreateSecretStatementSegment"),
            Ref("DropSecretStatementSegment"),
            Ref("AttachStatementSegment"),
            Ref("DetachStatementSegment"),
            Ref("UpdateExtensionsStatementSegment"),
        ]
    )


class FromPivotExpressionSegment(BaseSegment):
    """A PIVOT expression."""

    type = "from_pivot_expression"
    match_grammar = Sequence(
        "PIVOT",
        Bracketed(
            Delimited(
                Sequence(
                    Ref("FunctionSegment"),
                    Ref("AliasExpressionSegment", optional=True),
                ),
                allow_trailing=True,
            ),
            "FOR",
            AnyNumberOf(
                Sequence(
                    Ref("SingleIdentifierGrammar"),
                    "IN",
                    Bracketed(Delimited(Ref("LiteralGrammar"), allow_trailing=True)),
                ),
            ),
            Ref("GroupByClauseSegment", optional=True),
            Ref("OrderByClauseSegment", optional=True),
            Ref("LimitClauseSegment", optional=True),
        ),
        reset_terminators=True,
    )


class SimplifiedPivotExpressionSegment(BaseSegment):
    """The DuckDB simplified PIVOT syntax.

    https://duckdb.org/docs/sql/statements/pivot#simplified-pivot-full-syntax-diagram
    """

    type = "simplified_pivot"
    match_grammar = Sequence(
        OneOf("PIVOT", "PIVOT_WIDER"),
        Ref("TableExpressionSegment"),
        Sequence(
            "ON",
            Delimited(
                OneOf(
                    Ref("ColumnReferenceSegment"),
                    Ref("ExpressionSegment"),
                ),
                Sequence(
                    "IN",
                    Bracketed(Delimited(Ref("LiteralGrammar"), allow_trailing=True)),
                    optional=True,
                ),
                allow_trailing=True,
            ),
            optional=True,
        ),
        Sequence(
            "USING",
            Delimited(
                Sequence(
                    Ref("FunctionSegment"),
                    Ref("AliasExpressionSegment", optional=True),
                ),
                allow_trailing=True,
            ),
            optional=True,
        ),
        Ref("GroupByClauseSegment", optional=True),
        Ref("OrderByClauseSegment", optional=True),
        Ref("LimitClauseSegment", optional=True),
    )


class FromUnpivotExpressionSegment(BaseSegment):
    """An UNPIVOT expression."""

    type = "from_unpivot_expression"
    match_grammar = Sequence(
        "UNPIVOT",
        Sequence("INCLUDE", "NULLS", optional=True),
        Bracketed(
            OneOf(
                Ref("SingleIdentifierGrammar"),
                Bracketed(
                    Delimited(Ref("SingleIdentifierGrammar"), allow_trailing=True)
                ),
            ),
            "FOR",
            AnyNumberOf(
                Sequence(
                    Ref("SingleIdentifierGrammar"),
                    "IN",
                    Bracketed(
                        Delimited(
                            Sequence(
                                OptionallyBracketed(
                                    Delimited(
                                        Ref("SingleIdentifierGrammar"),
                                        allow_trailing=True,
                                    )
                                ),
                                Ref("AliasExpressionSegment", optional=True),
                            ),
                            Ref("ColumnsExpressionGrammar"),
                            allow_trailing=True,
                        ),
                    ),
                ),
                min_times=1,
            ),
        ),
    )


class SimplifiedUnpivotExpressionSegment(BaseSegment):
    """The DuckDB simplified UNPIVOT syntax.

    https://duckdb.org/docs/sql/statements/unpivot#simplified-unpivot-full-syntax-diagram
    """

    type = "simplified_unpivot"
    match_grammar = Sequence(
        OneOf("UNPIVOT", "PIVOT_LONGER"),
        Ref("TableExpressionSegment"),
        "ON",
        Delimited(
            Sequence(
                OneOf(
                    Ref("ExpressionSegment"),
                    Bracketed(Delimited(Ref("ExpressionSegment"), allow_trailing=True)),
                ),
                Ref("AliasExpressionSegment", optional=True),
            ),
            allow_trailing=True,
        ),
        Sequence(
            "INTO",
            "NAME",
            Ref("SingleIdentifierGrammar"),
            "VALUE",
            Delimited(
                Ref("SingleIdentifierGrammar"),
                allow_trailing=True,
            ),
            optional=True,
        ),
        Ref("OrderByClauseSegment", optional=True),
        Ref("LimitClauseSegment", optional=True),
    )


class CreateSecretStatementSegment(BaseSegment):
    """A `CREATE SECRET` statement.

    https://duckdb.org/docs/stable/sql/statements/create_secret
    """

    type = "create_secret_statement"
    match_grammar = Sequence(
        "CREATE",
        Ref("OrReplaceGrammar", optional=True),
        OneOf("PERSISTENT", "TEMPORARY", optional=True),
        "SECRET",
        Ref("IfNotExistsGrammar", optional=True),
        Ref("SingleIdentifierGrammar", optional=True),
        Sequence("IN", Ref("SingleIdentifierGrammar"), optional=True),
        Bracketed(
            Delimited(
                Sequence(
                    Ref("ParameterNameSegment"),
                    OneOf(Ref("MapLiteralSegment"), Ref("ExpressionSegment")),
                ),
                allow_trailing=True,
            ),
        ),
    )


class DropSecretStatementSegment(BaseSegment):
    """A `DROP SECRET` statement.

    https://duckdb.org/docs/stable/sql/statements/create_secret
    """

    type = "drop_secret_statement"
    match_grammar = Sequence(
        "DROP",
        OneOf("PERSISTENT", "TEMPORARY", optional=True),
        "SECRET",
        Ref("IfExistsGrammar", optional=True),
        Ref("SingleIdentifierGrammar"),
        Sequence("FROM", Ref("SingleIdentifierGrammar"), optional=True),
    )


class CreateViewStatementSegment(postgres.CreateViewStatementSegment):
    """An `Create VIEW` statement.

    https://duckdb.org/docs/sql/statements/create_view.html
    """

    type = "create_view_statement"

    match_grammar = Sequence(
        "CREATE",
        Ref("OrReplaceGrammar", optional=True),
        Ref("TemporaryGrammar", optional=True),
        "VIEW",
        Ref("IfNotExistsGrammar", optional=True),
        Ref("TableReferenceSegment"),
        Ref("BracketedColumnReferenceListGrammar", optional=True),
        "AS",
        OneOf(
            OptionallyBracketed(Ref("SelectableGrammar")),
            Ref("ValuesClauseSegment"),
        ),
    )


class CreateFunctionStatementSegment(postgres.CreateFunctionStatementSegment):
    """A `CREATE MACRO` or `CREATE FUNCTION` statement.

    https://duckdb.org/docs/sql/statements/create_macro
    """

    match_grammar = Sequence(
        "CREATE",
        Ref("OrReplaceGrammar", optional=True),
        Ref("TemporaryGrammar", optional=True),
        OneOf("MACRO", "FUNCTION"),
        Ref("IfNotExistsGrammar", optional=True),
        Ref("FunctionNameSegment"),
        Ref("FunctionParameterListGrammar"),
        "AS",
        OneOf(
            Sequence("TABLE", Indent, Ref("SelectableGrammar"), Dedent),
            Ref("ExpressionSegment"),
        ),
        Sequence(
            Ref("CommaSegment"),
            Indent,
            Delimited(Ref("MacroOverloadSegment")),
            Dedent,
            optional=True,
        ),
    )


class MacroOverloadSegment(BaseSegment):
    """Another overload of a macro, after the first one.

    e.g. `(a, b) AS a + b`. In a table macro, its query has to be bracketed.

    https://duckdb.org/docs/stable/sql/statements/create_macro
    """

    type = "macro_overload"
    match_grammar = Sequence(
        Bracketed(Delimited(Ref("FunctionParameterGrammar"), optional=True)),
        "AS",
        OneOf(
            Sequence("TABLE", Bracketed(Ref("SelectableGrammar"))),
            Ref("ExpressionSegment"),
        ),
    )


class DropFunctionStatementSegment(postgres.DropFunctionStatementSegment):
    """A `DROP MACRO` or `DROP FUNCTION` statement.

    https://duckdb.org/docs/sql/statements/drop.html
    """

    match_grammar = Sequence(
        "DROP",
        OneOf("MACRO", "FUNCTION"),
        Ref.keyword("TABLE", optional=True),
        Ref("IfExistsGrammar", optional=True),
        Ref("FunctionNameSegment"),
        Ref("DropBehaviorGrammar", optional=True),
    )


class CreateTypeStatementSegment(postgres.CreateTypeStatementSegment):
    """A `CREATE TYPE` statement.

    https://duckdb.org/docs/sql/statements/create_type.html
    """

    match_grammar = Sequence(
        "CREATE",
        Ref("OrReplaceGrammar", optional=True),
        "TYPE",
        Ref("DatatypeSegment"),
        "AS",
        OneOf(
            Ref("DatatypeSegment"),
            Sequence("ENUM", Bracketed(Delimited(Ref("QuotedLiteralSegment")))),
            Ref("StructTypeSegment"),
            Sequence("UNION", Ref("StructTypeSchemaSegment")),
        ),
    )


class CopyStatementSegment(postgres.CopyStatementSegment):
    """A `COPY` statement.

    As specified in https://duckdb.org/docs/stable/sql/statements/copy.html
    """

    type = "copy_statement"

    _file = OneOf(
        Ref("QuotedLiteralSegment"),
        Ref("QuotedIdentifierSegment"),
        Ref("ParameterizedSegment"),
        Ref("DollarNumericLiteralSegment"),
        Bracketed(Ref("ExpressionSegment")),
    )

    _table_definition = Sequence(
        Ref("TableReferenceSegment"),
        Bracketed(Delimited(Ref("ColumnReferenceSegment")), optional=True),
    )

    # https://duckdb.org/docs/stable/sql/statements/copy.html
    _options = Sequence(
        Ref.keyword("WITH", optional=True),
        Bracketed(
            Delimited(
                OneOf(
                    Sequence("FORMAT", Ref("SingleIdentifierGrammar")),
                    Sequence(
                        "HEADER",
                        OneOf(
                            Ref("BooleanLiteralGrammar"),
                            Ref("NumericLiteralSegment"),
                            Ref("QuotedLiteralSegment"),
                            optional=True,
                        ),
                    ),
                    Sequence(
                        OneOf(
                            "DATEFORMAT",
                            "DELIMITER",
                            "DELIM",
                            "SEP",
                            "NULL",
                            "NULLSTR",
                            "QUOTE",
                            "ESCAPE",
                            "NEW_LINE",
                            "PREFIX",
                            "SUFFIX",
                            "TIMESTAMPFORMAT",
                        ),
                        Ref("QuotedLiteralSegment"),
                    ),
                    Sequence(
                        OneOf("FILENAME_PATTERN", "FILE_EXTENSION"),
                        OneOf(
                            Ref("QuotedLiteralSegment"),
                            Ref("SingleIdentifierGrammar"),
                        ),
                    ),
                    Sequence(
                        "FORCE_QUOTE",
                        OneOf(
                            Bracketed(Delimited(Ref("ColumnReferenceSegment"))),
                            Ref("StarSegment"),
                        ),
                    ),
                    Sequence(
                        "OVERWRITE_OR_IGNORE",
                        Ref("BooleanLiteralGrammar", optional=True),
                    ),
                    Sequence("OVERWRITE", Ref("BooleanLiteralGrammar", optional=True)),
                    Sequence("APPEND", Ref("BooleanLiteralGrammar", optional=True)),
                    Sequence(
                        OneOf(
                            "USE_TMP_FILE",
                            "PRESERVE_ORDER",
                            "RETURN_FILES",
                            "RETURN_STATS",
                        ),
                        Ref("BooleanLiteralGrammar", optional=True),
                    ),
                    Sequence(
                        "PER_THREAD_OUTPUT",
                        OneOf(
                            Ref("BooleanLiteralGrammar"),
                            Ref("NumericLiteralSegment"),
                            Ref("QuotedLiteralSegment"),
                            optional=True,
                        ),
                    ),
                    Sequence(
                        "FILE_SIZE_BYTES",
                        OneOf(
                            Ref("NumericLiteralSegment"), Ref("QuotedLiteralSegment")
                        ),
                    ),
                    Sequence(
                        "PARTITION_BY",
                        OneOf(
                            Bracketed(Delimited(Ref("ColumnReferenceSegment"))),
                            Ref("ColumnReferenceSegment"),
                        ),
                    ),
                    Sequence(
                        "WRITE_PARTITION_COLUMNS",
                        Ref("BooleanLiteralGrammar", optional=True),
                    ),
                    Sequence(
                        # DuckDB also accepts CODEC as another name for COMPRESSION.
                        OneOf("COMPRESSION", "CODEC"),
                        OneOf(
                            Ref("QuotedLiteralSegment"),
                            Ref("SingleIdentifierGrammar"),
                        ),
                    ),
                    Sequence("COMPRESSION_LEVEL", Ref("NumericLiteralSegment")),
                    Sequence(
                        "ROW_GROUP_SIZE_BYTES",
                        OneOf(
                            Ref("NumericLiteralSegment"), Ref("QuotedLiteralSegment")
                        ),
                    ),
                    Sequence("ROW_GROUP_SIZE", Ref("NumericLiteralSegment")),
                    Sequence(
                        OneOf("PARQUET_VERSION", "GEOPARQUET_VERSION"),
                        OneOf(
                            Ref("QuotedLiteralSegment"),
                            Ref("SingleIdentifierGrammar"),
                        ),
                    ),
                    Sequence(
                        OneOf(
                            "ROW_GROUPS_PER_FILE",
                            "CHUNK_SIZE",
                            "DATA_PAGE_SIZE_LIMIT",
                            "DICTIONARY_SIZE_LIMIT",
                            "BLOOM_FILTER_FALSE_POSITIVE_RATIO",
                        ),
                        Ref("NumericLiteralSegment"),
                    ),
                    Sequence(
                        OneOf("WRITE_BLOOM_FILTER", "WRITE_TIMESTAMP_AS_INT96"),
                        Ref("BooleanLiteralGrammar"),
                    ),
                    Sequence(
                        "TIMESTAMP_IS_ADJUSTED_TO_UTC",
                        OneOf(
                            Ref("BooleanLiteralGrammar"),
                            Ref("QuotedLiteralSegment"),
                            Ref("SingleIdentifierGrammar"),
                        ),
                    ),
                    Sequence(
                        "FIELD_IDS",
                        OneOf(
                            Ref("ObjectLiteralSegment"),
                            Ref("QuotedLiteralSegment"),
                            Ref("SingleIdentifierGrammar"),
                        ),
                    ),
                    Sequence(
                        OneOf("KV_METADATA", "SHREDDING"),
                        Ref("ObjectLiteralSegment"),
                    ),
                    Sequence("ARRAY", Ref("BooleanLiteralGrammar", optional=True)),
                    # Extensions can add formats with their own options, so any
                    # name is valid. An option without a value means true.
                    Sequence(
                        Ref("ParameterNameSegment"),
                        OneOf(
                            Ref("ExpressionSegment"),
                            Bracketed(Delimited(Ref("ExpressionSegment"))),
                            Ref("StarSegment"),
                            optional=True,
                        ),
                    ),
                )
            )
        ),
        optional=True,
    )

    match_grammar = Sequence(
        "COPY",
        OneOf(
            # COPY TO
            Sequence(
                OneOf(_table_definition, Bracketed(Ref("SelectableGrammar"))),
                "TO",
                _file,
                _options,
            ),
            # COPY FROM
            Sequence(
                _table_definition,
                "FROM",
                _file,
                _options,
            ),
            # COPY FROM DATABASE
            # https://duckdb.org/docs/stable/sql/statements/copy#copy-from-database--to
            Sequence(
                "FROM",
                "DATABASE",
                Ref("DatabaseReferenceSegment"),
                "TO",
                Ref("DatabaseReferenceSegment"),
                Bracketed(OneOf("SCHEMA", "DATA"), optional=True),
            ),
        ),
    )


class ExportStatementSegment(BaseSegment):
    """An `EXPORT DATABASE` statement.

    It takes the same options as `COPY ... TO`, and exports the current database
    unless one is named before `TO`.
    https://duckdb.org/docs/stable/sql/statements/export
    """

    type = "export_statement"
    match_grammar = Sequence(
        "EXPORT",
        "DATABASE",
        Sequence(Ref("DatabaseReferenceSegment"), "TO", optional=True),
        Ref("QuotedLiteralSegment"),
        CopyStatementSegment._options,
    )


class ImportStatementSegment(BaseSegment):
    """An `IMPORT DATABASE` statement.

    https://duckdb.org/docs/stable/sql/statements/export
    """

    type = "import_statement"
    match_grammar = Sequence("IMPORT", "DATABASE", Ref("QuotedLiteralSegment"))


class SetStatementSegment(postgres.SetStatementSegment):
    """A `SET` Statement.

    DuckDB documentation: https://duckdb.org/docs/sql/statements/set
    """

    type = "set_statement"

    match_grammar = Sequence(
        "SET",
        OneOf(
            Sequence(
                "VARIABLE",
                Ref("NakedIdentifierSegment"),  # variable_name
                OneOf("TO", Ref("EqualsSegment")),
                Ref("ExpressionSegment"),
            ),
            Sequence(
                OneOf("SESSION", "LOCAL", "GLOBAL", optional=True),
                Ref("ParameterNameSegment"),
                OneOf("TO", Ref("EqualsSegment")),
                OneOf(
                    "DEFAULT",
                    Delimited(
                        Ref("LiteralGrammar"),
                        Ref("NakedIdentifierSegment"),
                        Ref("QuotedIdentifierSegment"),
                        Ref("OnKeywordAsIdentifierSegment"),
                    ),
                ),
            ),
        ),
    )


class ResetStatementSegment(BaseSegment):
    """DuckDB also supports resetting SQL variables.

    https://duckdb.org/docs/current/sql/statements/set_variable
    """

    type = "reset_statement"
    match_grammar = OneOf(
        Sequence("RESET", "VARIABLE", Ref("SingleIdentifierGrammar")),
        postgres.ResetStatementSegment.match_grammar,
    )


class ArrayLiteralSegment(BaseSegment):
    """An array literal segment.

    An unqualified array literal:
    e.g. [1, 2, 3]

    DuckDB allows for trailing commas:
    e.g. [1, 2, 3,]
    """

    type = "array_literal"
    match_grammar: Matchable = Bracketed(
        Delimited(
            Ref("BaseExpressionElementGrammar"), optional=True, allow_trailing=True
        ),
        bracket_type="square",
    )


class ValuesClauseSegment(postgres.ValuesClauseSegment):
    """A `VALUES` clause within in `WITH` or `SELECT`."""

    match_grammar = Sequence(
        "VALUES",
        Indent,
        Delimited(
            Bracketed(
                Delimited(
                    Ref("ExpressionSegment"),
                    # DEFAULT keyword used in
                    # INSERT INTO statement.
                    "DEFAULT",
                    allow_trailing=True,
                ),
                parse_mode=ParseMode.GREEDY,
            ),
            allow_trailing=True,
        ),
        Dedent,
        Ref("AliasExpressionSegment", optional=True),
        Ref("OrderByClauseSegment", optional=True),
        Ref("LimitClauseSegment", optional=True),
    )
