"""The SAP HANA dialect.

This covers queries, data manipulation and the core data definition statements.
SQLScript (procedures, functions, triggers and anonymous blocks) and most of the
system administration statements aren't supported yet.

https://help.sap.com/docs/SAP_HANA_PLATFORM/4fe29514fd584807ac9f2a04f6754767/b4b0eec1968f41a099c828a4a6c8ca0f.html
"""

from sqlfluff.core.dialects import load_raw_dialect
from sqlfluff.core.parser import (
    AnyNumberOf,
    AnySetOf,
    BaseSegment,
    Bracketed,
    CodeSegment,
    CommentSegment,
    Conditional,
    Dedent,
    Delimited,
    IdentifierSegment,
    Indent,
    LiteralKeywordSegment,
    LiteralSegment,
    Matchable,
    MultiStringParser,
    Nothing,
    OneOf,
    OptionallyBracketed,
    ParseMode,
    Ref,
    RegexLexer,
    RegexParser,
    SegmentGenerator,
    Sequence,
    StringLexer,
    StringParser,
    SymbolSegment,
    WordSegment,
)
from sqlfluff.dialects import dialect_ansi as ansi
from sqlfluff.dialects.dialect_hana_keywords import (
    RESERVED_KEYWORDS,
    UNRESERVED_KEYWORDS,
)

ansi_dialect = load_raw_dialect("ansi")

hana_dialect = ansi_dialect.copy_as(
    "hana",
    formatted_name="SAP HANA",
    docstring="""**Default Casing**: ``UPPERCASE``

**Quotes**: String Literals: ``''``, Identifiers: ``""``

The dialect for `SAP HANA <https://www.sap.com/products/data-cloud/hana.html>`_.

This covers queries, data manipulation and the core data definition statements.
SQLScript isn't supported yet.""",
)

hana_dialect.sets("reserved_keywords").clear()
hana_dialect.sets("reserved_keywords").update(RESERVED_KEYWORDS)
hana_dialect.sets("unreserved_keywords").difference_update(RESERVED_KEYWORDS)
hana_dialect.sets("unreserved_keywords").update(UNRESERVED_KEYWORDS)

hana_dialect.sets("bare_functions").update(
    [
        "CURRENT_CONNECTION",
        "CURRENT_SCHEMA",
        "CURRENT_TRANSACTION_ISOLATION_LEVEL",
        "CURRENT_USER",
        "CURRENT_UTCDATE",
        "CURRENT_UTCTIME",
        "CURRENT_UTCTIMESTAMP",
        "SESSION_USER",
        "SYSUUID",
    ]
)

hana_dialect.patch_lexer_matchers(
    [
        # `#` isn't a comment marker. It starts the name of a local temporary table.
        RegexLexer(
            "inline_comment",
            r"--[^\n]*",
            CommentSegment,
            segment_kwargs={"trim_start": ("--",)},
        ),
        # Quotes are escaped by doubling them. A backslash has no special meaning,
        # so `'\'` is a complete string. An `N` or `X` prefix is part of the constant.
        RegexLexer(
            "single_quote",
            r"[nNxX]?'([^']|'')*'",
            CodeSegment,
            segment_kwargs={
                "quoted_value": (r"[nNxX]?'((?:[^']|'')*)'", 1),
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
        # Identifiers can contain `#` and `$`.
        RegexLexer("word", r"[0-9a-zA-Z_#][0-9a-zA-Z_#$]*", WordSegment),
    ]
)

hana_dialect.insert_lexer_matchers(
    [StringLexer("right_arrow", "=>", CodeSegment)],
    before="equals",
)

hana_dialect.insert_lexer_matchers(
    [
        RegexLexer(
            "hexadecimal_literal",
            r"0x[\da-fA-F]+(?![\w#$])",
            LiteralSegment,
            segment_kwargs={"type": "numeric_literal"},
        ),
    ],
    before="numeric_literal",
)

hana_dialect.add(
    RightArrowSegment=StringParser("=>", SymbolSegment, type="right_arrow"),
    # The search functions which take a regular expression, and which separate
    # their arguments with keywords rather than commas.
    RegexpFunctionNameIdentifierSegment=MultiStringParser(
        [
            "LOCATE_REGEXPR",
            "OCCURRENCES_REGEXPR",
            "REPLACE_REGEXPR",
            "SUBSTR_REGEXPR",
            "SUBSTRING_REGEXPR",
        ],
        CodeSegment,
        type="function_name_identifier",
    ),
    # The JSON functions which have options after their arguments.
    JsonFunctionNameIdentifierSegment=MultiStringParser(
        ["JSON_QUERY", "JSON_TABLE", "JSON_VALUE"],
        CodeSegment,
        type="function_name_identifier",
    ),
    JsonWrapperGrammar=Sequence(
        OneOf(
            "WITHOUT",
            Sequence("WITH", OneOf("CONDITIONAL", "UNCONDITIONAL", optional=True)),
        ),
        Ref.keyword("ARRAY", optional=True),
        "WRAPPER",
    ),
    JsonOnEmptyOrErrorGrammar=Sequence(
        OneOf(
            "ERROR",
            "NULL",
            Sequence("EMPTY", OneOf("ARRAY", "OBJECT")),
            Sequence("DEFAULT", Ref("ExpressionSegment")),
        ),
        "ON",
        OneOf("EMPTY", "ERROR"),
    ),
    # The type which a column has in the column store, or in the ABAP dictionary. Both
    # follow the SQL type, and are in the definitions which the database generates.
    InternalDatatypeIdentifierSegment=RegexParser(
        r"(CS|DDIC)_[A-Z0-9_]+", CodeSegment, type="data_type_identifier"
    ),
    UnknownSegment=StringParser(
        "unknown", LiteralKeywordSegment, type="boolean_literal"
    ),
    SignedNumericLiteralGrammar=OneOf(
        Ref("NumericLiteralSegment"),
        Ref("QualifiedNumericLiteralSegment"),
    ),
    OnOffGrammar=OneOf("ON", "OFF"),
    TopClauseGrammar=Sequence(
        "TOP",
        OneOf(
            Ref("NumericLiteralSegment"),
            Ref("BindVariableSegment"),
            Ref("ParameterSegment"),
        ),
    ),
    WaitNowaitGrammar=OneOf(
        Sequence("WAIT", Ref("NumericLiteralSegment")),
        "NOWAIT",
    ),
    # The part of the application time to change, for UPDATE and DELETE.
    PortionOfTimeGrammar=Sequence(
        "FOR",
        "PORTION",
        "OF",
        "APPLICATION_TIME",
        "FROM",
        Ref("ExpressionSegment"),
        "TO",
        Ref("ExpressionSegment"),
    ),
    JoinCardinalityGrammar=Sequence(
        OneOf("MANY", Sequence(Ref.keyword("EXACT", optional=True), "ONE")),
        "TO",
        OneOf("MANY", Sequence(Ref.keyword("EXACT", optional=True), "ONE")),
    ),
    # The clauses which can only follow a complete query.
    QueryEndClauseGrammar=OneOf(
        Ref("ForUpdateClauseSegment"),
        Ref("ForJsonXmlClauseSegment"),
        Ref("TemporalQuerySegment"),
        Ref("CollationClauseSegment"),
        Ref("HintClauseSegment"),
    ),
    # Makes an INSERT fail rather than wait for a lock.
    WithNowaitGrammar=Sequence("WITH", "NOWAIT"),
    # The rows to write, for INSERT, UPSERT and REPLACE.
    InsertSourceGrammar=OneOf(
        # As in the ANSI INSERT, the column list isn't just made optional, because a
        # query can be bracketed too.
        Ref("SelectableGrammar"),
        Sequence(
            Indent,
            Ref("BracketedColumnReferenceListGrammar"),
            Dedent,
            Ref("SelectableGrammar"),
        ),
    ),
    OnlineGrammar=Sequence("ONLINE", Ref.keyword("PREFERRED", optional=True)),
    IndexTreeTypeGrammar=OneOf("BTREE", "CPBTREE"),
    IndexInvertedTypeGrammar=Sequence(
        "INVERTED",
        OneOf("HASH", "VALUE", "INDIVIDUAL", optional=True),
    ),
    LoadUnitGrammar=Sequence(OneOf("COLUMN", "PAGE", "DEFAULT"), "LOADABLE"),
    PersistentMemoryGrammar=Sequence(
        "PERSISTENT",
        "MEMORY",
        OneOf("ON", "OFF", "DEFAULT"),
        OneOf("IMMEDIATE", "DEFERRED", optional=True),
        Ref.keyword("CASCADE", optional=True),
    ),
    # The reference has a number here, but its examples have a string.
    NumaNodeIndexGrammar=OneOf(
        Ref("NumericLiteralSegment"), Ref("QuotedLiteralSegment")
    ),
    NumaNodeGrammar=Sequence(
        "NUMA",
        "NODE",
        OneOf(
            Bracketed(
                Delimited(
                    Sequence(
                        Ref("NumaNodeIndexGrammar"),
                        Sequence("TO", Ref("NumaNodeIndexGrammar"), optional=True),
                    ),
                ),
            ),
            "NULL",
        ),
        OneOf("IMMEDIATE", "DEFERRED", optional=True),
    ),
    LocationGrammar=Sequence(
        "AT",
        OneOf(
            Sequence(
                OneOf("LOCATION", "LOCATIONS", optional=True),
                OptionallyBracketed(Delimited(Ref("QuotedLiteralSegment"))),
            ),
            # Deprecated, but still supported.
            Sequence(OneOf("ALL", Ref("NumericLiteralSegment")), "LOCATIONS"),
        ),
    ),
    ReplicaModeGrammar=OneOf("SYNCHRONOUS", "ASYNCHRONOUS"),
    ReplicaGrammar=Sequence(
        Ref("ReplicaModeGrammar", optional=True),
        OneOf("COLUMN", "ROW", optional=True),
        "REPLICA",
        Ref("BracketedColumnReferenceListGrammar", optional=True),
        Ref("TablePartitioningClauseSegment", optional=True),
        Ref("LocationGrammar", optional=True),
    ),
    TableGroupGrammar=Sequence(
        "GROUP",
        OneOf(
            Sequence(
                OneOf("TYPE", "SUBTYPE", "NAME"),
                OneOf(Ref("SingleIdentifierGrammar"), Ref("QuotedLiteralSegment")),
            ),
            "LEAD",
        ),
    ),
    ConstraintEnforcementGrammar=AnySetOf(
        Sequence(Ref.keyword("NOT", optional=True), "ENFORCED"),
        Sequence(Ref.keyword("NOT", optional=True), "VALIDATED"),
    ),
    SchemaFlexibilityOptionGrammar=OneOf(
        Sequence(Ref.keyword("NO", optional=True), "RECLAIM"),
        Sequence(
            "DEFAULT", "DATA", "TYPE", OneOf(Ref("DatatypeSegment"), Ref("StarSegment"))
        ),
        Sequence("NO", "DEFAULT", "DATA", "TYPE"),
        Sequence(Ref.keyword("NO", optional=True), "AUTO", "DATA", "TYPE", "PROMOTION"),
    ),
    MaskListGrammar=Bracketed(
        Delimited(
            Sequence(
                Ref("SingleIdentifierGrammar"),
                "USING",
                Ref("ExpressionSegment"),
            ),
        ),
    ),
    WithMaskGrammar=Sequence(
        "WITH",
        Sequence("SESSION", "USER", optional=True),
        "MASK",
        Ref("MaskListGrammar"),
    ),
    # The parts of a column definition which aren't constraints.
    ColumnAttributeGrammar=OneOf(
        Sequence(Ref.keyword("NOT", optional=True), "HIDDEN"),
        Sequence("MEMORY", "THRESHOLD", OneOf(Ref("NumericLiteralSegment"), "NULL")),
        Sequence(OneOf("ENABLE", "DISABLE"), "SCHEMA", "FLEXIBILITY"),
        Sequence("FUZZY", "SEARCH", "INDEX", Ref("OnOffGrammar")),
        Sequence("FUZZY", "SEARCH", "MODE", OneOf(Ref("QuotedLiteralSegment"), "NULL")),
        Sequence(
            "CLIENTSIDE",
            "ENCRYPTION",
            "ON",
            "WITH",
            Ref("ObjectReferenceSegment"),
            OneOf("RANDOM", "DETERMINISTIC", optional=True),
        ),
        Ref("PersistentMemoryGrammar"),
        Ref("LoadUnitGrammar"),
        Ref("NumaNodeGrammar"),
    ),
    # The options which can follow the columns in CREATE TABLE. Most of them can also
    # be used in ALTER TABLE.
    TableOptionGrammar=OneOf(
        Ref("TablePartitioningClauseSegment"),
        Ref("CommentClauseSegment"),
        Ref("PersistentMemoryGrammar"),
        Ref("LoadUnitGrammar"),
        Ref("NumaNodeGrammar"),
        Ref("TableGroupGrammar"),
        Ref("WithMaskGrammar"),
        Sequence(
            "WITH",
            "SYSTEM",
            "VERSIONING",
            "HISTORY",
            "TABLE",
            Ref("TableReferenceSegment"),
            Sequence(Ref.keyword("NOT", optional=True), "VALIDATED", optional=True),
        ),
        Sequence(
            "WITH",
            "SCHEMA",
            "FLEXIBILITY",
            Bracketed(
                AnyNumberOf(Ref("SchemaFlexibilityOptionGrammar"), min_times=1),
                optional=True,
            ),
        ),
        "LOGGING",
        Sequence(
            "NO",
            "LOGGING",
            Sequence("RETENTION", Ref("NumericLiteralSegment"), optional=True),
        ),
        Sequence(Ref.keyword("NO", optional=True), "AUTO", "MERGE"),
        Sequence("UNLOAD", "PRIORITY", Ref("NumericLiteralSegment")),
        Sequence(
            Sequence(Ref.keyword("NOT", optional=True), "MOVABLE", optional=True),
            Ref("LocationGrammar"),
        ),
        Ref("ReplicaGrammar"),
        Sequence("ON", "COMMIT", OneOf("PRESERVE", "DELETE"), "ROWS"),
        Sequence(
            "UNUSED",
            "RETENTION",
            "PERIOD",
            OptionallyBracketed(Delimited(Ref("NumericLiteralSegment"))),
        ),
        Sequence("RECORD", "COMMIT", "TIMESTAMP"),
    ),
    # The options which can follow the query in CREATE VIEW and ALTER VIEW.
    ViewOptionGrammar=OneOf(
        Ref("WithMaskGrammar"),
        Sequence(
            "WITH",
            Ref.keyword("NO", optional=True),
            "STRUCTURED",
            "PRIVILEGE",
            "CHECK",
        ),
        Sequence("WITH", Ref.keyword("NO", optional=True), "CHECK", "OPTION"),
        Sequence(
            "WITH", Ref.keyword("NO", optional=True), OneOf("DDL", "READ"), "ONLY"
        ),
        Sequence("WITH", Ref("ViewCacheGrammar")),
        Sequence(
            "WITH",
            "EXPRESSION",
            "MACROS",
            Bracketed(
                Delimited(
                    Sequence(
                        Ref("ExpressionSegment"), "AS", Ref("SingleIdentifierGrammar")
                    ),
                ),
            ),
        ),
    ),
    ViewCacheGrammar=Sequence(
        OneOf("STATIC", "DYNAMIC", optional=True),
        "CACHE",
        Sequence("RETENTION", Ref("NumericLiteralSegment"), optional=True),
        Sequence(
            "OF",
            Delimited(Ref("FunctionSegment"), Ref("ColumnReferenceSegment")),
            optional=True,
        ),
        Sequence("FILTER", Ref("ExpressionSegment"), optional=True),
        Ref("LocationGrammar", optional=True),
        Ref.keyword("FORCE", optional=True),
    ),
)

hana_dialect.replace(
    # Unlike ANSI, identifiers can contain `#` and `$`, and can't start with a digit.
    NakedIdentifierSegment=SegmentGenerator(
        lambda dialect: RegexParser(
            r"[A-Z_#][A-Z0-9_#$]*",
            IdentifierSegment,
            type="naked_identifier",
            anti_template=r"^("
            + r"|".join(sorted(dialect.sets("reserved_keywords")))
            + r")$",
            casefold=str.upper,
        )
    ),
    ParameterNameSegment=RegexParser(
        r"\"?[A-Z_][A-Z0-9_#$]*\"?", CodeSegment, type="parameter"
    ),
    BaseExpressionElementGrammar=ansi_dialect.get_grammar(
        "BaseExpressionElementGrammar"
    ).copy(
        insert=[
            Ref("SequenceValueSegment"),
            Ref("BindVariableSegment"),
            Ref("ParameterSegment"),
        ],
        before=Ref("ColumnReferenceSegment"),
    ),
    Expression_D_Potential_Select_Statement_Without_Brackets=ansi_dialect.get_grammar(
        "Expression_D_Potential_Select_Statement_Without_Brackets"
    ).copy(
        insert=[
            Ref("SequenceValueSegment"),
            Ref("BindVariableSegment"),
            Ref("ParameterSegment"),
        ],
        before=Ref("ColumnReferenceSegment"),
    ),
    # ANY, SOME and ALL would otherwise be read as functions in `a = ANY (1, 2)`.
    FunctionNameExclusionGrammar=ansi_dialect.get_grammar(
        "FunctionNameExclusionGrammar"
    ).copy(
        insert=[
            Ref("JsonFunctionNameSegment"),
            Ref("RegexpFunctionNameSegment"),
            Ref.keyword("ALL"),
            Ref.keyword("ANY"),
            Ref.keyword("SOME"),
        ],
    ),
    # The clauses which end a query can also follow one in brackets.
    NonWithSelectableGrammar=ansi_dialect.get_grammar("NonWithSelectableGrammar").copy(
        insert=[
            Sequence(
                Bracketed(Ref("SelectableGrammar")),
                AnyNumberOf(Ref("QueryEndClauseGrammar"), min_times=1),
            ),
        ],
    ),
    BooleanLiteralGrammar=OneOf(
        Ref("TrueSegment"), Ref("FalseSegment"), Ref("UnknownSegment")
    ),
    FrameClauseUnitGrammar=OneOf("ROWS", "RANGE", "GROUPS"),
    # A function with several results needs the name of one, e.g. `f(a, b).total`.
    AccessorGrammar=AnyNumberOf(
        Ref("ArrayAccessorSegment"),
        Sequence(Ref("DotSegment"), Ref("SingleIdentifierGrammar")),
    ),
    # Unlike ANSI, a list of values can be used as well as a query.
    QuantifiedComparisonOperatorGrammar=Sequence(
        Ref("ComparisonOperatorGrammar"),
        OneOf("ALL", "ANY", "SOME"),
        Bracketed(
            OneOf(
                Ref("SelectableGrammar"),
                Delimited(Ref("ExpressionSegment")),
            ),
            parse_mode=ParseMode.GREEDY,
        ),
    ),
    FunctionContentsExpressionGrammar=OneOf(
        Ref("ExpressionSegment"),
        Ref("NamedArgumentSegment"),
        # `CONTAINS(*, 'text')` searches all of the columns.
        Ref("StarSegment"),
    ),
    PostFunctionGrammar=OneOf(
        Sequence(
            Ref("WithinGroupClauseSegment"),
            Ref("OverClauseSegment", optional=True),
        ),
        Ref("OverClauseSegment"),
    ),
    LikeExpressionGrammar=OneOf(
        ansi_dialect.get_grammar("LikeExpressionGrammar"),
        Sequence(
            Ref.keyword("NOT", optional=True),
            "LIKE_REGEXPR",
            Ref("Expression_A_Grammar"),
            Sequence("FLAG", Ref("Expression_A_Grammar"), optional=True),
        ),
    ),
    LikeGrammar=Ref.keyword("LIKE"),
    PatternMatchingGrammar=Sequence(Ref.keyword("NOT", optional=True), "MEMBER", "OF"),
    CollateGrammar=Sequence("COLLATE", Ref("CollationReferenceSegment")),
    PreTableFunctionKeywordsGrammar=Ref.keyword("LATERAL"),
    # The cardinality can be used with or without a join type.
    ConditionalJoinKeywordsGrammar=OneOf(
        Sequence(
            Ref("JoinTypeKeywordsGrammar"),
            Ref("JoinCardinalityGrammar", optional=True),
        ),
        Ref("JoinCardinalityGrammar"),
        Ref("ConditionalCrossJoinKeywordsGrammar"),
    ),
    PrimaryKeyGrammar=Sequence(
        "PRIMARY",
        "KEY",
        OneOf(
            Ref("IndexTreeTypeGrammar"),
            Ref("IndexInvertedTypeGrammar"),
            optional=True,
        ),
    ),
    UniqueKeyGrammar=Sequence("UNIQUE", Ref("IndexTreeTypeGrammar", optional=True)),
    AutoIncrementGrammar=Nothing(),
    ReferenceDefinitionGrammar=Sequence(
        "REFERENCES",
        Ref("TableReferenceSegment"),
        Ref("BracketedColumnReferenceListGrammar", optional=True),
        AnySetOf(
            Sequence("ON", "DELETE", Ref("ReferentialActionGrammar")),
            Sequence("ON", "UPDATE", Ref("ReferentialActionGrammar")),
        ),
        Ref("ConstraintEnforcementGrammar", optional=True),
        Sequence("INITIALLY", OneOf("IMMEDIATE", "DEFERRED"), optional=True),
    ),
    ColumnGeneratedGrammar=OneOf(
        Sequence(
            "GENERATED",
            OneOf("ALWAYS", Sequence("BY", "DEFAULT")),
            "AS",
            "IDENTITY",
            Bracketed(
                AnyNumberOf(Delimited(Ref("CreateSequenceOptionsSegment"))),
                optional=True,
            ),
        ),
        Sequence("GENERATED", "ALWAYS", "AS", "ROW", OneOf("START", "END")),
        Sequence(
            Sequence("GENERATED", "ALWAYS", optional=True),
            "AS",
            Ref("ExpressionSegment"),
        ),
    ),
    SequenceMinValueGrammar=OneOf(
        Sequence("MINVALUE", Ref("SignedNumericLiteralGrammar")),
        Sequence("NO", "MINVALUE"),
    ),
    SequenceMaxValueGrammar=OneOf(
        Sequence("MAXVALUE", Ref("SignedNumericLiteralGrammar")),
        Sequence("NO", "MAXVALUE"),
    ),
)


class BindVariableSegment(BaseSegment):
    """A reference to a parameter, or to a scalar or table variable.

    e.g. `:p1` for a parameter of a view, or `:lt_items` for a table variable.
    """

    type = "bind_variable"
    match_grammar = Sequence(
        Ref("ColonPrefixSegment"),
        Ref("ParameterNameSegment"),
        allow_gaps=False,
    )


class SequenceValueSegment(BaseSegment):
    """The current or next value of a sequence, e.g. `my_schema.my_seq.NEXTVAL`.

    NEXTVAL and CURRVAL are reserved, so this is never a reference to a column.
    """

    type = "sequence_value"
    match_grammar = Sequence(
        Ref("SequenceReferenceSegment"),
        Ref("DotSegment"),
        OneOf("NEXTVAL", "CURRVAL"),
        allow_gaps=False,
    )


class NamedArgumentSegment(BaseSegment):
    """A named argument to a function, procedure or parameterized view.

    e.g. `VALUE => temperature`, or `PLACEHOLDER."$$P_YEAR$$" => '2024'` for the
    input parameter of a calculation view.
    """

    type = "named_argument"
    match_grammar = Sequence(
        OneOf(
            Sequence(
                "PLACEHOLDER",
                Ref("DotSegment"),
                Ref("QuotedIdentifierSegment"),
                allow_gaps=False,
            ),
            Ref("NakedIdentifierSegment"),
            Ref("QuotedIdentifierSegment"),
        ),
        Ref("RightArrowSegment"),
        Ref("ExpressionSegment"),
    )


class OrderByClauseSegment(ansi.OrderByClauseSegment):
    """A `ORDER BY` clause like in `SELECT`.

    Overridden because ROWS, RANGE and GROUPS aren't reserved, so `ORDER BY rows` is
    valid. Only a whole frame clause ends the list.
    """

    match_grammar = Sequence(
        "ORDER",
        "BY",
        Indent,
        Delimited(
            Sequence(
                OneOf(
                    Ref("ColumnReferenceSegment"),
                    Ref("NumericLiteralSegment"),
                    Ref("ExpressionSegment"),
                ),
                OneOf("ASC", "DESC", optional=True),
                Sequence("NULLS", OneOf("FIRST", "LAST"), optional=True),
            ),
            terminators=[Ref("LimitClauseSegment"), Ref("FrameClauseSegment")],
        ),
        Dedent,
    )


class RegexpFunctionNameSegment(BaseSegment):
    """The name of a function which takes a regular expression."""

    type = "function_name"
    match_grammar: Matchable = Ref("RegexpFunctionNameIdentifierSegment")


class RegexpFunctionContentsSegment(BaseSegment):
    """The arguments of a function which takes a regular expression.

    e.g. `REPLACE_REGEXPR('[0-9]+' FLAG 'i' IN name WITH '#' OCCURRENCE ALL)`
    """

    type = "function_contents"
    match_grammar = Bracketed(
        OneOf("START", "AFTER", optional=True),
        # The pattern can't be a full expression, because the `IN` which follows
        # it would be read as the operator.
        Ref("Expression_B_Grammar"),
        Sequence("FLAG", Ref("Expression_B_Grammar"), optional=True),
        "IN",
        Ref("ExpressionSegment"),
        Sequence("WITH", Ref("ExpressionSegment"), optional=True),
        Sequence("FROM", Ref("ExpressionSegment"), optional=True),
        Sequence("OCCURRENCE", OneOf("ALL", Ref("ExpressionSegment")), optional=True),
        Sequence("GROUP", Ref("ExpressionSegment"), optional=True),
    )


class JsonFunctionNameSegment(BaseSegment):
    """The name of a JSON function which has options after its arguments."""

    type = "function_name"
    match_grammar = Ref("JsonFunctionNameIdentifierSegment")


class JsonTableColumnDefinitionSegment(BaseSegment):
    """A column definition in the COLUMNS clause of JSON_TABLE."""

    type = "json_table_column_definition"
    match_grammar = OneOf(
        Sequence(Ref("SingleIdentifierGrammar"), "FOR", "ORDINALITY"),
        Sequence(
            "NESTED",
            Ref.keyword("PATH", optional=True),
            Ref("QuotedLiteralSegment"),
            Ref("JsonTableColumnsClauseSegment"),
        ),
        Sequence(
            Ref("SingleIdentifierGrammar"),
            Ref("DatatypeSegment"),
            Sequence(
                "FORMAT",
                "JSON",
                Sequence("ENCODING", OneOf("UTF8", "UTF16", "UTF32"), optional=True),
                optional=True,
            ),
            "PATH",
            Ref("QuotedLiteralSegment"),
            Ref("JsonWrapperGrammar", optional=True),
            AnyNumberOf(Ref("JsonOnEmptyOrErrorGrammar")),
        ),
    )


class JsonTableColumnsClauseSegment(BaseSegment):
    """The COLUMNS clause of JSON_TABLE."""

    type = "json_table_columns_clause"
    match_grammar = Sequence(
        "COLUMNS",
        Bracketed(Delimited(Ref("JsonTableColumnDefinitionSegment"))),
    )


class JsonFunctionContentsSegment(BaseSegment):
    """The arguments of JSON_QUERY, JSON_TABLE and JSON_VALUE.

    e.g. `JSON_VALUE(doc, '$.id' RETURNING INTEGER DEFAULT 0 ON EMPTY)`
    """

    type = "function_contents"
    match_grammar = Bracketed(
        Ref("ExpressionSegment"),
        Ref("CommaSegment"),
        Ref("ExpressionSegment"),
        AnyNumberOf(
            Ref("JsonTableColumnsClauseSegment"),
            Sequence("RETURNING", Ref("DatatypeSegment")),
            Ref("JsonWrapperGrammar"),
            Ref("JsonOnEmptyOrErrorGrammar"),
        ),
    )


class FunctionSegment(ansi.FunctionSegment):
    """A scalar or aggregate function.

    Overridden to add the functions which separate their arguments with keywords.
    """

    match_grammar = ansi.FunctionSegment.match_grammar.copy(
        insert=[
            Sequence(
                Ref("JsonFunctionNameSegment"),
                Ref("JsonFunctionContentsSegment"),
            ),
            Sequence(
                Ref("RegexpFunctionNameSegment"),
                Ref("RegexpFunctionContentsSegment"),
            ),
        ],
        at=0,
    )


class WithinGroupClauseSegment(BaseSegment):
    """A WITHIN GROUP clause, for PERCENTILE_CONT and PERCENTILE_DISC."""

    type = "withingroup_clause"
    match_grammar = Sequence(
        "WITHIN",
        "GROUP",
        Bracketed(Ref("OrderByClauseSegment")),
    )


class DatatypeSegment(ansi.DatatypeSegment):
    """A data type.

    Overridden to allow arrays, e.g. `INT ARRAY` or `INT ARRAY (1, 10)`, and an
    internal type after the SQL type, e.g. `INTEGER CS_INT`.
    """

    match_grammar = Sequence(
        ansi.DatatypeSegment.match_grammar,
        Sequence(
            "ARRAY",
            Bracketed(
                Delimited(Ref("NumericLiteralSegment"), Ref("StarSegment")),
                optional=True,
            ),
            Sequence("WITHOUT", "DUPLICATES", optional=True),
            optional=True,
        ),
        Ref("InternalDatatypeIdentifierSegment", optional=True),
    )


class SelectClauseModifierSegment(ansi.SelectClauseModifierSegment):
    """Things that come after SELECT but before the columns.

    Overridden to add TOP.
    """

    match_grammar = OneOf(
        Sequence(Ref("TopClauseGrammar"), OneOf("DISTINCT", "ALL", optional=True)),
        "DISTINCT",
        "ALL",
    )


class PartitionRestrictionSegment(BaseSegment):
    """The partitions of a table to use, e.g. `PARTITION (1, 2)`."""

    type = "partition_clause"
    match_grammar = Sequence(
        "PARTITION",
        Bracketed(Delimited(Ref("NumericLiteralSegment"))),
    )


class TemporalQuerySegment(ansi.TemporalQuerySegment):
    """The point or period in time to read a versioned table at."""

    match_grammar: Matchable = OneOf(
        Sequence(
            "FOR",
            "SYSTEM_TIME",
            OneOf(
                Sequence("AS", "OF", Ref("ExpressionSegment")),
                Sequence(
                    "FROM", Ref("ExpressionSegment"), "TO", Ref("ExpressionSegment")
                ),
                Sequence(
                    "BETWEEN",
                    # `AND` would be read as an operator in a full expression.
                    Ref("Expression_B_Grammar"),
                    "AND",
                    Ref("Expression_B_Grammar"),
                ),
            ),
        ),
        Sequence("FOR", "APPLICATION_TIME", "AS", "OF", Ref("ExpressionSegment")),
        Sequence(
            "AS",
            "OF",
            OneOf(
                Sequence("COMMIT", "ID", Ref("ExpressionSegment")),
                Sequence("UTCTIMESTAMP", Ref("ExpressionSegment")),
            ),
        ),
    )


class SamplingExpressionSegment(ansi.SamplingExpressionSegment):
    """A TABLESAMPLE clause.

    Overridden because the sampling method is optional.
    """

    match_grammar = Sequence(
        "TABLESAMPLE",
        OneOf("BERNOULLI", "SYSTEM", optional=True),
        Bracketed(Ref("NumericLiteralSegment")),
    )


class TableExpressionSegment(ansi.TableExpressionSegment):
    """The main table expression e.g. within a FROM clause.

    Overridden to allow table variables, e.g. `FROM :lt_items`.
    """

    match_grammar = ansi.TableExpressionSegment.match_grammar.copy(
        insert=[Ref("BindVariableSegment")],
    )


class FromExpressionElementSegment(ansi.FromExpressionElementSegment):
    """A table expression.

    Overridden to add `PARTITION (...)` and `WITH ORDINALITY`, which both come before
    the alias.
    """

    _base_from_expression_element = Sequence(
        Ref("PreTableFunctionKeywordsGrammar", optional=True),
        OptionallyBracketed(Ref("TableExpressionSegment")),
        Ref("TemporalQuerySegment", optional=True),
        Ref("PartitionRestrictionSegment", optional=True),
        Sequence("WITH", "ORDINALITY", optional=True),
        Ref(
            "AliasExpressionSegment",
            exclude=OneOf(
                Ref("FromClauseTerminatorGrammar"),
                Ref("SamplingExpressionSegment"),
                Ref("JoinClauseSegment"),
                # `AS OF`, at the end of the query.
                Ref("TemporalQuerySegment"),
            ),
            optional=True,
        ),
        Ref("SamplingExpressionSegment", optional=True),
    )

    match_grammar = OneOf(
        _base_from_expression_element,
        Bracketed(
            _base_from_expression_element,
            AnyNumberOf(Ref("JoinClauseSegment")),
        ),
    )


class GroupingOptionsSegment(BaseSegment):
    """The options of GROUPING SETS, ROLLUP and CUBE.

    e.g. `ROLLUP BEST 1 LIMIT 2 WITH SUBTOTAL (a, b)`
    """

    type = "grouping_options"
    match_grammar = AnyNumberOf(
        Sequence("BEST", Ref("SignedNumericLiteralGrammar")),
        Sequence(
            "LIMIT",
            Ref("NumericLiteralSegment"),
            Sequence("OFFSET", Ref("NumericLiteralSegment"), optional=True),
        ),
        Sequence("WITH", OneOf("SUBTOTAL", "BALANCE", "TOTAL")),
        Sequence(
            "TEXT_FILTER",
            Ref("QuotedLiteralSegment"),
            Sequence(
                "FILL",
                "UP",
                Sequence("SORT", "MATCHES", "TO", "TOP", optional=True),
                optional=True,
            ),
        ),
        Sequence(
            "STRUCTURED",
            "RESULT",
            Sequence("WITH", "OVERVIEW", optional=True),
            Sequence("PREFIX", Ref("QuotedLiteralSegment"), optional=True),
        ),
        Sequence("MULTIPLE", "RESULTSETS"),
        min_times=1,
    )


class GroupingSetsClauseSegment(ansi.GroupingSetsClauseSegment):
    """`GROUPING SETS` clause within the `GROUP BY` clause.

    Overridden to add the grouping options.
    """

    match_grammar = ansi.GroupingSetsClauseSegment.match_grammar.copy(
        insert=[Ref("GroupingOptionsSegment", optional=True)],
        at=2,
    )


class CubeRollupClauseSegment(ansi.CubeRollupClauseSegment):
    """`CUBE` / `ROLLUP` clause within the `GROUP BY` clause.

    Overridden to add the grouping options.
    """

    match_grammar = ansi.CubeRollupClauseSegment.match_grammar.copy(
        insert=[Ref("GroupingOptionsSegment", optional=True)],
        at=1,
    )


class LimitClauseSegment(ansi.LimitClauseSegment):
    """A `LIMIT` clause.

    Overridden to add TOTAL ROWCOUNT.
    """

    match_grammar = Sequence(
        "LIMIT",
        Indent,
        OneOf(Ref("NumericLiteralSegment"), Ref("ExpressionSegment")),
        Sequence(
            "OFFSET",
            OneOf(Ref("NumericLiteralSegment"), Ref("ExpressionSegment")),
            optional=True,
        ),
        Sequence("TOTAL", "ROWCOUNT", optional=True),
        Dedent,
    )


class ForUpdateClauseSegment(BaseSegment):
    """The FOR UPDATE and FOR SHARE LOCK clauses of a query."""

    type = "for_update_clause"
    match_grammar = Sequence(
        "FOR",
        OneOf("UPDATE", Sequence("SHARE", "LOCK")),
        Sequence(
            "OF",
            OptionallyBracketed(Delimited(Ref("ColumnReferenceSegment"))),
            optional=True,
        ),
        Ref("WaitNowaitGrammar", optional=True),
        Sequence("IGNORE", "LOCKED", optional=True),
    )


class ForJsonXmlClauseSegment(BaseSegment):
    """The FOR JSON and FOR XML clauses of a query."""

    type = "for_json_xml_clause"
    match_grammar = Sequence(
        "FOR",
        OneOf("JSON", "XML"),
        Bracketed(
            Delimited(
                Sequence(
                    Ref("QuotedLiteralSegment"),
                    Ref("EqualsSegment"),
                    Ref("QuotedLiteralSegment"),
                ),
            ),
            optional=True,
        ),
        Sequence("RETURNS", Ref("DatatypeSegment"), optional=True),
    )


class CollationClauseSegment(BaseSegment):
    """The collation to use for a query, e.g. `WITH COLLATION ENGLISH_CI`."""

    type = "collation_clause"
    match_grammar = Sequence("WITH", "COLLATION", Ref("CollationReferenceSegment"))


class HintClauseSegment(BaseSegment):
    """A WITH HINT clause, e.g. `WITH HINT(NO_CS_JOIN, ROUTE_TO(1, 2))`."""

    type = "hint_clause"
    match_grammar = Sequence(
        "WITH",
        "HINT",
        Bracketed(
            Delimited(
                Ref("FunctionSegment"),
                Ref("ParameterNameSegment"),
            ),
        ),
    )


class UnorderedSelectStatementSegment(ansi.UnorderedSelectStatementSegment):
    """A `SELECT` statement without any ORDER clauses or later.

    Overridden because more clauses can follow it.
    """

    match_grammar = ansi.UnorderedSelectStatementSegment.match_grammar.copy(
        terminators=[
            Ref("QueryEndClauseGrammar"),
            Ref("ViewOptionGrammar"),
            Ref("WithNowaitGrammar"),
        ],
    )


class SelectStatementSegment(ansi.SelectStatementSegment):
    """A `SELECT` statement.

    Overridden to add the clauses which can follow a query.
    """

    match_grammar = ansi.SelectStatementSegment.match_grammar.copy(
        insert=[AnyNumberOf(Ref("QueryEndClauseGrammar"))],
        terminators=[Ref("ViewOptionGrammar"), Ref("WithNowaitGrammar")],
    )


class SetExpressionSegment(ansi.SetExpressionSegment):
    """A set expression with either Union, Minus, Except or Intersect.

    Overridden to add the clauses which can follow a query.
    """

    match_grammar = ansi.SetExpressionSegment.match_grammar.copy(
        insert=[AnyNumberOf(Ref("QueryEndClauseGrammar"))],
    )


class InsertTargetAliasSegment(BaseSegment):
    """The alias of the table in an INSERT statement.

    AliasExpressionSegment would read the column list which follows as part of the
    alias. AsAliasExpressionSegment doesn't, but the AS is optional here.
    """

    type = "alias_expression"
    match_grammar = Sequence(
        Indent,
        Ref("AsAliasOperatorSegment", optional=True),
        Ref("SingleIdentifierGrammar", exclude=Ref.keyword("OVERRIDING")),
        Dedent,
    )


class InsertStatementSegment(ansi.InsertStatementSegment):
    """An `INSERT` statement.

    INSERT INTO <table> [PARTITION (<n>)] [[AS] <alias>] [(<columns>)]
        {VALUES (...) | [OVERRIDING {SYSTEM | USER} VALUE] <query>}
        [<hints> | WITH NOWAIT]
    """

    match_grammar = Sequence(
        "INSERT",
        "INTO",
        Indent,
        Ref("TableReferenceSegment"),
        Ref("PartitionRestrictionSegment", optional=True),
        Ref("InsertTargetAliasSegment", optional=True),
        Dedent,
        OneOf(
            Ref("InsertSourceGrammar"),
            Sequence(
                Sequence(
                    Indent,
                    Ref("BracketedColumnReferenceListGrammar"),
                    Dedent,
                    optional=True,
                ),
                "OVERRIDING",
                OneOf("SYSTEM", "USER"),
                "VALUE",
                Ref("SelectableGrammar"),
            ),
        ),
        OneOf(
            Ref("HintClauseSegment"),
            Ref("WithNowaitGrammar"),
            optional=True,
        ),
    )


class UpsertStatementSegment(BaseSegment):
    """An `UPSERT` statement.

    UPSERT <table> [PARTITION (<n>)] [(<columns>)]
        {VALUES (...) [WHERE <condition> | WITH PRIMARY KEY] | <query>}
    """

    type = "upsert_statement"
    match_grammar = Sequence(
        "UPSERT",
        Indent,
        Ref("TableReferenceSegment"),
        Ref("PartitionRestrictionSegment", optional=True),
        Dedent,
        Ref("InsertSourceGrammar"),
        OneOf(
            Ref("WhereClauseSegment"),
            Sequence("WITH", "PRIMARY", "KEY"),
            optional=True,
        ),
    )


class ReplaceStatementSegment(BaseSegment):
    """A `REPLACE` statement, which does the same as `UPSERT`."""

    type = "replace_statement"
    match_grammar = UpsertStatementSegment.match_grammar.copy(
        insert=[Ref.keyword("REPLACE")],
        at=0,
        remove=[Ref.keyword("UPSERT")],
    )


class DeleteStatementSegment(ansi.DeleteStatementSegment):
    """A `DELETE` statement.

    DELETE [HISTORY] FROM <table> [PARTITION (<n>)]
        [FOR PORTION OF APPLICATION_TIME FROM <from> TO <to>]
        [WHERE <condition>] [<hints>]
    """

    match_grammar = Sequence(
        "DELETE",
        Ref.keyword("HISTORY", optional=True),
        Ref("FromClauseSegment"),
        Ref("PortionOfTimeGrammar", optional=True),
        Ref("WhereClauseSegment", optional=True),
        Ref("HintClauseSegment", optional=True),
    )


class UpdateStatementSegment(ansi.UpdateStatementSegment):
    """An `UPDATE` statement.

    UPDATE [TOP <n>] <table> [[AS] <alias>]
        [FOR PORTION OF APPLICATION_TIME FROM <from> TO <to>] [PARTITION (<n>)]
        [<from_clause>] SET ... [<from_clause>] [WHERE <condition>] [<hints>]

    The reference has the FROM clause before SET, but after it also works.
    """

    match_grammar = Sequence(
        "UPDATE",
        Ref("TopClauseGrammar", optional=True),
        Indent,
        Ref("TableReferenceSegment"),
        Ref(
            "AliasExpressionSegment",
            exclude=Ref("PartitionRestrictionSegment"),
            optional=True,
        ),
        Ref("PortionOfTimeGrammar", optional=True),
        Ref("PartitionRestrictionSegment", optional=True),
        Dedent,
        Ref("FromClauseSegment", optional=True),
        Ref("SetClauseListSegment"),
        Ref("FromClauseSegment", optional=True),
        Ref("WhereClauseSegment", optional=True),
        Ref("HintClauseSegment", optional=True),
    )


class SetClauseSegment(ansi.SetClauseSegment):
    """A clause of SET in an `UPDATE` statement.

    Overridden to allow several columns to be set from one query, e.g.
    `SET (a, b) = (SELECT c, d FROM t)`.
    """

    match_grammar = Sequence(
        OneOf(
            Ref("ColumnReferenceSegment"),
            Ref("BracketedColumnReferenceListGrammar"),
        ),
        Ref("EqualsSegment"),
        OneOf(
            # DEFAULT isn't reserved, so it has to come before the column reference.
            "DEFAULT",
            Ref("LiteralGrammar"),
            Ref("BareFunctionSegment"),
            Ref("FunctionSegment"),
            Ref("ColumnReferenceSegment"),
            Ref("ExpressionSegment"),
        ),
    )


class MergeStatementSegment(ansi.MergeStatementSegment):
    """A `MERGE INTO` statement.

    Overridden to add `PARTITION (...)` after the target table.
    """

    match_grammar = Sequence(
        Ref("MergeIntoLiteralGrammar"),
        Indent,
        Ref("TableReferenceSegment"),
        Ref("PartitionRestrictionSegment", optional=True),
        Ref("AliasExpressionSegment", optional=True),
        Dedent,
        "USING",
        Indent,
        OneOf(
            Ref("TableReferenceSegment"),
            Ref("BindVariableSegment"),
            Ref("FunctionSegment"),
            Bracketed(Ref("SelectableGrammar")),
        ),
        Ref("AliasExpressionSegment", optional=True),
        Dedent,
        Conditional(Indent, indented_using_on=True),
        Ref("JoinOnConditionSegment"),
        Conditional(Dedent, indented_using_on=True),
        Ref("MergeMatchSegment"),
    )


class MergeDeltaStatementSegment(BaseSegment):
    """A `MERGE DELTA` statement."""

    type = "merge_delta_statement"
    match_grammar = Sequence(
        "MERGE",
        Ref.keyword("HISTORY", optional=True),
        "DELTA",
        "OF",
        Ref("TableReferenceSegment"),
        Sequence("PART", Ref("NumericLiteralSegment"), optional=True),
        Sequence(
            "WITH",
            "PARAMETERS",
            Bracketed(
                Delimited(
                    Sequence(
                        Ref("QuotedLiteralSegment"),
                        Ref("EqualsSegment"),
                        Ref("QuotedLiteralSegment"),
                    ),
                ),
            ),
            optional=True,
        ),
        Sequence("FORCE", "REBUILD", optional=True),
    )


class LoadStatementSegment(BaseSegment):
    """A `LOAD` statement, which loads a column table into memory."""

    type = "load_statement"
    match_grammar = Sequence(
        "LOAD",
        Ref("TableReferenceSegment"),
        Ref.keyword("HISTORY", optional=True),
        OneOf("DELTA", "ALL", Ref("BracketedColumnReferenceListGrammar")),
    )


class UnloadStatementSegment(BaseSegment):
    """An `UNLOAD` statement, which unloads a column table from memory."""

    type = "unload_statement"

    _persistent_memory_clause = Sequence(
        OneOf("DELETE", "RETAIN"), "PERSISTENT", "MEMORY"
    )

    match_grammar = Sequence(
        "UNLOAD",
        Ref("TableReferenceSegment"),
        OneOf(
            Sequence(
                "PARTITION",
                Bracketed(
                    Delimited(
                        Sequence(
                            Ref("NumericLiteralSegment"),
                            Sequence(_persistent_memory_clause, optional=True),
                        ),
                    ),
                ),
            ),
            _persistent_memory_clause,
            optional=True,
        ),
    )


class PeriodSegment(BaseSegment):
    """The period of a system-versioned or application-time table."""

    type = "period_segment"
    match_grammar = Sequence(
        "PERIOD",
        "FOR",
        OneOf("SYSTEM_TIME", "APPLICATION_TIME"),
        Bracketed(Delimited(Ref("ColumnReferenceSegment"))),
    )


class ColumnDefinitionSegment(ansi.ColumnDefinitionSegment):
    """A column definition, e.g. for CREATE TABLE or ALTER TABLE.

    Overridden to add the column attributes.
    """

    match_grammar = Sequence(
        Ref("SingleIdentifierGrammar"),
        Ref("DatatypeSegment"),
        AnyNumberOf(
            Ref("ColumnConstraintSegment"),
            Ref("ColumnAttributeGrammar"),
        ),
    )


class TableConstraintSegment(ansi.TableConstraintSegment):
    """A table constraint, e.g. for CREATE TABLE.

    Overridden to add the index types and CHECK.
    """

    match_grammar = Sequence(
        Sequence("CONSTRAINT", Ref("ObjectReferenceSegment"), optional=True),
        OneOf(
            Sequence(
                OneOf(Ref("UniqueKeyGrammar"), Ref("PrimaryKeyGrammar")),
                Ref("BracketedColumnReferenceListGrammar"),
            ),
            Sequence(
                Ref("ForeignKeyGrammar"),
                Ref("BracketedColumnReferenceListGrammar"),
                Ref("ReferenceDefinitionGrammar"),
            ),
            Sequence("CHECK", Bracketed(Ref("ExpressionSegment"))),
        ),
    )


class TablePartitionElementSegment(BaseSegment):
    """One partition of a range partitioned table.

    e.g. `PARTITION '2010' <= VALUES < '2020'`, `PARTITION VALUE = 5` or
    `PARTITION OTHERS`.
    """

    type = "table_partition_element"
    match_grammar = Sequence(
        "PARTITION",
        Ref("PartitionRangeValuesGrammar"),
        Sequence("IS", "CURRENT", optional=True),
        AnyNumberOf(
            Sequence("INSERT", Ref("OnOffGrammar")),
            Ref("LocationGrammar"),
            Ref("LoadUnitGrammar"),
            Ref("TableGroupGrammar"),
            Ref("PersistentMemoryGrammar"),
            Ref("NumaNodeGrammar"),
        ),
    )


hana_dialect.add(
    PartitionBoundGrammar=OneOf(
        Ref("QuotedLiteralSegment"),
        Ref("SignedNumericLiteralGrammar"),
    ),
    PartitionRangeValuesGrammar=OneOf(
        Sequence(
            Ref("PartitionBoundGrammar"),
            Ref("LessThanOrEqualToSegment"),
            "VALUES",
            Ref("LessThanSegment"),
            Ref("PartitionBoundGrammar"),
        ),
        Sequence(
            OneOf("VALUE", "VALUES"),
            Ref("EqualsSegment"),
            Ref("PartitionBoundGrammar"),
        ),
        Sequence("OTHERS", Ref("PartitionDynamicGrammar", optional=True)),
    ),
    PartitionIntervalGrammar=Sequence(
        Ref("NumericLiteralSegment"),
        OneOf("YEAR", "MONTH", "HOUR", optional=True),
    ),
    PartitionDynamicGrammar=OneOf(
        Sequence(
            "DYNAMIC",
            OneOf(
                Sequence("THRESHOLD", Ref("NumericLiteralSegment")),
                Sequence("INTERVAL", Ref("PartitionIntervalGrammar")),
                optional=True,
            ),
            Sequence(
                "DISTANCE",
                Ref("PartitionIntervalGrammar"),
                Ref("LoadUnitGrammar"),
                optional=True,
            ),
        ),
        Sequence("NO", "DYNAMIC", Ref.keyword("DISTANCE", optional=True)),
    ),
    # The expressions to partition by, e.g. `(a, YEAR(b))`.
    PartitionExpressionListGrammar=Bracketed(
        Delimited(
            Sequence(
                OneOf(Ref("ColumnReferenceSegment"), Ref("FunctionSegment")),
                Sequence("AS", Ref("DatatypeSegment"), optional=True),
            ),
        ),
    ),
    PartitionCountGrammar=Sequence(
        "PARTITIONS",
        OneOf(Ref("NumericLiteralSegment"), Ref("FunctionSegment")),
        Ref("LocationGrammar", optional=True),
    ),
    PartitionSchemeGrammar=OneOf(
        Sequence(
            "HASH",
            Ref("PartitionExpressionListGrammar"),
            Ref("PartitionCountGrammar"),
        ),
        Sequence("ROUNDROBIN", Ref("PartitionCountGrammar")),
        Ref("PartitionRangeSchemeGrammar"),
    ),
    PartitionRangeSchemeGrammar=Sequence(
        "RANGE",
        Ref("PartitionExpressionListGrammar"),
        Bracketed(
            OneOf(
                Delimited(
                    Ref("TablePartitionElementSegment"),
                    # With bracketed partitions, each group of them can have its own
                    # subpartitions.
                    Sequence(
                        Bracketed(Delimited(Ref("TablePartitionElementSegment"))),
                        Sequence(
                            "SUBPARTITION",
                            "BY",
                            Ref("PartitionSchemeGrammar"),
                            optional=True,
                        ),
                    ),
                ),
                AnyNumberOf(
                    Sequence(
                        "USING",
                        OneOf("DEFAULT", "EXTENDED"),
                        "STORAGE",
                        Bracketed(Delimited(Ref("TablePartitionElementSegment"))),
                    ),
                ),
            ),
        ),
    ),
)


class TablePartitioningClauseSegment(BaseSegment):
    """The PARTITION BY clause of CREATE TABLE and ALTER TABLE.

    A second level of partitioning can follow the first, e.g.
    `PARTITION BY HASH (a) PARTITIONS 4, RANGE (b) (PARTITION OTHERS)`.
    """

    type = "table_partitioning_clause"
    match_grammar = Sequence(
        "PARTITION",
        "BY",
        Delimited(Ref("PartitionSchemeGrammar")),
        AnyNumberOf(Ref("PartitionAttributeGrammar")),
    )


hana_dialect.add(
    PartitionAttributeGrammar=OneOf(
        Sequence("PRIMARY", "KEY", "UPDATE", Ref("OnOffGrammar")),
        Sequence("WITH", "PARTITIONING", "ON", "ANY", "COLUMNS", Ref("OnOffGrammar")),
        Sequence(
            "FOR",
            "NON",
            "CURRENT",
            "PARTITIONS",
            "UNIQUE",
            "CONSTRAINTS",
            Ref("OnOffGrammar"),
        ),
        Sequence(
            "FOR",
            "DEFAULT",
            "STORAGE",
            OneOf("ALL", Sequence("NON", "CURRENT")),
            "PARTITIONS",
            Ref("LoadUnitGrammar"),
        ),
    ),
)


class CreateTableStatementSegment(ansi.CreateTableStatementSegment):
    """A `CREATE TABLE` statement.

    CREATE [<table_type>] TABLE <table>
        {(<columns>) | LIKE <table> | [(<names>)] AS (<query>)} [<options>]
    """

    _table_type = OneOf(
        "ROW",
        "COLUMN",
        Sequence("HISTORY", "COLUMN"),
        Sequence(
            OneOf("GLOBAL", "LOCAL"),
            "TEMPORARY",
            OneOf("ROW", "COLUMN", optional=True),
        ),
        optional=True,
    )

    _like_without_option = Sequence(
        "WITHOUT",
        OneOf(
            Sequence("AUTO", "MERGE"),
            "HISTORY",
            Sequence("NO", "LOGGING"),
            "PARTITION",
            Sequence("SCHEMA", "FLEXIBILITY"),
            Sequence("UNLOAD", Ref.keyword("PRIORITY", optional=True)),
            "PRELOAD",
            "INDEX",
            Sequence("FUZZY", "SEARCH", OneOf("INDEX", "MODE")),
            Sequence(OneOf("GLOBAL", "LOCAL"), "TEMPORARY"),
            "CONSTRAINT",
            Sequence("NUMA", "NODE"),
        ),
    )

    match_grammar = Sequence(
        "CREATE",
        _table_type,
        "TABLE",
        Ref("TableReferenceSegment"),
        OneOf(
            Bracketed(
                Delimited(
                    Ref("TableConstraintSegment"),
                    Ref("PeriodSegment"),
                    Ref("ColumnDefinitionSegment"),
                ),
            ),
            Sequence(
                "LIKE",
                Ref("TableReferenceSegment"),
                Ref("WithDataClauseSegment", optional=True),
                AnyNumberOf(_like_without_option),
                Sequence(
                    "WITH",
                    "INDEX",
                    Delimited(
                        Sequence(
                            Ref("IndexReferenceSegment"),
                            "AS",
                            Ref("IndexReferenceSegment"),
                        ),
                    ),
                    optional=True,
                ),
            ),
            Sequence(
                Ref("BracketedColumnReferenceListGrammar", optional=True),
                "AS",
                OptionallyBracketed(Ref("SelectableGrammar")),
                Ref("WithDataClauseSegment", optional=True),
            ),
        ),
        AnyNumberOf(Ref("TableOptionGrammar")),
    )


class AlterTableStatementSegment(ansi.AlterTableStatementSegment):
    """An `ALTER TABLE` statement.

    Overridden because the clauses aren't separated by commas.
    """

    match_grammar = Sequence(
        "ALTER",
        "TABLE",
        Ref("TableReferenceSegment"),
        AnyNumberOf(Ref("AlterTableOptionsGrammar"), min_times=1),
    )


class AlterColumnDefinitionSegment(BaseSegment):
    """The changes to a column in ALTER TABLE.

    Unlike in ColumnDefinitionSegment, the data type can be left out.
    """

    type = "column_definition"
    match_grammar = Sequence(
        Ref("SingleIdentifierGrammar"),
        OneOf(
            AnyNumberOf(
                Ref("ColumnConstraintSegment"),
                Ref("ColumnAttributeGrammar"),
                min_times=1,
            ),
            Sequence("ALTER", Ref("LoadUnitGrammar")),
            Sequence(
                "ALTER",
                "CLIENTSIDE",
                "ENCRYPTION",
                OneOf(
                    "OFF",
                    Sequence("ACTIVATE", "NEW", "VERSION"),
                    Sequence(
                        Ref.keyword("ON", optional=True),
                        "WITH",
                        Ref("ObjectReferenceSegment"),
                        OneOf("RANDOM", "DETERMINISTIC", optional=True),
                    ),
                ),
            ),
        ),
    )


hana_dialect.add(
    PartitionTargetGrammar=Sequence(
        "TO",
        Ref.keyword("LOCATION", optional=True),
        OptionallyBracketed(Delimited(Ref("QuotedLiteralSegment"))),
    ),
    AlterTablePartitionGrammar=OneOf(
        Sequence("ADD", "PARTITION", "FROM", "OTHERS"),
        Sequence(
            OneOf("ADD", "DROP"),
            "PARTITION",
            Bracketed(Ref("ColumnReferenceSegment"), optional=True),
            Sequence("USING", "DEFAULT", "STORAGE", optional=True),
            OptionallyBracketed(Ref("PartitionRangeValuesGrammar")),
        ),
        Sequence(
            OneOf("ADD", "DROP"),
            Ref.keyword("PARTITION", optional=True),
            Ref("PartitionRangeSchemeGrammar"),
        ),
        Sequence("DROP", "EMPTY", "PARTITIONS"),
        Sequence("MERGE", "PARTITIONS"),
        Sequence(
            "MOVE",
            OneOf(
                # Each group of partitions can have its own location.
                Delimited(
                    Sequence(
                        "PARTITION",
                        Delimited(Ref("NumericLiteralSegment")),
                        Ref("PartitionTargetGrammar", optional=True),
                    ),
                ),
                Sequence(
                    Ref.keyword("PARTITION", optional=True),
                    Ref("PartitionRangeSchemeGrammar"),
                ),
                Sequence("SUBPARTITIONS", "OF", Ref("PartitionRangeSchemeGrammar")),
                optional=True,
            ),
            Ref("PartitionTargetGrammar", optional=True),
            Ref.keyword("PHYSICAL", optional=True),
        ),
        Sequence(
            "ALTER",
            "PARTITION",
            OneOf(
                Delimited(Ref("NumericLiteralSegment")),
                "OTHERS",
                Ref("PartitionRangeSchemeGrammar"),
            ),
            OneOf(
                Ref("PartitionDynamicGrammar"),
                Sequence(Ref("LoadUnitGrammar"), Ref.keyword("CASCADE", optional=True)),
                Ref("NumaNodeGrammar"),
                Ref("PersistentMemoryGrammar"),
                Sequence(
                    Ref("AlterTableGroupGrammar"),
                    Ref.keyword("CASCADE", optional=True),
                ),
                # Change the subpartitions of one partition.
                Sequence("PARTITION", "BY", Ref("PartitionRangeSchemeGrammar")),
                Sequence(
                    OneOf("ADD", "DROP"),
                    "PARTITION",
                    Ref("PartitionRangeSchemeGrammar"),
                ),
            ),
        ),
        Sequence("PARTITION", "OTHERS", Ref("PartitionDynamicGrammar")),
        Sequence("REFRESH", "DYNAMIC", "DISTANCE"),
        Ref("PartitionAttributeGrammar"),
    ),
    AlterTableGroupGrammar=OneOf(
        Sequence("SET", AnyNumberOf(Ref("TableGroupGrammar"), min_times=1)),
        Sequence("UNSET", "GROUP"),
    ),
    AlterTableReplicaGrammar=OneOf(
        Sequence("ADD", Ref("ReplicaGrammar")),
        Sequence("DROP", "REPLICA", Ref("LocationGrammar")),
        Sequence(
            OneOf("ENABLE", "DISABLE"),
            Ref("ReplicaModeGrammar", optional=True),
            "REPLICA",
            Sequence("PARTITION", Ref("NumericLiteralSegment"), optional=True),
        ),
        Sequence(
            "MOVE",
            "REPLICA",
            Sequence("PARTITION", Ref("NumericLiteralSegment"), optional=True),
            "FROM",
            Ref.keyword("LOCATION", optional=True),
            Ref("QuotedLiteralSegment"),
            "TO",
            Ref.keyword("LOCATION", optional=True),
            Ref("QuotedLiteralSegment"),
        ),
        Sequence("SET", "REPLICA", "SOURCE", Ref("LocationGrammar")),
    ),
)

hana_dialect.replace(
    AlterTableOptionsGrammar=OneOf(
        Sequence(
            "ADD",
            Bracketed(Delimited(Ref("ColumnDefinitionSegment"))),
        ),
        Sequence(
            "ALTER",
            Bracketed(
                Delimited(
                    # This has to be first, so that `NULL` isn't read as a data type.
                    Ref("AlterColumnDefinitionSegment"),
                    Ref("ColumnDefinitionSegment"),
                ),
            ),
        ),
        Sequence(
            "DROP",
            Ref("BracketedColumnReferenceListGrammar"),
        ),
        Sequence("ADD", Ref("TableConstraintSegment")),
        Sequence(
            "ADD", "PRIMARY", "KEY", "USING", "INDEX", Ref("IndexReferenceSegment")
        ),
        Sequence(
            "ALTER",
            "CONSTRAINT",
            Ref("ObjectReferenceSegment"),
            Ref("ConstraintEnforcementGrammar"),
        ),
        Sequence("ALTER", Ref("PrimaryKeyGrammar")),
        Sequence("DROP", "PRIMARY", "KEY"),
        Sequence("DROP", "CONSTRAINT", Ref("ObjectReferenceSegment")),
        Sequence("ADD", Ref("PeriodSegment")),
        Sequence("DROP", "PERIOD", "FOR", OneOf("SYSTEM_TIME", "APPLICATION_TIME")),
        Sequence(
            "ADD",
            "SYSTEM",
            "VERSIONING",
            "HISTORY",
            "TABLE",
            Ref("TableReferenceSegment"),
            Sequence(Ref.keyword("NOT", optional=True), "VALIDATED", optional=True),
        ),
        Sequence("DROP", "SYSTEM", "VERSIONING"),
        Sequence(OneOf("ADD", "ALTER"), "MASK", Ref("MaskListGrammar")),
        Sequence("DROP", "MASK", Ref("BracketedColumnReferenceListGrammar")),
        Sequence(
            "PRELOAD",
            OneOf("ALL", "NONE", Ref("BracketedColumnReferenceListGrammar")),
        ),
        # Convert between a row and a column table.
        Sequence(
            Sequence("ALTER", "TYPE", optional=True),
            OneOf("ROW", "COLUMN"),
            Sequence(
                "THREADS",
                Ref("NumericLiteralSegment"),
                Sequence("BATCH", Ref("NumericLiteralSegment"), optional=True),
                optional=True,
            ),
        ),
        Sequence(
            OneOf("ENABLE", "DISABLE"),
            OneOf(
                Sequence("PERSISTENT", "MERGE"),
                Sequence("DELTA", "LOG"),
                "AUTOMERGE",
                Sequence("SCHEMA", "FLEXIBILITY"),
                Sequence("TRIGGER", Ref("TriggerReferenceSegment", optional=True)),
            ),
        ),
        Sequence(
            "ALTER",
            "SCHEMA",
            "FLEXIBILITY",
            OptionallyBracketed(
                AnyNumberOf(Ref("SchemaFlexibilityOptionGrammar"), min_times=1)
            ),
        ),
        Ref("AlterTableGroupGrammar"),
        Sequence("SET", Ref.keyword("NOT", optional=True), "MOVABLE"),
        Sequence(
            "SET",
            "ROW",
            "ORDER",
            Sequence("BY", "VALUE", optional=True),
            Ref("BracketedColumnReferenceListGrammar"),
        ),
        Sequence("UNSET", "ROW", "ORDER"),
        Sequence("RECLAIM", "DATA", "SPACE"),
        Sequence(
            "LOB",
            "REORGANIZE",
            Ref("BracketedColumnReferenceListGrammar", optional=True),
        ),
        Sequence("CLEAR", "COLUMN", "JOIN", "DATA", "STATISTICS"),
        Sequence("CANCEL", "CLIENTSIDE", "ENCRYPTION"),
        Sequence("OWNER", "TO", Ref("RoleReferenceSegment")),
        Sequence(Ref("LoadUnitGrammar"), Ref.keyword("CASCADE", optional=True)),
        Ref("AlterTablePartitionGrammar"),
        Ref("AlterTableReplicaGrammar"),
        Ref("TableOptionGrammar"),
        # This applies to the change before it.
        Ref("OnlineGrammar"),
    ),
)


class CreateIndexStatementSegment(ansi.CreateIndexStatementSegment):
    """A `CREATE INDEX` statement.

    CREATE [UNIQUE] [BTREE | CPBTREE | INVERTED [HASH | VALUE | INDIVIDUAL]]
        INDEX <index> ON <table> (<columns>) [ASC | DESC] [FILLFACTOR <n>]
        [NOWAIT] [ONLINE] [{COLUMN | PAGE | DEFAULT} LOADABLE]
    """

    match_grammar = Sequence(
        "CREATE",
        Ref.keyword("UNIQUE", optional=True),
        OneOf(
            Ref("IndexTreeTypeGrammar"),
            Ref("IndexInvertedTypeGrammar"),
            optional=True,
        ),
        "INDEX",
        Ref("IndexReferenceSegment"),
        "ON",
        Ref("TableReferenceSegment"),
        Bracketed(Delimited(Ref("IndexColumnDefinitionSegment"))),
        OneOf("ASC", "DESC", optional=True),
        Sequence("FILLFACTOR", Ref("NumericLiteralSegment"), optional=True),
        Ref.keyword("NOWAIT", optional=True),
        Ref.keyword("ONLINE", optional=True),
        Ref("LoadUnitGrammar", optional=True),
    )


class AlterIndexStatementSegment(BaseSegment):
    """An `ALTER INDEX` statement."""

    type = "alter_index_statement"
    match_grammar = Sequence(
        "ALTER",
        "INDEX",
        Ref("IndexReferenceSegment"),
        OneOf(
            "REBUILD",
            Sequence(
                Ref.keyword("UNIQUE", optional=True), Ref("IndexInvertedTypeGrammar")
            ),
            Ref("LoadUnitGrammar"),
        ),
        Ref("OnlineGrammar", optional=True),
    )


class ViewParameterListSegment(BaseSegment):
    """The parameters of a view, e.g. `(IN p1 INT, IN p2 INT DEFAULT 5)`."""

    type = "view_parameter_list"
    match_grammar = Bracketed(
        Delimited(
            Sequence(
                "IN",
                Ref("ParameterNameSegment"),
                Ref("DatatypeSegment"),
                Sequence("DEFAULT", Ref("ExpressionSegment"), optional=True),
            ),
        ),
    )


class CreateViewStatementSegment(ansi.CreateViewStatementSegment):
    """A `CREATE VIEW` statement.

    CREATE [OR REPLACE] VIEW <view> [COMMENT <comment>] [(<columns>)]
        [(<parameters>)] AS <query> [<options>]
    """

    match_grammar = Sequence(
        "CREATE",
        Ref("OrReplaceGrammar", optional=True),
        "VIEW",
        Ref("TableReferenceSegment"),
        Ref("CommentClauseSegment", optional=True),
        Ref("BracketedColumnReferenceListGrammar", optional=True),
        Ref("ViewParameterListSegment", optional=True),
        "AS",
        OptionallyBracketed(Ref("SelectableGrammar")),
        AnyNumberOf(Ref("ViewOptionGrammar")),
    )


class AlterViewStatementSegment(BaseSegment):
    """An `ALTER VIEW` statement."""

    type = "alter_view_statement"
    match_grammar = Sequence(
        "ALTER",
        "VIEW",
        Ref("TableReferenceSegment"),
        OneOf(
            Sequence(
                Ref("BracketedColumnReferenceListGrammar", optional=True),
                "AS",
                OptionallyBracketed(Ref("SelectableGrammar")),
                AnyNumberOf(Ref("ViewOptionGrammar")),
            ),
            Sequence("ADD", Ref("ViewCacheGrammar")),
            Sequence("DROP", OneOf("STATIC", "DYNAMIC", optional=True), "CACHE"),
            Sequence(
                "ALTER",
                OneOf("STATIC", "DYNAMIC", optional=True),
                "CACHE",
                OneOf(
                    Sequence("RETENTION", Ref("NumericLiteralSegment")),
                    Sequence(OneOf("ADD", "DROP"), Ref("LocationGrammar")),
                    Sequence(
                        OneOf("ADD", "DROP"),
                        "INDEX",
                        "ON",
                        Ref("ColumnReferenceSegment"),
                    ),
                ),
            ),
            Sequence(OneOf("ADD", "ALTER"), "MASK", Ref("MaskListGrammar")),
            Sequence("DROP", "MASK", Ref("BracketedColumnReferenceListGrammar")),
            Sequence(Ref.keyword("NO", optional=True), OneOf("READ", "DDL"), "ONLY"),
        ),
    )


class CreateSequenceOptionsSegment(ansi.CreateSequenceOptionsSegment):
    """Options for a `CREATE SEQUENCE` statement or an identity column.

    Overridden to add `NO CYCLE`, `NO CACHE` and `RESET BY`, and negative numbers.
    """

    match_grammar: Matchable = OneOf(
        Sequence("START", "WITH", Ref("SignedNumericLiteralGrammar")),
        Sequence("INCREMENT", "BY", Ref("SignedNumericLiteralGrammar")),
        Ref("SequenceMinValueGrammar"),
        Ref("SequenceMaxValueGrammar"),
        Sequence(Ref.keyword("NO", optional=True), "CYCLE"),
        Sequence("CACHE", Ref("NumericLiteralSegment")),
        Sequence("NO", "CACHE"),
        Sequence("RESET", "BY", OptionallyBracketed(Ref("SelectableGrammar"))),
    )


class CreateSequenceStatementSegment(ansi.CreateSequenceStatementSegment):
    """A `CREATE SEQUENCE` statement.

    Overridden because the options can be separated by commas. The syntax in the
    reference has them, and its examples don't.
    """

    match_grammar = Sequence(
        "CREATE",
        "SEQUENCE",
        Ref("SequenceReferenceSegment"),
        AnyNumberOf(Delimited(Ref("CreateSequenceOptionsSegment"))),
    )


class AlterSequenceOptionsSegment(ansi.AlterSequenceOptionsSegment):
    """Options for an `ALTER SEQUENCE` statement.

    Overridden to add `RESTART WITH`.
    """

    match_grammar: Matchable = OneOf(
        Sequence("RESTART", "WITH", Ref("SignedNumericLiteralGrammar")),
        CreateSequenceOptionsSegment.match_grammar,
    )


class AlterSequenceStatementSegment(ansi.AlterSequenceStatementSegment):
    """An `ALTER SEQUENCE` statement.

    Overridden because the options can be separated by commas.
    """

    match_grammar = Sequence(
        "ALTER",
        "SEQUENCE",
        Ref("SequenceReferenceSegment"),
        AnyNumberOf(Delimited(Ref("AlterSequenceOptionsSegment")), min_times=1),
    )


class DropSequenceStatementSegment(ansi.DropSequenceStatementSegment):
    """A `DROP SEQUENCE` statement.

    Overridden to add `CASCADE` and `RESTRICT`.
    """

    match_grammar = Sequence(
        "DROP",
        "SEQUENCE",
        Ref("SequenceReferenceSegment"),
        Ref("DropBehaviorGrammar", optional=True),
    )


class CreateSchemaStatementSegment(ansi.CreateSchemaStatementSegment):
    """A `CREATE SCHEMA` statement.

    Overridden to add `OWNED BY`.
    """

    match_grammar = Sequence(
        "CREATE",
        "SCHEMA",
        Ref("SchemaReferenceSegment"),
        Sequence("OWNED", "BY", Ref("RoleReferenceSegment"), optional=True),
    )


class CreateSynonymStatementSegment(BaseSegment):
    """A `CREATE SYNONYM` or `CREATE SCHEMA SYNONYM` statement."""

    type = "create_synonym_statement"
    match_grammar = Sequence(
        "CREATE",
        Ref("OrReplaceGrammar", optional=True),
        OneOf(
            Sequence(
                Ref.keyword("PUBLIC", optional=True),
                "SYNONYM",
                Ref("ObjectReferenceSegment"),
                "FOR",
                Ref("ObjectReferenceSegment"),
            ),
            Sequence(
                "SCHEMA",
                "SYNONYM",
                Ref("SchemaReferenceSegment"),
                "FOR",
                Ref("SchemaReferenceSegment"),
            ),
        ),
    )


class DropSynonymStatementSegment(BaseSegment):
    """A `DROP SYNONYM` or `DROP SCHEMA SYNONYM` statement."""

    type = "drop_synonym_statement"
    match_grammar = Sequence(
        "DROP",
        OneOf(
            Sequence(
                Ref.keyword("PUBLIC", optional=True),
                "SYNONYM",
                Ref("ObjectReferenceSegment"),
            ),
            Sequence("SCHEMA", "SYNONYM", Ref("SchemaReferenceSegment")),
        ),
        Ref("DropBehaviorGrammar", optional=True),
    )


class RenameStatementSegment(BaseSegment):
    """A `RENAME` statement for a table, column, index or schema."""

    type = "rename_statement"
    match_grammar = Sequence(
        "RENAME",
        OneOf(
            Sequence(
                "TABLE",
                Ref("TableReferenceSegment"),
                "TO",
                Ref("TableReferenceSegment"),
            ),
            Sequence(
                "COLUMN",
                Ref("ColumnReferenceSegment"),
                "TO",
                Ref("ColumnReferenceSegment"),
            ),
            Sequence(
                "INDEX",
                Ref("IndexReferenceSegment"),
                "TO",
                Ref("IndexReferenceSegment"),
            ),
            Sequence(
                "SCHEMA",
                Ref("SchemaReferenceSegment"),
                "TO",
                Ref("SchemaReferenceSegment"),
            ),
        ),
    )


class CommentStatementSegment(BaseSegment):
    """A `COMMENT ON` statement."""

    type = "comment_statement"
    match_grammar = Sequence(
        "COMMENT",
        "ON",
        OneOf(
            Sequence(OneOf("TABLE", "VIEW"), Ref("TableReferenceSegment")),
            Sequence("COLUMN", Ref("ColumnReferenceSegment")),
            Sequence(OneOf("USER", "ROLE", "USERGROUP"), Ref("ObjectReferenceSegment")),
        ),
        "IS",
        OneOf(Ref("QuotedLiteralSegment"), "NULL"),
    )


class SetSessionStatementSegment(BaseSegment):
    """A `SET [SESSION]`, `UNSET [SESSION]` or `SET HISTORY SESSION` statement."""

    type = "set_session_statement"
    match_grammar = OneOf(
        Sequence(
            "SET",
            Ref.keyword("SESSION", optional=True),
            Ref("QuotedLiteralSegment"),
            Ref("EqualsSegment"),
            Ref("ExpressionSegment"),
        ),
        Sequence(
            "UNSET",
            Ref.keyword("SESSION", optional=True),
            Ref("QuotedLiteralSegment"),
        ),
        Sequence(
            "SET",
            "HISTORY",
            "SESSION",
            "TO",
            OneOf(
                "NOW",
                Sequence("COMMIT", "ID", Ref("NumericLiteralSegment")),
                Sequence("UTCTIMESTAMP", Ref("QuotedLiteralSegment")),
            ),
        ),
    )


class SetTransactionStatementSegment(BaseSegment):
    """A `SET TRANSACTION` statement."""

    type = "set_transaction_statement"
    match_grammar = Sequence(
        "SET",
        "TRANSACTION",
        OneOf(
            Sequence(
                "ISOLATION",
                "LEVEL",
                OneOf(
                    Sequence("READ", "COMMITTED"),
                    Sequence("REPEATABLE", "READ"),
                    "SERIALIZABLE",
                ),
            ),
            Sequence("READ", OneOf("ONLY", "WRITE")),
            Sequence("LOCK", "WAIT", "TIMEOUT", Ref("NumericLiteralSegment")),
            Sequence(
                Ref.keyword("AUTOCOMMIT", optional=True), "DDL", Ref("OnOffGrammar")
            ),
        ),
    )


class TruncateStatementSegment(ansi.TruncateStatementSegment):
    """A `TRUNCATE TABLE` statement.

    Overridden to add the partitions.
    """

    match_grammar = ansi.TruncateStatementSegment.match_grammar.copy(
        insert=[Ref("PartitionRestrictionSegment", optional=True)],
    )


class LockTableStatementSegment(BaseSegment):
    """A `LOCK TABLE` statement."""

    type = "lock_table_statement"
    match_grammar = Sequence(
        "LOCK",
        "TABLE",
        Ref("TableReferenceSegment"),
        Sequence(
            "PARTITION",
            OptionallyBracketed(Ref("NumericLiteralSegment")),
            optional=True,
        ),
        "IN",
        Ref.keyword("INTENTIONAL", optional=True),
        "EXCLUSIVE",
        "MODE",
        Ref("WaitNowaitGrammar", optional=True),
    )


class CallStatementSegment(BaseSegment):
    """A `CALL` statement."""

    type = "call_statement"
    match_grammar = Sequence(
        "CALL",
        # The brackets can be left out if there are no arguments.
        OneOf(Ref("FunctionSegment"), Ref("FunctionNameSegment")),
        Sequence("WITH", "OVERVIEW", optional=True),
        Ref("HintClauseSegment", optional=True),
        Sequence("IN", "DEBUG", "MODE", optional=True),
    )


class ExplainStatementSegment(ansi.ExplainStatementSegment):
    """An `EXPLAIN PLAN` statement."""

    match_grammar = Sequence(
        "EXPLAIN",
        "PLAN",
        Sequence(
            "SET",
            "STATEMENT_NAME",
            Ref("EqualsSegment"),
            Ref("QuotedLiteralSegment"),
            optional=True,
        ),
        "FOR",
        OneOf(
            ansi.ExplainStatementSegment.explainable_stmt,
            Sequence("SQL", "PLAN", "CACHE", "ENTRY", Ref("NumericLiteralSegment")),
        ),
    )


class StatementSegment(ansi.StatementSegment):
    """A generic segment, to any of its child subsegments."""

    match_grammar = ansi.StatementSegment.match_grammar.copy(
        insert=[
            Ref("AlterIndexStatementSegment"),
            Ref("AlterViewStatementSegment"),
            Ref("CallStatementSegment"),
            Ref("CommentStatementSegment"),
            Ref("CreateSynonymStatementSegment"),
            Ref("DropSynonymStatementSegment"),
            Ref("LoadStatementSegment"),
            Ref("LockTableStatementSegment"),
            Ref("MergeDeltaStatementSegment"),
            Ref("RenameStatementSegment"),
            Ref("ReplaceStatementSegment"),
            Ref("SetSessionStatementSegment"),
            Ref("SetTransactionStatementSegment"),
            Ref("UnloadStatementSegment"),
            Ref("UpsertStatementSegment"),
        ],
    )
