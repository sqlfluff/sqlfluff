"""The Databricks Dialect.

Functionally, it is quite similar to SparkSQL,
however it's much less strict on keywords.
It also has some extensions.
"""

from sqlfluff.core.dialects import load_raw_dialect
from sqlfluff.core.parser import (
    AnyNumberOf,
    AnySetOf,
    Anything,
    BaseSegment,
    Bracketed,
    CodeSegment,
    CommentSegment,
    Dedent,
    Delimited,
    IdentifierSegment,
    Indent,
    Matchable,
    NewlineSegment,
    OneOf,
    OptionallyBracketed,
    Ref,
    RegexLexer,
    RegexParser,
    Sequence,
    StringLexer,
    StringParser,
    SymbolSegment,
    TypedParser,
    WordSegment,
)
from sqlfluff.dialects import dialect_ansi as ansi
from sqlfluff.dialects import dialect_sparksql as sparksql
from sqlfluff.dialects.dialect_databricks_keywords import (
    RESERVED_KEYWORDS,
    UNRESERVED_KEYWORDS,
)

sparksql_dialect = load_raw_dialect("sparksql")
databricks_dialect = sparksql_dialect.copy_as(
    "databricks",
    formatted_name="Databricks",
    docstring="The dialect for `Databricks <https://databricks.com/>`_.",
)

databricks_dialect.sets("unreserved_keywords").update(UNRESERVED_KEYWORDS)
databricks_dialect.sets("unreserved_keywords").update(
    sparksql_dialect.sets("reserved_keywords")
)
databricks_dialect.sets("unreserved_keywords").difference_update(RESERVED_KEYWORDS)
databricks_dialect.sets("reserved_keywords").clear()
databricks_dialect.sets("reserved_keywords").update(RESERVED_KEYWORDS)

databricks_dialect.sets("date_part_function_name").update(["TIMEDIFF"])


# Databricks documents a finite set of notebook magic commands. Keep the
# pattern shared between notebook-start and later-cell lexers.
BARE_MAGIC_COMMAND_PATTERN = (
    r"(?:%(?:python|scala|r|sh|md|run|fs|pip|conda|tensorboard|"
    r"set_cell_max_output_size_in_mb|skip)\b|%%(?:profile|oprofile)\b|"
    r"%uv[ \t]+pip\b)"
    r"[^\r\n]*"
)


databricks_dialect.insert_lexer_matchers(
    # Named Function Parameters:
    # https://docs.databricks.com/en/sql/language-manual/sql-ref-function-invocation.html#named-parameter-invocation
    [
        StringLexer("right_arrow", "=>", CodeSegment),
    ],
    before="equals",
)


databricks_dialect.insert_lexer_matchers(
    # ?:: is the try_cast shorthand (an error-tolerating cast). It must be matched
    # before the "?" (question) matcher so that "?::" lexes as a single token
    # rather than as "?" followed by "::".
    # https://docs.databricks.com/aws/en/sql/language-manual/functions/questiondoublecolonsign
    [
        StringLexer("try_casting_operator", "?::", CodeSegment),
    ],
    before="question",
)


databricks_dialect.insert_lexer_matchers(
    # Databricks Pipeline Parameters:
    # https://docs.databricks.com/en/delta-live-tables/parameters.html
    # Must come before spark_variable since both start with $
    [
        RegexLexer(
            "pipeline_parameter",
            r"\$\{[A-Za-z_][A-Za-z0-9_]*\}",
            CodeSegment,
        ),
    ],
    before="spark_variable",
)


databricks_dialect.insert_lexer_matchers(
    # Notebook Cell Delimiter:
    # https://learn.microsoft.com/en-us/azure/databricks/notebooks/notebook-export-import#sql-1
    [
        RegexLexer("command", r"(\r?\n){2}-- COMMAND ----------(\r?\n)", CodeSegment),
    ],
    before="newline",
)

databricks_dialect.insert_lexer_matchers(
    # Bare notebook magic in the first cell must consume the notebook header,
    # because the lexer only matches against the remaining string slice.
    [
        RegexLexer(
            "notebook_start_bare_magic_sql",
            r"-- Databricks notebook source(?:\r?\n)%sql\b[^\r\n]*",
            CommentSegment,
            subdivider=RegexLexer("newline", r"\r\n|\n", NewlineSegment),
            trim_post_subdivide=RegexLexer(
                "notebook_start", r"-- Databricks notebook source", CommentSegment
            ),
        ),
        RegexLexer(
            "notebook_start_bare_magic_cell",
            (
                r"(?s)-- Databricks notebook source(?:\r?\n)"
                + BARE_MAGIC_COMMAND_PATTERN
                + r"(?:(?!(?:\r?\n){2}-- COMMAND ----------(?:\r?\n)).)*"
                r"(?=(?:\r?\n){2}-- COMMAND ----------(?:\r?\n)|\Z)"
            ),
            CodeSegment,
            subdivider=RegexLexer("newline", r"\r\n|\n", NewlineSegment),
            trim_post_subdivide=RegexLexer(
                "notebook_start", r"-- Databricks notebook source", CommentSegment
            ),
        ),
    ],
    before="inline_comment",
)


databricks_dialect.insert_lexer_matchers(
    # Databricks Notebook Start:
    # needed to insert "so early" to avoid magic + notebook
    # start to be interpreted as inline comments
    # https://learn.microsoft.com/en-us/azure/databricks/notebooks/notebooks-code#language-magic
    [
        RegexLexer(
            "notebook_start", r"-- Databricks notebook source(\r?\n){1}", CommentSegment
        ),
        RegexLexer(
            "magic_single_line",
            r"(-- MAGIC %)([^\r\n]{2,})( [^%]{1})([^\r\n]*)",
            CodeSegment,
        ),
        RegexLexer(
            "magic_line", r"(-- MAGIC)(?! ?%)(?: [^%\r\n][^\r\n]*)?", CodeSegment
        ),
        RegexLexer("magic_start", r"(-- MAGIC %)([^\r\n]{2,})", CodeSegment),
        RegexLexer(
            "bare_magic_sql",
            r"(\r?\n)+-- COMMAND ----------(\r?\n)+%sql\b[^\r\n]*",
            CommentSegment,
            subdivider=RegexLexer("newline", r"\r\n|\n", NewlineSegment),
            trim_post_subdivide=RegexLexer(
                "command", r"-- COMMAND ----------", CodeSegment
            ),
        ),
        RegexLexer(
            "bare_magic_cell",
            (
                r"(?s)(\r?\n)+-- COMMAND ----------(\r?\n)+"
                + BARE_MAGIC_COMMAND_PATTERN
                + r"(?:(?!(?:\r?\n){2}-- COMMAND ----------(?:\r?\n)).)*"
                r"(?=(?:\r?\n){2}-- COMMAND ----------(?:\r?\n)|\Z)"
            ),
            CodeSegment,
            subdivider=RegexLexer("newline", r"\r\n|\n", NewlineSegment),
            trim_post_subdivide=RegexLexer(
                "command", r"-- COMMAND ----------", CodeSegment
            ),
        ),
        RegexLexer(
            "command",
            r"(\r?\n){2}-- COMMAND ----------(\r?\n)",
            CodeSegment,
            subdivider=RegexLexer("newline", r"\r\n|\n", NewlineSegment),
        ),
    ],
    before="inline_comment",
)


databricks_dialect.add(
    CommandCellSegment=TypedParser("command", CodeSegment, type="command_cell"),
    DoubleQuotedUDFBody=TypedParser(
        "double_quote",
        CodeSegment,
        type="udf_body",
        trim_chars=('"',),
    ),
    SingleQuotedUDFBody=TypedParser(
        "single_quote",
        CodeSegment,
        type="udf_body",
        trim_chars=("'",),
    ),
    DollarQuotedUDFBody=TypedParser(
        "dollar_quote",
        CodeSegment,
        type="udf_body",
        trim_chars=("$",),
    ),
    PipelineParameterSegment=TypedParser(
        "pipeline_parameter",
        CodeSegment,
        type="pipeline_parameter",
    ),
    RightArrowSegment=StringParser("=>", SymbolSegment, type="right_arrow"),
    TryCastOperatorSegment=StringParser(
        "?::", SymbolSegment, type="try_casting_operator"
    ),
    # https://docs.databricks.com/en/sql/language-manual/sql-ref-principal.html
    PrincipalIdentifierSegment=OneOf(
        Ref("NakedIdentifierSegment"),
        Ref("BackQuotedIdentifierSegment"),
    ),
)

# Override SingleIdentifierGrammar to include parameterized segments
databricks_dialect.replace(
    SingleIdentifierGrammar=sparksql_dialect.get_grammar(
        "SingleIdentifierGrammar"
    ).copy(
        insert=[
            Ref("ParameterizedSegment"),
        ]
    ),
    CollateGrammar=Sequence("COLLATE", Ref("CollationReferenceSegment")),
    # Timestamp time travel accepts an arithmetic timestamp expression.
    TimestampAsOfGrammar=Sequence(
        "TIMESTAMP",
        "AS",
        "OF",
        Ref("ExpressionSegment"),
    ),
)

databricks_dialect.add(
    # A default collation may be a bare identifier (CREATE) or a quoted string
    # (ALTER CATALOG / SCHEMA). RETAIN DROPPED takes FOR on the CREATE
    # statements and TO on ALTER, with an optional SET.
    DefaultCollationClauseGrammar=Sequence(
        "DEFAULT",
        "COLLATION",
        OneOf(Ref("SingleIdentifierGrammar"), Ref("QuotedLiteralSegment")),
    ),
    RetainDroppedClauseGrammar=Sequence(
        Ref.keyword("SET", optional=True),
        "RETAIN",
        "DROPPED",
        OneOf("FOR", "TO"),
        Ref("NumericLiteralSegment"),
        OneOf("HOUR", "HOURS", "DAY", "DAYS", "WEEK", "WEEKS"),
    ),
    PredictiveOptimizationGrammar=Sequence(
        OneOf("ENABLE", "DISABLE", "INHERIT"),
        "PREDICTIVE",
        "OPTIMIZATION",
    ),
    SetOwnerGrammar=Sequence(
        Ref.keyword("SET", optional=True),
        "OWNER",
        "TO",
        Ref("PrincipalIdentifierSegment"),
    ),
    SetTagOnGrammar=Sequence("SET", "TAG", "ON"),
    UnsetTagOnGrammar=Sequence("UNSET", "TAG", "ON"),
    SetTagsGrammar=Sequence(
        "SET",
        "TAGS",
        Ref("BracketedPropertyListGrammar"),
    ),
    UnsetTagsGrammar=Sequence(
        "UNSET",
        "TAGS",
        Ref("BracketedPropertyNameListGrammar"),
    ),
    ColumnDefaultGrammar=Sequence(
        "DEFAULT",
        OneOf(
            Ref("LiteralGrammar"),
            Ref("FunctionSegment"),
        ),
    ),
    ConstraintOptionGrammar=AnySetOf(
        Sequence("ENABLE", "NOVALIDATE"),
        Sequence("NOT", "ENFORCED"),
        "DEFERRABLE",
        Sequence("INITIALLY", "DEFERRED"),
        OneOf("NORELY", "RELY"),
    ),
    ForeignKeyOptionGrammar=Sequence(
        Sequence("MATCH", "FULL", optional=True),
        AnySetOf(
            Sequence("ON", "UPDATE", "NO", "ACTION"),
            Sequence("ON", "DELETE", "NO", "ACTION"),
        ),
    ),
    DropConstraintGrammar=Sequence(
        "DROP",
        OneOf(
            Sequence(
                Ref("PrimaryKeyGrammar"),
                Ref("IfExistsGrammar", optional=True),
                OneOf(
                    "RESTRICT",
                    "CASCADE",
                    optional=True,
                ),
            ),
            Sequence(
                Ref("ForeignKeyGrammar"),
                Ref("IfExistsGrammar", optional=True),
                Bracketed(
                    Delimited(
                        Ref("ColumnReferenceSegment"),
                    )
                ),
            ),
            Sequence(
                "CONSTRAINT",
                Ref("IfExistsGrammar", optional=True),
                Ref("ObjectReferenceSegment"),
                OneOf(
                    "RESTRICT",
                    "CASCADE",
                    optional=True,
                ),
            ),
        ),
    ),
    AlterPartitionGrammar=Sequence(
        "PARTITION",
        Bracketed(
            Delimited(
                AnyNumberOf(
                    OneOf(
                        Ref("ColumnReferenceSegment"),
                        Ref("SetClauseSegment"),
                    ),
                    min_times=1,
                ),
            ),
        ),
    ),
    RowFilterClauseGrammar=Sequence(
        "ROW",
        "FILTER",
        Ref("ObjectReferenceSegment"),
        "ON",
        Bracketed(
            Delimited(
                OneOf(
                    Ref("ColumnReferenceSegment"),
                    Ref("LiteralGrammar"),
                ),
                optional=True,
            ),
        ),
    ),
    PropertiesBackTickedIdentifierSegment=RegexParser(
        r"`.+`",
        IdentifierSegment,
        type="properties_naked_identifier",
    ),
    LocationWithCredentialGrammar=Sequence(
        "LOCATION",
        Ref("QuotedLiteralSegment"),
        Sequence(
            "WITH",
            Bracketed(
                "CREDENTIAL",
                Ref("PrincipalIdentifierSegment"),
            ),
            optional=True,
        ),
    ),
    NotebookStart=TypedParser("notebook_start", CommentSegment, type="notebook_start"),
    MagicSingleLineGrammar=TypedParser(
        "magic_single_line", CodeSegment, type="magic_single_line"
    ),
    MagicLineGrammar=TypedParser("magic_line", CodeSegment, type="magic_line"),
    MagicStartGrammar=TypedParser("magic_start", CodeSegment, type="magic_start"),
    BareMagicCellGrammar=TypedParser(
        "bare_magic_cell", CodeSegment, type="bare_magic_cell"
    ),
    NotebookStartBareMagicCellGrammar=TypedParser(
        "notebook_start_bare_magic_cell", CodeSegment, type="bare_magic_cell"
    ),
    VariableNameIdentifierSegment=OneOf(
        Ref("NakedIdentifierSegment"),
        Ref("BackQuotedIdentifierSegment"),
    ),
)

databricks_dialect.replace(
    DelimiterGrammar=OneOf(Ref("SemicolonSegment"), Ref("CommandCellSegment")),
    # `KEYS` follows the source table in `APPLY CHANGES INTO` and
    # `AUTO CDC INTO`, so it must end the FROM clause.
    FromClauseTerminatorGrammar=databricks_dialect.get_grammar(
        "FromClauseTerminatorGrammar"
    ).copy(insert=[Ref.keyword("KEYS")]),
    # A Lakeflow pipeline may mark a streaming table PRIVATE, so that it is
    # visible inside the pipeline but not published to the catalog:
    #   CREATE [ OR REFRESH ] [ PRIVATE ] STREAMING TABLE table_name ...
    # Materialized views already accept it; streaming tables are defined by
    # the shared SparkSQL TableDefinitionSegment, so Databricks widens it here
    # rather than adding Databricks-only syntax to SparkSQL.
    #
    # PRIVATE is bound to STREAMING rather than inserted as a separate
    # optional keyword: STREAMING is itself optional, so an independent
    # PRIVATE would also accept `CREATE PRIVATE TABLE`, which is not valid.
    # https://docs.databricks.com/aws/en/ldp/developer/ldp-sql-ref-create-streaming-table
    TableDefinitionSegment=sparksql_dialect.get_grammar("TableDefinitionSegment").copy(
        insert=[
            OneOf(
                Sequence(Ref.keyword("PRIVATE"), Ref.keyword("STREAMING")),
                Ref.keyword("STREAMING"),
                optional=True,
            )
        ],
        before=Ref.keyword("STREAMING", optional=True),
        remove=[Ref.keyword("STREAMING", optional=True)],
    ),
    # `ANALYZE TABLE ... COMPUTE DELTA STATISTICS`
    # https://docs.databricks.com/aws/en/sql/language-manual/sql-ref-syntax-aux-analyze-table
    AnalyzeTableDeltaGrammar=Ref.keyword("DELTA"),
    # https://docs.databricks.com/en/sql/language-manual/sql-ref-syntax-aux-describe-volume.html
    DescribeObjectGrammar=sparksql_dialect.get_grammar("DescribeObjectGrammar").copy(
        insert=[
            Sequence(
                "CATALOG",
                Ref.keyword("EXTENDED", optional=True),
                Ref("CatalogReferenceSegment"),
            ),
            Sequence("CONNECTION", Ref("ObjectReferenceSegment")),
            Sequence(
                OneOf("STORAGE", "SERVICE", optional=True),
                "CREDENTIAL",
                Ref("ObjectReferenceSegment"),
            ),
            Sequence("EXTERNAL", "LOCATION", Ref("ObjectReferenceSegment")),
            Sequence(
                "POLICY",
                Ref("ObjectReferenceSegment"),
                "ON",
                OneOf(
                    "METASTORE",
                    Sequence(Ref.keyword("CATALOG"), Ref("CatalogReferenceSegment")),
                    Sequence(Ref.keyword("SCHEMA"), Ref("DatabaseReferenceSegment")),
                    Sequence(Ref.keyword("TABLE"), Ref("TableReferenceSegment")),
                ),
            ),
            Sequence(
                "PROCEDURE",
                Ref.keyword("EXTENDED", optional=True),
                Ref("ObjectReferenceSegment"),
            ),
            Sequence("PROVIDER", Ref("ObjectReferenceSegment")),
            Sequence("RECIPIENT", Ref("ObjectReferenceSegment")),
            Sequence("SHARE", Ref("ObjectReferenceSegment")),
            Sequence(
                "VOLUME",
                Ref("VolumeReferenceSegment"),
            ),
        ],
        at=0,
    ),
    # Add ParameterizedSegment to the LiteralGrammar to support named parameters
    LiteralGrammar=sparksql_dialect.get_grammar("LiteralGrammar").copy(
        insert=[
            Ref("ParameterizedSegment"),
        ]
    ),
    FunctionContentsExpressionGrammar=sparksql_dialect.get_grammar(
        "FunctionContentsExpressionGrammar"
    ).copy(insert=[Ref("NamedArgumentSegment")]),
    PropertiesNakedIdentifierSegment=RegexParser(
        r"[A-Z_][A-Z0-9_]*",
        IdentifierSegment,
        type="properties_naked_identifier",
    ),
    # https://docs.databricks.com/en/sql/language-manual/sql-ref-syntax-aux-show-schemas.html
    # Differences between this and the SparkSQL version:
    # - Support for `FROM`|`IN` at the catalog level
    # - `LIKE` keyword is optional
    ShowDatabasesSchemasGrammar=Sequence(
        # SHOW { DATABASES | SCHEMAS }
        OneOf("DATABASES", "SCHEMAS"),
        Sequence(
            OneOf("FROM", "IN"),
            Ref("DatabaseReferenceSegment"),
            optional=True,
        ),
        Sequence(
            Ref.keyword("LIKE", optional=True),
            Ref("QuotedLiteralSegment"),
            optional=True,
        ),
    ),
    # https://docs.databricks.com/en/sql/language-manual/sql-ref-syntax-aux-show-functions.html
    # Differences between this and the SparkSQL version:
    # - Support for `FROM`|`IN` at the schema level
    # - `LIKE` keyword is optional
    ShowFunctionsGrammar=Sequence(
        # SHOW FUNCTIONS
        OneOf("USER", "SYSTEM", "ALL", optional=True),
        "FUNCTIONS",
        Sequence(
            Sequence(
                OneOf("FROM", "IN"),
                Ref("DatabaseReferenceSegment"),
                optional=True,
            ),
            Sequence(
                Ref.keyword("LIKE", optional=True),
                OneOf(
                    # qualified function from a database
                    Sequence(
                        Ref("DatabaseReferenceSegment"),
                        Ref("DotSegment"),
                        Ref("FunctionNameSegment"),
                        allow_gaps=False,
                    ),
                    # non-qualified function
                    Ref("FunctionNameSegment"),
                    # Regex/like string
                    Ref("QuotedLiteralSegment"),
                ),
                optional=True,
            ),
            optional=True,
        ),
    ),
    # https://docs.databricks.com/en/sql/language-manual/sql-ref-syntax-aux-show-tables.html
    # Differences between this and the SparkSQL version:
    # - `LIKE` keyword is optional
    ShowTablesGrammar=Sequence(
        # SHOW TABLES
        "TABLES",
        Sequence(
            OneOf("FROM", "IN"),
            Ref("DatabaseReferenceSegment"),
            optional=True,
        ),
        Sequence(
            Ref.keyword("LIKE", optional=True),
            Ref("QuotedLiteralSegment"),
            optional=True,
        ),
    ),
    # https://docs.databricks.com/en/sql/language-manual/sql-ref-syntax-aux-show-views.html
    # Only difference between this and the SparkSQL version:
    # - `LIKE` keyword is optional
    ShowViewsGrammar=Sequence(
        # SHOW VIEWS
        "VIEWS",
        Sequence(
            OneOf("FROM", "IN"),
            Ref("DatabaseReferenceSegment"),
            optional=True,
        ),
        Sequence(
            Ref.keyword("LIKE", optional=True),
            Ref("QuotedLiteralSegment"),
            optional=True,
        ),
    ),
    # https://docs.databricks.com/en/sql/language-manual/sql-ref-syntax-aux-show-volumes.html
    ShowObjectGrammar=sparksql_dialect.get_grammar("ShowObjectGrammar").copy(
        insert=[
            Sequence(
                "CATALOGS",
                Sequence(
                    Ref.keyword("LIKE", optional=True),
                    Ref("QuotedLiteralSegment"),
                    optional=True,
                ),
            ),
            OneOf("CONNECTIONS", "SERVERS"),
            Sequence(
                OneOf("STORAGE", "SERVICE", optional=True),
                "CREDENTIALS",
            ),
            Sequence("EXTERNAL", "LOCATIONS"),
            Sequence(
                "GROUPS",
                OneOf(
                    Sequence("WITH", "USER", Ref("ObjectReferenceSegment")),
                    Sequence("WITH", "GROUP", Ref("ObjectReferenceSegment")),
                    optional=True,
                ),
                Sequence(
                    Ref.keyword("LIKE", optional=True),
                    Ref("QuotedLiteralSegment"),
                    optional=True,
                ),
            ),
            Sequence(
                "EFFECTIVE",
                "POLICIES",
                "ON",
                OneOf(
                    "METASTORE",
                    Sequence(Ref.keyword("CATALOG"), Ref("CatalogReferenceSegment")),
                    Sequence(Ref.keyword("SCHEMA"), Ref("DatabaseReferenceSegment")),
                    Sequence(Ref.keyword("TABLE"), Ref("TableReferenceSegment")),
                ),
            ),
            Sequence(
                "POLICIES",
                "ON",
                OneOf(
                    "METASTORE",
                    Sequence(Ref.keyword("CATALOG"), Ref("CatalogReferenceSegment")),
                    Sequence(Ref.keyword("SCHEMA"), Ref("DatabaseReferenceSegment")),
                    Sequence(Ref.keyword("TABLE"), Ref("TableReferenceSegment")),
                ),
            ),
            Sequence(
                "PROCEDURES",
                Sequence(
                    OneOf("FROM", "IN"),
                    Ref("DatabaseReferenceSegment"),
                    optional=True,
                ),
            ),
            Sequence(
                "PROVIDERS",
                Sequence(
                    Ref.keyword("LIKE", optional=True),
                    Ref("QuotedLiteralSegment"),
                    optional=True,
                ),
            ),
            Sequence(
                "RECIPIENTS",
                Sequence(
                    Ref.keyword("LIKE", optional=True),
                    Ref("QuotedLiteralSegment"),
                    optional=True,
                ),
            ),
            Sequence(
                "SHARES",
                "IN",
                "PROVIDER",
                Ref("ObjectReferenceSegment"),
                Sequence(
                    Ref.keyword("LIKE", optional=True),
                    Ref("QuotedLiteralSegment"),
                    optional=True,
                ),
            ),
            Sequence(
                "SHARES",
                Sequence(
                    Ref.keyword("LIKE", optional=True),
                    Ref("QuotedLiteralSegment"),
                    optional=True,
                ),
            ),
            Sequence(
                "TABLES",
                "DROPPED",
                Sequence(
                    OneOf("FROM", "IN"),
                    Ref("DatabaseReferenceSegment"),
                    optional=True,
                ),
                Sequence("LIMIT", Ref("NumericLiteralSegment"), optional=True),
            ),
            Sequence(
                "USERS",
                Sequence(
                    Ref.keyword("LIKE", optional=True),
                    Ref("QuotedLiteralSegment"),
                    optional=True,
                ),
            ),
            Sequence("ALL", "IN", "SHARE", Ref("ObjectReferenceSegment")),
            Sequence(
                "COLUMNS",
                OneOf("IN", "FROM"),
                Ref("TableReferenceSegment"),
                Sequence(
                    OneOf("IN", "FROM"),
                    Ref("DatabaseReferenceSegment"),
                    optional=True,
                ),
            ),
            Sequence("GRANTS", "TO", "RECIPIENT", Ref("ObjectReferenceSegment")),
            Sequence(
                "VOLUMES",
                Sequence(
                    OneOf("FROM", "IN"),
                    Ref("DatabaseReferenceSegment"),
                    optional=True,
                ),
                Sequence(
                    Ref.keyword("LIKE", optional=True),
                    Ref("QuotedLiteralSegment"),
                    optional=True,
                ),
            ),
            # SHOW GRANTS [ principal ] ON securable_object
            # GRANT is accepted as an alternative spelling of GRANTS.
            # https://docs.databricks.com/aws/en/sql/language-manual/security-show-grant
            Sequence(
                OneOf("GRANTS", "GRANT"),
                Ref("RoleReferenceSegment", optional=True),
                "ON",
                Ref("AccessObjectSegment"),
            ),
        ],
    ),
    NotNullGrammar=Sequence(
        "NOT",
        "NULL",
    ),
    # `IDENTIFIER` heads the identifier clause, not a function, so it is
    # excluded from function names (which otherwise accept any word).
    FunctionNameIdentifierSegment=OneOf(
        RegexParser(
            r"[A-Z_][A-Z0-9_]*",
            WordSegment,
            type="function_name_identifier",
            anti_template=r"^IDENTIFIER$",
        ),
        Ref("BackQuotedIdentifierSegment"),
        Ref("InterpolatedIdentifierSegment"),
        Ref("PipelineParameterSegment"),
        Ref("SparkVariableSegment"),
    ),
    PreTableFunctionKeywordsGrammar=OneOf("STREAM"),
    ColumnGeneratedGrammar=OneOf(
        Sequence(
            "GENERATED",
            "ALWAYS",
            "AS",
            Bracketed(
                OneOf(
                    Ref("FunctionSegment"),
                    Ref("BareFunctionSegment"),
                    Ref("ExpressionSegment"),
                ),
            ),
        ),
        Sequence(
            "GENERATED",
            OneOf(
                "ALWAYS",
                Sequence("BY", "DEFAULT"),
            ),
            "AS",
            "IDENTITY",
            Bracketed(
                Sequence(
                    Sequence(
                        "START",
                        "WITH",
                        Ref("NumericLiteralSegment"),
                        optional=True,
                    ),
                    Sequence(
                        "INCREMENT",
                        "BY",
                        Ref("NumericLiteralSegment"),
                        optional=True,
                    ),
                ),
                optional=True,
            ),
        ),
    ),
)

databricks_dialect.replace(
    PostFunctionGrammar=sparksql_dialect.get_grammar("PostFunctionGrammar").copy(
        insert=[
            Ref("WithinGroupClauseSegment"),
        ],
    ),
)


class WithinGroupClauseSegment(BaseSegment):
    """An WITHIN GROUP clause for ordered-set aggregate functions.

    https://docs.databricks.com/en/sql/language-manual/functions/percentile_cont.html
    """

    type = "withingroup_clause"
    match_grammar = Sequence(
        "WITHIN",
        "GROUP",
        Bracketed(Ref("OrderByClauseSegment")),
    )


class ShorthandCastSegment(ansi.ShorthandCastSegment):
    """A casting operation using '::' or '?::'.

    '?::' is shorthand for try_cast (an error-tolerating cast).
    https://docs.databricks.com/aws/en/sql/language-manual/functions/questiondoublecolonsign
    """

    match_grammar: Matchable = Sequence(
        OneOf(
            Ref("Expression_D_Grammar"),
            Ref("CaseExpressionSegment"),
        ),
        AnyNumberOf(
            Sequence(
                OneOf(Ref("CastOperatorSegment"), Ref("TryCastOperatorSegment")),
                Ref("DatatypeSegment"),
                Ref("TimeZoneGrammar", optional=True),
                allow_gaps=True,
            ),
            min_times=1,
        ),
    )


class IdentifierClauseSegment(BaseSegment):
    """An `IDENTIFIER` clause segment.

    https://docs.databricks.com/en/sql/language-manual/sql-ref-names-identifier-clause.html
    """

    type = "identifier_clause_segment"
    match_grammar = Sequence(
        "IDENTIFIER",
        Bracketed(Ref("ExpressionSegment")),
    )


class ObjectReferenceSegment(ansi.ObjectReferenceSegment):
    """A reference to an object."""

    # Allow whitespace around the dots, e.g. `cat . sch . tbl`
    match_grammar: Matchable = Delimited(
        OneOf(Ref("SingleIdentifierGrammar"), Ref("IdentifierClauseSegment")),
        delimiter=Ref("ObjectReferenceDelimiterGrammar"),
        terminators=[Ref("ObjectReferenceTerminatorGrammar")],
        allow_gaps=True,
    )


class ColumnReferenceSegment(ObjectReferenceSegment):
    """A reference to a column, field or alias.

    Inherits the Databricks object reference so `IDENTIFIER( ... )` can appear
    as a column (`SELECT IDENTIFIER('col')`); the ANSI column reference
    captures the ANSI grammar, which does not carry the identifier clause.
    """

    type = "column_reference"


class DatabaseReferenceSegment(ObjectReferenceSegment):
    """A reference to a database."""

    type = "database_reference"


class TableReferenceSegment(ObjectReferenceSegment):
    """A reference to an table, CTE, subquery or alias."""

    type = "table_reference"


class SchemaReferenceSegment(ObjectReferenceSegment):
    """A reference to a schema."""

    type = "schema_reference"


class TableExpressionSegment(sparksql.TableExpressionSegment):
    """The main table expression e.g. within a FROM clause.

    Enhance to allow for additional clauses allowed in Spark and Delta Lake.
    """

    match_grammar = sparksql.TableExpressionSegment.match_grammar.copy(
        insert=[
            Ref("IdentifierClauseSegment"),
        ],
        before=Ref("ValuesClauseSegment"),
    )


class FromExpressionElementSegment(sparksql.FromExpressionElementSegment):
    """A table in a FROM clause, with Databricks `STREAM` and `LATERAL` support.

    `STREAM` marks a streaming read (`FROM STREAM read_files(…)`,
    `FROM STREAM source`), but it may only be a prefix keyword when a table
    expression follows it. Making it a plain optional prefix, as the shared
    grammar allows, makes a table named `stream` unparsable.

    `LATERAL` lets a table function or subquery refer to the tables before it
    (`CROSS JOIN LATERAL EXPLODE(s.x)`).
    https://docs.databricks.com/aws/en/sql/language-manual/sql-ref-syntax-qry-select-table-reference
    """

    match_grammar = sparksql.FromExpressionElementSegment.match_grammar.copy(
        insert=[
            OneOf(
                Sequence(
                    OneOf("STREAM", "LATERAL"),
                    OptionallyBracketed(Ref("TableExpressionSegment")),
                ),
                OptionallyBracketed(Ref("TableExpressionSegment")),
            )
        ],
        at=0,
        remove=[
            Ref("PreTableFunctionKeywordsGrammar", optional=True),
            Ref("LateralTableExpressionGrammar"),
        ],
    )


class CatalogReferenceSegment(ansi.ObjectReferenceSegment):
    """A reference to a catalog.

    https://docs.databricks.com/data-governance/unity-catalog/create-catalogs.html
    """

    type = "catalog_reference"

    # Allow catalog names to be identifiers or parameters
    match_grammar: Matchable = OneOf(
        Delimited(
            OneOf(Ref("SingleIdentifierGrammar"), Ref("IdentifierClauseSegment")),
            delimiter=Ref("ObjectReferenceDelimiterGrammar"),
            terminators=[Ref("ObjectReferenceTerminatorGrammar")],
            allow_gaps=True,
        ),
        Ref("ParameterizedSegment"),
    )


class VolumeReferenceSegment(ansi.ObjectReferenceSegment):
    """Volume reference."""

    type = "volume_reference"


class AccessSchemaObjectSegment(ansi.AccessSchemaObjectSegment):
    """A securable object that lives inside a schema.

    Unity Catalog lists VOLUME among the securable objects a privilege can be
    granted on, and `CREATE VOLUME` among the privileges grantable on a schema.

    https://docs.databricks.com/aws/en/data-governance/unity-catalog/access-control/privileges-reference
    """

    match_grammar = ansi.AccessSchemaObjectSegment.match_grammar.copy(
        insert=[
            Ref.keyword("VOLUME"),
        ],
    )


class AccessObjectSegment(ansi.AccessObjectSegment):
    """A securable object, including the Unity Catalog securables.

    Adds the metastore, a share, a connection, a clean room, an external
    location or metadata, a procedure and a `[STORAGE | SERVICE] CREDENTIAL`.

    METASTORE is inserted first so it is matched as a keyword rather than as
    an object reference of the same length.

    https://docs.databricks.com/aws/en/data-governance/unity-catalog/access-control/privileges-reference
    """

    match_grammar = ansi.AccessObjectSegment.match_grammar.copy(
        insert=[
            Ref.keyword("METASTORE"),
            # `Ref.keyword` rather than a bare string: elements added by
            # `copy()` are past the point where the dialect expands strings
            # into keyword references.
            # `ON CATALOG` with no name is the current catalog.
            Ref.keyword("CATALOG"),
            Sequence(
                Ref.keyword("CLEAN"),
                Ref.keyword("ROOM"),
                Ref("ObjectReferenceSegment"),
            ),
            Sequence(
                Ref.keyword("CONNECTION"),
                Ref("ObjectReferenceSegment"),
            ),
            Sequence(
                Ref.keyword("EXTERNAL"),
                Ref.keyword("LOCATION"),
                Ref("ObjectReferenceSegment"),
            ),
            Sequence(
                Ref.keyword("EXTERNAL"),
                Ref.keyword("METADATA"),
                Ref("ObjectReferenceSegment"),
            ),
            Sequence(
                Ref.keyword("PROCEDURE"),
                Ref("ObjectReferenceSegment"),
            ),
            Sequence(
                Ref.keyword("SHARE"),
                Ref("ObjectReferenceSegment"),
            ),
            Sequence(
                Ref.keyword("STORAGE"),
                Ref.keyword("CREDENTIAL"),
                Ref("ObjectReferenceSegment"),
            ),
            Sequence(
                Ref.keyword("SERVICE"),
                Ref.keyword("CREDENTIAL"),
                Ref("ObjectReferenceSegment"),
            ),
            Sequence(
                Ref.keyword("CREDENTIAL"),
                Ref("ObjectReferenceSegment"),
            ),
            Sequence(
                Ref.keyword("ANY"),
                Ref.keyword("FILE"),
            ),
        ],
        at=0,
    )


class AccessPermissionSegment(ansi.AccessPermissionSegment):
    """A Unity Catalog privilege.

    READ VOLUME and WRITE VOLUME are the two privileges governing volume
    contents. Neither is a bare READ or WRITE, so they are matched as
    sequences rather than as the single keywords ANSI already carries.

    https://docs.databricks.com/aws/en/data-governance/unity-catalog/access-control/privileges-reference
    """

    match_grammar = ansi.AccessPermissionSegment.match_grammar.copy(
        insert=[
            Sequence(
                OneOf("READ", "WRITE"),
                "VOLUME",
            ),
            Sequence("READ", "FILES"),
        ],
    )


class AlterCatalogStatementSegment(BaseSegment):
    """An `ALTER CATALOG` statement.

    https://docs.databricks.com/sql/language-manual/sql-ref-syntax-ddl-alter-catalog.html
    """

    type = "alter_catalog_statement"
    match_grammar = Sequence(
        "ALTER",
        "CATALOG",
        Ref("CatalogReferenceSegment"),
        OneOf(
            Ref("SetOwnerGrammar"),
            Ref("SetTagsGrammar"),
            Ref("UnsetTagsGrammar"),
            Ref("PredictiveOptimizationGrammar"),
            Ref("DefaultCollationClauseGrammar"),
            Ref("RetainDroppedClauseGrammar"),
            Sequence("SET", "MANAGED", "LOCATION", Ref("QuotedLiteralSegment")),
            Sequence(
                "OPTIONS",
                Bracketed(
                    Delimited(
                        Sequence(
                            OneOf(
                                Ref("ObjectReferenceSegment"),
                                Ref("QuotedLiteralSegment"),
                            ),
                            OneOf(
                                Ref("LiteralGrammar"),
                                Ref("FunctionSegment"),
                            ),
                        )
                    )
                ),
            ),
        ),
    )


class CreateCatalogStatementSegment(BaseSegment):
    """A `CREATE CATALOG` statement.

    https://docs.databricks.com/sql/language-manual/sql-ref-syntax-ddl-create-catalog.html
    """

    type = "create_catalog_statement"
    match_grammar = Sequence(
        "CREATE",
        "CATALOG",
        Ref("IfNotExistsGrammar", optional=True),
        Ref("CatalogReferenceSegment"),
        # The reference gives these as a bracketed alternation followed by
        # `[...]`, so they may appear in either order.
        AnySetOf(
            Sequence(
                "MANAGED",
                "LOCATION",
                Ref("QuotedLiteralSegment"),
            ),
            Ref("CommentGrammar"),
        ),
    )


class DropCatalogStatementSegment(BaseSegment):
    """A `DROP CATALOG` statement.

    https://docs.databricks.com/sql/language-manual/sql-ref-syntax-ddl-drop-catalog.html
    """

    type = "drop_catalog_statement"
    match_grammar = Sequence(
        "DROP",
        "CATALOG",
        Ref("IfExistsGrammar", optional=True),
        Ref("CatalogReferenceSegment"),
        Ref("DropBehaviorGrammar", optional=True),
    )


class UseCatalogStatementSegment(BaseSegment):
    """A `USE CATALOG` statement.

    https://docs.databricks.com/sql/language-manual/sql-ref-syntax-ddl-use-catalog.html
    """

    type = "use_catalog_statement"
    match_grammar = Sequence(
        OneOf("USE", "SET"),
        "CATALOG",
        OneOf(
            Ref("CatalogReferenceSegment"),
            Ref("QuotedLiteralSegment"),
            Ref("IdentifierClauseSegment"),
            optional=True,
        ),
    )


class UseDatabaseStatementSegment(sparksql.UseDatabaseStatementSegment):
    """A `USE DATABASE` statement.

    https://docs.databricks.com/sql/language-manual/sql-ref-syntax-ddl-usedb.html
    """

    type = "use_database_statement"
    match_grammar = Sequence(
        "USE",
        OneOf("DATABASE", "SCHEMA", optional=True),
        Ref("DatabaseReferenceSegment"),
    )


class AlterDatabaseStatementSegment(sparksql.AlterDatabaseStatementSegment):
    """An `ALTER DATABASE/SCHEMA` statement.

    https://docs.databricks.com/en/sql/language-manual/sql-ref-syntax-ddl-alter-schema.html
    """

    match_grammar = Sequence(
        "ALTER",
        OneOf("DATABASE", "SCHEMA"),
        Ref("DatabaseReferenceSegment"),
        OneOf(
            Sequence(
                "SET",
                Ref("DatabasePropertiesGrammar"),
            ),
            Ref("SetOwnerGrammar"),
            Ref("SetTagsGrammar"),
            Ref("UnsetTagsGrammar"),
            Ref("PredictiveOptimizationGrammar"),
            Ref("DefaultCollationClauseGrammar"),
            Ref("RetainDroppedClauseGrammar"),
            Sequence("SET", "MANAGED", "LOCATION", Ref("QuotedLiteralSegment")),
        ),
    )


class AlterVolumeStatementSegment(BaseSegment):
    """Alter Volume Statement.

    https://docs.databricks.com/en/sql/language-manual/sql-ref-syntax-ddl-alter-volume.html
    """

    type = "alter_volume_statement"

    match_grammar = Sequence(
        "ALTER",
        "VOLUME",
        Ref("VolumeReferenceSegment"),
        OneOf(
            Sequence(
                "RENAME",
                "TO",
                Ref("VolumeReferenceSegment"),
            ),
            Ref("SetOwnerGrammar"),
            Ref("SetTagsGrammar"),
            Ref("UnsetTagsGrammar"),
        ),
    )


class CreateVolumeStatementSegment(BaseSegment):
    """Create Volume Statement.

    https://docs.databricks.com/en/sql/language-manual/sql-ref-syntax-ddl-create-volume.html
    """

    type = "create_volume_statement"

    match_grammar = OneOf(
        # You can create a non-external volume without a location
        Sequence(
            "CREATE",
            "VOLUME",
            Ref("IfNotExistsGrammar", optional=True),
            Ref("VolumeReferenceSegment"),
            Ref("CommentGrammar", optional=True),
        ),
        # Or you can create an external volume that must have a location
        Sequence(
            "CREATE",
            "EXTERNAL",
            "VOLUME",
            Ref("IfNotExistsGrammar", optional=True),
            Ref("VolumeReferenceSegment"),
            Ref("LocationGrammar"),
            Ref("CommentGrammar", optional=True),
        ),
    )


class CreateShareStatementSegment(BaseSegment):
    """A `CREATE SHARE` statement.

    https://docs.databricks.com/aws/en/sql/language-manual/sql-ref-syntax-ddl-create-share
    """

    type = "create_share_statement"

    match_grammar = Sequence(
        "CREATE",
        "SHARE",
        Ref("IfNotExistsGrammar", optional=True),
        Ref("ObjectReferenceSegment"),
        Ref("CommentGrammar", optional=True),
    )


class CreateRecipientStatementSegment(BaseSegment):
    """A `CREATE RECIPIENT` statement.

    https://docs.databricks.com/aws/en/sql/language-manual/sql-ref-syntax-ddl-create-recipient
    """

    type = "create_recipient_statement"

    match_grammar = Sequence(
        "CREATE",
        "RECIPIENT",
        Ref("IfNotExistsGrammar", optional=True),
        Ref("ObjectReferenceSegment"),
        Sequence("USING", "ID", Ref("QuotedLiteralSegment"), optional=True),
        Ref("CommentGrammar", optional=True),
        Sequence(
            "PROPERTIES",
            Ref("BracketedPropertyListGrammar"),
            optional=True,
        ),
    )


class DropShareStatementSegment(BaseSegment):
    """Drop Share Statement.

    https://docs.databricks.com/aws/en/sql/language-manual/sql-ref-syntax-ddl-drop-share
    """

    type = "drop_share_statement"

    match_grammar = Sequence(
        "DROP",
        "SHARE",
        Ref("IfExistsGrammar", optional=True),
        Ref("ObjectReferenceSegment"),
    )


class DropConnectionStatementSegment(BaseSegment):
    """Drop Connection Statement.

    https://docs.databricks.com/aws/en/sql/language-manual/sql-ref-syntax-ddl-drop-connection
    """

    type = "drop_connection_statement"
    match_grammar = Sequence(
        "DROP",
        "CONNECTION",
        Ref("IfExistsGrammar", optional=True),
        Ref("ObjectReferenceSegment"),
    )


class DropRecipientStatementSegment(BaseSegment):
    """Drop Recipient Statement.

    https://docs.databricks.com/aws/en/sql/language-manual/sql-ref-syntax-ddl-drop-recipient
    """

    type = "drop_recipient_statement"
    match_grammar = Sequence(
        "DROP",
        "RECIPIENT",
        Ref("IfExistsGrammar", optional=True),
        Ref("ObjectReferenceSegment"),
    )


class DropVolumeStatementSegment(BaseSegment):
    """Drop Volume Statement.

    https://docs.databricks.com/en/sql/language-manual/sql-ref-syntax-ddl-drop-volume.html
    """

    type = "drop_volume_statement"

    match_grammar = Sequence(
        "DROP",
        "VOLUME",
        Ref("IfExistsGrammar", optional=True),
        Ref("VolumeReferenceSegment"),
    )


class DropViewStatementSegment(ansi.DropViewStatementSegment):
    """A `DROP VIEW` statement.

    Databricks documents an optional MATERIALIZED keyword:

    https://docs.databricks.com/aws/en/sql/language-manual/sql-ref-syntax-ddl-drop-view
    """

    match_grammar = ansi.DropViewStatementSegment.match_grammar.copy(
        insert=[Ref.keyword("MATERIALIZED", optional=True)],
        before=Ref.keyword("VIEW"),
    )


class CreateDatabaseStatementSegment(sparksql.CreateDatabaseStatementSegment):
    """A `CREATE DATABASE` statement.

    https://docs.databricks.com/en/sql/language-manual/sql-ref-syntax-ddl-create-schema.html
    """

    match_grammar = sparksql.CreateDatabaseStatementSegment.match_grammar.copy(
        insert=[
            Sequence(
                Ref.keyword("MANAGED", optional=True),
                "LOCATION",
                Ref("QuotedLiteralSegment"),
                optional=True,
            ),
        ],
        at=5,
        remove=[
            Ref("LocationGrammar", optional=True),
        ],
    )


class CreateTableStatementSegment(sparksql.CreateTableStatementSegment):
    """A `CREATE TABLE` statement, including an inline pipeline flow.

    A streaming or pipeline table may declare one flow inline instead of an
    AS query:

    https://docs.databricks.com/aws/en/ldp/developer/ldp-sql-ref-create-streaming-table
    """

    match_grammar = Sequence(
        OneOf(
            # A flow declared inline instead of an AS query, on a streaming
            # table or a pipeline table:
            # https://docs.databricks.com/aws/en/ldp/developer/ldp-sql-ref-create-table-flow
            Sequence(
                "CREATE",
                Ref("OrRefreshGrammar", optional=True),
                OneOf(
                    Sequence(Ref.keyword("PRIVATE"), Ref.keyword("STREAMING")),
                    Ref.keyword("STREAMING"),
                    optional=True,
                ),
                Ref("TableDefinitionSegment"),
                Ref("FlowClauseSegment"),
            ),
            sparksql.CreateTableStatementSegment.match_grammar,
        )
    )


class CreateViewStatementSegment(BaseSegment):
    """A `CREATE VIEW` statement.

    https://docs.databricks.com/aws/en/sql/language-manual/sql-ref-syntax-ddl-create-view

    Does not inherit from SparkSQL to properly support Databricks-specific syntax
    and to be distinct from `CREATE MATERIALIZED VIEW`.
    """

    type = "create_view_statement"

    _schema_binding = OneOf(
        "METRICS",
        Sequence(
            "SCHEMA",
            OneOf(
                "BINDING",
                "COMPENSATION",
                Sequence(
                    Ref.keyword("TYPE", optional=True),
                    "EVOLUTION",
                ),
            ),
        ),
    )

    # with_clause: WITH { schema_binding | METRICS | ( ... ) }. The
    # parenthesised list is the same production in brackets.
    _with_clause = Sequence(
        "WITH",
        OneOf(
            _schema_binding,
            Bracketed(Delimited(_schema_binding)),
        ),
    )

    _view_clauses = AnyNumberOf(
        Ref("CommentClauseSegment"),
        Sequence(
            "DEFAULT",
            "COLLATION",
            Ref("ObjectReferenceSegment"),  # collation_name
        ),
        Ref("TablePropertiesGrammar"),
        Sequence("LANGUAGE", "YAML"),
        _with_clause,
    )

    _column_list = Bracketed(
        Delimited(
            Sequence(
                Ref("ColumnReferenceSegment"),
                Ref("CommentClauseSegment", optional=True),
            ),
            # Pipeline expectations, e.g.
            # CONSTRAINT valid_a EXPECT (a IS NOT NULL)
            Ref("ConstraintStatementSegment", optional=True),
        ),
    )

    match_grammar = OneOf(
        # The query-backed or metric view.
        Sequence(
            "CREATE",
            Ref("OrReplaceGrammar", optional=True),
            Ref("TemporaryGrammar", optional=True),
            # A pipeline view declared against the legacy LIVE schema.
            # STREAMING is bound to LIVE rather than being independently
            # optional, because there is no `CREATE STREAMING VIEW`.
            Sequence(
                Ref.keyword("STREAMING", optional=True),
                "LIVE",
                optional=True,
            ),
            "VIEW",
            Ref("IfNotExistsGrammar", optional=True),
            Ref("TableReferenceSegment"),
            Sequence(_column_list, optional=True),
            _view_clauses,
            "AS",
            OneOf(
                OptionallyBracketed(Ref("SelectableGrammar")),
                # YAML metric view definition: $$ yaml_string $$
                Ref("DollarQuotedUDFBody"),
            ),
        ),
        # The temporary view backed by a data source. Unlike the query-backed
        # production, TEMPORARY is not bracketed here and there is no AS, so
        # `CREATE VIEW v USING csv` stays rejected.
        Sequence(
            "CREATE",
            Ref("OrReplaceGrammar", optional=True),
            Ref("TemporaryGrammar"),
            "VIEW",
            Ref("IfNotExistsGrammar", optional=True),
            Ref("TableReferenceSegment"),
            Sequence(_column_list, optional=True),
            "USING",
            Ref("DataSourceFormatSegment"),
            Ref("OptionsGrammar", optional=True),
        ),
    )


class MaterializedViewExpectationConstraintSegment(BaseSegment):
    """A data quality expectation for a materialized view."""

    type = "constraint_statement"

    match_grammar = Sequence(
        "CONSTRAINT",
        Ref("ObjectReferenceSegment"),
        "EXPECT",
        Bracketed(Ref("ExpressionSegment")),
        Sequence(
            "ON",
            "VIOLATION",
            OneOf(
                Sequence("FAIL", "UPDATE"),
                Sequence("DROP", "ROW"),
            ),
            optional=True,
        ),
    )


class CreateMaterializedViewStatementSegment(BaseSegment):
    """A `CREATE MATERIALIZED VIEW` Statement.

    Covers both standard Databricks SQL and Lakeflow/DLT syntax:
    https://docs.databricks.com/aws/en/sql/language-manual/sql-ref-syntax-ddl-create-materialized-view
    https://docs.databricks.com/aws/en/ldp/developer/ldp-sql-ref-create-materialized-view
    """

    type = "create_materialized_view_statement"

    _schedule = OneOf(
        Sequence(
            "SCHEDULE",
            Ref.keyword("REFRESH", optional=True),
            OneOf(
                Sequence(
                    "EVERY",
                    Ref("NumericLiteralSegment"),
                    OneOf("HOUR", "HOURS", "DAY", "DAYS", "WEEK", "WEEKS"),
                ),
                Sequence(
                    "CRON",
                    Ref("QuotedLiteralSegment"),
                    Sequence(
                        "AT",
                        "TIME",
                        "ZONE",
                        Ref("QuotedLiteralSegment"),
                        optional=True,
                    ),
                ),
            ),
        ),
        Sequence(
            "TRIGGER",
            "ON",
            "UPDATE",
            Sequence(
                "AT",
                "MOST",
                "EVERY",
                Ref("IntervalExpressionSegment"),
                optional=True,
            ),
        ),
        optional=True,
    )

    _view_clauses = AnyNumberOf(
        Ref("PartitionSpecGrammar"),
        Ref("TableClusterByClauseSegment"),
        Ref("CommentClauseSegment"),
        Sequence(
            "DEFAULT",
            "COLLATION",
            Ref("ObjectReferenceSegment"),
        ),
        Ref("TablePropertiesGrammar"),
        _schedule,
        Sequence(
            "WITH",
            Ref("RowFilterClauseGrammar"),
        ),
    )

    match_grammar = Sequence(
        "CREATE",
        # OR REPLACE for standard SQL, OR REFRESH for DLT
        OneOf(Ref("OrReplaceGrammar"), Ref("OrRefreshGrammar"), optional=True),
        Ref.keyword("PRIVATE", optional=True),  # DLT-specific
        "MATERIALIZED",
        "VIEW",
        Ref("IfNotExistsGrammar", optional=True),
        Ref("TableReferenceSegment"),
        Bracketed(
            # The two branches differ only in what may come first, and their
            # trailing expectation and table-constraint loops must stay in
            # step. They are written out rather than shared: referencing one
            # grammar instance from both branches, or building one per branch
            # from a factory, both stop the column list parsing at all.
            OneOf(
                Sequence(
                    Ref("ColumnFieldDefinitionSegment"),
                    AnyNumberOf(
                        Sequence(
                            Ref("CommaSegment"),
                            Ref("ColumnFieldDefinitionSegment"),
                        ),
                    ),
                    AnyNumberOf(
                        Sequence(
                            Ref("CommaSegment"),
                            Ref("MaterializedViewExpectationConstraintSegment"),
                        ),
                    ),
                    AnyNumberOf(
                        Sequence(
                            Ref("CommaSegment"),
                            Ref("TableConstraintSegment"),
                        ),
                    ),
                ),
                # A DLT materialized view may declare no columns at all,
                # letting their types come from the query, and list only
                # expectations. The documented syntax writes the column group
                # as required, but Databricks' own published pipelines use
                # this form, so the column group is optional here. The order
                # of the three groups is otherwise unchanged.
                Sequence(
                    Ref("MaterializedViewExpectationConstraintSegment"),
                    AnyNumberOf(
                        Sequence(
                            Ref("CommaSegment"),
                            Ref("MaterializedViewExpectationConstraintSegment"),
                        ),
                    ),
                    AnyNumberOf(
                        Sequence(
                            Ref("CommaSegment"),
                            Ref("TableConstraintSegment"),
                        ),
                    ),
                ),
            ),
            optional=True,
        ),
        _view_clauses,
        "AS",
        OptionallyBracketed(Ref("SelectableGrammar")),
    )


class MaskStatementSegment(BaseSegment):
    """A `MASK` statement.

    https://docs.databricks.com/en/sql/language-manual/sql-ref-syntax-ddl-column-mask.html
    """

    type = "mask_statement"
    match_grammar = Sequence(
        "MASK",
        Ref("FunctionNameSegment"),
        Sequence(
            "USING",
            "COLUMNS",
            Bracketed(
                AnyNumberOf(
                    OneOf(
                        Ref("ColumnReferenceSegment"),
                        Ref("ExpressionSegment"),
                    ),
                ),
            ),
            optional=True,
        ),
    )


class PrimitiveTypeSegment(sparksql.PrimitiveTypeSegment):
    """Databricks primitive data types, adding the geospatial types.

    https://docs.databricks.com/aws/en/sql/language-manual/data-types/geography-type
    https://docs.databricks.com/aws/en/sql/language-manual/data-types/geometry-type
    """

    match_grammar = sparksql.PrimitiveTypeSegment.match_grammar.copy(
        insert=[
            # GEOGRAPHY and GEOMETRY take an SRID or `ANY`.
            Sequence(
                OneOf("GEOGRAPHY", "GEOMETRY"),
                Bracketed(OneOf(Ref("NumericLiteralSegment"), "ANY")),
            ),
        ]
    )


class ColumnFieldDefinitionSegment(ansi.ColumnDefinitionSegment):
    """A column field definition, e.g. for CREATE TABLE or ALTER TABLE.

    This supports the iceberg syntax and allows for iceberg syntax such
    as ADD COLUMN a.b.
    """

    match_grammar: Matchable = Sequence(
        Ref("ColumnReferenceSegment"),  # Column name
        Ref("DatatypeSegment"),  # Column type
        Bracketed(Anything(), optional=True),  # For types like VARCHAR(100)
        AnyNumberOf(
            Ref("ColumnPropertiesSegment"),
            Ref("ColumnConstraintSegment"),
            Ref("ColumnDefaultGrammar"),  # For default values
        ),
    )


class PropertyNameSegment(sparksql.PropertyNameSegment):
    """A property name segment. Databricks allows for back quoted segments."""

    match_grammar = Sequence(
        OneOf(
            Delimited(
                OneOf(
                    Ref("PropertiesNakedIdentifierSegment"),
                    Ref("PropertiesBackTickedIdentifierSegment"),
                ),
                delimiter=Ref("DotSegment"),
                allow_gaps=False,
            ),
            Ref("SingleIdentifierGrammar"),
        ),
    )


class TableConstraintSegment(ansi.TableConstraintSegment):
    """A table constraint, e.g. for CREATE TABLE or ALTER TABLE.

    https://docs.databricks.com/en/sql/language-manual/sql-ref-syntax-ddl-create-table-constraint.html
    """

    match_grammar = Sequence(
        "CONSTRAINT",
        OneOf(
            Sequence(
                Ref("ObjectReferenceSegment", optional=True),
                Ref("PrimaryKeyGrammar"),
                Bracketed(
                    Delimited(
                        Ref("ColumnReferenceSegment"),
                        Ref.keyword("TIMESERIES", optional=True),
                    ),
                ),
                Ref("ConstraintOptionGrammar", optional=True),
            ),
            Sequence(
                Ref("ObjectReferenceSegment", optional=True),
                Indent,
                Ref("ForeignKeyGrammar"),
                Bracketed(
                    Delimited(
                        Ref("ColumnReferenceSegment"),
                    ),
                ),
                "REFERENCES",
                Ref("TableReferenceSegment"),
                Ref("BracketedColumnReferenceListGrammar", optional=True),
                OneOf(
                    Ref("ForeignKeyOptionGrammar"),
                    Ref("ConstraintOptionGrammar"),
                    optional=True,
                ),
                Dedent,
            ),
            Sequence(
                Ref("ObjectReferenceSegment"),
                "CHECK",
                Bracketed(Ref("ExpressionSegment")),
                Ref.keyword("ENFORCED", optional=True),
            ),
        ),
    )


class UnsetTagStatementSegment(BaseSegment):
    """An `UNSET TAG ON` statement.

    https://docs.databricks.com/aws/en/sql/language-manual/sql-ref-syntax-ddl-set-tag
    """

    type = "tag_statement"
    match_grammar = Sequence(
        Ref("UnsetTagOnGrammar"),
        OneOf(
            Sequence(
                "CATALOG",
                Ref("CatalogReferenceSegment"),
            ),
            Sequence(
                OneOf("DATABASE", "SCHEMA"),
                Ref("DatabaseReferenceSegment"),
            ),
            Sequence(
                OneOf("TABLE", "VIEW"),
                Ref("TableReferenceSegment"),
            ),
            Sequence(
                "VOLUME",
                Ref("VolumeReferenceSegment"),
            ),
            Sequence(
                "COLUMN",
                Ref("ColumnReferenceSegment"),
            ),
            Sequence(
                "EXTERNAL",
                "METADATA",
                Ref("ObjectReferenceSegment"),
            ),
            Sequence(
                OneOf("FUNCTION", "PROCEDURE"),
                Ref("FunctionNameSegment"),
            ),
        ),
        OneOf(Ref("BackQuotedIdentifierSegment"), Ref("NakedIdentifierSegment")),
    )


class TagStatementSegment(BaseSegment):
    """An `SET TAG ON` statement.

    https://docs.databricks.com/aws/en/sql/language-manual/sql-ref-syntax-ddl-set-tag
    """

    type = "tag_statement"
    match_grammar = Sequence(
        Ref("SetTagOnGrammar"),
        OneOf(
            Sequence(
                "CATALOG",
                Ref("CatalogReferenceSegment"),
            ),
            Sequence(
                OneOf("DATABASE", "SCHEMA"),
                Ref("DatabaseReferenceSegment"),
            ),
            Sequence(
                OneOf("TABLE", "VIEW"),
                Ref("TableReferenceSegment"),
            ),
            Sequence(
                "VOLUME",
                Ref("VolumeReferenceSegment"),
            ),
            Sequence(
                "COLUMN",
                Ref("ColumnReferenceSegment"),
            ),
            Sequence(
                "EXTERNAL",
                "METADATA",
                Ref("ObjectReferenceSegment"),
            ),
            Sequence(
                OneOf("FUNCTION", "PROCEDURE"),
                Ref("FunctionNameSegment"),
            ),
        ),
        Ref("SingleIdentifierGrammar"),
        Sequence(
            Ref("EqualsSegment"),
            OneOf(
                Ref("QuotedLiteralSegment"),
                Ref("BackQuotedIdentifierSegment"),
                Ref("NakedIdentifierSegment"),
            ),
            optional=True,
        ),
    )


class AlterTableStatementSegment(sparksql.AlterTableStatementSegment):
    """An `ALTER TABLE` statement.

    https://docs.databricks.com/en/sql/language-manual/sql-ref-syntax-ddl-alter-table.html
    """

    match_grammar = Sequence(
        "ALTER",
        "TABLE",
        Ref("TableReferenceSegment"),
        Indent,
        OneOf(
            Sequence(
                "RENAME",
                "TO",
                Ref("TableReferenceSegment"),
            ),
            Sequence(
                "ADD",
                OneOf("COLUMNS", "COLUMN"),
                Indent,
                OptionallyBracketed(
                    Delimited(
                        Sequence(
                            Ref("ColumnFieldDefinitionSegment"),
                            Ref("ColumnDefaultGrammar", optional=True),
                            Ref("CommentGrammar", optional=True),
                            Ref("FirstOrAfterGrammar", optional=True),
                            Ref("MaskStatementSegment", optional=True),
                        ),
                    ),
                ),
                Dedent,
            ),
            Sequence(
                OneOf("ALTER", "CHANGE"),
                Ref.keyword("COLUMN", optional=True),
                Delimited(
                    Sequence(
                        Ref("ColumnReferenceSegment"),
                        OneOf(
                            Ref("CommentGrammar"),
                            Ref("FirstOrAfterGrammar"),
                            Sequence(
                                OneOf("SET", "DROP"),
                                "NOT",
                                "NULL",
                            ),
                            Sequence(
                                "TYPE",
                                Ref("DatatypeSegment"),
                            ),
                            Sequence(
                                "SET",
                                Ref("ColumnDefaultGrammar"),
                            ),
                            Sequence(
                                "DROP",
                                "DEFAULT",
                            ),
                            Sequence(
                                "SYNC",
                                "IDENTITY",
                            ),
                            Sequence(
                                "SET",
                                Ref("MaskStatementSegment"),
                            ),
                            Sequence(
                                "DROP",
                                "MASK",
                            ),
                            Ref("SetTagsGrammar"),
                            Ref("UnsetTagsGrammar"),
                        ),
                    ),
                ),
            ),
            Sequence(
                "DROP",
                OneOf("COLUMN", "COLUMNS", optional=True),
                Ref("IfExistsGrammar", optional=True),
                OptionallyBracketed(
                    Delimited(
                        Ref("ColumnReferenceSegment"),
                    ),
                ),
            ),
            Sequence(
                "RENAME",
                "COLUMN",
                Ref("ColumnReferenceSegment"),
                "TO",
                Ref("ColumnReferenceSegment"),
            ),
            Sequence(
                "ADD",
                Ref("TableConstraintSegment"),
            ),
            Ref("DropConstraintGrammar"),
            Sequence(
                "DROP",
                "FEATURE",
                Ref("ObjectReferenceSegment"),
                Sequence(
                    "TRUNCATE",
                    "HISTORY",
                    optional=True,
                ),
            ),
            Sequence(
                "ADD",
                Ref("IfNotExistsGrammar", optional=True),
                AnyNumberOf(Ref("AlterPartitionGrammar")),
            ),
            Sequence(
                "DROP",
                Ref("IfExistsGrammar", optional=True),
                AnyNumberOf(Ref("AlterPartitionGrammar")),
            ),
            Sequence(
                Ref("AlterPartitionGrammar"),
                "SET",
                Ref("LocationGrammar"),
            ),
            Sequence(
                Ref("AlterPartitionGrammar"),
                "RENAME",
                "TO",
                Ref("AlterPartitionGrammar"),
            ),
            Sequence(
                "RECOVER",
                "PARTITIONS",
            ),
            Sequence(
                "SET",
                Ref("RowFilterClauseGrammar"),
            ),
            Sequence(
                "DROP",
                "ROW",
                "FILTER",
            ),
            Sequence(
                "SET",
                Ref("TablePropertiesGrammar"),
            ),
            Ref("UnsetTablePropertiesGrammar"),
            Sequence(
                "SET",
                "SERDE",
                Ref("QuotedLiteralSegment"),
                Sequence(
                    "WITH",
                    "SERDEPROPERTIES",
                    Ref("BracketedPropertyListGrammar"),
                    optional=True,
                ),
            ),
            Sequence(
                "SET",
                Ref("LocationGrammar"),
            ),
            Ref("SetOwnerGrammar"),
            Sequence(
                Sequence(
                    "ALTER",
                    "COLUMN",
                    Ref("ColumnReferenceSegment"),
                    optional=True,
                ),
                Ref("SetTagsGrammar"),
            ),
            Sequence(
                Sequence(
                    "ALTER",
                    "COLUMN",
                    Ref("ColumnReferenceSegment"),
                    optional=True,
                ),
                Ref("UnsetTagsGrammar"),
            ),
            Ref("DefaultCollationClauseGrammar"),
            Sequence(
                "SET",
                "EXTERNAL",
                Sequence("DRY", "RUN", optional=True),
            ),
            Sequence(
                "SET",
                "MANAGED",
                OneOf(
                    Sequence("TRUNCATE", "UNIFORM", "HISTORY"),
                    "MOVE",
                    "COPY",
                    optional=True,
                ),
            ),
            Sequence(
                "UNSET",
                "MANAGED",
                Sequence("TRUNCATE", "UNIFORM", "HISTORY", optional=True),
            ),
            Sequence(
                "REPLACE",
                "PARTITIONED",
                "BY",
                "WITH",
                "CLUSTER",
                "BY",
                OneOf(
                    "AUTO",
                    Bracketed(Delimited(Ref("ColumnReferenceSegment"))),
                ),
            ),
            Ref("TableClusterByClauseSegment"),
            Ref("PredictiveOptimizationGrammar"),
        ),
        Dedent,
    )


class AlterViewStatementSegment(sparksql.AlterViewStatementSegment):
    """An `ALTER VIEW` statement.

    https://docs.databricks.com/en/sql/language-manual/sql-ref-syntax-ddl-alter-view.html
    """

    match_grammar = Sequence(
        "ALTER",
        Ref.keyword("MATERIALIZED", optional=True),
        "VIEW",
        Ref("TableReferenceSegment"),
        OneOf(
            Sequence(
                "RENAME",
                "TO",
                Ref("TableReferenceSegment"),
            ),
            Sequence(
                "SET",
                Ref("TablePropertiesGrammar"),
            ),
            Ref("UnsetTablePropertiesGrammar"),
            Sequence(
                "AS",
                Ref("SelectStatementSegment"),
            ),
            Sequence(
                "WITH",
                "SCHEMA",
                OneOf(
                    "BINDING",
                    "COMPENSATION",
                    Sequence(
                        Ref.keyword("TYPE", optional=True),
                        "EVOLUTION",
                    ),
                ),
            ),
            Ref("SetOwnerGrammar"),
            Ref("SetTagsGrammar"),
            Ref("UnsetTagsGrammar"),
            Sequence(
                Indent,
                OneOf(
                    Sequence(
                        OneOf("ADD", "ALTER"),
                        "SCHEDULE",
                        Ref.keyword("REFRESH", optional=True),
                        "CRON",
                        Ref("QuotedLiteralSegment"),
                        Sequence(
                            "AT",
                            "TIME",
                            "ZONE",
                            Ref("QuotedLiteralSegment"),
                            optional=True,
                        ),
                    ),
                    Sequence(
                        "DROP",
                        "SCHEDULE",
                    ),
                ),
                Dedent,
            ),
        ),
    )


class SetTimeZoneStatementSegment(BaseSegment):
    """A `SET TIME ZONE` statement.

    https://docs.databricks.com/sql/language-manual/sql-ref-syntax-aux-conf-mgmt-set-timezone.html
    """

    type = "set_timezone_statement"
    match_grammar = Sequence(
        "SET",
        "TIME",
        "ZONE",
        OneOf("LOCAL", Ref("QuotedLiteralSegment"), Ref("IntervalExpressionSegment")),
    )


class TableClusterByClauseSegment(sparksql.TableClusterByClauseSegment):
    """A `CLUSTER BY` clause in table definitions.

    https://docs.databricks.com/aws/en/sql/language-manual/sql-ref-syntax-ddl-cluster-by
    """

    match_grammar = Sequence(
        "CLUSTER",
        "BY",
        Indent,
        OneOf(
            Ref("BracketedColumnReferenceListGrammar"),
            "AUTO",
            "NONE",
        ),
        Dedent,
    )


class OptimizeTableStatementSegment(BaseSegment):
    """An `OPTIMIZE` statement.

    https://docs.databricks.com/en/sql/language-manual/delta-optimize.html
    """

    type = "optimize_table_statement"
    match_grammar = Sequence(
        "OPTIMIZE",
        Ref("TableReferenceSegment"),
        # The FULL mode is a full-file rewrite (DBR 16.0+).
        Ref.keyword("FULL", optional=True),
        Sequence(
            "WHERE",
            Ref("ExpressionSegment"),
            optional=True,
        ),
        Sequence(
            "ZORDER",
            "BY",
            Bracketed(Delimited(Ref("ColumnReferenceSegment"))),
            optional=True,
        ),
    )


class VacuumStatementSegment(sparksql.VacuumStatementSegment):
    """A `VACUUM` statement, with the FULL and LITE modes.

    https://docs.databricks.com/aws/en/sql/language-manual/delta-vacuum
    """

    match_grammar: Matchable = Sequence(
        "VACUUM",
        OneOf(
            Ref("QuotedLiteralSegment"),
            Ref("FileReferenceSegment"),
            Ref("TableReferenceSegment"),
        ),
        AnySetOf(
            Sequence(
                "RETAIN",
                Ref("NumericLiteralSegment"),
                Ref("DatetimeUnitSegment"),
            ),
            Sequence("DRY", "RUN"),
            OneOf("FULL", "LITE"),
        ),
    )


databricks_dialect.replace(
    # MERGE [WITH SCHEMA EVOLUTION] INTO
    # https://docs.databricks.com/aws/en/sql/language-manual/delta-merge-into
    MergeIntoLiteralGrammar=Sequence(
        "MERGE",
        Sequence("WITH", "SCHEMA", "EVOLUTION", optional=True),
        "INTO",
    ),
)


class MergeInsertClauseSegment(sparksql.MergeInsertClauseSegment):
    """`INSERT` clause within the `MERGE` statement.

    Databricks MERGE should not treat trailing `WHEN` as an alias for the
    inserted values clause, so we match the values list explicitly.
    """

    match_grammar: Matchable = Sequence(
        "INSERT",
        OneOf(
            Ref("WildcardExpressionSegment"),
            Sequence(
                Indent,
                Ref("BracketedColumnReferenceListGrammar"),
                Dedent,
                "VALUES",
                Bracketed(
                    Delimited(
                        Ref("ExpressionSegment"),
                    )
                ),
            ),
        ),
    )


class AlterConnectionStatementSegment(BaseSegment):
    """An `ALTER CONNECTION` statement.

    https://docs.databricks.com/aws/en/sql/language-manual/sql-ref-syntax-ddl-alter-connection
    """

    type = "alter_connection_statement"

    match_grammar = Sequence(
        "ALTER",
        "CONNECTION",
        Ref("SingleIdentifierGrammar"),
        OneOf(
            Ref("SetOwnerGrammar"),
            Sequence("RENAME", "TO", Ref("ObjectReferenceSegment")),
            Sequence(
                "OPTIONS",
                Bracketed(
                    Delimited(
                        Sequence(
                            OneOf(
                                Ref("ObjectReferenceSegment"),
                                Ref("QuotedLiteralSegment"),
                            ),
                            OneOf(
                                Ref("LiteralGrammar"),
                                Ref("FunctionSegment"),
                            ),
                        )
                    )
                ),
            ),
        ),
    )


class AlterExternalLocationStatementSegment(BaseSegment):
    """An `ALTER EXTERNAL LOCATION` statement.

    https://docs.databricks.com/aws/en/sql/language-manual/sql-ref-syntax-ddl-alter-location
    """

    type = "alter_external_location_statement"

    match_grammar = Sequence(
        "ALTER",
        "EXTERNAL",
        "LOCATION",
        Ref("SingleIdentifierGrammar"),
        OneOf(
            Sequence("RENAME", "TO", Ref("ObjectReferenceSegment")),
            Sequence(
                "SET",
                "URL",
                Ref("QuotedLiteralSegment"),
                Sequence("FORCE", optional=True),
            ),
            Sequence(
                "SET",
                "STORAGE",
                "CREDENTIAL",
                Ref("ObjectReferenceSegment"),
            ),
            Ref("SetOwnerGrammar"),
        ),
    )


class AlterCredentialStatementSegment(BaseSegment):
    """An `ALTER [STORAGE | SERVICE] CREDENTIAL` statement.

    https://docs.databricks.com/aws/en/sql/language-manual/sql-ref-syntax-ddl-alter-credential
    """

    type = "alter_credential_statement"

    match_grammar = Sequence(
        "ALTER",
        OneOf("STORAGE", "SERVICE", optional=True),
        "CREDENTIAL",
        Ref("SingleIdentifierGrammar"),
        OneOf(
            Sequence("RENAME", "TO", Ref("ObjectReferenceSegment")),
            Ref("SetOwnerGrammar"),
        ),
    )


class AlterGroupStatementSegment(BaseSegment):
    """An `ALTER GROUP` statement.

    https://docs.databricks.com/aws/en/sql/language-manual/security-alter-group
    """

    type = "alter_group_statement"

    match_grammar = Sequence(
        "ALTER",
        "GROUP",
        Ref("SingleIdentifierGrammar"),
        OneOf("ADD", "DROP"),
        OneOf(
            Sequence("GROUP", Delimited(Ref("ObjectReferenceSegment"))),
            Sequence("USER", Delimited(Ref("ObjectReferenceSegment"))),
        ),
    )


databricks_dialect.add(
    # The `schedule` of ALTER MATERIALIZED VIEW and ALTER STREAMING TABLE.
    AlterScheduleGrammar=OneOf(
        Sequence(
            "SCHEDULE",
            Ref.keyword("REFRESH", optional=True),
            OneOf(
                Sequence(
                    "EVERY",
                    Ref("NumericLiteralSegment"),
                    OneOf("HOUR", "HOURS", "DAY", "DAYS", "WEEK", "WEEKS"),
                ),
                Sequence(
                    "CRON",
                    Ref("QuotedLiteralSegment"),
                    Sequence(
                        "AT", "TIME", "ZONE", Ref("QuotedLiteralSegment"), optional=True
                    ),
                ),
            ),
        ),
        Sequence(
            "TRIGGER",
            "ON",
            "UPDATE",
            Sequence(
                "AT",
                "MOST",
                "EVERY",
                Ref("IntervalExpressionSegment"),
                optional=True,
            ),
        ),
    ),
    # The `column_clause` of the same two statements.
    AlterColumnClauseGrammar=Sequence(
        Ref("ColumnReferenceSegment"),
        OneOf(
            Ref("CommentGrammar"),
            Sequence("SET", Ref("MaskStatementSegment")),
            Sequence("DROP", "MASK"),
            Ref("SetTagsGrammar"),
            Ref("UnsetTagsGrammar"),
        ),
    ),
)


class AlterMaterializedViewStatementSegment(BaseSegment):
    """An `ALTER MATERIALIZED VIEW` statement.

    https://docs.databricks.com/aws/en/sql/language-manual/sql-ref-syntax-ddl-alter-materialized-view
    """

    type = "alter_materialized_view_statement"

    match_grammar = Sequence(
        "ALTER",
        "MATERIALIZED",
        "VIEW",
        Ref("TableReferenceSegment"),
        OneOf(
            Sequence(OneOf("ADD", "ALTER"), Ref("AlterScheduleGrammar")),
            Sequence("DROP", "SCHEDULE"),
            Sequence("ALTER", "COLUMN", Ref("AlterColumnClauseGrammar")),
            Sequence("SET", Ref("RowFilterClauseGrammar")),
            Sequence("DROP", "ROW", "FILTER"),
            Ref("SetTagsGrammar"),
            Ref("UnsetTagsGrammar"),
            Ref("SetOwnerGrammar"),
        ),
    )


class AlterStreamingTableStatementSegment(BaseSegment):
    """An `ALTER STREAMING TABLE` statement.

    https://docs.databricks.com/aws/en/sql/language-manual/sql-ref-syntax-ddl-alter-streaming-table
    """

    type = "alter_streaming_table_statement"

    match_grammar = Sequence(
        "ALTER",
        "STREAMING",
        "TABLE",
        Ref("TableReferenceSegment"),
        OneOf(
            Sequence(OneOf("ADD", "ALTER"), Ref("AlterScheduleGrammar")),
            Sequence("DROP", "SCHEDULE"),
            Sequence("ALTER", "COLUMN", Ref("AlterColumnClauseGrammar")),
            Sequence("SET", Ref("RowFilterClauseGrammar")),
            Sequence("DROP", "ROW", "FILTER"),
            Ref("SetTagsGrammar"),
            Ref("UnsetTagsGrammar"),
            Ref("SetOwnerGrammar"),
        ),
    )


class AlterRecipientStatementSegment(BaseSegment):
    """An `ALTER RECIPIENT` statement.

    https://docs.databricks.com/aws/en/sql/language-manual/sql-ref-syntax-ddl-alter-recipient
    """

    type = "alter_recipient_statement"

    match_grammar = Sequence(
        "ALTER",
        "RECIPIENT",
        Ref("SingleIdentifierGrammar"),
        OneOf(
            Sequence("RENAME", "TO", Ref("ObjectReferenceSegment")),
            Ref("SetOwnerGrammar"),
            Sequence(
                "SET",
                "PROPERTIES",
                Bracketed(
                    Delimited(
                        Sequence(
                            Ref("ObjectReferenceSegment"),
                            Ref("EqualsSegment", optional=True),
                            Ref("QuotedLiteralSegment"),
                        )
                    )
                ),
            ),
            Sequence(
                "UNSET",
                "PROPERTIES",
                Ref("BracketedPropertyNameListGrammar"),
            ),
        ),
    )


class AlterProviderStatementSegment(BaseSegment):
    """An `ALTER PROVIDER` statement.

    https://docs.databricks.com/aws/en/sql/language-manual/sql-ref-syntax-ddl-alter-provider
    """

    type = "alter_provider_statement"

    match_grammar = Sequence(
        "ALTER",
        "PROVIDER",
        Ref("SingleIdentifierGrammar"),
        OneOf(
            Sequence("RENAME", "TO", Ref("ObjectReferenceSegment")),
            Ref("SetOwnerGrammar"),
        ),
    )


class AlterShareStatementSegment(BaseSegment):
    """An `ALTER SHARE` statement.

    https://docs.databricks.com/aws/en/sql/language-manual/sql-ref-syntax-ddl-alter-share
    """

    type = "alter_share_statement"

    # { ALTER | ADD } <object>. TABLE is the only optional keyword.
    _add_object = Sequence(
        OneOf("ALTER", "ADD"),
        OneOf(
            Sequence(
                "MATERIALIZED",
                "VIEW",
                Ref("ObjectReferenceSegment"),
                Ref("CommentGrammar", optional=True),
                Sequence("AS", Ref("ObjectReferenceSegment"), optional=True),
            ),
            Sequence(
                "SCHEMA",
                Ref("ObjectReferenceSegment"),
                Ref("CommentGrammar", optional=True),
            ),
            Sequence(
                "VIEW",
                Ref("ObjectReferenceSegment"),
                Ref("CommentGrammar", optional=True),
                Sequence("AS", Ref("ObjectReferenceSegment"), optional=True),
            ),
            Sequence(
                "MODEL",
                Ref("ObjectReferenceSegment"),
                Ref("CommentGrammar", optional=True),
                Sequence("AS", Ref("ObjectReferenceSegment"), optional=True),
            ),
            Sequence(
                Ref.keyword("TABLE", optional=True),
                Ref("ObjectReferenceSegment"),
                Ref("CommentGrammar", optional=True),
                Ref("PartitionSpecGrammar", optional=True),
                Sequence("AS", Ref("ObjectReferenceSegment"), optional=True),
                OneOf(
                    Sequence("WITH", "HISTORY"),
                    Sequence("WITHOUT", "HISTORY"),
                    optional=True,
                ),
            ),
        ),
    )

    match_grammar = Sequence(
        "ALTER",
        "SHARE",
        Ref("SingleIdentifierGrammar"),
        OneOf(
            _add_object,
            Sequence(
                "REMOVE",
                OneOf(
                    Sequence("MATERIALIZED", "VIEW"),
                    "TABLE",
                    "SCHEMA",
                    "VIEW",
                    "MODEL",
                ),
                Ref("ObjectReferenceSegment"),
            ),
            Sequence("RENAME", "TO", Ref("ObjectReferenceSegment")),
            Ref("SetOwnerGrammar"),
        ),
    )


class CreateGroupStatementSegment(BaseSegment):
    """A `CREATE GROUP` statement.

    https://docs.databricks.com/aws/en/sql/language-manual/security-create-group
    """

    type = "create_group_statement"
    match_grammar = Sequence(
        "CREATE",
        "GROUP",
        Ref("ObjectReferenceSegment"),
        Sequence(
            "WITH",
            AnyNumberOf(
                OneOf(
                    Sequence("USER", Delimited(Ref("ObjectReferenceSegment"))),
                    Sequence("GROUP", Delimited(Ref("ObjectReferenceSegment"))),
                ),
                min_times=1,
            ),
            optional=True,
        ),
    )


class DropGroupStatementSegment(BaseSegment):
    """A `DROP GROUP` statement.

    https://docs.databricks.com/aws/en/sql/language-manual/security-drop-group
    """

    type = "drop_group_statement"
    match_grammar = Sequence("DROP", "GROUP", Ref("ObjectReferenceSegment"))


class DenyStatementSegment(BaseSegment):
    """A `DENY` statement.

    https://docs.databricks.com/aws/en/sql/language-manual/security-deny
    """

    type = "deny_statement"
    match_grammar = Sequence(
        "DENY",
        Ref("AccessPermissionsSegment"),
        "ON",
        Ref("AccessObjectSegment"),
        "TO",
        Ref("AccessTargetSegment"),
    )


class GrantOnShareStatementSegment(BaseSegment):
    """A `GRANT ... ON SHARE ... TO RECIPIENT` statement.

    https://docs.databricks.com/aws/en/sql/language-manual/security-grant-share
    """

    type = "grant_on_share_statement"
    match_grammar = Sequence(
        "GRANT",
        Ref("AccessPermissionsSegment"),
        "ON",
        "SHARE",
        Ref("ObjectReferenceSegment"),
        "TO",
        "RECIPIENT",
        Ref("ObjectReferenceSegment"),
    )


class RevokeOnShareStatementSegment(BaseSegment):
    """A `REVOKE ... ON SHARE ... FROM RECIPIENT` statement.

    https://docs.databricks.com/aws/en/sql/language-manual/security-revoke-share
    """

    type = "revoke_on_share_statement"
    match_grammar = Sequence(
        "REVOKE",
        Ref("AccessPermissionsSegment"),
        "ON",
        "SHARE",
        Ref("ObjectReferenceSegment"),
        "FROM",
        "RECIPIENT",
        Ref("ObjectReferenceSegment"),
    )


class MsckRepairPrivilegesStatementSegment(BaseSegment):
    """An `MSCK REPAIR ... PRIVILEGES` statement.

    https://docs.databricks.com/aws/en/sql/language-manual/security-msck-repair-privileges
    """

    type = "msck_repair_privileges_statement"
    match_grammar = Sequence(
        "MSCK",
        "REPAIR",
        OneOf(
            Sequence(
                OneOf("SCHEMA", "DATABASE", optional=True),
                Ref("DatabaseReferenceSegment"),
            ),
            Sequence("FUNCTION", Ref("FunctionNameSegment")),
            Sequence("TABLE", Ref("TableReferenceSegment")),
            Sequence("VIEW", Ref("TableReferenceSegment")),
            Sequence("ANONYMOUS", "FUNCTION"),
            Sequence("ANY", "FILE"),
        ),
        "PRIVILEGES",
    )


class SetRecipientStatementSegment(BaseSegment):
    """A `SET RECIPIENT` statement.

    https://docs.databricks.com/aws/en/sql/language-manual/sql-ref-syntax-aux-set-recipient
    """

    type = "set_recipient_statement"
    match_grammar = Sequence("SET", "RECIPIENT", Ref("ObjectReferenceSegment"))


class RestoreTableStatementSegment(sparksql.RestoreTableStatementSegment):
    """A `RESTORE` statement with optional `TABLE` and `TO`.

    https://docs.databricks.com/aws/en/sql/language-manual/delta-restore
    """

    match_grammar = Sequence(
        "RESTORE",
        Ref.keyword("TABLE", optional=True),
        OneOf(
            Ref("QuotedLiteralSegment"),
            Ref("FileReferenceSegment"),
            Ref("TableReferenceSegment"),
        ),
        Ref.keyword("TO", optional=True),
        OneOf(
            Ref("TimestampAsOfGrammar"),
            Ref("VersionAsOfGrammar"),
        ),
    )


class FsckRepairTableStatementSegment(BaseSegment):
    """An `FSCK REPAIR TABLE` statement.

    https://docs.databricks.com/aws/en/sql/language-manual/delta-fsck
    """

    type = "fsck_repair_table_statement"
    match_grammar = Sequence(
        "FSCK",
        "REPAIR",
        "TABLE",
        Ref("TableReferenceSegment"),
        OneOf(
            Sequence("METADATA", "ONLY"),
            Sequence("VERIFY", "ALL", "FILES"),
            Sequence(
                "VERIFY",
                "FILES",
                "MODIFIED",
                "BETWEEN",
                Ref("Expression_B_Grammar"),
                "AND",
                Ref("Expression_B_Grammar"),
            ),
            optional=True,
        ),
        Sequence("DRY", "RUN", optional=True),
    )


class ReorgTableStatementSegment(BaseSegment):
    """A `REORG TABLE` statement.

    https://docs.databricks.com/aws/en/sql/language-manual/delta-reorg-table
    """

    type = "reorg_table_statement"
    match_grammar = Sequence(
        "REORG",
        Ref.keyword("TABLE", optional=True),
        Ref("TableReferenceSegment"),
        Sequence("WHERE", Ref("ExpressionSegment"), optional=True),
        "APPLY",
        Bracketed(
            OneOf(
                "PURGE",
                "CHECKPOINT",
                Sequence(
                    "UPGRADE",
                    "UNIFORM",
                    Bracketed(
                        "ICEBERG_COMPAT_VERSION",
                        Ref("EqualsSegment"),
                        Ref("NumericLiteralSegment"),
                    ),
                ),
                Sequence(
                    "SET",
                    "PARQUET",
                    Bracketed(
                        "FORMAT_VERSION",
                        Ref("EqualsSegment"),
                        Ref("QuotedLiteralSegment"),
                    ),
                ),
            )
        ),
    )


class CacheSelectStatementSegment(BaseSegment):
    """A `CACHE SELECT` statement.

    https://docs.databricks.com/aws/en/sql/language-manual/delta-cache
    """

    type = "cache_select_statement"
    match_grammar = Sequence(
        "CACHE",
        "SELECT",
        Delimited(
            Ref("WildcardExpressionSegment"),
            Ref("ColumnReferenceSegment"),
        ),
        "FROM",
        Ref("TableReferenceSegment"),
        Sequence("WHERE", Ref("ExpressionSegment"), optional=True),
    )


class CreateBloomfilterIndexStatementSegment(BaseSegment):
    """A `CREATE BLOOMFILTER INDEX` statement.

    https://docs.databricks.com/aws/en/sql/language-manual/delta-create-bloomfilter-index
    """

    type = "create_bloomfilter_index_statement"
    match_grammar = Sequence(
        "CREATE",
        "BLOOMFILTER",
        "INDEX",
        "ON",
        Ref.keyword("TABLE", optional=True),
        Ref("TableReferenceSegment"),
        "FOR",
        "COLUMNS",
        Bracketed(
            Delimited(
                Sequence(
                    Ref("ColumnReferenceSegment"),
                    Sequence(
                        "OPTIONS",
                        Bracketed(
                            Delimited(
                                Sequence(
                                    Ref("NakedIdentifierSegment"),
                                    Ref("EqualsSegment", optional=True),
                                    Ref("LiteralGrammar"),
                                ),
                            ),
                        ),
                        optional=True,
                    ),
                ),
            ),
        ),
        Ref("OptionsGrammar", optional=True),
    )


class DropBloomFilterIndexStatementSegment(BaseSegment):
    """A `DROP BLOOMFILTER INDEX` statement.

    https://docs.databricks.com/aws/en/sql/language-manual/delta-drop-bloomfilter-index
    """

    type = "drop_bloom_filter_index_statement"
    match_grammar = Sequence(
        "DROP",
        "BLOOMFILTER",
        "INDEX",
        "ON",
        Ref.keyword("TABLE", optional=True),
        Ref("TableReferenceSegment"),
        Sequence(
            "FOR",
            "COLUMNS",
            Bracketed(Delimited(Ref("ColumnReferenceSegment"))),
            optional=True,
        ),
    )


class MsckRepairTableStatementSegment(sparksql.MsckRepairTableStatementSegment):
    """A `[MSCK] REPAIR TABLE` statement.

    https://docs.databricks.com/aws/en/sql/language-manual/sql-ref-syntax-ddl-repair-table
    """

    match_grammar = Sequence(
        Ref.keyword("MSCK", optional=True),
        "REPAIR",
        "TABLE",
        Ref("TableReferenceSegment"),
        OneOf(
            Sequence(OneOf("ADD", "DROP", "SYNC"), "PARTITIONS"),
            Sequence("SYNC", "METADATA"),
            optional=True,
        ),
    )


class RefreshStatementSegment(sparksql.RefreshStatementSegment):
    """A `REFRESH` statement.

    https://docs.databricks.com/aws/en/sql/language-manual/sql-ref-syntax-ddl-refresh-full
    https://docs.databricks.com/aws/en/sql/language-manual/sql-ref-syntax-ddl-refresh-foreign
    """

    type = "refresh_statement"
    match_grammar = Sequence(
        "REFRESH",
        OneOf(
            Sequence(
                "FOREIGN",
                OneOf(
                    Sequence("CATALOG", Ref("CatalogReferenceSegment")),
                    Sequence(
                        "SCHEMA",
                        Ref("DatabaseReferenceSegment"),
                        Sequence("RESOLVE", "DBFS", "LOCATION", optional=True),
                    ),
                    Sequence(
                        "TABLE",
                        Ref("TableReferenceSegment"),
                        Sequence("RESOLVE", "DBFS", "LOCATION", optional=True),
                    ),
                ),
            ),
            Sequence(
                OneOf(
                    Sequence("MATERIALIZED", "VIEW"),
                    Sequence(Ref.keyword("STREAMING", optional=True), "TABLE"),
                    optional=True,
                ),
                Ref("TableReferenceSegment"),
                Ref.keyword("FULL", optional=True),
                Sequence("WHERE", Ref("ExpressionSegment"), optional=True),
                OneOf("SYNC", "ASYNC", optional=True),
            ),
            Sequence("FUNCTION", Ref("FunctionNameSegment")),
            Ref("QuotedLiteralSegment"),
        ),
    )


class UndropStatementSegment(BaseSegment):
    """An `UNDROP` statement.

    https://docs.databricks.com/aws/en/sql/language-manual/sql-ref-syntax-ddl-undrop-table
    https://docs.databricks.com/aws/en/sql/language-manual/sql-ref-syntax-ddl-undrop-schema
    """

    type = "undrop_statement"
    match_grammar = Sequence(
        "UNDROP",
        OneOf(
            Sequence(
                OneOf(Sequence("MATERIALIZED", "VIEW"), "TABLE"),
                OneOf(
                    Sequence("WITH", "ID", Ref("QuotedLiteralSegment")),
                    Ref("TableReferenceSegment"),
                ),
            ),
            Sequence(
                OneOf("SCHEMA", "DATABASE"),
                OneOf(
                    Sequence("WITH", "ID", Ref("QuotedLiteralSegment")),
                    Ref("DatabaseReferenceSegment"),
                ),
            ),
        ),
    )


class SyncStatementSegment(BaseSegment):
    """A `SYNC` statement.

    https://docs.databricks.com/aws/en/sql/language-manual/sql-ref-syntax-aux-sync
    """

    type = "sync_statement"
    match_grammar = Sequence(
        "SYNC",
        OneOf(
            Sequence(
                "SCHEMA",
                Ref("DatabaseReferenceSegment"),
                Sequence("AS", "EXTERNAL", optional=True),
                "FROM",
                Ref("DatabaseReferenceSegment"),
            ),
            Sequence(
                "TABLE",
                Ref("TableReferenceSegment"),
                Sequence("AS", "EXTERNAL", optional=True),
                "FROM",
                Ref("TableReferenceSegment"),
            ),
        ),
        Sequence(
            "SET",
            "OWNER",
            Ref("PrincipalIdentifierSegment"),
            optional=True,
        ),
        Sequence("DRY", "RUN", optional=True),
    )


class AnalyzeStorageMetricsStatementSegment(BaseSegment):
    """An `ANALYZE TABLE ... COMPUTE STORAGE METRICS` statement.

    https://docs.databricks.com/aws/en/sql/language-manual/sql-ref-syntax-aux-analyze-compute-storage-metrics
    """

    type = "analyze_storage_metrics_statement"
    match_grammar = Sequence(
        "ANALYZE",
        "TABLE",
        Ref("TableReferenceSegment"),
        "COMPUTE",
        "STORAGE",
        "METRICS",
        Sequence(
            "USING",
            "INVENTORY",
            "LOCATION",
            Ref("QuotedLiteralSegment"),
            "CONF",
            Ref("QuotedLiteralSegment"),
            optional=True,
        ),
    )


class AnalyzeDropStatisticsStatementSegment(BaseSegment):
    """An `ANALYZE TABLE ... DROP STATISTICS` statement.

    https://docs.databricks.com/aws/en/sql/language-manual/sql-ref-syntax-aux-analyze-drop-statistics
    """

    type = "analyze_drop_statistics_statement"
    match_grammar = Sequence(
        "ANALYZE",
        "TABLE",
        Ref("TableReferenceSegment"),
        "DROP",
        Sequence(
            OneOf("MANUAL", "AUTO", "ALL"),
            optional=True,
        ),
        "STATISTICS",
    )


class CopyIntoTableStatementSegment(BaseSegment):
    """A `COPY INTO` statement.

    https://docs.databricks.com/aws/en/sql/language-manual/delta-copy-into
    """

    type = "copy_into_table_statement"

    # ( { option_name = option_value } [, ...] )
    _options = Bracketed(
        Delimited(
            Sequence(
                Ref("SingleIdentifierGrammar"),
                Ref("EqualsSegment"),
                Ref("QuotedLiteralSegment"),
            )
        )
    )

    # source [ WITH ( [ CREDENTIAL { credential_name |
    #                             (temporary_credential_options) } ]
    #               [ ENCRYPTION (encryption_options) ] ) ]
    _source_clause = Sequence(
        OneOf(Ref("QuotedLiteralSegment"), Ref("FileReferenceSegment")),
        Sequence(
            "WITH",
            Bracketed(
                Sequence(
                    "CREDENTIAL",
                    OneOf(Ref("ObjectReferenceSegment"), _options),
                    optional=True,
                ),
                Sequence("ENCRYPTION", _options, optional=True),
            ),
            optional=True,
        ),
    )

    match_grammar = Sequence(
        "COPY",
        "INTO",
        Ref("TableReferenceSegment"),
        OneOf(
            Sequence("BY", "POSITION"),
            Bracketed(Delimited(Ref("ColumnReferenceSegment"))),
            optional=True,
        ),
        "FROM",
        OneOf(
            _source_clause,
            Bracketed(Ref("SelectStatementSegment")),
        ),
        "FILEFORMAT",
        Ref("EqualsSegment"),
        Ref("DataSourceFormatSegment"),
        Sequence(
            "VALIDATE",
            OneOf(
                "ALL",
                Sequence(Ref("NumericLiteralSegment"), "ROWS"),
                optional=True,
            ),
            optional=True,
        ),
        OneOf(
            Sequence(
                "FILES",
                Ref("EqualsSegment"),
                Bracketed(Delimited(Ref("QuotedLiteralSegment"))),
            ),
            Sequence(
                "PATTERN",
                Ref("EqualsSegment"),
                Ref("QuotedLiteralSegment"),
            ),
            optional=True,
        ),
        Sequence("FORMAT_OPTIONS", _options, optional=True),
        Sequence("COPY_OPTIONS", _options, optional=True),
    )


class ListStatementSegment(BaseSegment):
    """A `LIST` statement.

    https://docs.databricks.com/aws/en/sql/language-manual/sql-ref-syntax-aux-list
    """

    type = "list_statement"
    match_grammar = Sequence(
        "LIST",
        Ref("QuotedLiteralSegment"),
        Sequence(
            "WITH",
            Bracketed(
                Sequence(
                    "CREDENTIAL",
                    Ref("ObjectReferenceSegment"),
                )
            ),
            optional=True,
        ),
        Sequence("LIMIT", Ref("NumericLiteralSegment"), optional=True),
    )


class ReplaceOnConditionSegment(BaseSegment):
    """The condition of a `REPLACE ON` ahead of a parenthesised query.

    Comparisons of column references, joined by `AND` or `OR`. Typed as an
    expression so the tree matches the general `REPLACE ON` form.
    """

    type = "expression"
    match_grammar = Delimited(
        Sequence(
            Ref("ColumnReferenceSegment"),
            Ref("ComparisonOperatorGrammar"),
            Ref("ColumnReferenceSegment"),
        ),
        delimiter=Ref("BooleanBinaryOperatorGrammar"),
    )


class InsertStatementSegment(sparksql.InsertStatementSegment):
    """An `INSERT` statement.

    Adds `WITH SCHEMA EVOLUTION` and the `REPLACE ON` alternative.
    https://docs.databricks.com/aws/en/sql/language-manual/sql-ref-syntax-dml-insert-into
    """

    type = "insert_statement"
    match_grammar = Sequence(
        "INSERT",
        Sequence("WITH", "SCHEMA", "EVOLUTION", optional=True),
        OneOf("INTO", "OVERWRITE"),
        Ref.keyword("TABLE", optional=True),
        Ref("TableReferenceSegment"),
        OneOf(
            Sequence(
                Ref("PartitionSpecGrammar", optional=True),
                OneOf(
                    Ref("BracketedColumnReferenceListGrammar"),
                    Sequence("BY", "NAME"),
                    optional=True,
                ),
                Ref("InsertSourceGrammar"),
            ),
            Sequence(
                "REPLACE",
                Ref("WhereClauseSegment"),
                Ref("InsertSourceGrammar"),
            ),
            Sequence(
                "REPLACE",
                "USING",
                Ref("BracketedColumnReferenceListGrammar"),
                Ref("InsertSourceGrammar"),
            ),
            # A parenthesised query source. It comes before the general
            # `REPLACE ON` alternative because an expression greedily reads
            # `s.a (SELECT ...)` as a function call, so the boolean here is
            # bound tightly enough to leave the query for this grammar.
            Sequence(
                Sequence("AS", Ref("SingleIdentifierGrammar"), optional=True),
                "REPLACE",
                "ON",
                Ref("ReplaceOnConditionSegment"),
                Bracketed(Ref("SelectableGrammar")),
                Ref("AliasExpressionSegment", optional=True),
            ),
            Sequence(
                Sequence("AS", Ref("SingleIdentifierGrammar"), optional=True),
                "REPLACE",
                "ON",
                Ref("ExpressionSegment"),
                OneOf(
                    Sequence(
                        Bracketed(Ref("SelectableGrammar")),
                        Ref("AliasExpressionSegment", optional=True),
                    ),
                    Ref("InsertSourceGrammar"),
                ),
            ),
        ),
    )


class ScriptingLabelGrammar(BaseSegment):
    """An optional `label :` prefix for a scripting statement."""

    type = "scripting_label"
    match_grammar = Sequence(
        Ref("SingleIdentifierGrammar"),
        Ref("ColonSegment"),
    )


class ScriptingBodyGrammar(BaseSegment):
    """A `{ statement ; } [...]` body of a scripting statement."""

    type = "scripting_body"
    match_grammar = AnyNumberOf(
        Sequence(
            Ref("ScriptingStatementSegment"),
            Ref("DelimiterGrammar"),
        ),
        min_times=1,
    )


class ScriptingConditionValuesGrammar(BaseSegment):
    """`condition_values` of a handler declaration."""

    type = "scripting_condition_values"
    match_grammar = Delimited(
        OneOf(
            "SQLEXCEPTION",
            Sequence("NOT", "FOUND"),
            Sequence(
                "SQLSTATE",
                Ref.keyword("VALUE", optional=True),
                Ref("QuotedLiteralSegment"),
            ),
            Ref("SingleIdentifierGrammar"),
        )
    )


class ScriptingDeclareStatementSegment(BaseSegment):
    """A handler, condition or cursor `DECLARE` inside a scripting block.

    Variables use `DeclareOrReplaceVariableStatementSegment`.

    https://docs.databricks.com/aws/en/sql/language-manual/control-flow/compound-stmt
    """

    type = "scripting_declare_statement"
    match_grammar = Sequence(
        "DECLARE",
        OneOf(
            # DECLARE handler_type HANDLER FOR condition_values handler_action
            Sequence(
                OneOf("EXIT", "CONTINUE"),
                "HANDLER",
                "FOR",
                Ref("ScriptingConditionValuesGrammar"),
                Ref("ScriptingStatementSegment"),
            ),
            # DECLARE condition_name CONDITION [ FOR SQLSTATE [ VALUE ] sqlstate ]
            Sequence(
                Ref("SingleIdentifierGrammar"),
                "CONDITION",
                Sequence(
                    "FOR",
                    "SQLSTATE",
                    Ref.keyword("VALUE", optional=True),
                    Ref("QuotedLiteralSegment"),
                    optional=True,
                ),
            ),
            # DECLARE cursor_name [ ASENSITIVE | INSENSITIVE ] CURSOR FOR query
            # [ FOR READ ONLY ]
            Sequence(
                Ref("SingleIdentifierGrammar"),
                OneOf("ASENSITIVE", "INSENSITIVE", optional=True),
                "CURSOR",
                "FOR",
                Ref("SelectableGrammar"),
                Sequence("FOR", "READ", "ONLY", optional=True),
            ),
        ),
    )


class ScriptingIfStatementSegment(BaseSegment):
    """An `IF ... THEN ... END IF` statement.

    https://docs.databricks.com/aws/en/sql/language-manual/control-flow/if-stmt
    """

    type = "scripting_if_statement"
    match_grammar = Sequence(
        "IF",
        Ref("ExpressionSegment"),
        "THEN",
        Ref("ScriptingBodyGrammar"),
        AnyNumberOf(
            Sequence(
                "ELSEIF",
                Ref("ExpressionSegment"),
                "THEN",
                Ref("ScriptingBodyGrammar"),
            )
        ),
        Sequence("ELSE", Ref("ScriptingBodyGrammar"), optional=True),
        "END",
        "IF",
    )


class ScriptingCaseStatementSegment(BaseSegment):
    """A `CASE ... END CASE` statement.

    https://docs.databricks.com/aws/en/sql/language-manual/control-flow/case-stmt
    """

    type = "scripting_case_statement"
    match_grammar = Sequence(
        "CASE",
        OneOf(
            # Simple CASE: an operand followed by the WHEN branches.
            Sequence(
                Ref("ExpressionSegment"),
                AnyNumberOf(
                    Sequence(
                        "WHEN",
                        Ref("ExpressionSegment"),
                        "THEN",
                        Ref("ScriptingBodyGrammar"),
                    ),
                    min_times=1,
                ),
            ),
            # Searched CASE: no operand, only the WHEN branches.
            AnyNumberOf(
                Sequence(
                    "WHEN",
                    Ref("ExpressionSegment"),
                    "THEN",
                    Ref("ScriptingBodyGrammar"),
                ),
                min_times=1,
            ),
        ),
        Sequence("ELSE", Ref("ScriptingBodyGrammar"), optional=True),
        "END",
        "CASE",
    )


class ScriptingWhileStatementSegment(BaseSegment):
    """A `WHILE ... DO ... END WHILE` statement.

    https://docs.databricks.com/aws/en/sql/language-manual/control-flow/while-stmt
    """

    type = "scripting_while_statement"
    match_grammar = Sequence(
        Ref("ScriptingLabelGrammar", optional=True),
        "WHILE",
        Ref("ExpressionSegment"),
        "DO",
        Ref("ScriptingBodyGrammar"),
        "END",
        "WHILE",
        Ref("SingleIdentifierGrammar", optional=True),
    )


class ScriptingLoopStatementSegment(BaseSegment):
    """A `LOOP ... END LOOP` statement.

    https://docs.databricks.com/aws/en/sql/language-manual/control-flow/loop-stmt
    """

    type = "scripting_loop_statement"
    match_grammar = Sequence(
        Ref("ScriptingLabelGrammar", optional=True),
        "LOOP",
        Ref("ScriptingBodyGrammar"),
        "END",
        "LOOP",
        Ref("SingleIdentifierGrammar", optional=True),
    )


class ScriptingRepeatStatementSegment(BaseSegment):
    """A `REPEAT ... UNTIL ... END REPEAT` statement.

    https://docs.databricks.com/aws/en/sql/language-manual/control-flow/repeat-stmt
    """

    type = "scripting_repeat_statement"
    match_grammar = Sequence(
        Ref("ScriptingLabelGrammar", optional=True),
        "REPEAT",
        Ref("ScriptingBodyGrammar"),
        "UNTIL",
        Ref("ExpressionSegment"),
        "END",
        "REPEAT",
        Ref("SingleIdentifierGrammar", optional=True),
    )


class ScriptingForStatementSegment(BaseSegment):
    """A `FOR ... DO ... END FOR` statement.

    https://docs.databricks.com/aws/en/sql/language-manual/control-flow/for-stmt
    """

    type = "scripting_for_statement"
    match_grammar = Sequence(
        Ref("ScriptingLabelGrammar", optional=True),
        "FOR",
        Sequence(
            Ref("SingleIdentifierGrammar"),
            "AS",
            optional=True,
        ),
        Ref("SelectableGrammar", terminators=[Ref.keyword("DO")]),
        "DO",
        Ref("ScriptingBodyGrammar"),
        "END",
        "FOR",
        Ref("SingleIdentifierGrammar", optional=True),
    )


class ScriptingLeaveStatementSegment(BaseSegment):
    """A `LEAVE label` statement."""

    type = "scripting_leave_statement"
    match_grammar = Sequence("LEAVE", Ref("SingleIdentifierGrammar"))


class ScriptingIterateStatementSegment(BaseSegment):
    """An `ITERATE label` statement."""

    type = "scripting_iterate_statement"
    match_grammar = Sequence("ITERATE", Ref("SingleIdentifierGrammar"))


class ScriptingResignalStatementSegment(BaseSegment):
    """A `RESIGNAL` statement."""

    type = "scripting_resignal_statement"
    match_grammar = Sequence("RESIGNAL")


class ScriptingSignalStatementSegment(BaseSegment):
    """A `SIGNAL` statement.

    https://docs.databricks.com/aws/en/sql/language-manual/control-flow/signal-stmt
    """

    type = "scripting_signal_statement"
    match_grammar = Sequence(
        "SIGNAL",
        OneOf(
            Sequence(
                Ref("SingleIdentifierGrammar"),
                Sequence(
                    "SET",
                    OneOf(
                        Sequence(
                            "MESSAGE_ARGUMENTS",
                            Ref("EqualsSegment"),
                            Ref("ExpressionSegment"),
                        ),
                        Sequence(
                            "MESSAGE_TEXT",
                            Ref("EqualsSegment"),
                            Ref("ExpressionSegment"),
                        ),
                    ),
                    optional=True,
                ),
            ),
            Sequence(
                "SQLSTATE",
                Ref.keyword("VALUE", optional=True),
                Ref("QuotedLiteralSegment"),
                Sequence(
                    "SET",
                    "MESSAGE_TEXT",
                    Ref("EqualsSegment"),
                    Ref("ExpressionSegment"),
                    optional=True,
                ),
            ),
        ),
    )


class ScriptingGetDiagnosticsStatementSegment(BaseSegment):
    """A `GET DIAGNOSTICS` statement.

    https://docs.databricks.com/aws/en/sql/language-manual/control-flow/get-diagnostics-stmt
    """

    type = "scripting_get_diagnostics_statement"
    match_grammar = Sequence(
        "GET",
        "DIAGNOSTICS",
        Sequence(
            "CONDITION",
            Ref("NumericLiteralSegment"),
            optional=True,
        ),
        Delimited(
            Sequence(
                Ref("SingleIdentifierGrammar"),
                Ref("EqualsSegment"),
                OneOf(
                    "MESSAGE_TEXT",
                    "RETURNED_SQLSTATE",
                    "MESSAGE_ARGUMENTS",
                    "CONDITION_IDENTIFIER",
                    "LINE_NUMBER",
                    "TRANSACTION_ACTIVE",
                    "ROW_COUNT",
                ),
            )
        ),
    )


class ScriptingBlockStatementSegment(BaseSegment):
    """A `BEGIN [ATOMIC] ... END` compound statement.

    https://docs.databricks.com/aws/en/sql/language-manual/control-flow/compound-stmt
    """

    type = "scripting_block_statement"
    match_grammar = Sequence(
        Ref("ScriptingLabelGrammar", optional=True),
        "BEGIN",
        Ref.keyword("ATOMIC", optional=True),
        Ref("ScriptingBodyGrammar", optional=True),
        "END",
        Ref("SingleIdentifierGrammar", optional=True),
    )


class ProcedureParameterGrammar(BaseSegment):
    """A parameter of a `CREATE PROCEDURE` statement."""

    type = "procedure_parameter"
    match_grammar = Sequence(
        OneOf("IN", "OUT", "INOUT", optional=True),
        Ref("SingleIdentifierGrammar"),
        Ref("DatatypeSegment"),
        Sequence(
            "DEFAULT",
            Ref("ExpressionSegment"),
            optional=True,
        ),
        Ref("CommentGrammar", optional=True),
    )


class CreateProcedureStatementSegment(BaseSegment):
    """A `CREATE PROCEDURE` statement.

    https://docs.databricks.com/aws/en/sql/language-manual/sql-ref-syntax-ddl-create-procedure
    """

    type = "create_procedure_statement"
    match_grammar = Sequence(
        "CREATE",
        Ref("OrReplaceGrammar", optional=True),
        "PROCEDURE",
        Ref("IfNotExistsGrammar", optional=True),
        Ref("ObjectReferenceSegment"),
        Bracketed(
            Delimited(Ref("ProcedureParameterGrammar"), optional=True),
        ),
        AnyNumberOf(
            Sequence("LANGUAGE", "SQL"),
            Sequence("SQL", "SECURITY", OneOf("INVOKER", "DEFINER")),
            Sequence("NOT", "DETERMINISTIC"),
            Ref("CommentGrammar"),
            Sequence(
                "DEFAULT",
                "COLLATION",
                Ref("SingleIdentifierGrammar"),
            ),
            Sequence("MODIFIES", "SQL", "DATA"),
        ),
        "AS",
        Ref("StatementSegment"),
    )


class DropProcedureStatementSegment(BaseSegment):
    """A `DROP PROCEDURE` statement."""

    type = "drop_procedure_statement"
    match_grammar = Sequence(
        "DROP",
        "PROCEDURE",
        Ref("IfExistsGrammar", optional=True),
        Ref("ObjectReferenceSegment"),
    )


class CallStatementSegment(BaseSegment):
    """A `CALL` statement.

    https://docs.databricks.com/aws/en/sql/language-manual/sql-ref-syntax-aux-call
    """

    type = "call_statement"
    match_grammar = Sequence("CALL", Ref("FunctionSegment"))


class StatementSegment(sparksql.StatementSegment):
    """Overriding StatementSegment to allow for additional segment parsing."""

    match_grammar = (
        sparksql.StatementSegment.match_grammar.copy(
            # Databricks has its own, fuller, SQL function statement.
            remove=[Ref("CreateSqlFunctionStatementSegment")],
            # Segments defined in Databricks SQL dialect
            insert=[
                Ref("CreateGroupStatementSegment"),
                Ref("DropGroupStatementSegment"),
                Ref("DenyStatementSegment"),
                Ref("GrantOnShareStatementSegment"),
                Ref("RevokeOnShareStatementSegment"),
                Ref("MsckRepairPrivilegesStatementSegment"),
                Ref("SetRecipientStatementSegment"),
                Ref("ScriptingBlockStatementSegment"),
                Ref("ScriptingDeclareStatementSegment"),
                Ref("ScriptingIfStatementSegment"),
                Ref("ScriptingCaseStatementSegment"),
                Ref("ScriptingWhileStatementSegment"),
                Ref("ScriptingLoopStatementSegment"),
                Ref("ScriptingRepeatStatementSegment"),
                Ref("ScriptingForStatementSegment"),
                Ref("ScriptingLeaveStatementSegment"),
                Ref("ScriptingIterateStatementSegment"),
                Ref("ScriptingResignalStatementSegment"),
                Ref("ScriptingSignalStatementSegment"),
                Ref("ScriptingGetDiagnosticsStatementSegment"),
                Ref("CreateProcedureStatementSegment"),
                Ref("DropProcedureStatementSegment"),
                Ref("CallStatementSegment"),
                # Unity Catalog
                Ref("AlterCatalogStatementSegment"),
                Ref("CreateCatalogStatementSegment"),
                Ref("AlterConnectionStatementSegment"),
                Ref("AlterExternalLocationStatementSegment"),
                Ref("AlterCredentialStatementSegment"),
                Ref("AlterGroupStatementSegment"),
                Ref("AlterStreamingTableStatementSegment"),
                Ref("AlterRecipientStatementSegment"),
                Ref("AlterProviderStatementSegment"),
                Ref("AlterShareStatementSegment"),
                Ref("DropCatalogStatementSegment"),
                Ref("AlterVolumeStatementSegment"),
                Ref("CreateVolumeStatementSegment"),
                Ref("CreateRecipientStatementSegment"),
                Ref("CreateShareStatementSegment"),
                Ref("DropConnectionStatementSegment"),
                Ref("DropRecipientStatementSegment"),
                Ref("DropShareStatementSegment"),
                Ref("DropVolumeStatementSegment"),
                Ref("CreateDatabaseStatementSegment"),
                Ref("SetTimeZoneStatementSegment"),
                Ref("OptimizeTableStatementSegment"),
                Ref("FsckRepairTableStatementSegment"),
                Ref("ReorgTableStatementSegment"),
                Ref("CacheSelectStatementSegment"),
                Ref("CreateBloomfilterIndexStatementSegment"),
                Ref("DropBloomFilterIndexStatementSegment"),
                Ref("UndropStatementSegment"),
                Ref("SyncStatementSegment"),
                Ref("AnalyzeStorageMetricsStatementSegment"),
                Ref("AnalyzeDropStatisticsStatementSegment"),
                Ref("CopyIntoTableStatementSegment"),
                Ref("ListStatementSegment"),
                Ref("CreateDatabricksFunctionStatementSegment"),
                Ref("CreateTableCloneStatementSegment"),
                Ref("FunctionParameterListGrammarWithComments"),
                Ref("DeclareOrReplaceVariableStatementSegment"),
                Ref("CommentOnStatementSegment"),
                Ref("TagStatementSegment"),
                Ref("UnsetTagStatementSegment"),
                # Notebook grammar
                Ref("MagicCellStatementSegment"),
                # Databricks - Delta Live Tables
                Ref("ApplyChangesIntoStatementSegment"),
                Ref("CreateFlowStatementSegment"),
                Ref("CreateMaterializedViewStatementSegment"),
            ],
        )
        .copy(
            # Ahead of the generic ALTER VIEW, which also accepts `MATERIALIZED`,
            # so the clauses both statements share parse as the specialised one.
            insert=[Ref("AlterMaterializedViewStatementSegment")],
            before=Ref("AlterViewStatementSegment"),
        )
        .copy(
            # Ahead of the generic USE, which would read a bare `USE CATALOG` as a
            # database named `catalog`.
            insert=[Ref("UseCatalogStatementSegment")],
            before=Ref("UseStatementSegment"),
        )
    )


class ScriptingStatementSegment(StatementSegment):
    """A statement inside a script.

    `SET name = value` assigns to a variable here. A `SET` which can't be that
    (e.g. of a dotted config property) is still a `SetStatementSegment`.
    """

    match_grammar = StatementSegment.match_grammar.copy(
        # First, since the first of two equally long matches is taken.
        insert=[Ref("ScriptingSetStatementSegment")],
        at=0,
    )


class FunctionParameterListGrammarWithComments(BaseSegment):
    """The parameters for a function ie. `(column type COMMENT 'comment')`."""

    type = "function_parameter_list_with_comments"

    match_grammar: Matchable = Bracketed(
        Delimited(
            Sequence(
                Ref("FunctionParameterGrammar"),
                AnyNumberOf(
                    Sequence(
                        "DEFAULT",
                        OneOf(Ref("LiteralGrammar"), Ref("FunctionSegment")),
                        optional=True,
                    ),
                    Ref("CommentClauseSegment", optional=True),
                ),
            ),
            optional=True,
        ),
    )


class FunctionDefinitionGrammar(ansi.FunctionDefinitionGrammar):
    """This is the body of a `CREATE FUNCTION AS` statement."""

    match_grammar = Sequence(
        AnyNumberOf(
            Sequence(
                "LANGUAGE",
                OneOf(Ref.keyword("SQL"), Ref.keyword("PYTHON")),
                optional=True,
            ),
            Sequence(
                OneOf("DETERMINISTIC", Sequence("NOT", "DETERMINISTIC")),
                optional=True,
            ),
            Ref("CommentClauseSegment", optional=True),
            Sequence(
                OneOf(Sequence("CONTAINS", "SQL"), Sequence("READS", "SQL", "DATA")),
                optional=True,
            ),
            Sequence(
                OneOf(
                    Sequence(
                        "AS",
                        OneOf(
                            Ref("DoubleQuotedUDFBody"),
                            Ref("SingleQuotedUDFBody"),
                            Ref("DollarQuotedUDFBody"),
                            Bracketed(
                                OneOf(
                                    Ref("ExpressionSegment"),
                                    Ref("SelectStatementSegment"),
                                )
                            ),
                        ),
                    ),
                    Sequence(
                        "RETURN",
                        OneOf(
                            Ref("SetExpressionSegment"),
                            Ref("ExpressionSegment"),
                            Ref("SelectStatementSegment"),
                            Ref("WithCompoundStatementSegment"),
                        ),
                    ),
                )
            ),
        )
    )


class CreateDatabricksFunctionStatementSegment(BaseSegment):
    """A `CREATE FUNCTION` statement.

    https://docs.databricks.com/en/sql/language-manual/sql-ref-syntax-ddl-create-sql-function.html
    """

    type = "create_sql_function_statement"

    match_grammar: Matchable = Sequence(
        "CREATE",
        Ref("OrReplaceGrammar", optional=True),
        Ref("TemporaryGrammar", optional=True),
        "FUNCTION",
        Ref("IfNotExistsGrammar", optional=True),
        Ref("FunctionNameSegment"),
        Ref("FunctionParameterListGrammarWithComments"),
        Sequence(
            "RETURNS",
            OneOf(
                Ref("DatatypeSegment"),
                Sequence(
                    "TABLE",
                    Sequence(
                        Bracketed(
                            Delimited(
                                Sequence(
                                    Ref("ColumnReferenceSegment"),
                                    Ref("DatatypeSegment"),
                                    Ref("CommentGrammar", optional=True),
                                ),
                            ),
                        ),
                        optional=True,
                    ),
                ),
            ),
            optional=True,
        ),
        Ref("FunctionDefinitionGrammar"),
    )


class NamedArgumentSegment(BaseSegment):
    """Named argument to a function.

    https://docs.databricks.com/en/sql/language-manual/sql-ref-function-invocation.html#named-parameter-invocation
    """

    type = "named_argument"
    match_grammar = Sequence(
        Ref("VariableNameIdentifierSegment"),
        Ref("RightArrowSegment"),
        Ref("ExpressionSegment"),
    )


class AliasExpressionSegment(sparksql.AliasExpressionSegment):
    """A reference to an object with an `AS` clause.

    The optional AS keyword allows both implicit and explicit aliasing.
    Note also that it's possible to specify just column aliases without aliasing the
    table as well:
    .. code-block:: sql

        SELECT * FROM VALUES (1,2) as t (a, b);
        SELECT * FROM VALUES (1,2) as (a, b);
        SELECT * FROM VALUES (1,2) as t;

    Note that in Spark SQL, identifiers are quoted using backticks (`my_table`) rather
    than double quotes ("my_table"). Quoted identifiers are allowed in aliases, but
    unlike ANSI which allows single quoted identifiers ('my_table') in aliases, this is
    not allowed in Spark and so the definition of this segment must depart from ANSI.
    It differs from the SparkSQL segment in also excluding `FOR`, so that the
    anonymous form of `PIVOT (agg FOR col IN (...))` is not read as an alias.
    """

    match_grammar = Sequence(
        Indent,
        OneOf(
            # An explicit alias may be any identifier except the words the
            # reference reserves as table aliases, even when it shares its
            # name with a following clause (`AS PIVOT`, `AS KEYS`).
            Sequence(
                Ref("AsAliasOperatorSegment"),
                OneOf(
                    # maybe table alias and column aliases
                    Sequence(
                        Ref("SingleIdentifierGrammar", optional=True),
                        Bracketed(Ref("SingleIdentifierListSegment")),
                    ),
                    # just a table alias
                    Ref("SingleIdentifierGrammar"),
                    exclude=OneOf(
                        "LATERAL",
                        Ref("JoinTypeKeywords"),
                        "FROM",
                        "FOR",
                    ),
                ),
            ),
            # An implicit alias must not consume a following clause keyword.
            OneOf(
                # maybe table alias and column aliases
                Sequence(
                    Ref("SingleIdentifierGrammar", optional=True),
                    Bracketed(Ref("SingleIdentifierListSegment")),
                ),
                # just a table alias
                Ref("SingleIdentifierGrammar"),
                exclude=OneOf(
                    "LATERAL",
                    Ref("JoinTypeKeywords"),
                    "WINDOW",
                    "PIVOT",
                    "KEYS",
                    "FROM",
                    "FOR",
                ),
            ),
        ),
        Dedent,
    )


class ColumnConstraintSegment(ansi.ColumnConstraintSegment):
    """A column constraint, e.g. for CREATE TABLE or ALTER TABLE.

    https://docs.databricks.com/en/sql/language-manual/sql-ref-syntax-ddl-create-table-constraint.html
    """

    match_grammar = Sequence(
        Sequence(
            "CONSTRAINT",
            Ref("ObjectReferenceSegment"),
            optional=True,
        ),
        OneOf(
            Sequence(
                Ref("PrimaryKeyGrammar"),
                Ref("ConstraintOptionGrammar", optional=True),
            ),
            Sequence(
                Ref("ForeignKeyGrammar", optional=True),
                "REFERENCES",
                Ref("TableReferenceSegment"),
                Ref("BracketedColumnReferenceListGrammar", optional=True),
                OneOf(
                    Ref("ForeignKeyOptionGrammar"),
                    Ref("ConstraintOptionGrammar"),
                    optional=True,
                ),
            ),
        ),
    )


class CreateTableUsingStatementSegment(sparksql.CreateTableStatementSegment):
    """A `CREATE TABLE [USING]` statement.

    https://docs.databricks.com/en/sql/language-manual/sql-ref-syntax-ddl-create-table-using.html
    """

    type = "create_table_using_statement"

    match_grammar = Sequence(
        OneOf(
            Sequence(
                Sequence(
                    "CREATE",
                    "OR",
                    optional=True,
                ),
                "REPLACE",
                "TABLE",
            ),
            Sequence(
                "CREATE",
                Ref.keyword("EXTERNAL", optional=True),
                "TABLE",
                Ref("IfNotExistsGrammar", optional=True),
            ),
        ),
        Ref("TableReferenceSegment"),
        Ref("TableSpecificationSegment", optional=True),
        Sequence(
            "USING",
            Ref("DataSourceSegment"),
            optional=True,
        ),
        AnyNumberOf(Ref("TableClausesSegment")),
        Sequence(
            "AS",
            OneOf(
                Ref("SelectStatementSegment"),
                Ref("ValuesClauseSegment"),
            ),
            optional=True,
        ),
    )


class CreateTableCloneStatementSegment(BaseSegment):
    """A create table clone statement.

    https://docs.databricks.com/aws/en/sql/language-manual/delta-clone
    """

    type = "create_table_clone_statement"

    match_grammar = Sequence(
        OneOf(
            Sequence(
                Sequence(
                    "CREATE",
                    "OR",
                    optional=True,
                ),
                "REPLACE",
                "TABLE",
            ),
            Sequence(
                "CREATE",
                "TABLE",
                Ref("IfNotExistsGrammar", optional=True),
            ),
        ),
        Ref("TableReferenceSegment"),
        OneOf("SHALLOW", "DEEP", optional=True),
        "CLONE",
        Ref("TableReferenceSegment"),
        Ref("TablePropertiesGrammar", optional=True),
        Ref("LocationGrammar", optional=True),
    )


class TableSpecificationSegment(BaseSegment):
    """A table specification, e.g. for CREATE TABLE or ALTER TABLE.

    https://docs.databricks.com/en/sql/language-manual/sql-ref-syntax-ddl-create-table-spec.html
    """

    type = "table_specification_segment"

    match_grammar = Bracketed(
        Delimited(
            Sequence(
                Ref("ColumnReferenceSegment"),
                Ref("DatatypeSegment"),
                AnyNumberOf(
                    Ref("ColumnPropertiesSegment"),
                ),
            ),
        ),
    )


class ColumnPropertiesSegment(BaseSegment):
    """Properties for a column in a table specification.

    https://docs.databricks.com/en/sql/language-manual/sql-ref-syntax-ddl-create-table-spec.html
    """

    type = "column_properties_segment"

    match_grammar = OneOf(
        Ref("NotNullGrammar"),
        Ref("ColumnGeneratedGrammar"),
        Sequence(
            "DEFAULT",
            Ref("ColumnConstraintDefaultGrammar"),
        ),
        Ref("CollateGrammar"),
        Ref("CommentGrammar"),
        Ref("ColumnConstraintSegment"),
        Ref("MaskStatementSegment"),
    )


class TableClausesSegment(BaseSegment):
    """Clauses for a table specification.

    https://docs.databricks.com/en/sql/language-manual/sql-ref-syntax-ddl-create-table-spec.html
    """

    type = "table_clauses_segment"

    match_grammar = OneOf(
        Ref("PartitionClauseSegment"),
        Ref("TableClusterByClauseSegment"),
        Ref("LocationWithCredentialGrammar"),
        Ref("OptionsGrammar"),
        Ref("CommentGrammar"),
        Ref("TablePropertiesGrammar"),
        Sequence(
            "WITH",
            Ref("RowFilterClauseGrammar"),
        ),
    )


class DeclareOrReplaceVariableStatementSegment(BaseSegment):
    """A `DECLARE [OR REPLACE] VARIABLE` statement.

    https://docs.databricks.com/en/sql/language-manual/sql-ref-syntax-ddl-declare-variable.html
    """

    type = "declare_or_replace_variable_statement"
    match_grammar = Sequence(
        Ref.keyword("DECLARE"),
        Ref("OrReplaceGrammar", optional=True),
        Ref.keyword("VARIABLE", optional=True),
        Delimited(Ref("SingleIdentifierGrammar")),  # Variable names
        Ref("DatatypeSegment", optional=True),  # Variable type
        Sequence(
            OneOf("DEFAULT", Ref("EqualsSegment")),
            Ref("ExpressionSegment"),
            optional=True,
        ),
    )


class CommentOnStatementSegment(BaseSegment):
    """`COMMENT ON` statement.

    https://docs.databricks.com/en/sql/language-manual/sql-ref-syntax-ddl-comment.html
    """

    type = "comment_clause"

    match_grammar = Sequence(
        "COMMENT",
        "ON",
        OneOf(
            Sequence(
                "CATALOG",
                Ref("CatalogReferenceSegment"),
            ),
            Sequence(
                OneOf("DATABASE", "SCHEMA"),
                Ref("DatabaseReferenceSegment"),
            ),
            Sequence(
                "TABLE",
                Ref("TableReferenceSegment"),
            ),
            Sequence(
                "VOLUME",
                Ref("VolumeReferenceSegment"),
            ),
            Sequence(
                "COLUMN",
                Ref("ColumnReferenceSegment"),
            ),
            # TODO: Split out individual items if they have references
            Sequence(
                OneOf(
                    "CONNECTION",
                    "PROVIDER",
                    "RECIPIENT",
                    "SHARE",
                ),
                Ref("ObjectReferenceSegment"),
            ),
        ),
        "IS",
        OneOf(Ref("QuotedLiteralSegment"), "NULL"),
    )


class FunctionNameSegment(BaseSegment):
    """Function name, including any prefix bits, e.g. project or schema."""

    type = "function_name"
    match_grammar: Matchable = Sequence(
        # Project name, schema identifier, etc.
        AnyNumberOf(
            Sequence(
                OneOf(
                    Ref("SingleIdentifierGrammar"),
                    Ref("IdentifierClauseSegment"),
                ),
                Ref("DotSegment"),
            ),
            terminators=[Ref("BracketedSegment")],
        ),
        # Base function name. `TABLE(...)` is a table argument, not a function
        # call, and Databricks' function names would otherwise accept it.
        OneOf(
            Ref(
                "FunctionNameIdentifierSegment",
                terminators=[Ref("BracketedSegment")],
                exclude=Ref.keyword("TABLE"),
            ),
            Ref("IdentifierClauseSegment"),
        ),
        allow_gaps=False,
    )


class MagicCellStatementSegment(BaseSegment):
    """Treat -- MAGIC %md/py/sh/... Cells as their own segments.

    N.B. This is a workaround, to make databricks notebooks
    with leading parsable by sqlfluff.

    https://learn.microsoft.com/en-us/azure/databricks/notebooks/notebooks-code#language-magic
    """

    type = "magic_cell_segment"
    match_grammar = Sequence(
        Ref("NotebookStart", optional=True),
        OneOf(
            Sequence(
                # A cell opens with the magic directive either alone on its
                # line (`-- MAGIC %md`) or with content after it
                # (`-- MAGIC %md # Title`). Both may be followed by further
                # `-- MAGIC` lines: the directive only names the language, it
                # does not say how many lines the cell has. A later line may
                # itself start with `%` (an `%md` cell quoting `%pip`, for
                # example) without opening another cell, so directive-shaped
                # lines are body text too.
                OneOf(
                    Ref("MagicStartGrammar"),
                    Ref("MagicSingleLineGrammar"),
                    optional=True,
                ),
                AnyNumberOf(
                    OneOf(
                        Ref("MagicLineGrammar"),
                        Ref("MagicSingleLineGrammar"),
                        Ref("MagicStartGrammar"),
                    ),
                    optional=True,
                ),
            ),
            # One `bare_magic_cell` token per line (see the lexer subdivider).
            AnyNumberOf(
                OneOf(
                    Ref("BareMagicCellGrammar"),
                    Ref("NotebookStartBareMagicCellGrammar"),
                )
            ),
        ),
        terminators=[Ref("CommandCellSegment", optional=True)],
        reset_terminators=True,
    )


class ParameterizedSegment(BaseSegment):
    """Databricks named parameters to prevent SQL Injection.

    Supports both colon-based (:param) and pipeline (${param}) parameters:
    - Colon syntax:
      https://docs.databricks.com/aws/en/jobs/parameter-use
    - Pipeline syntax:
      https://docs.databricks.com/en/delta-live-tables/parameters.html
    """

    type = "parameterized_expression"
    match_grammar = OneOf(
        # Colon-based parameters: :param_name
        Sequence(
            Ref("ColonPrefixSegment"),
            OneOf(
                Ref("NakedIdentifierSegment"),
                Ref("BackQuotedIdentifierSegment"),
            ),
            allow_gaps=False,
        ),
        # Pipeline parameters: ${param_name}
        Ref("PipelineParameterSegment"),
    )


class SetVariableStatementSegment(BaseSegment):
    """A `SET VARIABLE` statement used to set session variables.

    https://docs.databricks.com/en/sql/language-manual/sql-ref-syntax-aux-set-variable.html
    """

    type = "set_variable_statement"

    # set var v1=val, v2=val2;
    set_kv_pair = Sequence(
        Delimited(
            Sequence(
                Ref("VariableNameIdentifierSegment"),
                Ref("EqualsSegment"),
                OneOf("DEFAULT", OptionallyBracketed(Ref("ExpressionSegment"))),
            ),
        )
    )
    # set var (v1,v2) = (values(100,200))
    set_bracketed = Sequence(
        Bracketed(
            Delimited(Ref("VariableNameIdentifierSegment")),
        ),
        Ref("EqualsSegment"),
        Bracketed(
            OneOf(
                Ref("SelectStatementSegment"),
                Ref("ValuesClauseSegment"),
            )
        ),
    )

    match_grammar = Sequence(
        "SET",
        OneOf(
            "VAR",
            "VARIABLE",
        ),
        OneOf(
            set_kv_pair,
            set_bracketed,
        ),
        allow_gaps=True,
    )


class ScriptingSetStatementSegment(BaseSegment):
    """A `SET` statement which assigns to variables inside a script.

    Here `VAR` is optional. Outside a script, a `SET` without it is parsed by
    `SetStatementSegment`, whose value is a config value and not an expression.

    https://docs.databricks.com/aws/en/sql/language-manual/sql-ref-syntax-aux-set-variable
    """

    type = "set_variable_statement"

    match_grammar = Sequence(
        "SET",
        OneOf(
            SetVariableStatementSegment.set_kv_pair,
            SetVariableStatementSegment.set_bracketed,
        ),
    )


class CDCSpecificationSegment(BaseSegment):
    """The segment shared by APPLY CHANGES INTO and CREATE FLOW...AUTO CDC INTO.

    Used for specifying the data location and rules for ingesting a CDC data source
    """

    type = "cdc_specification_segment"

    match_grammar = Sequence(
        Ref("FromClauseSegment"),
        Sequence(
            "KEYS",
            Indent,
            Ref("BracketedColumnReferenceListGrammar"),
            Dedent,
        ),
        Sequence("IGNORE", "NULL", "UPDATES", optional=True),
        Ref("WhereClauseSegment", optional=True),
        AnyNumberOf(
            Sequence(
                "APPLY",
                "AS",
                OneOf("DELETE", "TRUNCATE"),
                "WHEN",
                Ref("ColumnReferenceSegment"),
                Ref("EqualsSegment"),
                Ref("QuotedLiteralSegment"),
            ),
            # NB: Setting max_times to allow for one instance
            #     of DELETE and TRUNCATE at most
            max_times=2,
        ),
        Sequence(
            "SEQUENCE",
            "BY",
            OneOf(Ref("FunctionSegment"), Ref("ColumnReferenceSegment")),
        ),
        Sequence(
            "COLUMNS",
            OneOf(
                Delimited(
                    Ref("ColumnReferenceSegment"),
                ),
                Sequence(
                    Ref("StarSegment"),
                    "EXCEPT",
                    Ref("BracketedColumnReferenceListGrammar"),
                ),
            ),
            optional=True,
        ),
        Sequence(
            "STORED",
            "AS",
            "SCD",
            "TYPE",
            Ref("NumericLiteralSegment"),
            optional=True,
        ),
        Sequence(
            "TRACK",
            "HISTORY",
            "ON",
            OneOf(
                Delimited(
                    Ref("ColumnReferenceSegment"),
                ),
                Sequence(
                    Ref("StarSegment"),
                    "EXCEPT",
                    Ref("BracketedColumnReferenceListGrammar"),
                ),
            ),
            optional=True,
        ),
    )


class ApplyChangesIntoStatementSegment(BaseSegment):
    """A statement to ingest CDC data into a target table.

    https://docs.databricks.com/workflows/delta-live-tables/delta-live-tables-cdc.html#sql
    """

    type = "apply_changes_into_statement"

    match_grammar = Sequence(
        Sequence(
            "APPLY",
            "CHANGES",
            "INTO",
        ),
        Indent,
        Ref("TableExpressionSegment"),
        Dedent,
        Ref("CDCSpecificationSegment"),
    )


class FlowReferenceSegment(ObjectReferenceSegment):
    """A reference to a flow."""

    type = "flow_reference"


class CreateFlowStatementSegment(BaseSegment):
    """A statement for creating a flow to ingest CDC data into a target table.

    https://docs.databricks.com/aws/en/ldp/flows
    https://docs.databricks.com/aws/en/ldp/developer/ldp-sql-ref-apply-changes-into
    """

    type = "create_flow_statement"

    match_grammar = Sequence(
        Sequence(
            "CREATE",
            "FLOW",
        ),
        Ref("FlowReferenceSegment"),
        Ref("CommentGrammar", optional=True),
        "AS",
        OneOf(
            # AUTO CDC [ONCE] INTO target <cdc spec>
            Sequence(
                "AUTO",
                "CDC",
                Ref.keyword("ONCE", optional=True),
                "INTO",
                Indent,
                Ref("TableReferenceSegment"),
                Dedent,
                Ref("CDCSpecificationSegment"),
            ),
            # INSERT [ONCE] INTO [ONCE] target BY NAME
            # [REPLACE USING (...) SEQUENCE BY col]
            # query -- an append flow, which is how a pipeline points several
            # sources at one streaming table.
            #
            # The reference page writes `INSERT [ONCE] INTO`, while the flow
            # examples and backfill pages write `INSERT INTO ONCE`. Both
            # spellings are in the Databricks documentation, so both parse.
            Sequence(
                "INSERT",
                # The target is spelled out in each alternative rather than
                # factored out after an optional ONCE. A table may itself be
                # named `once`, and a trailing optional keyword would consume
                # it before the target was tried, making a valid append flow
                # unparsable.
                # BY NAME is repeated inside each alternative rather than
                # factored out after the OneOf. OneOf takes the longest local
                # match, so for a target named `once` the INTO ONCE branch
                # would otherwise win by consuming one token more and then
                # strand the rest of the statement.
                OneOf(
                    Sequence(
                        "ONCE",
                        "INTO",
                        Indent,
                        Ref("TableReferenceSegment"),
                        Dedent,
                        "BY",
                        "NAME",
                    ),
                    Sequence(
                        "INTO",
                        "ONCE",
                        Indent,
                        Ref("TableReferenceSegment"),
                        Dedent,
                        "BY",
                        "NAME",
                    ),
                    Sequence(
                        "INTO",
                        Indent,
                        Ref("TableReferenceSegment"),
                        Dedent,
                        "BY",
                        "NAME",
                    ),
                ),
                Sequence(
                    "REPLACE",
                    "USING",
                    Ref("BracketedColumnReferenceListGrammar"),
                    "SEQUENCE",
                    "BY",
                    Ref("ColumnReferenceSegment"),
                    optional=True,
                ),
                Ref("SelectableGrammar"),
            ),
        ),
    )


class FlowClauseSegment(BaseSegment):
    """A flow declared inline on a pipeline streaming table.

    https://docs.databricks.com/aws/en/ldp/developer/ldp-sql-ref-create-streaming-table
    """

    type = "flow_clause"

    match_grammar = Sequence(
        "FLOW",
        Indent,
        OneOf(
            # FLOW INSERT [ONCE] BY NAME query
            Sequence(
                "INSERT",
                Ref.keyword("ONCE", optional=True),
                "BY",
                "NAME",
                Ref("SelectableGrammar"),
            ),
            # FLOW AUTO CDC <cdc spec>. The target is the table itself, so
            # there is no INTO here, unlike the standalone CREATE FLOW form.
            Sequence(
                "AUTO",
                "CDC",
                Ref("CDCSpecificationSegment"),
            ),
            # FLOW REPLACE WHERE predicate BY NAME query
            Sequence(
                "REPLACE",
                "WHERE",
                Ref("ExpressionSegment"),
                "BY",
                "NAME",
                Ref("SelectableGrammar"),
            ),
            # FLOW REPLACE USING ( column_name [, ...] )
            #   SEQUENCE BY sequence_column BY NAME query
            #
            # The list and its SEQUENCE BY column are bound as a pair: the
            # reference defines replace_using_spec with both, and accepting
            # them independently is the defect #8509 shipped for the
            # standalone statement.
            Sequence(
                "REPLACE",
                "USING",
                Ref("BracketedColumnReferenceListGrammar"),
                "SEQUENCE",
                "BY",
                Ref("ColumnReferenceSegment"),
                "BY",
                "NAME",
                Ref("SelectableGrammar"),
            ),
        ),
        Dedent,
    )
