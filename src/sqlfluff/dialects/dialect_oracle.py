"""The Oracle dialect.

This inherits from the ansi dialect.
"""

from sqlfluff.core.dialects import load_raw_dialect
from sqlfluff.core.parser import (
    AnyNumberOf,
    AnySetOf,
    Anything,
    BaseFileSegment,
    BaseSegment,
    Bracketed,
    BracketedSegment,
    CodeSegment,
    CommentSegment,
    CompositeComparisonOperatorSegment,
    Conditional,
    Dedent,
    Delimited,
    IdentifierSegment,
    ImplicitIndent,
    Indent,
    LiteralSegment,
    Matchable,
    MultiStringParser,
    NewlineSegment,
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
    TypedParser,
    WordSegment,
)
from sqlfluff.core.parser.grammar.lookbehind import (
    PrecededByMatcher,
    is_distinct_from_lookbehind,
)
from sqlfluff.core.parser.grammar.standalone import StandaloneLineMatcher
from sqlfluff.dialects import dialect_ansi as ansi
from sqlfluff.dialects.dialect_oracle_keywords import (
    oracle_reserved_keywords,
    oracle_unreserved_keywords,
)

ansi_dialect = load_raw_dialect("ansi")
oracle_dialect = ansi_dialect.copy_as(
    "oracle",
    formatted_name="Oracle",
    docstring="""The dialect for `Oracle`_ SQL. Note: this does include PL/SQL.

.. _`Oracle`: https://www.oracle.com/database/technologies/appdev/sql.html""",
)

oracle_dialect.update_keywords_set_from_multiline_string(
    "reserved_keywords", oracle_reserved_keywords
)

oracle_dialect.update_keywords_set_from_multiline_string(
    "unreserved_keywords", oracle_unreserved_keywords
)

oracle_dialect.sets("bare_functions").clear()
oracle_dialect.sets("bare_functions").update(
    [
        "column_value",
        "current_date",
        "current_timestamp",
        "dbtimezone",
        "localtimestamp",
        "ora_rowscn",
        "session_user",
        "sessiontimestamp",
        "sysdate",
        "systimestamp",
        "uid",
        "user",
    ]
)


oracle_dialect.patch_lexer_matchers(
    [
        RegexLexer("word", r"[\p{L}][\p{L}\p{N}_$#]*", WordSegment),
        RegexLexer(
            "single_quote",
            r"'[^']*(?:''[^']*)*'",
            CodeSegment,
            segment_kwargs={
                "quoted_value": (r"'([^']*(?:''[^']*)*)'", 1),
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
        RegexLexer(
            "numeric_literal",
            # Like ANSI, but no bare leading-dot form (.\d+). Allow trailing-dot
            # numerics (1.) via \d+\.(?![\.\w]), keep (?=\b) for digit/identifier
            # splits, and also allow Oracle size suffixes (256K / 10P / 10E)
            # matching SizeClauseGrammar's K/M/G/T/P/E (case-insensitive) (#8110).
            r"(?>\d+\.\d+|\d+\.(?![\.\w])|\d+)(\.?[eE][+-]?\d+)?((?<=\.)|(?=\b)|(?=[KMGTPEkmgtpe]\b))",
            LiteralSegment,
        ),
    ]
)

oracle_dialect.insert_lexer_matchers(
    [
        RegexLexer(
            "alternative_quote",
            r"(?s)[nN]?[qQ]'(?:\[.*?\]|\{.*?\}|\(.*?\)|<.*?>|"
            r"(?P<delimiter>[^ \t\r\n\[\{(<]).*?(?P=delimiter))'",
            CodeSegment,
            segment_kwargs={"quoted_value": (r"(?s)[nN]?[qQ]'.(.*).'", 1)},
        ),
        RegexLexer(
            "prompt_command",
            r"PROMPT([^(\r\n)])*((?=\n)|(?=\r\n))?",
            CommentSegment,
        ),
        RegexLexer(
            "accept_command",
            (
                r"[aA][cC][cC](?:[eE][pP][tT])?"
                r"[^\S\r\n]+(?>(?:[^';(\r\n)]*'[^;(\r\n)]*[;()][^'\r\n]*')*"
                r"[^;(\r\n)]*)((?=\n)|(?=\r\n)|$)"
            ),
            CommentSegment,
        ),
        RegexLexer(
            "remark_command",
            (
                r"[rR][eE][mM](?:[aA][rR][kK])?"
                r"(?:[^\S\r\n]+(?>(?:[^';(\r\n)]*'[^;(\r\n)]*[;()][^'\r\n]*')*"
                r"[^;(\r\n)]*))?((?=\n)|(?=\r\n)|$)"
            ),
            CommentSegment,
        ),
        StringLexer("at_sign", "@", CodeSegment),
    ],
    before="word",
)

oracle_dialect.insert_lexer_matchers(
    [
        # Positional SQL*Plus substitution variables (&1, &&1) are lexed as a
        # single token so that a trailing "." terminator (e.g. `&&1.`) is left
        # as a separate segment rather than being absorbed into a numeric
        # literal (`1.`), which would lose the substitution-variable boundary.
        RegexLexer("substitution_variable", r"&&?\d+", CodeSegment),
    ],
    before="ampersand",
)

oracle_dialect.insert_lexer_matchers(
    # JSON Operators: https://www.postgresql.org/docs/9.5/functions-json.html
    [
        StringLexer("right_arrow", "=>", CodeSegment),
        StringLexer("assignment_operator", ":=", CodeSegment),
    ],
    before="equals",
)

oracle_dialect.insert_lexer_matchers(
    [
        StringLexer("power_operator", "**", CodeSegment),
    ],
    before="star",
)

oracle_dialect.add(
    SequencePseudocolumnGrammar=OneOf(
        # 3-part: schema.sequence.{NEXTVAL|CURRVAL}
        Sequence(
            Ref("NakedIdentifierSegment"),
            Ref("DotSegment"),
            Ref("NakedIdentifierSegment"),
            Ref("DotSegment"),
            OneOf("NEXTVAL", "CURRVAL"),
            allow_gaps=False,
        ),
        # 2-part: sequence.{NEXTVAL|CURRVAL}
        Sequence(
            Ref("NakedIdentifierSegment"),
            Ref("DotSegment"),
            OneOf("NEXTVAL", "CURRVAL"),
            allow_gaps=False,
        ),
    ),
    AtSignSegment=StringParser("@", SymbolSegment, type="at_sign"),
    # `%` as an attribute indicator (%TYPE, %ROWTYPE, %FOUND, ...). Distinct
    # from ModuloSegment so the global `spacing_within = touch` on
    # "binary_operator" doesn't force spaces around it as if it were arithmetic.
    AttributeIndicatorSegment=StringParser(
        "%", SymbolSegment, type="attribute_indicator"
    ),
    RightArrowSegment=StringParser("=>", SymbolSegment, type="right_arrow"),
    # Colon prefix for bind variables (:var) and trigger pseudorecords
    # (:NEW, :OLD). Distinct from ColonSegment so the global
    # `spacing_before = touch` on type "colon" doesn't collapse the
    # required space before these variables.
    BindColonSegment=StringParser(":", SymbolSegment, type="bind_colon"),
    AssignmentOperatorSegment=StringParser(
        ":=", SymbolSegment, type="assignment_operator"
    ),
    PowerOperatorSegment=StringParser("**", SymbolSegment, type="binary_operator"),
    ModOperatorSegment=StringParser("MOD", WordSegment, type="binary_operator"),
    OnCommitGrammar=Sequence(
        "ON",
        "COMMIT",
        OneOf(
            Sequence(OneOf("DROP", "PRESERVE"), Ref.keyword("DEFINITION")),
            Sequence(OneOf("DELETE", "PRESERVE"), Ref.keyword("ROWS")),
        ),
    ),
    ConnectByRootGrammar=Sequence("CONNECT_BY_ROOT", Ref("NakedIdentifierSegment")),
    PlusJoinSegment=Sequence(
        Ref("StartBracketSegment"),
        StringParser("+", SymbolSegment, type="plus_join_symbol"),
        Ref("EndBracketSegment"),
    ),
    PlusJoinGrammar=OneOf(
        Sequence(
            OneOf(
                Ref("ColumnReferenceSegment"),
                Ref("FunctionSegment"),
                Ref("LiteralGrammar"),
            ),
            Ref("EqualsSegment"),
            Ref("ColumnReferenceSegment"),
            Ref("PlusJoinSegment"),
        ),
        Sequence(
            Ref("ColumnReferenceSegment"),
            Ref("PlusJoinSegment"),
            Ref("EqualsSegment"),
            OneOf(
                Ref("ColumnReferenceSegment"),
                Ref("FunctionSegment"),
                Ref("LiteralGrammar"),
            ),
        ),
    ),
    IntervalUnitsGrammar=OneOf("YEAR", "MONTH", "DAY", "HOUR", "MINUTE", "SECOND"),
    TriggerCorrelationReferenceSegment=Ref("TriggerCorrelationReferenceSegment"),
    PivotForGrammar=Sequence(
        "FOR",
        OptionallyBracketed(Delimited(Ref("ColumnReferenceSegment"))),
    ),
    PivotInGrammar=Sequence(
        "IN",
        Bracketed(
            Delimited(
                Sequence(
                    Ref("Expression_D_Grammar"),
                    Ref("AliasExpressionSegment", optional=True),
                )
            )
        ),
    ),
    UnpivotAsCharacterLiteralGrammar=Delimited(
        Sequence(
            OptionallyBracketed(Delimited(Ref("ColumnReferenceSegment"))),
            Sequence(
                "AS",
                OptionallyBracketed(Delimited(Ref("QuotedLiteralSegment"))),
                optional=True,
            ),
        ),
    ),
    UnpivotAsNumericLiteralGrammar=Delimited(
        Sequence(
            OptionallyBracketed(Delimited(Ref("ColumnReferenceSegment"))),
            Sequence(
                "AS",
                OptionallyBracketed(Delimited(Ref("NumericLiteralSegment"))),
                optional=True,
            ),
        ),
    ),
    UnpivotInGrammar=Sequence(
        "IN",
        Bracketed(
            # Literals have to be either all characters or all numeric
            OneOf(
                Ref("UnpivotAsCharacterLiteralGrammar"),
                Ref("UnpivotAsNumericLiteralGrammar"),
            )
        ),
    ),
    UnpivotNullsGrammar=Sequence(OneOf("INCLUDE", "EXCLUDE"), "NULLS"),
    StatementAndDelimiterGrammar=Sequence(
        # PlsqlStatementSegment extends StatementSegment with ProcedureCallStatementSegment.
        # Using it here (rather than plain StatementSegment) means bare procedure-call
        # syntax is only tried inside PL/SQL block bodies (BEGIN/END, loops, IF, etc.)
        # that use OneOrMoreStatementsGrammar -> StatementAndDelimiterGrammar.
        # The top-level BatchSegment references StatementSegment directly, so it is
        # shielded from ProcedureCallStatementSegment and cannot silently absorb DDL
        # unreserved keywords (e.g. NOCACHE, NOROWDEPENDENCIES) as phantom calls.
        # Keep ELSIF (...) for the enclosing IF statement.
        Ref("PlsqlStatementSegment", exclude=Ref.keyword("ELSIF")),
        Ref("DelimiterGrammar", optional=True),
    ),
    OneOrMoreStatementsGrammar=AnyNumberOf(
        Ref("StatementAndDelimiterGrammar"),
        min_times=1,
    ),
    TimingPointGrammar=Sequence(
        OneOf("BEFORE", "AFTER", Sequence("INSTEAD", "OF")),
        OneOf("STATEMENT", Sequence("EACH", "ROW")),
    ),
    SharingClauseGrammar=Sequence("SHARING", OneOf("METADATA", "NONE"), optional=True),
    DefaultCollationClauseGrammar=Sequence(
        "DEFAULT", "COLLATION", Ref("NakedIdentifierSegment"), optional=True
    ),
    InvokerRightsClauseGrammar=Sequence("AUTHID", OneOf("CURRENT_USER", "DEFINER")),
    AccessibleByClauseGrammar=Sequence(
        "ACCESSIBLE",
        "BY",
        Delimited(
            Bracketed(
                Sequence(
                    OneOf(
                        "FUNCTION",
                        "PROCEDURE",
                        "PACKAGE",
                        "TRIGGER",
                        "TYPE",
                        optional=True,
                    ),
                    Ref("FunctionNameSegment"),
                )
            )
        ),
    ),
    DmlGrammar=OneOf(
        "DELETE",
        "INSERT",
        Sequence(
            "UPDATE",
            Sequence("OF", Delimited(Ref("ColumnReferenceSegment")), optional=True),
        ),
    ),
    FetchLimitOperandGrammar=OneOf(
        Ref("NumericLiteralSegment"),
        Ref("BindVariableSegment"),
        Ref("FunctionSegment"),
        Ref("CaseExpressionSegment", exclude=Sequence("CASE", OneOf("END", "ELSE"))),
        Sequence(
            "SQL",
            Ref("AttributeIndicatorSegment"),
            OneOf(
                "ROWCOUNT", Sequence("BULK_ROWCOUNT", Ref("BulkRowcountIndexSegment"))
            ),
        ),
        Sequence(
            Delimited(
                Ref(
                    "SingleIdentifierGrammar",
                    exclude=OneOf(
                        "END", "ELSIF", "EXCEPTION", Ref("BooleanLiteralGrammar")
                    ),
                ),
                delimiter=Ref("DotSegment"),
            ),
            Sequence(Ref("AttributeIndicatorSegment"), "ROWCOUNT", optional=True),
        ),
        Bracketed(Ref("FetchLimitExpressionGrammar")),
    ),
    FetchLimitExpressionGrammar=Delimited(
        Sequence(
            Ref("SignedSegmentGrammar", optional=True),
            Ref("FetchLimitOperandGrammar"),
        ),
        # In PL/SQL, % introduces a cursor attribute, not a modulo operation.
        delimiter=MultiStringParser(
            ["+", "-", "*", "/", "**"], SymbolSegment, type="binary_operator"
        ),
    ),
    IterationBoundsGrammar=OneOf(
        Ref("NumericLiteralSegment"),
        Ref("FunctionSegment"),
        Ref("SingleIdentifierGrammar"),
        Sequence(
            Ref("SingleIdentifierGrammar"),
            Ref("DotSegment"),
            Ref("SingleIdentifierGrammar"),
        ),
    ),
    IterationSteppedControlGrammar=Sequence(
        Ref("IterationBoundsGrammar"),
        Ref("DotSegment"),
        Ref("DotSegment"),
        Ref("IterationBoundsGrammar"),
        Sequence("BY", "STEP", optional=True),
    ),
    ParallelEnableClauseGrammar=Sequence(
        "PARALLEL_ENABLE",
        Sequence(
            Bracketed(
                "PARTITION",
                Ref("SingleIdentifierGrammar"),
                "BY",
                OneOf(
                    "ANY",
                    Sequence(
                        OneOf("HASH", "RANGE"),
                        Bracketed(Delimited(Ref("ColumnReferenceSegment"))),
                        Sequence(
                            OneOf("ORDER", "CLUSTER"),
                            Ref("ExpressionSegment"),
                            "BY",
                            Bracketed(Delimited(Ref("ColumnReferenceSegment"))),
                            optional=True,
                        ),
                    ),
                    Sequence("VALUE", Bracketed(Ref("ColumnReferenceSegment"))),
                ),
            ),
            optional=True,
        ),
    ),
    ResultCacheClauseGrammar=Sequence(
        "RESULT_CACHE",
        Sequence(
            "RELIES_ON",
            Bracketed(Delimited(Ref("SingleIdentifierGrammar"))),
            optional=True,
        ),
    ),
    PipelinedClauseGrammar=Sequence(
        "PIPELINED",
        OneOf(
            Sequence("USING", Ref("ObjectReferenceSegment"), optional=True),
            Sequence(
                OneOf("ROW", "TABLE"),
                "POLYMORPHIC",
                Sequence("USING", Ref("ObjectReferenceSegment"), optional=True),
            ),
        ),
    ),
    OracleDeferrableGrammar=OneOf(
        "DEFERRABLE",
        Sequence("NOT", "DEFERRABLE"),
    ),
    OracleInitiallyGrammar=Sequence(
        "INITIALLY",
        OneOf("IMMEDIATE", "DEFERRED"),
    ),
    OracleStoreInGrammar=Sequence(
        "STORE",
        "IN",
        Bracketed(Delimited(Ref("ObjectReferenceSegment"))),
    ),
    OracleSubstitutableColumnGrammar=OneOf(
        Sequence(
            Ref.keyword("NOT", optional=True), "SUBSTITUTABLE", "AT", "ALL", "LEVELS"
        ),
        Sequence(
            Ref.keyword("ELEMENT", optional=True),
            "IS",
            "OF",
            Ref.keyword("TYPE", optional=True),
            Bracketed("ONLY", Ref("ObjectReferenceSegment")),
        ),
    ),
    OracleCollectionItemGrammar=OneOf("COLUMN_VALUE", Ref("ColumnReferenceSegment")),
    OracleInmemoryMemcompressGrammar=OneOf(
        Sequence("NO", "MEMCOMPRESS"),
        Sequence(
            "MEMCOMPRESS",
            "FOR",
            OneOf(
                "DML",
                Sequence("QUERY", OneOf("LOW", "HIGH", optional=True)),
                Sequence("CAPACITY", OneOf("LOW", "HIGH", optional=True)),
                Sequence("ARCHIVE", OneOf("LOW", "HIGH", optional=True)),
            ),
        ),
    ),
    OracleInmemoryAttributesGrammar=AnySetOf(
        Ref("OracleInmemoryMemcompressGrammar"),
        Sequence(
            "PRIORITY",
            OneOf("NONE", "LOW", "MEDIUM", "HIGH", "CRITICAL"),
        ),
        # NOTE: Both the AUTO/BY and FOR SERVICE sub-options are
        # individually optional. This means bare `DISTRIBUTE`
        # (with neither sub-option) is accepted by the grammar.
        # This is intentional: Oracle allows `DISTRIBUTE` alone
        # to reset to the default distribution method.
        Sequence(
            "DISTRIBUTE",
            OneOf(
                "AUTO",
                Sequence(
                    "BY",
                    OneOf(
                        Sequence("ROWID", "RANGE"),
                        "PARTITION",
                        "SUBPARTITION",
                    ),
                ),
                optional=True,
            ),
            Sequence(
                "FOR",
                "SERVICE",
                OneOf(
                    "DEFAULT",
                    "ALL",
                    "NONE",
                    Ref("ObjectReferenceSegment"),
                ),
                optional=True,
            ),
        ),
        OneOf(
            Sequence("DUPLICATE", Ref.keyword("ALL", optional=True)),
            Sequence("NO", "DUPLICATE"),
        ),
    ),
    OracleTableCompressionGrammar=OneOf(
        "NOCOMPRESS",
        Sequence(
            "COMPRESS",
            OneOf(
                Ref("NumericLiteralSegment"),  # Index-organized prefix compression
                Sequence(
                    "FOR",
                    OneOf(
                        "OLTP",
                        Sequence(
                            "QUERY",
                            OneOf("LOW", "HIGH", optional=True),
                        ),
                        Sequence(
                            "ARCHIVE",
                            OneOf("LOW", "HIGH", optional=True),
                        ),
                    ),
                ),
                optional=True,
            ),
        ),
        # ROW STORE COMPRESS [ BASIC | ADVANCED ] (Oracle 11g+)
        Sequence(
            "ROW",
            "STORE",
            "COMPRESS",
            OneOf("BASIC", "ADVANCED", optional=True),
        ),
        # COLUMN STORE COMPRESS (HCC / Exadata)
        Sequence(
            "COLUMN",
            "STORE",
            "COMPRESS",
            Sequence(
                "FOR",
                OneOf(
                    Sequence("QUERY", OneOf("LOW", "HIGH", optional=True)),
                    Sequence("ARCHIVE", OneOf("LOW", "HIGH", optional=True)),
                ),
                optional=True,
            ),
            Sequence(
                Ref.keyword("NO", optional=True),
                "ROW",
                "LEVEL",
                "LOCKING",
                optional=True,
            ),
        ),
    ),
    OracleIndexOrganizedStorageOptionGrammar=OneOf(
        Sequence("MAPPING", "TABLE"),
        "NOMAPPING",
        Sequence("PCTTHRESHOLD", Ref("NumericLiteralSegment")),
        Ref("OracleIndexOrganizedOverflowSegment"),
    ),
    OracleNestedTableObjectPropertiesGrammar=Bracketed(
        Delimited(
            Ref("TableConstraintSegment"),
            Sequence(
                Ref("ColumnReferenceSegment"),
                Sequence("DEFAULT", Ref("ExpressionSegment"), optional=True),
                AnyNumberOf(Ref("ColumnConstraintSegment")),
            ),
        ),
    ),
    OracleNestedTableStorageGrammar=Sequence(
        "NESTED",
        "TABLE",
        Ref("OracleCollectionItemGrammar"),
        Ref("OracleSubstitutableColumnGrammar", optional=True),
        OneOf("LOCAL", "GLOBAL", optional=True),
        "STORE",
        "AS",
        Ref("TableReferenceSegment"),
        Bracketed(
            AnyNumberOf(
                Ref("OraclePhysicalAttributesSegment"),
                Ref("LobStorageClauseSegment"),
                Ref("OracleNestedTableStorageGrammar"),
                Sequence("ORGANIZATION", OneOf("HEAP", "INDEX")),
                Ref("OracleIndexOrganizedStorageOptionGrammar"),
                Ref("OracleNestedTableObjectPropertiesGrammar"),
                min_times=1,
            ),
            optional=True,
        ),
        Sequence(
            "RETURN",
            Ref.keyword("AS", optional=True),
            OneOf("LOCATOR", "VALUE"),
            optional=True,
        ),
    ),
    OracleLocalIndexPropertiesGrammar=Sequence(
        Ref("OracleIndexPhysicalAttributesSegment", optional=True),
        Ref("OracleLocalPartitionedIndexSegment"),
        Ref("OracleIndexPhysicalAttributesSegment", optional=True),
    ),
    OracleConstraintStateGrammar=Sequence(
        OneOf(
            Sequence(
                Ref("OracleDeferrableGrammar"),
                Ref("OracleInitiallyGrammar", optional=True),
            ),
            Sequence(
                Ref("OracleInitiallyGrammar"),
                Ref("OracleDeferrableGrammar", optional=True),
            ),
            optional=True,
        ),
        OneOf("RELY", "NORELY", optional=True),
        OneOf("ENABLE", "DISABLE", optional=True),
        OneOf("VALIDATE", "NOVALIDATE", optional=True),
    ),
    ElementSpecificationGrammar=Sequence(
        AnyNumberOf(
            Sequence(
                Ref.keyword("NOT"),
                OneOf("OVERRIDING", "FINAL", "INSTANTIABLE"),
            ),
            optional=True,
        ),
        AnyNumberOf(
            Sequence(
                OneOf("MEMBER", "STATIC"),
                OneOf(
                    Ref("CreateFunctionStatementSegment"),
                    Ref("CreateProcedureStatementSegment"),
                ),
            )
        ),
    ),
    ImplicitCursorAttributesGrammar=Sequence(
        Ref("SingleIdentifierGrammar"),
        Ref("AttributeIndicatorSegment"),
        OneOf(
            "ISOPEN",
            "FOUND",
            "NOTFOUND",
            "ROWCOUNT",
            "BULK_ROWCOUNT",
            "BULK_EXCEPTIONS",
        ),
    ),
    ObjectTypeAndSubtypeDefGrammar=Sequence(
        OneOf("OBJECT", Sequence("UNDER", Ref("ObjectReferenceSegment"))),
        Bracketed(
            Delimited(
                OneOf(
                    Sequence(
                        Ref("SingleIdentifierGrammar"),
                        Ref("DatatypeSegment"),
                    ),
                    Ref("ElementSpecificationGrammar"),
                )
            ),
            optional=True,
        ),
        AnyNumberOf(
            Sequence(
                Ref.keyword("NOT", optional=True),
                OneOf("FINAL", "INSTANTIABLE", "PERSISTABLE"),
            ),
            optional=True,
        ),
    ),
    VarrayAndNestedTypeSpecGrammar=Sequence(
        OneOf(
            Sequence(
                OneOf(
                    "VARRAY",
                    Sequence(Ref.keyword("VARYING", optional=True), "ARRAY"),
                ),
                Bracketed(Ref("NumericLiteralSegment")),
            ),
            "TABLE",
        ),
        "OF",
        OneOf(
            Sequence(
                Ref("StartBracketSegment", optional=True),
                Ref("DatatypeSegment"),
                Sequence("NOT", "NULL", optional=True),
                Ref("EndBracketSegment", optional=True),
            ),
            Sequence(
                Bracketed(
                    Sequence(
                        Ref("DatatypeSegment"),
                        Sequence("NOT", "NULL", optional=True),
                    )
                ),
                Ref.keyword("NOT", optional=True),
                Ref.keyword("PERSISTABLE", optional=True),
            ),
        ),
    ),
    ForUpdateGrammar=Sequence(
        "FOR",
        "UPDATE",
        Sequence("OF", Ref("TableReferenceSegment"), optional=True),
        # Locking behaviour: NOWAIT | WAIT integer | SKIP LOCKED
        OneOf(
            "NOWAIT",
            Sequence("WAIT", Ref("NumericLiteralSegment")),
            Sequence("SKIP", "LOCKED"),
            optional=True,
        ),
    ),
    CompileClauseGrammar=Sequence(
        "COMPILE",
        Ref.keyword("DEBUG", optional=True),
        OneOf("PACKAGE", "SPECIFICATION", "BODY", optional=True),
        Delimited(
            Ref("ParameterNameSegment"),
            Ref("EqualsSegment"),
            Ref("NakedIdentifierSegment"),
            optional=True,
        ),
        Sequence("REUSE", "SETTINGS", optional=True),
    ),
    IdentityClauseGrammar=Sequence(
        "GENERATED",
        OneOf(
            "ALWAYS",
            Sequence(
                "BY",
                "DEFAULT",
                Sequence(
                    "ON",
                    "NULL",
                    Sequence(
                        "FOR",
                        "INSERT",
                        OneOf("ONLY", Sequence("AND", "UPDATE")),
                        optional=True,
                    ),
                    optional=True,
                ),
            ),
            optional=True,
        ),
        "AS",
        "IDENTITY",
        Bracketed(Ref("IdentityOptionsGrammar"), optional=True),
    ),
    IdentityOptionsGrammar=AnyNumberOf(
        Sequence(
            OneOf(
                Sequence("START", "WITH"),
                Sequence("INCREMENT", "BY"),
                "MAXVALUE",
                "MINVALUE",
                "CACHE",
            ),
            Ref("NumericLiteralSegment"),
            Sequence("LIMIT", "VALUE", optional=True),
        ),
        "NOMAXVALUE",
        "NOMINVALUE",
        "CYCLE",
        "NOCYCLE",
        "NOCACHE",
        "ORDER",
        "NOORDER",
    ),
    SizeClauseGrammar=Sequence(
        Ref("NumericLiteralSegment"),
        RegexParser(r"[KMGTPE]?", LiteralSegment, type="size_prefix"),
    ),
    TriggerPredicatesGrammar=OneOf(
        "INSERTING",
        Sequence("UPDATING", Bracketed(Ref("QuotedLiteralSegment"), optional=True)),
        "DELETING",
    ),
    # AND binds more tightly than OR (same as SQL precedence rules).
    # Conjunction level handles AND; disjunction level handles OR.
    TriggerPredicatesConjunctionGrammar=Sequence(
        Ref.keyword("NOT", optional=True),
        Ref("TriggerPredicatesGrammar"),
        AnyNumberOf(
            Sequence(
                "AND",
                Ref.keyword("NOT", optional=True),
                Ref("TriggerPredicatesGrammar"),
            )
        ),
    ),
    # OR-level wraps the conjunction level so A OR B AND C parses as A OR (B AND C).
    TriggerPredicatesExpressionGrammar=Sequence(
        Ref("TriggerPredicatesConjunctionGrammar"),
        AnyNumberOf(
            Sequence(
                "OR",
                Ref("TriggerPredicatesConjunctionGrammar"),
            )
        ),
    ),
    JSONObjectContentSegment=Sequence(
        OneOf(Ref("StarSegment"), Delimited(Ref("JSONEntrySegment")), optional=True),
        Ref("JSONOnNullClause", optional=True),
        Ref("JSONReturningClause", optional=True),
        Ref.keyword("STRICT", optional=True),
        Sequence("WITH", "UNIQUE", "KEYS", optional=True),
    ),
    JSONEntrySegment=OneOf(
        Sequence(
            Ref("JSONRegularEntrySegment"),
            Sequence("FORMAT", "JSON", optional=True),
        ),
        Ref("WildcardIdentifierSegment"),
    ),
    JSONRegularEntrySegment=Sequence(
        OneOf(
            Sequence(
                Ref.keyword("KEY", optional=True),
                Ref("QuotedLiteralSegment"),
                "VALUE",
                Ref("ExpressionSegment"),
            ),
            Sequence(
                Ref("ExpressionSegment"),
                Sequence(Ref("ColonSegment"), Ref("ExpressionSegment"), optional=True),
            ),
            Ref("ColumnReferenceSegment"),
        )
    ),
    JSONOnNullClause=Sequence(OneOf("NULL", "ABSENT"), "ON", "NULL"),
    ExceptionWhenHandlerGrammar=Sequence(
        "WHEN",
        OneOf(
            "OTHERS",
            Sequence(
                Ref("SingleIdentifierGrammar"),
                AnyNumberOf(Sequence("OR", Ref("SingleIdentifierGrammar"))),
            ),
        ),
        "THEN",
        Indent,
        Ref("OneOrMoreStatementsGrammar"),
        Dedent,
    ),
    ExceptionBlockGrammar=Sequence(
        "EXCEPTION",
        Indent,
        # Using AnyNumberOf with min_times=1 is not greedy enough to grab multiple
        # exceptions here. So define it once, then have AnyNumberOf after.
        Ref("ExceptionWhenHandlerGrammar"),
        AnyNumberOf(Ref("ExceptionWhenHandlerGrammar")),
        Dedent,
    ),
    JSONReturningClause=Sequence(
        "RETURNING",
        OneOf(
            Sequence(
                "VARCHAR",
                Bracketed(
                    Sequence(
                        Ref("NumericLiteralSegment"),
                        OneOf("BYTE", "CHAR", optional=True),
                    ),
                    optional=True,
                ),
                Sequence("WITH", "TYPENAME", optional=True),
            ),
            Sequence(
                OneOf("CLOB", "BLOB"), Ref("SingleIdentifierGrammar", optional=True)
            ),
            "JSON",
        ),
    ),
    DBLinkAuthenticationGrammar=OneOf(
        Sequence(
            "AUTHENTICATED",
            "BY",
            Ref("RoleReferenceSegment"),
            "IDENTIFIED",
            "BY",
            Ref("SingleIdentifierGrammar"),
        ),
        Sequence("WITH", "CREDENTIAL"),
    ),
    BatchDelimiterGrammar=Ref("SlashBufferExecutorSegment"),
)

oracle_dialect.replace(
    # Oracle's word lexer also accepts non-ASCII names.
    FunctionNameIdentifierSegment=TypedParser(
        "word", WordSegment, type="function_name_identifier"
    ),
    QuotedLiteralSegment=OneOf(
        TypedParser("single_quote", LiteralSegment, type="quoted_literal"),
        TypedParser("alternative_quote", LiteralSegment, type="quoted_literal"),
    ),
    FromClauseTerminatorGrammar=ansi_dialect.get_grammar(
        "FromClauseTerminatorGrammar"
    ).copy(insert=[Ref("ReturningClauseSegment")]),
    ColumnConstraintDefaultGrammar=OneOf(
        ansi_dialect.get_grammar("ColumnConstraintDefaultGrammar"),
        Ref("SequencePseudocolumnGrammar"),
    ),
    # https://docs.oracle.com/en/database/oracle/oracle-database/19/sqlrf/DROP-TABLE.html
    DropBehaviorGrammar=Sequence(
        Sequence(
            "CASCADE",
            "CONSTRAINTS",
            optional=True,
        ),
        Ref.keyword("PURGE", optional=True),
        optional=True,
    ),
    IsClauseGrammar=OneOf(
        ansi_dialect.get_grammar("IsClauseGrammar"),
        # https://docs.oracle.com/en/database/oracle/oracle-database/26/sqlrf/is-json-condition.html
        Sequence(
            "JSON",
            OneOf(
                Sequence(
                    "VALIDATE",
                    Ref.keyword("CAST", optional=True),
                    Ref.keyword("USING", optional=True),
                    OneOf(Ref("QuotedLiteralSegment"), Ref("ObjectReferenceSegment")),
                ),
                Sequence(
                    Sequence("FORMAT", "JSON", optional=True),
                    OptionallyBracketed(OneOf("STRICT", "LAX"), optional=True),
                    Sequence(OneOf("ALLOW", "DISALLOW"), "SCALARS", optional=True),
                    Sequence(OneOf("WITH", "WITHOUT"), "UNIQUE", "KEYS", optional=True),
                ),
                optional=True,
            ),
        ),
        "EMPTY",
        Sequence(
            "OF",
            Ref.keyword("TYPE", optional=True),
            Bracketed(
                Delimited(
                    Sequence(
                        Ref.keyword("ONLY", optional=True),
                        Ref("ObjectReferenceSegment"),
                    )
                )
            ),
        ),
    ),
    NakedIdentifierSegment=SegmentGenerator(
        lambda dialect: RegexParser(
            r"[\p{L}\p{N}_]*[\p{L}][\p{L}\p{N}_#$]*",
            IdentifierSegment,
            type="naked_identifier",
            anti_template=r"^("
            + r"|".join(sorted(dialect.sets("reserved_keywords")))
            + r")$",
            casefold=str.upper,
        )
    ),
    PostFunctionGrammar=AnyNumberOf(
        Ref("WithinGroupClauseSegment"),
        Ref("KeepClauseSegment"),
        Ref("FilterClauseGrammar"),
        Ref("OverClauseSegment", optional=True),
    ),
    FunctionContentsExpressionGrammar=OneOf(
        Ref("ExpressionSegment"),
        Ref("NamedArgumentSegment"),
        Ref.keyword("DEFAULT"),
    ),
    FunctionContentsGrammar=ansi_dialect.get_grammar("FunctionContentsGrammar").copy(
        insert=[Ref("ListaggOverflowClauseSegment"), Ref("JSONObjectContentSegment")]
    ),
    TemporaryGrammar=Sequence(
        OneOf("GLOBAL", "PRIVATE"),
        Ref.keyword("TEMPORARY"),
        optional=True,
    ),
    TimeWithTZGrammar=OneOf(
        Sequence(
            "TIMESTAMP",
            Ref("BracketedArguments", optional=True),
            OneOf(
                Sequence("WITH", "LOCAL", "TIME", "ZONE"),
                Sequence(OneOf("WITH", "WITHOUT"), "TIME", "ZONE"),
                optional=True,
            ),
        ),
        Sequence(
            "TIME",
            Ref("BracketedArguments", optional=True),
            Sequence(OneOf("WITH", "WITHOUT"), "TIME", "ZONE", optional=True),
        ),
    ),
    ParameterNameSegment=RegexParser(
        r'[A-Z_][A-Z0-9_$]*|"[^"]*"', CodeSegment, type="parameter"
    ),
    JoinLikeClauseGrammar=Sequence(
        AnyNumberOf(
            Ref("PivotSegment"),
            Ref("UnpivotSegment"),
            min_times=1,
        ),
        Ref("AliasExpressionSegment", optional=True),
    ),
    LiteralGrammar=ansi_dialect.get_grammar("LiteralGrammar").copy(
        insert=[
            Ref("TriggerCorrelationReferenceSegment"),
            Ref("BindVariableSegment"),
            Ref.keyword("LEVEL"),
            Ref.keyword("ROWNUM"),
            Ref.keyword("ANY"),
        ],
        before=Ref("ArrayLiteralSegment"),
    ),
    BaseExpressionElementGrammar=ansi_dialect.get_grammar(
        "BaseExpressionElementGrammar"
    ).copy(
        insert=[
            Ref("ConnectByRootGrammar"),
            Ref("SubstitutionVariableSegment"),
        ]
    ),
    Expression_D_Grammar=Sequence(
        OneOf(
            Ref("PlusJoinGrammar"),
            Ref("BareFunctionSegment"),
            Ref("FunctionSegment"),
            Ref("TriggerCorrelationReferenceSegment"),
            Bracketed(
                OneOf(
                    # We're using the expression segment here rather than the grammar so
                    # that in the parsed structure we get nested elements.
                    Ref("ExpressionSegment"),
                    Ref("SelectableGrammar"),
                    Delimited(
                        Ref(
                            "ColumnReferenceSegment"
                        ),  # WHERE (a,b,c) IN (select a,b,c FROM...)
                        Ref(
                            "FunctionSegment"
                        ),  # WHERE (a, substr(b,1,3)) IN (select c,d FROM...)
                        Ref("LiteralGrammar"),  # WHERE (a, 2) IN (SELECT b, c FROM ...)
                        Ref("LocalAliasSegment"),  # WHERE (LOCAL.a, LOCAL.b) IN (...)
                    ),
                ),
                parse_mode=ParseMode.GREEDY,
            ),
            # Allow potential select statement without brackets
            Ref("SelectStatementSegment"),
            Ref("LiteralGrammar"),
            Ref("IntervalExpressionSegment"),
            Ref("TypedStructLiteralSegment"),
            Ref("ArrayExpressionSegment"),
            Ref("ColumnReferenceSegment"),
            # For triggers, we allow "NEW.*" but not just "*" nor "a.b.*"
            # So can't use WildcardIdentifierSegment nor WildcardExpressionSegment
            Sequence(
                Ref("SingleIdentifierGrammar"),
                Ref("ObjectReferenceDelimiterGrammar"),
                Ref("StarSegment"),
            ),
            Sequence(
                Ref("StructTypeSegment"),
                Bracketed(Delimited(Ref("ExpressionSegment"))),
            ),
            Sequence(
                Ref("DatatypeSegment"),
                # Don't use the full LiteralGrammar here
                # because only some of them are applicable.
                # Notably we shouldn't use QualifiedNumericLiteralSegment
                # here because it looks like an arithmetic operation.
                OneOf(
                    Ref("QuotedLiteralSegment"),
                    Ref("NumericLiteralSegment"),
                    Ref("BooleanLiteralGrammar"),
                    Ref("NullLiteralSegment"),
                    Ref("DateTimeLiteralGrammar"),
                ),
            ),
            Ref("LocalAliasSegment"),
            Ref("SubstitutionVariableSegment"),
            Ref("ImplicitCursorAttributesGrammar"),
            Sequence(
                Ref("ObjectReferenceSegment"),
                Bracketed(
                    OneOf(
                        Ref("ObjectReferenceSegment"),
                        Ref("SingleQuotedIdentifierSegment"),
                        Ref("NumericLiteralSegment"),
                    ),
                    optional=True,
                ),
                Ref("DotSegment", optional=True),
            ),
            terminators=[Ref("CommaSegment")],
        ),
        Ref("AccessorGrammar", optional=True),
        allow_gaps=True,
    ),
    DateTimeLiteralGrammar=Sequence(
        OneOf("DATE", "TIME", "TIMESTAMP", "INTERVAL"),
        TypedParser("single_quote", LiteralSegment, type="date_constructor_literal"),
        Sequence(
            Ref("IntervalUnitsGrammar"),
            Sequence("TO", Ref("IntervalUnitsGrammar"), optional=True),
        ),
    ),
    PreTableFunctionKeywordsGrammar=OneOf("LATERAL"),
    ConditionalCrossJoinKeywordsGrammar=Nothing(),
    UnconditionalCrossJoinKeywordsGrammar=Ref.keyword("CROSS"),
    SingleIdentifierGrammar=ansi_dialect.get_grammar("SingleIdentifierGrammar").copy(
        insert=[
            Ref("SubstitutionVariableSegment"),
        ]
    ),
    SequenceMinValueGrammar=OneOf(
        Sequence("MINVALUE", Ref("NumericLiteralSegment")),
        "NOMINVALUE",
    ),
    SequenceMaxValueGrammar=OneOf(
        Sequence("MAXVALUE", Ref("NumericLiteralSegment")),
        "NOMAXVALUE",
    ),
    FunctionParameterGrammar=Sequence(
        Ref("ParameterNameSegment"),
        OneOf(
            Sequence(
                Ref.keyword("IN", optional=True),
                OneOf(
                    Ref("DatatypeSegment"),
                    Ref("ColumnTypeReferenceSegment"),
                    Ref("RowTypeReferenceSegment"),
                ),
                Sequence(
                    OneOf(Ref("AssignmentOperatorSegment"), "DEFAULT"),
                    Ref("ExpressionSegment"),
                    optional=True,
                ),
            ),
            Sequence(
                Ref.keyword("IN", optional=True),
                "OUT",
                Ref.keyword("NOCOPY", optional=True),
                OneOf(
                    Ref("DatatypeSegment"),
                    Ref("ColumnTypeReferenceSegment"),
                    Ref("RowTypeReferenceSegment"),
                ),
            ),
        ),
    ),
    ArithmeticBinaryOperatorGrammar=ansi_dialect.get_grammar(
        "ArithmeticBinaryOperatorGrammar"
    ).copy(
        insert=[
            Ref("ModOperatorSegment"),
            Ref("PowerOperatorSegment"),
        ]
    ),
    BinaryOperatorGrammar=ansi_dialect.get_grammar("BinaryOperatorGrammar").copy(
        insert=[Ref("MultisetOperatorSegment")]
    ),
    SelectClauseTerminatorGrammar=OneOf(
        "BULK",
        "INTO",
        Ref(
            "FromKeywordSegment",
            exclude=is_distinct_from_lookbehind,
        ),
        "WHERE",
        Sequence("ORDER", "BY"),
        "LIMIT",
        "OVERLAPS",
        # In Oracle, MULTISET EXCEPT/INTERSECT/UNION are binary operators
        # on nested table collections, so we must not treat the UNION/EXCEPT/
        # INTERSECT keyword as a set-operator terminator when it is preceded
        # by MULTISET.
        Ref(
            "SetOperatorSegment",
            exclude=PrecededByMatcher(
                preceding_sequences=(("MULTISET",),),
            ),
        ),
        "FETCH",
    ),
)


class IntervalDataTypeSegment(BaseSegment):
    """An INTERVAL data type segment for Oracle.

    Handles the two Oracle interval types:
    - INTERVAL YEAR [(year_precision)] TO MONTH
    - INTERVAL DAY [(day_precision)] TO SECOND [(fractional_seconds_precision)]

    https://docs.oracle.com/en/database/oracle/oracle-database/21/sqlrf/Data-Types.html#GUID-C8C6D1D4-7B68-4A6A-BD77-DA8B5578B35C
    """

    type = "interval_data_type"
    match_grammar: Matchable = Sequence(
        "INTERVAL",
        OneOf(
            Sequence(
                "YEAR",
                Bracketed(Ref("NumericLiteralSegment"), optional=True),
                "TO",
                "MONTH",
            ),
            Sequence(
                "DAY",
                Bracketed(Ref("NumericLiteralSegment"), optional=True),
                "TO",
                "SECOND",
                Bracketed(Ref("NumericLiteralSegment"), optional=True),
            ),
        ),
    )


class DatatypeSegment(ansi.DatatypeSegment):
    """A data type segment for Oracle.

    Extends the ANSI data type segment to include Oracle-specific interval types.
    """

    match_grammar: Matchable = OneOf(
        Ref("IntervalDataTypeSegment"),
        ansi.DatatypeSegment.match_grammar,
    )


class MultisetOperatorSegment(BaseSegment):
    """A MULTISET operator (MULTISET EXCEPT/INTERSECT/UNION [ALL|DISTINCT]).

    https://docs.oracle.com/en/database/oracle/oracle-database/26/sqlrf/Multiset-Operators.html
    """

    type = "binary_operator"

    match_grammar = Sequence(
        "MULTISET",
        OneOf("EXCEPT", "INTERSECT", "UNION"),
        OneOf("ALL", "DISTINCT", optional=True),
    )


class AlterIndexStatementSegment(BaseSegment):
    """An `ALTER INDEX` statement.

    https://docs.oracle.com/en/database/oracle/oracle-database/21/sqlrf/ALTER-INDEX.html
    If possible, please keep the order below the same as Oracle's doc:
    """

    type = "alter_index_statement"
    match_grammar: Matchable = Sequence(
        "ALTER",
        "INDEX",
        Ref("IndexReferenceSegment"),
        OneOf(
            Sequence(
                "REBUILD",
                OneOf(
                    "REVERSE",
                    "NOREVERSE",
                    optional=True,
                ),
            ),
            Sequence("MONITORING", "USAGE"),
            Sequence("NOMONITORING", "USAGE"),
            Sequence("PARAMETERS", Bracketed(Ref("QuotedLiteralSegment"))),
            Sequence("RENAME", "TO", Ref("IndexReferenceSegment")),
            "COMPILE",
            "LOGGING",
            "NOLOGGING",
            "ENABLE",
            "DISABLE",
            "UNUSABLE",
            "INVISIBLE",
            "VISIBLE",
        ),
    )


class AlterTableStatementSegment(ansi.AlterTableStatementSegment):
    """An `ALTER TABLE` statement.

    https://docs.oracle.com/en/database/oracle/oracle-database/21/sqlrf/ALTER-TABLE.html
    If possible, please keep the order below the same as Oracle's doc:
    """

    match_grammar: Matchable = Sequence(
        "ALTER",
        "TABLE",
        Ref("TableReferenceSegment"),
        OneOf(
            Ref("AlterTableMoveClauseSegment"),
            Ref("AlterTablePropertiesSegment"),
            # @TODO all stuff inside this "Delimited" is not validated for Oracle
            Delimited(
                OneOf(
                    # Table options
                    Sequence(
                        Ref("ParameterNameSegment"),
                        Ref("EqualsSegment", optional=True),
                        OneOf(Ref("LiteralGrammar"), Ref("NakedIdentifierSegment")),
                    ),
                ),
            ),
            Ref("AlterTableColumnClausesSegment"),
            Ref("AlterTableConstraintClauses"),
        ),
    )


class AlterTableMoveClauseSegment(BaseSegment):
    """Move a table, optionally online and with new physical attributes.

    https://docs.oracle.com/en/database/oracle/oracle-database/19/sqlrf/ALTER-TABLE.html
    """

    type = "alter_table_move_clause"
    _partition_target = Sequence(
        OneOf("PARTITION", "SUBPARTITION"),
        OneOf(
            Sequence("FOR", Bracketed(Delimited(Ref("ExpressionSegment")))),
            Ref("ObjectReferenceSegment"),
        ),
        optional=True,
    )
    _update_indexes = Sequence(
        "UPDATE",
        Ref.keyword("GLOBAL", optional=True),
        "INDEXES",
        Bracketed(
            Delimited(
                Sequence(
                    Ref("IndexReferenceSegment"),
                    OneOf(
                        Ref("OracleUpdateIndexPartitionSegment"),
                        Ref("OracleIndexPartitionAttributesSegment"),
                    ),
                )
            ),
            optional=True,
        ),
    )

    match_grammar: Matchable = Sequence(
        "MOVE",
        _partition_target,
        AnyNumberOf(
            "ONLINE",
            Sequence("INCLUDING", "ROWS", "WHERE", Ref("ExpressionSegment")),
            # Table and column storage
            Ref("OraclePhysicalAttributesSegment"),
            Ref("LobStorageClauseSegment"),
            Ref("OracleNestedTableStorageGrammar"),
            Sequence(OneOf("ALLOW", "DISALLOW"), "CLUSTERING"),
            # Index-organized table storage
            Ref("OracleIndexOrganizedStorageOptionGrammar"),
            # Partition options and index maintenance
            Sequence("INDEXING", OneOf("ON", "OFF")),
            Sequence("READ", OneOf("ONLY", "WRITE")),
            Sequence("INVALIDATE", "GLOBAL", "INDEXES"),
            _update_indexes,
            Ref("OracleIlmClauseSegment"),
        ),
    )


class OracleIlmClauseSegment(BaseSegment):
    """An Automatic Data Optimization (ILM) clause for a table or partition.

    https://docs.oracle.com/en/database/oracle/oracle-database/19/sqlrf/ALTER-TABLE.html
    """

    type = "oracle_ilm_clause"

    _time_period = Sequence(
        Ref("NumericLiteralSegment"),
        OneOf("DAY", "DAYS", "MONTH", "MONTHS", "YEAR", "YEARS"),
    )
    _after = Sequence(
        "AFTER",
        _time_period,
        "OF",
        OneOf(Sequence("NO", OneOf("ACCESS", "MODIFICATION")), "CREATION"),
    )
    _condition = OneOf(_after, Sequence("ON", Ref("FunctionNameSegment")))
    _level = OneOf("SEGMENT", "GROUP")

    _compression_policy = OneOf(
        Sequence(Ref("OracleTableCompressionGrammar"), _level, _condition),
        Sequence(
            OneOf(
                Sequence("ROW", "STORE", "COMPRESS", "ADVANCED"),
                Sequence("COLUMN", "STORE", "COMPRESS", "FOR", "QUERY"),
            ),
            "ROW",
            "AFTER",
            _time_period,
            "OF",
            "NO",
            "MODIFICATION",
        ),
    )
    _tiering_policy = Sequence(
        "TIER",
        "TO",
        Ref("TablespaceReferenceSegment"),
        Sequence("READ", "ONLY", optional=True),
        OneOf("SEGMENT", "GROUP", optional=True),
        Sequence(_condition, optional=True),
    )
    _inmemory_policy = Sequence(
        OneOf(
            Sequence(
                "SET",
                "INMEMORY",
                Ref("OracleInmemoryAttributesGrammar", optional=True),
            ),
            Sequence(
                "MODIFY",
                "INMEMORY",
                Ref("OracleInmemoryMemcompressGrammar"),
            ),
            Sequence("NO", "INMEMORY"),
        ),
        Ref.keyword("SEGMENT", optional=True),
        _condition,
    )

    match_grammar: Matchable = Sequence(
        "ILM",
        OneOf(
            Sequence(
                "ADD",
                "POLICY",
                OneOf(_compression_policy, _tiering_policy, _inmemory_policy),
            ),
            Sequence(
                OneOf("DELETE", "ENABLE", "DISABLE"),
                "POLICY",
                Ref("SingleIdentifierGrammar"),
            ),
            "DELETE_ALL",
            "ENABLE_ALL",
            "DISABLE_ALL",
        ),
    )


class OracleUpdateIndexPartitionSegment(BaseSegment):
    """Partition or subpartition descriptions in Oracle's UPDATE INDEXES.

    https://docs.oracle.com/en/database/oracle/oracle-database/19/sqlrf/ALTER-TABLE.html
    """

    type = "oracle_update_index_partition"

    _parameters = Sequence("PARAMETERS", Bracketed(Ref("QuotedLiteralSegment")))
    _statuses = ("USABLE", "UNUSABLE")

    _subpartition = Sequence(
        "SUBPARTITION",
        Ref(
            "SingleIdentifierGrammar",
            exclude=OneOf(*_statuses, Ref("OracleIndexPartitionAttributesSegment")),
            optional=True,
        ),
        Ref("OracleIndexPartitionAttributesSegment", optional=True),
        OneOf(*_statuses, optional=True),
    )

    _subpartition_storage = OneOf(
        Ref("OracleStoreInGrammar"),
        Bracketed(Delimited(_subpartition)),
        optional=True,
    )
    _partition = Sequence(
        "PARTITION",
        Ref(
            "SingleIdentifierGrammar",
            exclude=OneOf(
                _parameters,
                *_statuses,
                Ref("OracleIndexPartitionAttributesSegment"),
                Ref("OracleStoreInGrammar"),
            ),
            optional=True,
        ),
        OneOf(
            _parameters,
            Ref("OracleIndexPartitionAttributesSegment"),
            optional=True,
        ),
        OneOf(*_statuses, optional=True),
        _subpartition_storage,
    )

    match_grammar: Matchable = OptionallyBracketed(
        Delimited(_partition, _subpartition),
    )


class OracleIndexOrganizedOverflowSegment(BaseSegment):
    """Overflow storage for an index-organized table move."""

    type = "oracle_index_organized_overflow"
    match_grammar: Matchable = Sequence(
        Sequence("INCLUDING", Ref("ColumnReferenceSegment"), optional=True),
        "OVERFLOW",
        Ref("OraclePhysicalAttributesSegment", optional=True),
    )


class LobStorageClauseSegment(BaseSegment):
    """LOB storage for LOB, VARRAY, and JSON columns moved with a table.

    https://docs.oracle.com/en/database/oracle/oracle-database/19/sqlrf/img_text/lob_storage_clause.html
    """

    type = "lob_storage_clause"
    _storage_type = OneOf("SECUREFILE", "BASICFILE", optional=True)
    _varray_target = Sequence("VARRAY", Ref("OracleCollectionItemGrammar"))
    _storage_targets = (
        Sequence(
            "LOB",
            Ref("BracketedColumnReferenceListGrammar"),
            "STORE",
            "AS",
            _storage_type,
        ),
        Sequence(
            _varray_target,
            Ref("OracleSubstitutableColumnGrammar", optional=True),
            "STORE",
            "AS",
            _storage_type,
            "LOB",
        ),
        Sequence("JSON", Ref("BracketedColumnReferenceListGrammar"), "STORE", "AS"),
    )
    # An omitted segment name can be followed immediately by another move option.
    _segment_name = Ref(
        "ObjectReferenceSegment",
        exclude=OneOf(
            *_storage_targets,
            Sequence(_varray_target, Ref("OracleSubstitutableColumnGrammar")),
            Sequence("NESTED", "TABLE"),
            Sequence("TABLESPACE", Ref("ObjectReferenceSegment")),
            Ref("StorageClauseSegment"),
            Sequence("INDEXING", OneOf("ON", "OFF")),
            Sequence("READ", OneOf("ONLY", "WRITE")),
            Sequence("INCLUDING", "ROWS"),
            "PARALLEL",
            "NOPARALLEL",
            Sequence(OneOf("ALLOW", "DISALLOW"), "CLUSTERING"),
            "UPDATE",
            Sequence("INVALIDATE", "GLOBAL", "INDEXES"),
            "ONLINE",
        ),
        optional=True,
    )
    _storage_parameters = Bracketed(
        AnyNumberOf(
            Sequence(
                "TABLESPACE",
                Ref.keyword("SET", optional=True),
                Ref("ObjectReferenceSegment"),
            ),
            Ref("StorageClauseSegment"),
            Sequence("CACHE", Ref.keyword("READS", optional=True)),
            "NOCACHE",
            "LOGGING",
            "NOLOGGING",
            "FILESYSTEM_LIKE_LOGGING",
            Sequence(
                "RETENTION",
                OneOf(
                    "MAX",
                    Sequence("MIN", Ref("NumericLiteralSegment")),
                    "AUTO",
                    "NONE",
                    optional=True,
                ),
            ),
            "DEDUPLICATE",
            "KEEP_DUPLICATES",
            Sequence("COMPRESS", OneOf("HIGH", "MEDIUM", "LOW", optional=True)),
            "NOCOMPRESS",
            Sequence(
                "ENCRYPT",
                Sequence("USING", Ref("QuotedLiteralSegment"), optional=True),
                Sequence(
                    "IDENTIFIED",
                    "BY",
                    Ref("SingleIdentifierGrammar"),
                    optional=True,
                ),
            ),
            "DECRYPT",
            Sequence(
                OneOf("CHUNK", "PCTVERSION", "FREEPOOLS"),
                Ref("NumericLiteralSegment"),
            ),
            Sequence(OneOf("ENABLE", "DISABLE"), "STORAGE", "IN", "ROW"),
            min_times=1,
        ),
        optional=True,
    )

    match_grammar: Matchable = OneOf(
        Sequence(OneOf(*_storage_targets), _segment_name, _storage_parameters),
        Sequence(_varray_target, Ref("OracleSubstitutableColumnGrammar")),
    )


class AlterTablePropertiesSegment(BaseSegment):
    """ALTER TABLE `alter_table_properties` per defined in Oracle's grammar.

    https://docs.oracle.com/en/database/oracle/oracle-database/21/sqlrf/ALTER-TABLE.html

    If possible, please match the order of this sequence with what's defined in
    Oracle's alter_table_properties grammar.
    """

    type = "alter_table_properties"

    # TODO: There are many more alter_table_properties to implement
    match_grammar = OneOf(
        # Rename
        Sequence(
            "RENAME",
            "TO",
            Ref("TableReferenceSegment"),
        ),
        Ref("OracleIlmClauseSegment"),
    )


class AlterTableColumnClausesSegment(BaseSegment):
    """ALTER TABLE `column_clauses` per defined in Oracle's grammar.

    https://docs.oracle.com/en/database/oracle/oracle-database/21/sqlrf/ALTER-TABLE.html

    If possible, please match the order of this sequence with what's defined in
    Oracle's column_clauses grammar.
    """

    type = "alter_table_column_clauses"

    match_grammar = OneOf(
        # add_column_clause
        # modify_column_clause
        Sequence(
            OneOf(
                "ADD",
                "MODIFY",
            ),
            OneOf(
                Ref("ColumnDefinitionSegment"),
                Bracketed(Delimited(Ref("ColumnDefinitionSegment"))),
            ),
        ),
        # drop_column_clause
        # @TODO: extend drop_column_clause
        Sequence(
            "DROP",
            OneOf(
                Sequence("COLUMN", Ref("ColumnReferenceSegment")),
                Bracketed(Delimited(Ref("ColumnReferenceSegment"))),
            ),
        ),
        # @TODO: add_period_clause
        # @TODO: drop_period_clause
        # rename_column_clause
        Sequence(
            "RENAME",
            "COLUMN",
            Ref("ColumnReferenceSegment"),
            "TO",
            Ref("ColumnReferenceSegment"),
        ),
        # @TODO: modify_collection_retrieval
        # @TODO: modify_LOB_storage_clause
        # @TODO: alter_varray_col_properties
    )


class AlterTableConstraintClauses(BaseSegment):
    """ALTER TABLE `constraint_clauses` per defined in Oracle's grammar.

    https://docs.oracle.com/en/database/oracle/oracle-database/21/sqlrf/ALTER-TABLE.html

    If possible, please match the order of this sequence with what's defined in
    Oracle's constraint_clauses grammar.
    """

    type = "alter_table_constraint_clauses"

    match_grammar = OneOf(
        Sequence(
            "ADD",
            OneOf(
                Ref("TableConstraintSegment"),
                Bracketed(Delimited(Ref("TableConstraintSegment"))),
            ),
        ),
        # @TODO MODIFY
        # @TODO DROP
        # drop_constraint_clause
        Sequence(
            "DROP",
            OneOf(
                Sequence(
                    "PRIMARY",
                    "KEY",
                ),
                Sequence(
                    "UNIQUE",
                    Bracketed(Ref("ColumnReferenceSegment")),
                ),
                Sequence("CONSTRAINT", Ref("ObjectReferenceSegment")),
            ),
            Ref.keyword("CASCADE", optional=True),
            Sequence(
                OneOf(
                    "KEEP",
                    "DROP",
                ),
                "INDEX",
                optional=True,
            ),
            Ref.keyword("ONLINE", optional=True),
        ),
        Sequence(
            "RENAME",
            "CONSTRAINT",
            Ref("ObjectReferenceSegment"),
            "TO",
            Ref("ObjectReferenceSegment"),
        ),
    )


class ExecuteFileSegment(BaseSegment):
    """A reference to an indextype."""

    type = "execute_file_statement"

    match_grammar = Sequence(
        OneOf(
            Sequence(
                Ref("AtSignSegment"),
                Ref("AtSignSegment", optional=True),
            ),
            "START",
        ),
        # Probably should have a better file definition but this will do for now
        AnyNumberOf(
            Ref("SingleIdentifierGrammar"),
            Ref("DotSegment"),
            Ref("SlashSegment"),
        ),
    )


class IndexTypeReferenceSegment(BaseSegment):
    """A reference to an indextype."""

    type = "indextype_reference"

    match_grammar = ansi.ObjectReferenceSegment.match_grammar.copy()


# Adding Oracle specific statements.
class StatementSegment(ansi.StatementSegment):
    """A generic segment, to any of its child subsegments.

    Override ANSI to allow exclusion of ExecuteFileSegment.
    """

    type = "statement"

    match_grammar = ansi.StatementSegment.match_grammar.copy(
        insert=[
            Ref("CommentStatementSegment"),
            Ref("CreateProcedureStatementSegment"),
            Ref("DropProcedureStatementSegment"),
            Ref("AlterFunctionStatementSegment"),
            Ref("CreateTypeStatementSegment"),
            Ref("CreateTypeBodyStatementSegment"),
            Ref("CreatePackageBodyStatementSegment"),
            Ref("CreatePackageStatementSegment"),
            Ref("AlterSessionStatementSegment"),
            Ref("DropPackageStatementSegment"),
            Ref("AlterPackageStatementSegment"),
            Ref("AlterTriggerStatementSegment"),
            Ref("BeginEndSegment"),
            Ref("AssignmentStatementSegment"),
            Ref("RecordTypeDefinitionSegment"),
            Ref("DeclareCursorVariableSegment"),
            Ref("ExecuteImmediateSegment"),
            Ref("FunctionSegment"),
            Ref("IfExpressionStatement"),
            Ref("CaseExpressionSegment"),
            Ref("NullStatementSegment"),
            Ref("ForLoopStatementSegment"),
            Ref("WhileLoopStatementSegment"),
            Ref("LoopStatementSegment"),
            Ref("ForAllStatementSegment"),
            Ref("OpenStatementSegment"),
            Ref("CloseStatementSegment"),
            Ref("OpenForStatementSegment"),
            Ref("FetchStatementSegment"),
            Ref("ExitStatementSegment"),
            Ref("ContinueStatementSegment"),
            Ref("RaiseStatementSegment"),
            Ref("ReturnStatementSegment"),
            Ref("AlterIndexStatementSegment"),
            Ref("CreateDatabaseLinkStatementSegment"),
            Ref("DropDatabaseLinkStatementSegment"),
            Ref("AlterDatabaseLinkStatementSegment"),
            Ref("CreateSynonymStatementSegment"),
            Ref("DropSynonymStatementSegment"),
            Ref("AlterSynonymStatementSegment"),
            Ref("DropProfileStatementSegment"),
            Ref("DropClusterStatementSegment"),
        ],
    )


class PlsqlStatementSegment(StatementSegment):
    """PL/SQL block statement with bare procedure call support.

    Adds `ProcedureCallStatementSegment` (e.g. `my_proc;`) for use
    inside PL/SQL blocks only. This avoids a bug where unreserved DDL
    keywords (e.g. `NOCACHE`, `NOROWDEPENDENCIES`) could be silently
    consumed as phantom procedure calls at the top level, hiding real
    syntax errors. The bug was triggered by Python 3.14's changed
    dictionary iteration order affecting `longest_match` branch
    selection; earlier Python versions happened to avoid it due to
    different internal ordering, making the behaviour non-deterministic
    across runtimes.

    *Known limitation*: bare procedure calls outside a PL/SQL block
    (i.e. not inside `BEGIN/END`, loops, or `IF`) are not supported
    and will produce a parse error. Supporting both safely would require
    a context-aware grammar that can distinguish unreserved DDL keywords
    from procedure names -- not possible with the flat `BatchSegment`
    architecture.
    """

    type = "statement"

    match_grammar = StatementSegment.match_grammar.copy(
        insert=[
            # Must be last: bare reference or call without parentheses used as
            # a statement (procedure call).  More specific segments above take
            # priority when the lookahead matches their keywords.
            Ref("ProcedureCallStatementSegment"),
        ],
    )


class AlterSessionStatementSegment(BaseSegment):
    """An `ALTER SESSION` statement.

    https://docs.oracle.com/en/database/oracle/oracle-database/23/sqlrf/ALTER-SESSION.html
    """

    type = "alter_session_statement"

    match_grammar: Matchable = Sequence(
        "ALTER",
        "SESSION",
        OneOf(
            Sequence("ADVISE", OneOf("COMMIT", "ROLLBACK", "NOTHING")),
            Sequence(
                "CLOSE",
                "DATABASE",
                "LINK",
                Ref("DatabaseLinkReferenceSegment"),
            ),
            Sequence(
                OneOf("ENABLE", "DISABLE"),
                "COMMIT",
                "IN",
                "PROCEDURE",
            ),
            Sequence(OneOf("ENABLE", "DISABLE"), "GUARD"),
            Sequence(
                "ENABLE",
                "PARALLEL",
                OneOf("DML", "DDL", "QUERY"),
                Sequence("PARALLEL", Ref("NumericLiteralSegment"), optional=True),
            ),
            Sequence(
                "DISABLE",
                "PARALLEL",
                OneOf("DML", "DDL", "QUERY"),
            ),
            Sequence(
                "FORCE",
                "PARALLEL",
                OneOf("DML", "DDL", "QUERY"),
                Sequence(
                    "PARALLEL",
                    Ref("NumericLiteralSegment"),
                    optional=True,
                ),
            ),
            Sequence(
                "ENABLE",
                "RESUMABLE",
                Sequence("TIMEOUT", Ref("NumericLiteralSegment"), optional=True),
                Sequence("NAME", Ref("QuotedLiteralSegment"), optional=True),
            ),
            Sequence("DISABLE", "RESUMABLE"),
            Sequence(OneOf("ENABLE", "DISABLE"), "SHARD", "DDL"),
            Sequence("SYNC", "WITH", "PRIMARY"),
            Sequence(
                "SET",
                AnyNumberOf(
                    Sequence(
                        "ISOLATION_LEVEL",
                        Ref("EqualsSegment"),
                        OneOf("SERIALIZABLE", Sequence("READ", "COMMITTED")),
                    ),
                    Sequence(
                        OneOf("CONSTRAINT", "CONSTRAINTS"),
                        Ref("EqualsSegment"),
                        OneOf("IMMEDIATE", "DEFERRED", "DEFAULT"),
                    ),
                    Sequence(
                        "TIME_ZONE",
                        Ref("EqualsSegment"),
                        OneOf(
                            "LOCAL",
                            "DBTIMEZONE",
                            Ref("QuotedLiteralSegment"),
                        ),
                    ),
                    Sequence(
                        "ROW",
                        "ARCHIVAL",
                        "VISIBILITY",
                        Ref("EqualsSegment"),
                        OneOf("ACTIVE", "ALL"),
                    ),
                    Sequence(
                        "CONTAINER",
                        Ref("EqualsSegment"),
                        Ref("ObjectReferenceSegment"),
                        Sequence(
                            "SERVICE",
                            Ref("EqualsSegment"),
                            Ref("ObjectReferenceSegment"),
                            optional=True,
                        ),
                    ),
                    Sequence(
                        Ref("ParameterNameSegment"),
                        Ref("EqualsSegment"),
                        OneOf("DEFAULT", Ref("ExpressionSegment")),
                    ),
                    min_times=1,
                ),
            ),
        ),
    )


class FileSegment(BaseFileSegment):
    """A segment representing a whole file or script.

    We override default as Oracle allows concept of several
    batches of commands separated by '/' as well as usual
    semicolon-separated statement lines and ExecuteFileSegment.

    This is also the default "root" segment of the dialect,
    and so is usually instantiated directly. It therefore
    has no match_grammar.
    """

    match_grammar = Sequence(
        AnyNumberOf(
            Ref("BatchSegment"),
            Ref("ExecuteFileSegment"),
        ),
    )


class BatchSegment(BaseSegment):
    """A segment representing a '/' batch within a file or script."""

    type = "batch"
    match_grammar = OneOf(
        Sequence(
            Delimited(
                OneOf(
                    Ref("SqlplusSetStatementSegment"),
                    Ref("SqlplusShowStatementSegment"),
                    Ref("SqlplusWheneverStatementSegment"),
                    Ref("StatementSegment"),
                ),
                delimiter=AnyNumberOf(Ref("DelimiterGrammar"), min_times=1),
                allow_gaps=True,
                allow_trailing=True,
            ),
            Ref("BatchDelimiterGrammar", optional=True),
        ),
        Ref("BatchDelimiterGrammar"),
    )


class SlashBufferExecutorSegment(BaseSegment):
    """A `/` standalone, functioning as a batch delimiter for SQL*Plus."""

    type = "slash_buffer_executor"
    match_grammar = Ref("SlashSegment")


class SqlplusSetStatementSegment(BaseSegment):
    """A SQL*Plus `SET` command.

    Only valid in SQL*Plus, not in the SQL language itself. Covers the system
    variables commonly used in deployment scripts. Each accepts its full name or
    its shortest documented abbreviation, and one command can set several of them,
    e.g. SET ECHO OFF FEEDBACK OFF.

    https://docs.oracle.com/en/database/oracle/oracle-database/26/sqpug/SET-system-variable-summary.html
    """

    type = "sqlplus_set_statement"

    _on_off = OneOf("ON", "OFF")
    # Unquoted text is a single word, which may be a reserved word (SET NULL NULL).
    # It isn't an identifier or keyword, so capitalisation rules leave it alone.
    # Double-quoted text is a literal too, not a quoted identifier.
    _text = OneOf(
        Ref("QuotedLiteralSegment"),
        TypedParser("double_quote", LiteralSegment, type="quoted_literal"),
        RegexParser(r"[^\s;/'\"]+", CodeSegment, type="sqlplus_text"),
    )
    _integer = RegexParser(r"[0-9]+", LiteralSegment, type="numeric_literal")
    # A single non-alphanumeric character, bare or quoted, e.g. SET DEFINE & or '^'.
    # A bare `;` or `/` is left alone so it still ends the statement or batch.
    _character_on_off = OneOf(
        "ON",
        "OFF",
        RegexParser(r"'[^\w\s']'", LiteralSegment, type="quoted_literal"),
        RegexParser(r"[^\w\s;/]", SymbolSegment, type="sqlplus_character"),
    )

    match_grammar = Sequence(
        "SET",
        AnyNumberOf(
            OneOf(
                # SET DEFINE {& | c | ON | OFF}, abbreviated DEF
                Sequence(OneOf("DEFINE", "DEF"), _character_on_off),
                # SET ECHO {ON | OFF}
                Sequence("ECHO", _on_off),
                # SET ESC[APE] {\ | c | ON | OFF}
                Sequence(OneOf("ESCAPE", "ESC"), _character_on_off),
                # SET FEED[BACK] {6 | n | ON | OFF | ONLY} [SQL_ID]
                Sequence(
                    OneOf("FEEDBACK", "FEED"),
                    OneOf("ON", "OFF", "ONLY", _integer),
                    Ref.keyword("SQL_ID", optional=True),
                ),
                # SET FLAGGER {OFF | ENTRY | INTERMED[IATE] | FULL}
                Sequence(
                    "FLAGGER",
                    OneOf("OFF", "ENTRY", "INTERMEDIATE", "INTERMED", "FULL"),
                ),
                # SET HEA[DING] {ON | OFF}
                Sequence(OneOf("HEADING", "HEA"), _on_off),
                # SET LIN[ESIZE] {80 | n | WINDOW}
                Sequence(
                    OneOf("LINESIZE", "LIN"),
                    OneOf("WINDOW", _integer),
                ),
                # SET LONG {80 | n}
                Sequence("LONG", _integer),
                # SET NULL text
                Sequence("NULL", _text),
                # SET PAGES[IZE] {14 | n}
                Sequence(OneOf("PAGESIZE", "PAGES"), _integer),
                # SET SCAN {ON | OFF}
                Sequence("SCAN", _on_off),
                # SET SERVEROUT[PUT] {ON | OFF} [SIZE {n | UNL[IMITED]}]
                #   [FOR[MAT] {WRA[PPED] | WOR[D_WRAPPED] | TRU[NCATED]}]
                Sequence(
                    OneOf("SERVEROUTPUT", "SERVEROUT"),
                    _on_off,
                    Sequence(
                        "SIZE",
                        OneOf("UNLIMITED", "UNL", _integer),
                        optional=True,
                    ),
                    Sequence(
                        OneOf("FORMAT", "FOR"),
                        OneOf(
                            "WRAPPED",
                            "WRA",
                            "WORD_WRAPPED",
                            "WOR",
                            "TRUNCATED",
                            "TRU",
                        ),
                        optional=True,
                    ),
                ),
                # SET SQLBL[ANKLINES] {ON | OFF}
                Sequence(OneOf("SQLBLANKLINES", "SQLBL"), _on_off),
                # SET SUF[FIX] {SQL | text}
                Sequence(OneOf("SUFFIX", "SUF"), _text),
                # SET TERM[OUT] {ON | OFF}
                Sequence(OneOf("TERMOUT", "TERM"), _on_off),
                # SET TI[ME] {ON | OFF}
                Sequence(OneOf("TIME", "TI"), _on_off),
                # SET TIMI[NG] {ON | OFF}
                Sequence(OneOf("TIMING", "TIMI"), _on_off),
                # SET TRIMS[POOL] {ON | OFF}
                Sequence(OneOf("TRIMSPOOL", "TRIMS"), _on_off),
                # SET VER[IFY] {ON | OFF}
                Sequence(OneOf("VERIFY", "VER"), _on_off),
            ),
            min_times=1,
        ),
    )


class SqlplusShowStatementSegment(BaseSegment):
    """A SQL*Plus `SHOW` command.

    Only valid in SQL*Plus, not in the SQL language itself.

    https://docs.oracle.com/en/database/oracle/oracle-database/26/sqpug/SHOW.html
    """

    type = "sqlplus_show_statement"

    # Object types accepted by SHOW ERRORS.
    _errors_object_type = OneOf(
        Sequence("ANALYTIC", "VIEW"),
        Sequence("ATTRIBUTE", "DIMENSION"),
        "HIERARCHY",
        "FUNCTION",
        "PROCEDURE",
        "TRIGGER",
        "VIEW",
        "DIMENSION",
        Sequence("PACKAGE", Ref.keyword("BODY", optional=True)),
        Sequence("TYPE", Ref.keyword("BODY", optional=True)),
        Sequence("JAVA", "CLASS"),
    )

    match_grammar = Sequence(
        OneOf("SHOW", "SHO"),
        OneOf(
            # SHOW ERR[ORS] [object_type [schema.]name]
            Sequence(
                OneOf("ERRORS", "ERR"),
                Sequence(
                    _errors_object_type,
                    Ref("ObjectReferenceSegment"),
                    optional=True,
                ),
            ),
            # SHOW PARAMETER[S] [name]
            Sequence(
                OneOf("PARAMETERS", "PARAMETER"),
                Ref("ParameterNameSegment", optional=True),
            ),
            # SHOW SPPARAMETER[S] [name]
            Sequence(
                OneOf("SPPARAMETERS", "SPPARAMETER"),
                Ref("ParameterNameSegment", optional=True),
            ),
            # SHOW RECYC[LEBIN] [original_name]
            Sequence(
                OneOf("RECYCLEBIN", "RECYC"),
                Ref("ObjectReferenceSegment", optional=True),
            ),
            # SHOW CONN[ECTION] NETS[ERVICENAMES] [net_service_name ...]
            Sequence(
                OneOf("CONNECTION", "CONN"),
                OneOf("NETSERVICENAMES", "NETS"),
                AnyNumberOf(Ref("ObjectReferenceSegment")),
            ),
            # Single-keyword options.
            "ALL",
            "USER",
            "SGA",
            "PDBS",
            "EDITION",
            "HISTORY",
            "LNO",
            "PNO",
            "SQLCODE",
            "CON_ID",
            "CON_NAME",
            "XQUERY",
            OneOf("RELEASE", "REL"),
            OneOf("BTITLE", "BTI"),
            OneOf("TTITLE", "TTI"),
            OneOf("REPFOOTER", "REPF"),
            OneOf("REPHEADER", "REPH"),
            OneOf("LOBPREFETCH", "LOBPREF"),
            OneOf("ROWPREFETCH", "ROWPREF"),
            OneOf("SPOOL", "SPOO"),
            OneOf("STATEMENTCACHE", "STATEMENTC"),
            # Any other SET system variable (e.g. LINESIZE, PAGESIZE).
            Ref("SingleIdentifierGrammar"),
        ),
    )


class SqlplusWheneverStatementSegment(BaseSegment):
    """A SQL*Plus `WHENEVER OSERROR` or `WHENEVER SQLERROR` command.

    https://docs.oracle.com/en/database/oracle/oracle-database/19/sqpug/WHENEVER-OSERROR.html
    https://docs.oracle.com/en/database/oracle/oracle-database/19/sqpug/WHENEVER-SQLERROR.html
    """

    type = "sqlplus_whenever_statement"

    _variable = Sequence(
        Ref("ParameterNameSegment", exclude=OneOf("COMMIT", "ROLLBACK")),
        Sequence(
            Ref("DotSegment"),
            Ref("ParameterNameSegment"),
            allow_gaps=False,
            optional=True,
        ),
        allow_gaps=False,
    )
    _exit_status = OneOf(
        "SUCCESS",
        "FAILURE",
        "WARNING",
        Ref("NumericLiteralSegment"),
        Ref("QualifiedNumericLiteralSegment"),
        Ref("BindVariableSegment"),
        _variable,
    )
    match_grammar = Sequence(
        "WHENEVER",
        OneOf("OSERROR", "SQLERROR"),
        OneOf(
            Sequence(
                "EXIT",
                Sequence(_exit_status, optional=True),
                OneOf("COMMIT", "ROLLBACK", optional=True),
            ),
            Sequence(
                "CONTINUE",
                OneOf("COMMIT", "ROLLBACK", "NONE", optional=True),
            ),
        ),
        parse_mode=ParseMode.GREEDY_ONCE_STARTED,
        terminators=[
            # SQL*Plus commands end at a newline, even without a semicolon.
            TypedParser("newline", NewlineSegment),
            Ref("DelimiterGrammar"),
        ],
    )


class CommentStatementSegment(BaseSegment):
    """A `Comment` statement.

    COMMENT [text]
    https://docs.oracle.com/cd/B19306_01/server.102/b14200/statements_4009.htm
    """

    type = "comment_statement"

    match_grammar = Sequence(
        "COMMENT",
        "ON",
        Sequence(
            OneOf(
                Sequence(
                    "TABLE",
                    Ref("TableReferenceSegment"),
                ),
                Sequence(
                    "COLUMN",
                    Ref("ColumnReferenceSegment"),
                ),
                Sequence(
                    "OPERATOR",
                    Ref("ObjectReferenceSegment"),
                ),
                Sequence(
                    "INDEXTYPE",
                    Ref("IndexTypeReferenceSegment"),
                ),
                Sequence(
                    "MATERIALIZED",
                    "VIEW",
                    Ref("TableReferenceSegment"),
                ),
            ),
            Sequence("IS", OneOf(Ref("QuotedLiteralSegment"), "NULL")),
        ),
    )


# need to ignore type due to mypy rules on type variables
# see https://mypy.readthedocs.io/en/stable/common_issues.html#variables-vs-type-aliases
# for details
class TableReferenceSegment(ansi.ObjectReferenceSegment):
    """A reference to an table, CTE, subquery or alias.

    Extended from ANSI to allow Database Link syntax using AtSignSegment
    """

    type = "table_reference"
    match_grammar: Matchable = Delimited(
        Ref("SingleIdentifierGrammar"),
        delimiter=OneOf(
            Ref("DotSegment"),
            Sequence(Ref("DotSegment"), Ref("DotSegment")),
            Ref("AtSignSegment"),
        ),
        terminators=[
            "ON",
            "AS",
            "USING",
            Ref("CommaSegment"),
            Ref("CastOperatorSegment"),
            Ref("StartSquareBracketSegment"),
            Ref("StartBracketSegment"),
            Ref("BinaryOperatorGrammar"),
            Ref("ColonSegment"),
            Ref("DelimiterGrammar"),
            Ref("JoinLikeClauseGrammar"),
            BracketedSegment,
        ],
        allow_gaps=False,
    )


class FetchClauseSegment(ansi.FetchClauseSegment):
    """A `FETCH` clause, which in Oracle can limit by a percentage of rows.

    https://docs.oracle.com/en/database/oracle/oracle-database/23/sqlrf/SELECT.html
    """

    match_grammar: Matchable = Sequence(
        "FETCH",
        OneOf(
            "FIRST",
            "NEXT",
        ),
        Sequence(
            OneOf(
                Ref("NumericLiteralSegment"),
                Ref("ExpressionSegment", exclude=Ref.keyword("ROW")),
            ),
            Ref.keyword("PERCENT", optional=True),
            optional=True,
        ),
        OneOf("ROW", "ROWS"),
        OneOf("ONLY", Sequence("WITH", "TIES")),
    )


# A slash followed by a comment is a delimiter when the next token is a
# likely statement starter or there is no next token. Otherwise the slash may
# be a division operator with its right operand on the next line.
#
# These Oracle 19c references help check candidate keywords for this heuristic:
#   SQL statements: https://docs.oracle.com/en/database/oracle/oracle-database/19/sqlqr/SQL-Statements.html
#   SQL*Plus commands: https://docs.oracle.com/en/database/oracle/oracle-database/19/sqpug/SQL-Plus-command-summary.html
ORACLE_STATEMENT_STARTERS = frozenset(
    {
        "ACCEPT",
        "ALTER",
        "ANALYZE",
        "AUDIT",
        "BEGIN",
        "CALL",
        "COLUMN",
        "COMMENT",
        "COMMIT",
        "CONNECT",
        "CREATE",
        "DECLARE",
        "DEFINE",
        "DELETE",
        "DESC",
        "DESCRIBE",
        "DISCONNECT",
        "DROP",
        "EXEC",
        "EXECUTE",
        "EXIT",
        "EXPLAIN",
        "FLASHBACK",
        "GRANT",
        "HOST",
        "INSERT",
        "LOCK",
        "MERGE",
        "NOAUDIT",
        "PAUSE",
        "PRINT",
        "PROMPT",
        "PURGE",
        "REM",
        "REMARK",
        "RENAME",
        "REVOKE",
        "ROLLBACK",
        "SAVEPOINT",
        "SELECT",
        "SET",
        "SHOW",
        "SPOOL",
        "START",
        "TRUNCATE",
        "UNDEFINE",
        "UPDATE",
        "VALIDATE",
        "VARIABLE",
        "WHENEVER",
        "WITH",
    }
)


class SubqueryRestrictionClauseSegment(BaseSegment):
    """Oracle `subquery_restriction_clause`.

    https://docs.oracle.com/en/database/oracle/oracle-database/19/sqlrf/SELECT.html
    """

    type = "subquery_restriction_clause"
    match_grammar: Matchable = Sequence(
        "WITH",
        OneOf(
            Sequence("READ", "ONLY"),
            Sequence("CHECK", "OPTION"),
        ),
        Sequence(
            "CONSTRAINT",
            Ref("ObjectReferenceSegment"),
            optional=True,
        ),
    )


class CreateViewStatementSegment(ansi.CreateViewStatementSegment):
    """A `CREATE VIEW` statement."""

    type = "create_view_statement"
    # https://docs.oracle.com/en/database/oracle/oracle-database/19/sqlrf/CREATE-VIEW.html
    match_grammar: Matchable = Sequence(
        "CREATE",
        Ref("OrReplaceGrammar", optional=True),
        Sequence(Ref.keyword("NO", optional=True), "FORCE", optional=True),
        OneOf(
            "EDITIONING",
            Sequence("EDITIONABLE", Ref.keyword("EDITIONING", optional=True)),
            "NONEDITIONABLE",
            optional=True,
        ),
        Ref.keyword("MATERIALIZED", optional=True),
        "VIEW",
        Ref("IfNotExistsGrammar", optional=True),
        Ref("TableReferenceSegment"),
        # Optional list of column names
        Ref("BracketedColumnReferenceListGrammar", optional=True),
        Sequence("BEQUEATH", OneOf("CURRENT_USER", "DEFINER"), optional=True),
        "AS",
        OptionallyBracketed(
            Ref("SelectableGrammar"),
            # NOTE: The SQL*Plus `/` delimiter only terminates a statement when
            # it sits on a line of its own. Using the raw batch delimiter as a
            # terminator here would also match division, e.g. `SELECT 1 / 100`.
            terminators=[
                StandaloneLineMatcher(
                    StringParser("/", SymbolSegment, type="slash"),
                    resume_keywords=sorted(ORACLE_STATEMENT_STARTERS),
                ),
                Ref("SubqueryRestrictionClauseSegment"),
            ],
        ),
        Ref("SubqueryRestrictionClauseSegment", optional=True),
        Ref("WithNoSchemaBindingClauseSegment", optional=True),
    )


class WithinGroupClauseSegment(BaseSegment):
    """An WITHIN GROUP clause for window functions."""

    type = "withingroup_clause"
    match_grammar = Sequence(
        "WITHIN",
        "GROUP",
        Bracketed(Ref("OrderByClauseSegment", optional=False)),
    )


class KeepClauseSegment(BaseSegment):
    """A KEEP clause for aggregate functions.

    https://docs.oracle.com/en/database/oracle/oracle-database/21/sqlrf/FIRST.html
    """

    type = "keep_clause"
    match_grammar = Sequence(
        "KEEP",
        Bracketed(
            Sequence(
                "DENSE_RANK",
                OneOf("FIRST", "LAST"),
                Ref("OrderByClauseSegment"),
            )
        ),
    )


class ListaggOverflowClauseSegment(BaseSegment):
    """ON OVERFLOW clause of listagg function."""

    type = "listagg_overflow_clause"
    match_grammar = Sequence(
        "ON",
        "OVERFLOW",
        OneOf(
            "ERROR",
            Sequence(
                "TRUNCATE",
                Ref("SingleQuotedIdentifierSegment", optional=True),
                OneOf("WITH", "WITHOUT", optional=True),
                Ref.keyword("COUNT", optional=True),
            ),
        ),
    )


class NamedArgumentSegment(BaseSegment):
    """Named argument to a function.

    https://docs.oracle.com/en/database/oracle/oracle-database/26/lnpls/plsql-subprograms.html
    """

    type = "named_argument"
    match_grammar = Sequence(
        Ref("NakedIdentifierSegment"),
        Ref("RightArrowSegment"),
        Ref("ExpressionSegment"),
    )


class CreateTableStatementSegment(BaseSegment):
    """A CREATE TABLE statement.

    https://docs.oracle.com/en/database/oracle/oracle-database/19/sqlrf/CREATE-TABLE.html
    https://oracle-base.com/articles/misc/temporary-tables
    https://oracle-base.com/articles/18c/private-temporary-tables-18c
    """

    type = "create_table_statement"
    _partitioning = Sequence(
        Ref("PartitionBySegment"),
        Ref("OraclePhysicalAttributesSegment", optional=True),
        optional=True,
    )

    match_grammar: Matchable = Sequence(
        "CREATE",
        Ref("OrReplaceGrammar", optional=True),
        OneOf(
            Ref("TemporaryGrammar"),
            "SHARDED",
            "DUPLICATED",
            optional=True,
        ),
        "TABLE",
        Ref("IfNotExistsGrammar", optional=True),
        Ref("TableReferenceSegment"),
        OneOf(
            # Columns and comment syntax:
            Sequence(
                Bracketed(
                    Delimited(
                        OneOf(
                            Ref("TableConstraintSegment"),
                            Ref("ColumnDefinitionSegment"),
                        ),
                    )
                ),
                Ref("CommentClauseSegment", optional=True),
                Ref("OnCommitGrammar", optional=True),
                Ref("OraclePhysicalAttributesSegment", optional=True),
                Ref("OracleIlmClauseSegment", optional=True),
                _partitioning,
            ),
            # Create AS syntax:
            Sequence(
                Ref("OnCommitGrammar", optional=True),
                Ref("OraclePhysicalAttributesSegment", optional=True),
                Ref("OracleIlmClauseSegment", optional=True),
                _partitioning,
                "AS",
                OptionallyBracketed(Ref("SelectableGrammar")),
            ),
            # Create like syntax
            Sequence("LIKE", Ref("TableReferenceSegment")),
        ),
        Ref("TableEndClauseSegment", optional=True),
    )


class PartitionBySegment(BaseSegment):
    """The `PARTITION BY CONSISTENT HASH` clause of a sharded table.

    https://docs.oracle.com/en/database/oracle/oracle-database/19/sqlrf/CREATE-TABLE.html
    """

    type = "partition_by_segment"
    match_grammar: Matchable = Sequence(
        "PARTITION",
        "BY",
        "CONSISTENT",
        "HASH",
        Bracketed(Delimited(Ref("ColumnReferenceSegment"))),
        Sequence("PARTITIONS", "AUTO", optional=True),
    )


class CreateIndexStatementSegment(ansi.CreateIndexStatementSegment):
    """A CREATE INDEX statement, Oracle-specific extension.

    The `IF NOT EXISTS` clause was introduced in Oracle Database 19c Release
    Update 19.28 onwards.

    https://docs.oracle.com/en/database/oracle/oracle-database/23/sqlrf/CREATE-INDEX.html
    """

    type = "create_index_statement"

    match_grammar: Matchable = Sequence(
        "CREATE",
        OneOf(Ref.keyword("UNIQUE"), Ref.keyword("BITMAP"), optional=True),
        "INDEX",
        Ref("IfNotExistsGrammar", optional=True),
        Ref("IndexReferenceSegment"),
        "ON",
        Ref("TableReferenceSegment"),
        Bracketed(
            Delimited(
                Ref("IndexColumnDefinitionSegment"),
            ),
        ),
        OneOf(
            Ref("OracleLocalIndexPropertiesGrammar"),
            Ref("OracleIndexPhysicalAttributesSegment"),
            optional=True,
        ),
    )


class ColumnDefinitionSegment(BaseSegment):
    """A column definition, e.g. for CREATE TABLE or ALTER TABLE."""

    type = "column_definition"
    match_grammar: Matchable = Sequence(
        Ref("SingleIdentifierGrammar"),  # Column name
        OneOf(
            AnyNumberOf(Ref("ColumnConstraintSegment")),
            Sequence(
                Ref("DatatypeSegment"),  # Column type
                # For types like VARCHAR(100), VARCHAR(100 BYTE), VARCHAR (100 CHAR)
                Bracketed(
                    Sequence(
                        Anything(),
                        OneOf(
                            "BYTE",
                            "CHAR",
                            optional=True,
                        ),
                    ),
                    optional=True,
                ),
                AnyNumberOf(Ref("ColumnConstraintSegment")),
                Ref("IdentityClauseGrammar", optional=True),
            ),
        ),
    )


class BindVariableSegment(BaseSegment):
    """Bind variable (e.g. :var, :var.field).

    https://docs.oracle.com/en/database/oracle/oracle-database/26/mlejs/bind-variables.html
    """

    type = "bind_variable"

    match_grammar = Sequence(
        OptionallyBracketed(
            Ref("BindColonSegment"),
            Ref("ParameterNameSegment"),
            Sequence(Ref("DotSegment"), Ref("ParameterNameSegment"), optional=True),
        )
    )


class ConnectByClauseSegment(BaseSegment):
    """`CONNECT BY` clause used in Hierarchical Queries.

    https://docs.oracle.com/en/database/oracle/oracle-database/21/sqlrf/Hierarchical-Queries.html
    """

    type = "connectby_clause"

    match_grammar: Matchable = Sequence(
        "CONNECT",
        "BY",
        Ref.keyword("NOCYCLE", optional=True),
        Ref("ExpressionSegment"),
    )


class StartWithClauseSegment(BaseSegment):
    """`START WITH` clause used in Hierarchical Queries.

    https://docs.oracle.com/en/database/oracle/oracle-database/21/sqlrf/Hierarchical-Queries.html
    """

    type = "startwith_clause"

    match_grammar: Matchable = Sequence(
        "START",
        "WITH",
        Ref("ExpressionSegment"),
    )


class HierarchicalQueryClauseSegment(BaseSegment):
    """Hierarchical Query.

    https://docs.oracle.com/en/database/oracle/oracle-database/21/sqlrf/Hierarchical-Queries.html
    """

    type = "hierarchical_query_clause"

    match_grammar: Matchable = OneOf(
        Sequence(
            Ref("ConnectByClauseSegment"),
            Ref("StartWithClauseSegment", optional=True),
        ),
        Sequence(
            Ref("StartWithClauseSegment"),
            Ref("ConnectByClauseSegment"),
        ),
    )


class OrderByClauseSegment(ansi.OrderByClauseSegment):
    """A `ORDER BY` clause like in `SELECT`."""

    match_grammar: Matchable = ansi.OrderByClauseSegment.match_grammar.copy(
        insert=[Ref.keyword("SIBLINGS", optional=True)], before=Ref("ByKeywordSegment")
    )


class UnorderedSelectStatementSegment(ansi.UnorderedSelectStatementSegment):
    """A `SELECT` statement without any ORDER clauses or later.

    This is designed for use in the context of set operations,
    for other use cases, we should use the main
    SelectStatementSegment.
    """

    match_grammar = ansi.UnorderedSelectStatementSegment.match_grammar.copy(
        insert=[
            Ref("HierarchicalQueryClauseSegment", optional=True),
        ],
        before=Ref("GroupByClauseSegment", optional=True),
        terminators=[
            Ref("HierarchicalQueryClauseSegment"),
            Ref("SubqueryRestrictionClauseSegment"),
            "LOG",
        ],
    ).copy(
        insert=[
            OneOf(
                Ref("IntoClauseSegment"),
                Ref("BulkCollectIntoClauseSegment"),
                optional=True,
            ),
        ],
        before=Ref("FromClauseSegment", optional=True),
    )


class SelectStatementSegment(ansi.SelectStatementSegment):
    """A `SELECT` statement."""

    match_grammar: Matchable = UnorderedSelectStatementSegment.match_grammar.copy(
        insert=[
            Ref("IntoClauseSegment", optional=True),
            Ref("ForUpdateGrammar", optional=True),
            Ref("OrderByClauseSegment", optional=True),
            Ref("FetchClauseSegment", optional=True),
            Ref("LimitClauseSegment", optional=True),
            Ref("NamedWindowSegment", optional=True),
            Ref("ForUpdateGrammar", optional=True),
        ],
        replace_terminators=True,
        terminators=[
            Ref("SetOperatorSegment"),
            Ref("WithNoSchemaBindingClauseSegment"),
            Ref("WithDataClauseSegment"),
            Ref("SubqueryRestrictionClauseSegment"),
            "LOG",
        ],
    )


class GreaterThanOrEqualToSegment(CompositeComparisonOperatorSegment):
    """Allow spaces between operators."""

    match_grammar = OneOf(
        Sequence(
            Ref("RawGreaterThanSegment"),
            Ref("RawEqualsSegment"),
        ),
        Sequence(
            Ref("RawNotSegment"),
            Ref("RawLessThanSegment"),
        ),
    )


class LessThanOrEqualToSegment(CompositeComparisonOperatorSegment):
    """Allow spaces between operators."""

    match_grammar = OneOf(
        Sequence(
            Ref("RawLessThanSegment"),
            Ref("RawEqualsSegment"),
        ),
        Sequence(
            Ref("RawNotSegment"),
            Ref("RawGreaterThanSegment"),
        ),
    )


class NotEqualToSegment(CompositeComparisonOperatorSegment):
    """Allow spaces between operators."""

    match_grammar = OneOf(
        Sequence(Ref("RawNotSegment"), Ref("RawEqualsSegment")),
        Sequence(Ref("RawLessThanSegment"), Ref("RawGreaterThanSegment")),
    )


class PivotSegment(BaseSegment):
    """Pivot clause.

    https://docs.oracle.com/en/database/oracle/oracle-database/21/sqlrf/SELECT.html
    """

    type = "pivot_clause"

    match_grammar: Matchable = Sequence(
        "PIVOT",
        Ref.keyword("XML", optional=True),
        Bracketed(
            Delimited(
                Sequence(
                    Ref("FunctionSegment"), Ref("AliasExpressionSegment", optional=True)
                )
            ),
            Ref("PivotForGrammar"),
            Ref("PivotInGrammar"),
        ),
    )


class TriggerCorrelationNameSegment(BaseSegment):
    """A correlation name like OLD, NEW, or PARENT."""

    type = "trigger_correlation_name"
    match_grammar = OneOf("OLD", "NEW", "PARENT")


class TriggerCorrelationReferenceSegment(BaseSegment):
    """Trigger pseudorecord reference (:NEW, :OLD, :PARENT)."""

    type = "bind_variable"

    match_grammar = Sequence(
        Ref("BindColonSegment"),
        Ref("TriggerCorrelationNameSegment"),
        Sequence(
            Ref("DotSegment"),
            Ref("SingleIdentifierGrammar"),
            optional=True,
        ),
        allow_gaps=False,
    )


class UnpivotSegment(BaseSegment):
    """Unpivot clause.

    https://docs.oracle.com/en/database/oracle/oracle-database/21/sqlrf/SELECT.html
    """

    type = "unpivot_clause"

    match_grammar: Matchable = Sequence(
        "UNPIVOT",
        Ref("UnpivotNullsGrammar", optional=True),
        Bracketed(
            OptionallyBracketed(Delimited(Ref("ColumnReferenceSegment"))),
            Ref("PivotForGrammar"),
            Ref("UnpivotInGrammar"),
        ),
    )


class ObjectReferenceSegment(ansi.ObjectReferenceSegment):
    """A reference to an object."""

    # Allow whitespace
    match_grammar: Matchable = Delimited(
        Ref("SingleIdentifierGrammar"),
        delimiter=Ref("ObjectReferenceDelimiterGrammar"),
        terminators=[Ref("ObjectReferenceTerminatorGrammar")],
        allow_gaps=True,
    )


class ColumnReferenceSegment(ObjectReferenceSegment):
    """A reference to column, field or alias."""

    type = "column_reference"
    match_grammar: Matchable = OneOf(
        ObjectReferenceSegment.match_grammar,
        # Oracle generates this column for nested table storage.
        StringParser("NESTED_TABLE_ID", IdentifierSegment, type="naked_identifier"),
    )


class FunctionNameSegment(BaseSegment):
    """Function name, including any prefix bits, e.g. project or schema."""

    type = "function_name"
    match_grammar: Matchable = Sequence(
        # Project name, schema identifier, etc.
        AnyNumberOf(
            Sequence(
                Ref("SingleIdentifierGrammar"),
                Ref("DotSegment"),
            ),
            terminators=[Ref("BracketedSegment")],
        ),
        # Base function name
        Delimited(
            OneOf(
                Ref("FunctionNameIdentifierSegment"),
                Ref("QuotedIdentifierSegment"),
                terminators=[Ref("BracketedSegment")],
            ),
            delimiter=Ref("AtSignSegment"),
        ),
        allow_gaps=False,
    )


class SubstitutionVariableSegment(BaseSegment):
    """SQL*Plus substitution variable (&var, &&var, &1, &&1).

    Substitution variables are referenced either by name (``&var``, ``&&var``)
    or by position (``&1``, ``&&1``), the latter being substituted from the
    arguments passed to the calling script.

    https://docs.oracle.com/en/database/oracle/oracle-database/26/sqpug/using-substitution-variables-sqlplus.html
    """

    type = "substitution_variable"

    match_grammar = OneOf(
        # Positional (&1, &&1): lexed as a single token so the trailing "."
        # terminator is not swallowed into a numeric literal.
        TypedParser("substitution_variable", CodeSegment),
        # Named (&var, &&var).
        Sequence(
            Ref("AmpersandSegment"),
            Ref("AmpersandSegment", optional=True),
            Ref("SingleIdentifierGrammar"),
            allow_gaps=False,
        ),
    )


class JsonTableColumnDefinitionSegment(BaseSegment):
    """A column definition in a JSON_TABLE COLUMNS clause.

    https://docs.oracle.com/en/database/oracle/oracle-database/19/sqlrf/JSON_TABLE.html
    """

    type = "json_table_column_definition"
    match_grammar: Matchable = OneOf(
        # FOR ORDINALITY: col_name FOR ORDINALITY
        Sequence(
            Ref("SingleIdentifierGrammar"),
            "FOR",
            "ORDINALITY",
        ),
        # NESTED [PATH] path_expr COLUMNS(...)
        Sequence(
            "NESTED",
            Ref.keyword("PATH", optional=True),
            Ref("QuotedLiteralSegment"),
            Ref("JsonTableColumnsClauseSegment"),
        ),
        # Regular column: col_name type [FORMAT JSON] [PATH path_expr] [error_handling]
        Sequence(
            Ref("SingleIdentifierGrammar"),
            Ref("DatatypeSegment"),
            Sequence("FORMAT", "JSON", optional=True),
            Sequence(
                "PATH",
                Ref("QuotedLiteralSegment"),
                optional=True,
            ),
            AnyNumberOf(
                Sequence(
                    OneOf(
                        "NULL",
                        "ERROR",
                        Sequence("DEFAULT", Ref("ExpressionSegment")),
                    ),
                    "ON",
                    OneOf("EMPTY", "ERROR"),
                ),
            ),
        ),
    )


class JsonTableColumnsClauseSegment(BaseSegment):
    """The COLUMNS clause in a JSON_TABLE function.

    https://docs.oracle.com/en/database/oracle/oracle-database/19/sqlrf/JSON_TABLE.html
    """

    type = "json_table_columns_clause"
    match_grammar: Matchable = Sequence(
        "COLUMNS",
        Bracketed(
            Delimited(
                Ref("JsonTableColumnDefinitionSegment"),
            ),
        ),
    )


class JsonTableFunctionContentsSegment(BaseSegment):
    """JSON_TABLE function contents.

    https://docs.oracle.com/en/database/oracle/oracle-database/19/sqlrf/JSON_TABLE.html
    """

    type = "function_contents"
    match_grammar: Matchable = Bracketed(
        Ref("ExpressionSegment"),
        Ref("CommaSegment"),
        Ref("QuotedLiteralSegment"),
        AnyNumberOf(
            Sequence(
                OneOf("NULL", "ERROR"),
                "ON",
                "ERROR",
            ),
        ),
        Ref("JsonTableColumnsClauseSegment"),
    )


class JsonTableFunctionNameSegment(BaseSegment):
    """JSON_TABLE function name segment.

    Need to specify as type function_name so that linting rules identify it properly.
    """

    type = "function_name"
    match_grammar: Matchable = StringParser(
        "JSON_TABLE", WordSegment, type="function_name_identifier"
    )


class XmlAttributesFunctionNameSegment(BaseSegment):
    """XMLATTRIBUTES function name segment.

    Need to specify as type function_name so that linting rules identify it properly.
    """

    type = "function_name"
    match_grammar: Matchable = StringParser(
        "XMLATTRIBUTES", WordSegment, type="function_name_identifier"
    )


class XmlAttributesFunctionContentsSegment(BaseSegment):
    """XMLATTRIBUTES function contents.

    Each attribute takes an optional alias, either a static ``[AS] c_alias`` or a
    dynamic ``AS EVALNAME value_expr``. The generic function contents grammar
    rejects both because it only allows ``AS <datatype>``.

    https://docs.oracle.com/en/database/oracle/oracle-database/23/sqlrf/XMLATTRIBUTES.html
    """

    type = "function_contents"
    match_grammar: Matchable = Bracketed(
        Delimited(
            Sequence(
                Ref("ExpressionSegment"),
                OneOf(
                    Sequence("AS", "EVALNAME", Ref("ExpressionSegment")),
                    Ref("AliasExpressionSegment"),
                    optional=True,
                ),
            ),
        ),
    )


class FunctionSegment(ansi.FunctionSegment):
    """A scalar or aggregate function with Oracle-specific JSON_TABLE support."""

    match_grammar = ansi.FunctionSegment.match_grammar.copy(
        insert=[
            Sequence(
                Ref("JsonTableFunctionNameSegment"),
                Ref("JsonTableFunctionContentsSegment"),
            ),
            Sequence(
                Ref("XmlAttributesFunctionNameSegment"),
                Ref("XmlAttributesFunctionContentsSegment"),
            ),
        ],
        at=0,
    )


class TableExpressionSegment(ansi.TableExpressionSegment):
    """The main table expression e.g. within a FROM clause."""

    match_grammar = ansi.TableExpressionSegment.match_grammar.copy(
        insert=[
            Ref("SubstitutionVariableSegment"),
            Bracketed(
                Sequence(
                    Ref("SelectableGrammar"),
                    Ref("SubqueryRestrictionClauseSegment", optional=True),
                )
            ),
        ],
        remove=[
            Bracketed(Ref("SelectableGrammar")),
        ],
    )


class TemporalQuerySegment(ansi.TemporalQuerySegment):
    """A flashback query `AS OF TIMESTAMP|SCN <expr>` clause.

    https://docs.oracle.com/en/database/oracle/oracle-database/23/sqlrf/
    SELECT.html#GUID-CFA006CA-6FF1-4972-821E-6996142A51C6__BABIEJJI
    """

    match_grammar: Matchable = Sequence(
        "AS",
        "OF",
        OneOf("SCN", "TIMESTAMP"),
        Ref("ExpressionSegment"),
    )


class StorageClauseSegment(BaseSegment):
    """Oracle STORAGE clause for tables and indexes.

    https://docs.oracle.com/en/database/oracle/oracle-database/23/sqlrf/storage_clause.html
    """

    type = "storage_clause"

    match_grammar: Matchable = Sequence(
        "STORAGE",
        Bracketed(
            AnySetOf(
                Sequence(
                    "INITIAL",
                    OneOf(Ref("SizeClauseGrammar"), Ref("NumericLiteralSegment")),
                ),
                Sequence(
                    "NEXT",
                    OneOf(Ref("SizeClauseGrammar"), Ref("NumericLiteralSegment")),
                ),
                Sequence("MINEXTENTS", Ref("NumericLiteralSegment")),
                Sequence(
                    "MAXEXTENTS",
                    OneOf(Ref("NumericLiteralSegment"), "UNLIMITED"),
                ),
                Sequence("PCTINCREASE", Ref("NumericLiteralSegment")),
                Sequence("FREELISTS", Ref("NumericLiteralSegment")),
                Sequence("FREELIST", "GROUPS", Ref("NumericLiteralSegment")),
                Sequence("BUFFER_POOL", OneOf("DEFAULT", "KEEP", "RECYCLE")),
                Sequence("FLASH_CACHE", OneOf("DEFAULT", "KEEP", "NONE")),
                Sequence("CELL_FLASH_CACHE", OneOf("DEFAULT", "KEEP", "NONE")),
                # Max size (used for LOB segments)
                Sequence(
                    "MAXSIZE",
                    OneOf(
                        "UNLIMITED",
                        Ref("SizeClauseGrammar"),
                        Ref("NumericLiteralSegment"),
                    ),
                ),
                # Optimal size (rollback segments only)
                Sequence(
                    "OPTIMAL",
                    OneOf(
                        "NULL", Ref("SizeClauseGrammar"), Ref("NumericLiteralSegment")
                    ),
                ),
                min_times=1,
            ),
            # Use GREEDY parse mode so that once we match the opening
            # `STORAGE (` we commit to consuming everything up to the
            # closing `)`. This prevents the parser from backtracking and
            # interpreting `STORAGE(...)` as a function call when the
            # inner content is invalid (for example duplicate sub-params).
            # Instead, invalid inner tokens become unparsable children
            # of the `storage_clause`, which correctly surfaces the
            # syntax error at the clause level.
            parse_mode=ParseMode.GREEDY,
        ),
    )


class OraclePhysicalAttributesSegment(BaseSegment):
    """Oracle physical properties for tables.

    https://docs.oracle.com/en/database/oracle/oracle-database/23/sqlrf/CREATE-TABLE.html
    """

    type = "oracle_physical_attributes"

    match_grammar: Matchable = AnySetOf(
        # Segment creation policy (Oracle 11g+)
        Sequence("SEGMENT", "CREATION", OneOf("IMMEDIATE", "DEFERRED")),
        # Tablespace placement (a tablespace set for sharded tables)
        Sequence(
            "TABLESPACE",
            Ref.keyword("SET", optional=True),
            Ref("ObjectReferenceSegment"),
        ),
        # Block-level space management
        Sequence("PCTFREE", Ref("NumericLiteralSegment")),
        Sequence("PCTUSED", Ref("NumericLiteralSegment")),
        Sequence("INITRANS", Ref("NumericLiteralSegment")),
        Sequence("MAXTRANS", Ref("NumericLiteralSegment")),
        # Extent/storage parameters
        Ref("StorageClauseSegment"),
        # Redo logging
        OneOf("LOGGING", "NOLOGGING"),
        # Parallelism
        OneOf(
            "NOPARALLEL",
            Sequence("PARALLEL", Ref("NumericLiteralSegment", optional=True)),
        ),
        # Buffer cache
        OneOf("NOCACHE", "CACHE"),
        # Table/partition compression
        Ref("OracleTableCompressionGrammar"),
        # Monitoring (deprecated but still valid)
        OneOf("MONITORING", "NOMONITORING"),
        # Row movement
        Sequence(OneOf("ENABLE", "DISABLE"), "ROW", "MOVEMENT"),
        # Result cache
        Sequence(
            "RESULT_CACHE",
            Bracketed(
                Sequence("MODE", OneOf("DEFAULT", "FORCE")),
            ),
        ),
        # In-Memory column store (12c+)
        OneOf(
            Sequence(
                "INMEMORY",
                Ref("OracleInmemoryAttributesGrammar", optional=True),
            ),
            Sequence("NO", "INMEMORY"),
        ),
        # Flashback archive
        OneOf(
            Sequence(
                "FLASHBACK",
                "ARCHIVE",
                Ref("ObjectReferenceSegment", optional=True),
            ),
            Sequence("NO", "FLASHBACK", "ARCHIVE"),
        ),
        # Row dependency tracking
        OneOf("ROWDEPENDENCIES", "NOROWDEPENDENCIES"),
        min_times=1,
    )


class OracleLocalPartitionedIndexSegment(BaseSegment):
    """The LOCAL clause of an Oracle index, with optional partition details.

    https://docs.oracle.com/en/database/oracle/oracle-database/23/sqlrf/CREATE-INDEX.html
    """

    type = "oracle_local_partitioned_index"

    _attributes_and_status = Sequence(
        Ref("OracleIndexPartitionAttributesSegment", optional=True),
        OneOf("USABLE", "UNUSABLE", optional=True),
        optional=True,
    )
    _subpartition = Sequence(
        "SUBPARTITION",
        # _attributes_and_status must come first so ties treat a lone USABLE or UNUSABLE as status.
        OneOf(
            _attributes_and_status,
            Sequence(Ref("ObjectReferenceSegment"), _attributes_and_status),
            optional=True,
        ),
    )
    _partition_details = Sequence(
        _attributes_and_status,
        OneOf(
            Ref("OracleStoreInGrammar"),
            Bracketed(Delimited(_subpartition)),
            optional=True,
        ),
        optional=True,
    )

    match_grammar: Matchable = Sequence(
        "LOCAL",
        Ref("OracleStoreInGrammar", optional=True),
        Bracketed(
            Delimited(
                Sequence(
                    "PARTITION",
                    # _partition_details must come first so ties treat a lone USABLE or UNUSABLE as status.
                    OneOf(
                        _partition_details,
                        Sequence(Ref("ObjectReferenceSegment"), _partition_details),
                        optional=True,
                    ),
                )
            ),
            optional=True,
        ),
    )


class OracleIndexPartitionAttributesSegment(BaseSegment):
    """Physical attributes shared by indexes and their partitions.

    https://docs.oracle.com/en/database/oracle/oracle-database/23/sqlrf/CREATE-INDEX.html
    """

    type = "oracle_index_physical_attributes"

    match_grammar: Matchable = AnySetOf(
        # Tablespace placement
        Sequence(
            "TABLESPACE",
            OneOf(
                "DEFAULT",
                Sequence("SET", Ref("ObjectReferenceSegment")),
                Ref("ObjectReferenceSegment"),
            ),
        ),
        # Block-level space management (PCTUSED excluded – index-only allows PCTFREE)
        Sequence("PCTFREE", Ref("NumericLiteralSegment")),
        Sequence("INITRANS", Ref("NumericLiteralSegment")),
        # MAXTRANS is deprecated for indexes since Oracle 10g and not present
        # in the Oracle 23c CREATE INDEX grammar. It is retained here for
        # backward-compatibility with older Oracle versions (<=10g).
        # TODO: consider removing this entry when support for legacy Oracle
        # versions is dropped (track by minimum supported Oracle version).
        Sequence("MAXTRANS", Ref("NumericLiteralSegment")),
        # Extent/storage parameters
        Ref(
            "StorageClauseSegment",
            # STORAGE can name a partition followed by a subpartition list.
            exclude=Sequence("STORAGE", Ref("StartBracketSegment"), "SUBPARTITION"),
        ),
        # Redo logging
        OneOf("LOGGING", "NOLOGGING"),
        # Prefix or advanced index compression
        OneOf(
            "NOCOMPRESS",
            Sequence(
                "COMPRESS",
                OneOf(
                    Ref("NumericLiteralSegment"),
                    Sequence("ADVANCED", OneOf("LOW", "HIGH", optional=True)),
                    optional=True,
                ),
            ),
        ),
        min_times=1,
    )


class OracleIndexPhysicalAttributesSegment(BaseSegment):
    """Index attributes including options that apply to the entire index."""

    type = "oracle_index_physical_attributes"

    match_grammar: Matchable = OracleIndexPartitionAttributesSegment.match_grammar.copy(
        insert=[
            # Parallelism
            OneOf(
                "NOPARALLEL",
                Sequence("PARALLEL", Ref("NumericLiteralSegment", optional=True)),
            ),
            # NOSORT and REVERSE
            OneOf("NOSORT", "REVERSE"),
            # Visibility
            OneOf("VISIBLE", "INVISIBLE"),
            # Online build
            Ref.keyword("ONLINE"),
        ],
    )


class UsingIndexClauseSegment(BaseSegment):
    """Oracle USING INDEX clause within a constraint definition.

    https://docs.oracle.com/en/database/oracle/oracle-database/23/sqlrf/constraint.html
    """

    type = "using_index_clause"

    match_grammar: Matchable = Sequence(
        "USING",
        "INDEX",
        OneOf(
            Ref("OracleLocalIndexPropertiesGrammar"),
            # A non-partitioned index is global by default, and Oracle accepts an
            # explicit GLOBAL modifier here (optionally followed by index
            # attributes such as TABLESPACE), mirroring the standalone LOCAL form.
            # Placed before IndexReferenceSegment so GLOBAL is read as a keyword
            # rather than an index name, as LOCAL already is.
            Sequence(
                "GLOBAL",
                Ref("OracleIndexPhysicalAttributesSegment", optional=True),
            ),
            Ref("IndexReferenceSegment"),
            Ref("OracleIndexPhysicalAttributesSegment"),
            Bracketed(Ref("CreateIndexStatementSegment")),
            optional=True,
        ),
    )


class TableConstraintSegment(ansi.TableConstraintSegment):
    """A table constraint, e.g. for CREATE TABLE.

    https://docs.oracle.com/en/database/oracle/oracle-database/26/sqlrf/ALTER-TABLE.html
    """

    type = "table_constraint"

    # Later add support for CHECK constraint, others?
    # e.g. CONSTRAINT constraint_1 PRIMARY KEY(column_1)
    match_grammar: Matchable = Sequence(
        Sequence(  # [ CONSTRAINT <Constraint name> ]
            "CONSTRAINT", Ref("ObjectReferenceSegment"), optional=True
        ),
        OneOf(
            Sequence(
                "CHECK",
                Bracketed(Ref("ExpressionSegment")),
                Sequence("NO", "INHERIT", optional=True),
                Ref("OracleConstraintStateGrammar", optional=True),
            ),
            Sequence(  # UNIQUE ( column_name [, ... ] )
                "UNIQUE",
                Ref("BracketedColumnReferenceListGrammar"),
                Ref("UsingIndexClauseSegment", optional=True),
                Ref("OracleConstraintStateGrammar", optional=True),
            ),
            Sequence(  # PRIMARY KEY ( column_name [, ... ] ) index_parameters
                Ref("PrimaryKeyGrammar"),
                # Columns making up PRIMARY KEY constraint
                Ref("BracketedColumnReferenceListGrammar"),
                Ref("UsingIndexClauseSegment", optional=True),
                Ref("OracleConstraintStateGrammar", optional=True),
            ),
            Sequence(  # FOREIGN KEY ( column_name [, ... ] )
                # REFERENCES reftable [ ( refcolumn [, ... ] ) ]
                Ref("ForeignKeyGrammar"),
                # Local columns making up FOREIGN KEY constraint
                Ref("BracketedColumnReferenceListGrammar"),
                Ref(
                    "ReferenceDefinitionGrammar"
                ),  # REFERENCES reftable [ ( refcolumn) ]
                Ref("OracleConstraintStateGrammar", optional=True),
            ),
        ),
    )


class ColumnConstraintSegment(ansi.ColumnConstraintSegment):
    """A column constraint, e.g. for CREATE TABLE or ALTER TABLE ADD/MODIFY.

    Extends ANSI to support Oracle's inline `USING INDEX` clause, which Oracle
    allows after a column-level (unnamed-column-list) `PRIMARY KEY` or `UNIQUE`
    constraint, in addition to the table-level constraint form already handled
    by `TableConstraintSegment`.

    https://docs.oracle.com/en/database/oracle/oracle-database/23/sqlrf/constraint.html
    """

    type = "column_constraint_segment"

    match_grammar: Matchable = Sequence(
        Sequence(
            "CONSTRAINT",
            Ref("ObjectReferenceSegment"),
            optional=True,
        ),
        OneOf(
            Sequence(
                Ref.keyword("NOT", optional=True),
                "NULL",
                Ref("OracleConstraintStateGrammar", optional=True),
            ),
            Sequence(
                "CHECK",
                Bracketed(Ref("ExpressionSegment")),
                Ref("OracleConstraintStateGrammar", optional=True),
            ),
            Sequence(
                "DEFAULT",
                Ref("ColumnConstraintDefaultGrammar"),
            ),
            Sequence(
                Ref("PrimaryKeyGrammar"),
                Ref("UsingIndexClauseSegment", optional=True),
                Ref("OracleConstraintStateGrammar", optional=True),
            ),
            Sequence(
                Ref("UniqueKeyGrammar"),
                Ref("UsingIndexClauseSegment", optional=True),
                Ref("OracleConstraintStateGrammar", optional=True),
            ),
            Ref("AutoIncrementGrammar"),
            Sequence(
                Ref("ReferenceDefinitionGrammar"),
                Ref("OracleConstraintStateGrammar", optional=True),
            ),
            Ref("CommentClauseSegment"),
            Sequence("COLLATE", Ref("CollationReferenceSegment")),
            Ref("ColumnGeneratedGrammar"),
        ),
    )


class TransactionStatementSegment(BaseSegment):
    """A `COMMIT`, `ROLLBACK` or `TRANSACTION` statement."""

    type = "transaction_statement"
    match_grammar: Matchable = Sequence(
        OneOf("START", "COMMIT", "ROLLBACK"),
        OneOf("TRANSACTION", "WORK", optional=True),
        Sequence("NAME", Ref("SingleIdentifierGrammar"), optional=True),
        Sequence("AND", Ref.keyword("NO", optional=True), "CHAIN", optional=True),
    )


class CreateProcedureStatementSegment(BaseSegment):
    """A `CREATE OR ALTER PROCEDURE` statement.

    https://docs.oracle.com/en/database/oracle/oracle-database/26/lnpls/CREATE-PROCEDURE-statement.html
    """

    type = "create_procedure_statement"

    match_grammar = Sequence(
        Ref.keyword("CREATE", optional=True),
        Sequence("OR", "REPLACE", optional=True),
        OneOf("EDITIONABLE", "NONEDITIONABLE", optional=True),
        "PROCEDURE",
        Ref("IfNotExistsGrammar", optional=True),
        Ref("FunctionNameSegment"),
        Ref("FunctionParameterListGrammar", optional=True),
        Ref("SharingClauseGrammar", optional=True),
        AnyNumberOf(
            Ref("DefaultCollationClauseGrammar"),
            Ref("InvokerRightsClauseGrammar"),
            Ref("AccessibleByClauseGrammar"),
            optional=True,
        ),
        OneOf("IS", "AS", optional=True),
        AnyNumberOf(Ref("DeclareSegment"), optional=True),
        Ref("BeginEndSegment", optional=True),
        Ref("DelimiterGrammar", optional=True),
    )


class DropProcedureStatementSegment(BaseSegment):
    """A `DROP PROCEDURE` statement.

    https://docs.oracle.com/en/database/oracle/oracle-database/26/lnpls/DROP-PROCEDURE-statement.html
    """

    type = "drop_procedure_statement"

    match_grammar = Sequence(
        "DROP",
        "PROCEDURE",
        Ref("FunctionNameSegment"),
    )


class DeclareSegment(BaseSegment):
    """A declaration segment in PL/SQL.

    https://docs.oracle.com/en/database/oracle/oracle-database/26/lnpls/block.html
    """

    type = "declare_segment"

    match_grammar = Sequence(
        Ref.keyword("DECLARE", optional=True),
        Sequence(
            Indent,
            AnyNumberOf(
                Delimited(
                    OneOf(
                        Sequence(
                            OneOf(
                                Sequence(
                                    Ref("SingleIdentifierGrammar"),
                                    Ref.keyword("CONSTANT", optional=True),
                                    OneOf(
                                        Ref("DatatypeSegment"),
                                        Ref("ColumnTypeReferenceSegment"),
                                        Ref("RowTypeReferenceSegment"),
                                    ),
                                ),
                                Sequence(
                                    "PRAGMA",
                                    Ref("FunctionSegment"),
                                ),
                                Ref("CollectionTypeDefinitionSegment"),
                                Ref("RecordTypeDefinitionSegment"),
                                Ref("RefCursorTypeDefinitionSegment"),
                            ),
                            Sequence("NOT", "NULL", optional=True),
                            Sequence(
                                OneOf(
                                    Ref("AssignmentOperatorSegment"),
                                    "DEFAULT",
                                ),
                                Ref("ExpressionSegment"),
                                optional=True,
                            ),
                            Ref("DelimiterGrammar"),
                        ),
                        Ref("CreateProcedureStatementSegment"),
                        Ref("CreateFunctionStatementSegment"),
                        Ref("DeclareCursorVariableSegment"),
                    ),
                    delimiter=Ref("DelimiterGrammar"),
                    terminators=["BEGIN", "END"],
                ),
                min_times=1,
            ),
            Dedent,
            optional=True,
        ),
    )


class ColumnTypeReferenceSegment(BaseSegment):
    """A column type reference segment (e.g. `table_name.column_name%type`).

    https://docs.oracle.com/en/database/oracle/oracle-database/26/lnpls/TYPE-attribute.html
    """

    type = "column_type_reference"

    match_grammar = Sequence(
        Ref("ColumnReferenceSegment"), Ref("AttributeIndicatorSegment"), "TYPE"
    )


class RowTypeReferenceSegment(BaseSegment):
    """A column type reference segment (e.g. `table_name%rowtype`).

    https://docs.oracle.com/en/database/oracle/oracle-database/26/lnpls/ROWTYPE-attribute.html
    """

    type = "row_type_reference"

    match_grammar = Sequence(
        Ref("TableReferenceSegment"), Ref("AttributeIndicatorSegment"), "ROWTYPE"
    )


class CollectionTypeDefinitionSegment(BaseSegment):
    """A collection type definition.

    https://docs.oracle.com/en/database/oracle/oracle-database/26/lnpls/collection-variable.html
    """

    type = "collection_type"

    match_grammar = Sequence(
        "TYPE",
        Ref("SingleIdentifierGrammar"),
        "IS",
        Sequence("TABLE", "OF", optional=True),
        OneOf(
            Ref("DatatypeSegment"),
            Ref("ColumnTypeReferenceSegment"),
            Ref("RowTypeReferenceSegment"),
        ),
        Sequence("OF", Ref("DatatypeSegment"), optional=True),
        Sequence("NOT", "NULL", optional=True),
        Sequence("INDEX", "BY", Ref("DatatypeSegment"), optional=True),
    )


class RecordTypeDefinitionSegment(BaseSegment):
    """A `RECORD` type definition.

    https://docs.oracle.com/en/database/oracle/oracle-database/26/lnpls/record-variable-declaration.html
    """

    type = "record_type"

    match_grammar = Sequence(
        "TYPE",
        Ref("SingleIdentifierGrammar"),
        "IS",
        "RECORD",
        Bracketed(
            Delimited(
                Sequence(
                    Ref("SingleIdentifierGrammar"),
                    OneOf(Ref("DatatypeSegment"), Ref("ColumnTypeReferenceSegment")),
                    Sequence(
                        Sequence("NOT", "NULL", optional=True),
                        OneOf(
                            Ref("AssignmentOperatorSegment"),
                            "DEFAULT",
                        ),
                        Ref("ExpressionSegment"),
                        optional=True,
                    ),
                )
            )
        ),
    )


class RefCursorTypeDefinitionSegment(BaseSegment):
    """A `REF CURSOR TYPE` declaration.

    https://docs.oracle.com/en/database/oracle/oracle-database/26/lnpls/cursor-variable-declaration.html
    """

    type = "ref_cursor_type"

    match_grammar = Sequence(
        "TYPE",
        Ref("SingleIdentifierGrammar"),
        "IS",
        "REF",
        "CURSOR",
        Sequence(
            "RETURN",
            OneOf(
                Ref("RowTypeReferenceSegment"),
                Ref("ColumnTypeReferenceSegment"),
                Ref("ObjectReferenceSegment"),
            ),
            optional=True,
        ),
    )


class DeclareCursorVariableSegment(BaseSegment):
    """A `CURSOR` declaration.

    https://docs.oracle.com/en/database/oracle/oracle-database/26/lnpls/explicit-cursor-declaration-and-definition.html
    """

    type = "cursor_variable"

    match_grammar = Sequence(
        "CURSOR",
        Ref("SingleIdentifierGrammar"),
        Ref("FunctionParameterListGrammar", optional=True),
        Sequence(
            "RETURN",
            OneOf(
                Ref("ColumnTypeReferenceSegment"),
                Ref("RowTypeReferenceSegment"),
                Ref("DatatypeSegment"),
            ),
            optional=True,
        ),
        Sequence("IS", Indent, Ref("SelectStatementSegment"), Dedent, optional=True),
        Ref("DelimiterGrammar", optional=True),
    )


class ExecuteImmediateSegment(BaseSegment):
    """An `EXECUTE IMMEDIATE` statement.

    https://docs.oracle.com/en/database/oracle/oracle-database/26/lnpls/EXECUTE-IMMEDIATE-statement.html
    """

    type = "execute_immediate_statement"

    match_grammar = Sequence(
        "EXECUTE",
        "IMMEDIATE",
        Indent,
        Ref("ExpressionSegment"),
        OneOf(
            Ref("IntoClauseSegment"),
            Ref("BulkCollectIntoClauseSegment"),
            optional=True,
        ),
        Sequence(
            "USING",
            Delimited(
                Sequence(
                    OneOf("IN", "OUT", Sequence("IN", "OUT"), optional=True),
                    Ref("ExpressionSegment"),
                ),
            ),
            optional=True,
        ),
        Sequence(
            OneOf("RETURNING", "RETURN"),
            OneOf(
                Ref("IntoClauseSegment"),
                Ref("BulkCollectIntoClauseSegment"),
            ),
            optional=True,
        ),
        Dedent,
    )


class BeginEndSegment(BaseSegment):
    """A `BEGIN/END` block.

    Encloses multiple statements into a single statement object.

    https://docs.oracle.com/en/database/oracle/oracle-database/26/lnpls/block.html
    """

    type = "begin_end_block"
    match_grammar = Sequence(
        Ref("DeclareSegment", optional=True),
        "BEGIN",
        Indent,
        Ref("OneOrMoreStatementsGrammar"),
        Ref("ExceptionBlockGrammar", optional=True),
        Dedent,
        "END",
        Ref("ObjectReferenceSegment", optional=True),
    )


class CreateFunctionStatementSegment(BaseSegment):
    """A `CREATE OR ALTER FUNCTION` statement.

    https://docs.oracle.com/en/database/oracle/oracle-database/26/lnpls/CREATE-FUNCTION-statement.html
    """

    type = "create_function_statement"

    match_grammar = Sequence(
        Ref.keyword("CREATE", optional=True),
        Sequence("OR", "REPLACE", optional=True),
        OneOf("EDITIONABLE", "NONEDITIONABLE", optional=True),
        "FUNCTION",
        Ref("IfNotExistsGrammar", optional=True),
        Ref("FunctionNameSegment"),
        Ref("FunctionParameterListGrammar", optional=True),
        "RETURN",
        OneOf(
            Ref("ColumnTypeReferenceSegment"),
            Ref("RowTypeReferenceSegment"),
            Ref("DatatypeSegment"),
        ),
        Ref("SharingClauseGrammar", optional=True),
        AnyNumberOf(
            Ref("DefaultCollationClauseGrammar"),
            Ref("InvokerRightsClauseGrammar"),
            Ref("AccessibleByClauseGrammar"),
            "DETERMINISTIC",
            "SHARD_ENABLE",
            Ref("ParallelEnableClauseGrammar"),
            Ref("ResultCacheClauseGrammar"),
            Sequence("AGGREGATE", "USING", Ref("ObjectReferenceSegment")),
            Ref("PipelinedClauseGrammar"),
            Sequence(
                "SQL_MACRO",
                Bracketed(
                    Sequence("TYPE", Ref("RightArrowSegment")),
                    OneOf("SCALAR", "TABLE"),
                    optional=True,
                ),
            ),
            optional=True,
        ),
        OneOf("IS", "AS", optional=True),
        OneOf(
            Sequence(
                "LANGUAGE",
                "JAVA",
                "NAME",
                Ref("QuotedLiteralSegment"),
            ),
            Ref("BeginEndSegment"),
            optional=True,
        ),
        Ref("DelimiterGrammar", optional=True),
    )


class AlterFunctionStatementSegment(BaseSegment):
    """An `ALTER FUNCTION` or `ALTER PROCEDURE` statement.

    https://docs.oracle.com/en/database/oracle/oracle-database/26/lnpls/ALTER-FUNCTION-statement.html
    https://docs.oracle.com/en/database/oracle/oracle-database/26/lnpls/ALTER-PROCEDURE-statement.html
    """

    type = "alter_function_statement"

    match_grammar = Sequence(
        "ALTER",
        OneOf("FUNCTION", "PROCEDURE"),
        Ref("IfExistsGrammar", optional=True),
        Ref("FunctionNameSegment"),
        OneOf(
            Ref("CompileClauseGrammar"),
            "EDITIONABLE",
            "NONEDITIONABLE",
        ),
    )


class CreateTypeStatementSegment(BaseSegment):
    """A `CREATE TYPE` declaration.

    https://docs.oracle.com/en/database/oracle/oracle-database/26/lnpls/CREATE-TYPE-statement.html
    """

    type = "create_type_statement"

    match_grammar = Sequence(
        Ref.keyword("CREATE", optional=True),
        Sequence("OR", "REPLACE", optional=True),
        OneOf("EDITIONABLE", "NONEDITIONABLE", optional=True),
        "TYPE",
        Ref("IfNotExistsGrammar", optional=True),
        Ref("TypeReferenceSegment"),
        Ref.keyword("FORCE", optional=True),
        Sequence(
            "OID",
            Ref("SingleQuotedIdentifierSegment"),
            Ref("ObjectReferenceSegment"),
            Ref("SingleQuotedIdentifierSegment"),
            optional=True,
        ),
        Ref("SharingClauseGrammar", optional=True),
        Ref("DefaultCollationClauseGrammar", optional=True),
        AnyNumberOf(
            Ref("InvokerRightsClauseGrammar"),
            Ref("AccessibleByClauseGrammar"),
            optional=True,
        ),
        OneOf("IS", "AS", optional=True),
        OneOf(
            Ref("ObjectTypeAndSubtypeDefGrammar"),
            Ref("VarrayAndNestedTypeSpecGrammar"),
        ),
    )


class TypeReferenceSegment(ObjectReferenceSegment):
    """A reference to a type."""

    type = "type_reference"


class CreateTypeBodyStatementSegment(BaseSegment):
    """A `CREATE TYPE BODY` statement.

    https://docs.oracle.com/en/database/oracle/oracle-database/26/lnpls/CREATE-TYPE-BODY-statement.html
    """

    type = "create_type_body_statement"

    match_grammar = Sequence(
        Ref.keyword("CREATE", optional=True),
        Sequence("OR", "REPLACE", optional=True),
        OneOf("EDITIONABLE", "NONEDITIONABLE", optional=True),
        "TYPE",
        "BODY",
        Ref("IfNotExistsGrammar", optional=True),
        Ref("TypeReferenceSegment"),
        Ref("SharingClauseGrammar", optional=True),
        OneOf("IS", "AS"),
        Indent,
        Ref("ElementSpecificationGrammar"),
        Dedent,
        "END",
    )


class DropTypeStatementSegment(ansi.DropTypeStatementSegment):
    """A `DROP TYPE` statement.

    https://docs.oracle.com/en/database/oracle/oracle-database/26/lnpls/DROP-TYPE-statement.html
    """

    type = "drop_type_statement"

    match_grammar: Matchable = ansi.DropTypeStatementSegment.match_grammar.copy(
        insert=[Ref.keyword("BODY", optional=True)],
        before=Ref("IfExistsGrammar", optional=True),
    ).copy(
        insert=[OneOf("FORCE", "VALIDATE", optional=True)],
        before=Ref("DropBehaviorGrammar", optional=True),
    )


class CreatePackageBodyStatementSegment(BaseSegment):
    """A `CREATE PACKAGE BODY` statement.

    https://docs.oracle.com/en/database/oracle/oracle-database/26/lnpls/CREATE-PACKAGE-BODY-statement.html
    """

    type = "create_package_body_statement"

    match_grammar = Sequence(
        "CREATE",
        Sequence("OR", "REPLACE", optional=True),
        OneOf("EDITIONABLE", "NONEDITIONABLE", optional=True),
        "PACKAGE",
        "BODY",
        Ref("IfNotExistsGrammar", optional=True),
        Ref("PackageReferenceSegment"),
        Ref("SharingClauseGrammar", optional=True),
        AnyNumberOf(
            Ref("DefaultCollationClauseGrammar"),
            Ref("InvokerRightsClauseGrammar"),
            Ref("AccessibleByClauseGrammar"),
        ),
        OneOf("IS", "AS"),
        Ref("DeclareSegment", optional=True),
        Sequence(
            "BEGIN",
            Indent,
            Ref("OneOrMoreStatementsGrammar"),
            Ref("ExceptionBlockGrammar", optional=True),
            Dedent,
            optional=True,
        ),
        "END",
        Ref("PackageReferenceSegment", optional=True),
    )


class CreatePackageStatementSegment(BaseSegment):
    """A `CREATE PACKAGE` statement.

    https://docs.oracle.com/en/database/oracle/oracle-database/26/lnpls/CREATE-PACKAGE-statement.html
    """

    type = "create_package_statement"

    match_grammar = Sequence(
        "CREATE",
        Sequence("OR", "REPLACE", optional=True),
        OneOf("EDITIONABLE", "NONEDITIONABLE", optional=True),
        "PACKAGE",
        Ref("IfNotExistsGrammar", optional=True),
        Ref("PackageReferenceSegment"),
        Ref("SharingClauseGrammar", optional=True),
        AnyNumberOf(
            Ref("DefaultCollationClauseGrammar"),
            Ref("InvokerRightsClauseGrammar"),
            Ref("AccessibleByClauseGrammar"),
        ),
        OneOf("IS", "AS"),
        Ref("DeclareSegment"),
        "END",
        Ref("PackageReferenceSegment", optional=True),
    )


class PackageReferenceSegment(ObjectReferenceSegment):
    """A reference to a package."""

    type = "package_reference"


class AlterPackageStatementSegment(BaseSegment):
    """An `ALTER PACKAGE` statement.

    https://docs.oracle.com/en/database/oracle/oracle-database/26/lnpls/ALTER-PACKAGE-statement.html
    """

    type = "alter_package_statement"

    match_grammar = Sequence(
        "ALTER",
        "PACKAGE",
        Ref("IfExistsGrammar", optional=True),
        Ref("PackageReferenceSegment"),
        OneOf(Ref("CompileClauseGrammar"), "EDITIONABLE", "NONEDITIONABLE"),
    )


class DropPackageStatementSegment(BaseSegment):
    """A `DROP PACKAGE` statement.

    https://docs.oracle.com/en/database/oracle/oracle-database/26/lnpls/DROP-PACKAGE-statement.html
    """

    type = "drop_package_statement"

    match_grammar = Sequence(
        "DROP",
        "PACKAGE",
        Ref.keyword("BODY", optional=True),
        Ref("IfExistsGrammar", optional=True),
        Ref("PackageReferenceSegment"),
    )


class CreateTriggerStatementSegment(ansi.CreateTriggerStatementSegment):
    """Create Trigger Statement.

    https://docs.oracle.com/en/database/oracle/oracle-database/26/lnpls/CREATE-TRIGGER-statement.html
    """

    type = "create_trigger_statement"

    match_grammar: Matchable = Sequence(
        "CREATE",
        Sequence("OR", "REPLACE", optional=True),
        OneOf("EDITIONABLE", "NONEDITIONABLE", optional=True),
        "TRIGGER",
        Ref("IfNotExistsGrammar", optional=True),
        Ref("TriggerReferenceSegment"),
        Ref("SharingClauseGrammar", optional=True),
        Ref("DefaultCollationClauseGrammar", optional=True),
        Sequence(
            OneOf(OneOf("BEFORE", "AFTER"), Sequence("INSTEAD", "OF"), "FOR"),
            Ref("DmlEventClauseSegment"),
        ),
        Ref("ReferencingClauseSegment", optional=True),
        Sequence("FOR", "EACH", "ROW", optional=True),
        Sequence(
            OneOf("FORWARD", "REVERSE", optional=True), "CROSSEDITION", optional=True
        ),
        Sequence(
            OneOf("FOLLOWS", "PRECEDES"),
            Delimited(Ref("TriggerReferenceSegment")),
            optional=True,
        ),
        OneOf("ENABLE", "DISABLE", optional=True),
        Sequence("WHEN", Bracketed(Ref("ExpressionSegment")), optional=True),
        OneOf(Ref("CompoundTriggerBlock"), Ref("OneOrMoreStatementsGrammar")),
        Ref.keyword("END", optional=True),
        Ref("TriggerReferenceSegment", optional=True),
    )


class DmlEventClauseSegment(BaseSegment):
    """DML event clause.

    https://docs.oracle.com/en/database/oracle/oracle-database/26/lnpls/CREATE-TRIGGER-statement.html
    """

    type = "dml_event_clause"

    match_grammar: Matchable = Sequence(
        Ref("DmlGrammar"),
        AnyNumberOf(
            Sequence(
                "OR",
                Ref("DmlGrammar"),
            )
        ),
        "ON",
        Sequence("NESTED", "TABLE", Ref("ColumnReferenceSegment"), "OF", optional=True),
        Ref("TableReferenceSegment"),
    )


class ReferencingClauseSegment(BaseSegment):
    """`REFERENCING` clause.

    https://docs.oracle.com/en/database/oracle/oracle-database/26/lnpls/CREATE-TRIGGER-statement.html
    """

    type = "referencing_clause"

    match_grammar: Matchable = Sequence(
        "REFERENCING",
        AnyNumberOf(
            Sequence(
                Ref("TriggerCorrelationNameSegment"),
                Ref.keyword("AS", optional=True),
                Ref("NakedIdentifierSegment"),
            )
        ),
    )


class CompoundTriggerBlock(BaseSegment):
    """A compound trigger block.

    https://docs.oracle.com/en/database/oracle/oracle-database/26/lnpls/CREATE-TRIGGER-statement.html
    """

    type = "compound_trigger_statement"

    match_grammar: Matchable = Sequence(
        "COMPOUND",
        "TRIGGER",
        Ref("DeclareSegment", optional=True),
        AnyNumberOf(Ref("TimingPointSectionSegment")),
    )


class TimingPointSectionSegment(BaseSegment):
    """A timing point section.

    https://docs.oracle.com/en/database/oracle/oracle-database/26/lnpls/CREATE-TRIGGER-statement.html
    """

    type = "timing_point_section"

    match_grammar: Matchable = Sequence(
        Ref("TimingPointGrammar"),
        "IS",
        Ref("DeclareSegment", optional=True),
        "BEGIN",
        Ref("OneOrMoreStatementsGrammar"),
        Ref("ExceptionBlockGrammar", optional=True),
        Sequence("END", Ref("TimingPointGrammar")),
        Ref("DelimiterGrammar"),
    )


class AlterTriggerStatementSegment(BaseSegment):
    """An `ALTER TRIGGER` statement.

    https://docs.oracle.com/en/database/oracle/oracle-database/26/lnpls/ALTER-TRIGGER-statement.html
    """

    type = "alter_trigger_statement"

    match_grammar = Sequence(
        "ALTER",
        "TRIGGER",
        Ref("IfExistsGrammar", optional=True),
        Ref("FunctionNameSegment"),
        OneOf(
            Ref("CompileClauseGrammar"),
            "ENABLE",
            "DISABLE",
            Sequence("RENAME", "TO", Ref("FunctionNameSegment")),
            "EDITIONABLE",
            "NONEDITIONABLE",
        ),
    )


class AssignmentStatementSegment(BaseSegment):
    """A assignment segment in PL/SQL.

    https://docs.oracle.com/en/database/oracle/oracle-database/26/lnpls/assignment-statement.html
    """

    type = "assignment_segment_statement"

    match_grammar = Sequence(
        AnyNumberOf(
            Ref("ObjectReferenceSegment"),
            Bracketed(
                OneOf(
                    Ref("ObjectReferenceSegment"),
                    Ref("SingleQuotedIdentifierSegment"),
                    Ref("NumericLiteralSegment"),
                ),
                optional=True,
            ),
            Ref("DotSegment", optional=True),
            OneOf(
                Ref("TriggerCorrelationReferenceSegment"),
                Ref("BindVariableSegment"),
            ),
            optional=True,
        ),
        OneOf(Ref("AssignmentOperatorSegment"), "DEFAULT"),
        Ref("ExpressionSegment"),
    )


class ProcedureCallStatementSegment(BaseSegment):
    """A PL/SQL procedure invocation used as a statement, without an argument list.

    Oracle calls this a *subprogram invocation*; both procedures and functions
    fall under that umbrella. This segment handles only the **procedure** case
    (a procedure invocation is a PL/SQL *statement*, whereas a function
    invocation is an *expression*) and only when the argument list is omitted
    entirely.

    https://docs.oracle.com/en/database/oracle/oracle-database/26/lnpls/subprogram-invocations.html

    *Known limitation:* collection methods with reserved-keyword names
    (e.g. `my_collection.DELETE;`) cannot be parsed because
    `NakedIdentifierSegment` rejects reserved keywords.  Methods with
    unreserved names (`EXTEND`, `TRIM`, `FIRST`, `LAST`) work fine.
    """

    type = "procedure_call_statement"

    # END, EXCEPTION, and ELSIF are *unreserved*, so NakedIdentifierSegment
    # would accept them as identifiers and this segment would consume them
    # before the enclosing block structure can claim them as block-closing
    # tokens. All other block keywords (ELSE, WHEN, THEN, LOOP, BEGIN, IF,
    # ...) are *reserved* and are therefore already rejected by NakedIdentifier
    # Segment's anti_template without explicit exclusion here.
    _block_closing_kw_exclusion = OneOf(
        Ref.keyword("END"),
        Ref.keyword("EXCEPTION"),
        Ref.keyword("ELSIF"),
    )

    match_grammar = Sequence(
        Ref("SingleIdentifierGrammar", exclude=_block_closing_kw_exclusion),
        AnyNumberOf(
            Sequence(
                Ref("DotSegment"),
                Ref("SingleIdentifierGrammar", exclude=_block_closing_kw_exclusion),
            ),
            max_times=2,
        ),
    )


class IfExpressionStatement(BaseSegment):
    """IF-ELSE statement.

    https://docs.oracle.com/en/database/oracle/oracle-database/26/lnpls/IF-statement.html
    """

    type = "if_then_statement"

    match_grammar = Sequence(
        Ref("IfClauseSegment"),
        Indent,
        Ref("OneOrMoreStatementsGrammar"),
        Dedent,
        AnyNumberOf(
            Sequence(
                "ELSIF",
                # TriggerPredicatesExpressionGrammar is preferred over
                # ExpressionSegment so that bare keywords (INSERTING, DELETING)
                # and mixed predicate chains always parse via the dedicated
                # grammar rather than falling through to generic expression nodes.
                OneOf(
                    Ref("TriggerPredicatesExpressionGrammar"),
                    Ref("ExpressionSegment"),
                ),
                "THEN",
                Indent,
                Ref("OneOrMoreStatementsGrammar"),
                Dedent,
            ),
        ),
        Sequence(
            "ELSE",
            Indent,
            Ref("OneOrMoreStatementsGrammar"),
            Dedent,
            optional=True,
        ),
        "END",
        "IF",
    )


class IfClauseSegment(BaseSegment):
    """IF clause.

    https://docs.oracle.com/en/database/oracle/oracle-database/26/lnpls/IF-statement.html
    """

    type = "if_clause"

    match_grammar = Sequence(
        "IF",
        # TriggerPredicatesExpressionGrammar is preferred over ExpressionSegment
        # so bare trigger keywords and mixed OR/AND/NOT chains are always parsed
        # via the dedicated grammar rather than falling through to generic
        # expression nodes.
        OneOf(
            Ref("TriggerPredicatesExpressionGrammar"),
            Ref("ExpressionSegment"),
        ),
        "THEN",
    )


class CaseExpressionSegment(BaseSegment):
    """A `CASE WHEN` clause.

    https://docs.oracle.com/en/database/oracle/oracle-database/26/sqlrf/CASE-Expressions.html
    """

    type = "case_expression"
    match_grammar: Matchable = OneOf(
        Sequence(
            "CASE",
            ImplicitIndent,
            AnyNumberOf(
                Ref("WhenClauseSegment", terminators=[Ref.keyword("WHEN")]),
                reset_terminators=True,
                terminators=[Ref.keyword("ELSE"), Ref.keyword("END")],
            ),
            Ref(
                "ElseClauseSegment",
                optional=True,
                reset_terminators=True,
                terminators=[Ref.keyword("END")],
            ),
            Dedent,
            "END",
        ),
        Sequence(
            "CASE",
            ImplicitIndent,
            AnyNumberOf(
                Ref("WhenClauseSegment", terminators=[Ref.keyword("WHEN")]),
                reset_terminators=True,
                terminators=[Ref.keyword("ELSE"), Ref.keyword("END")],
            ),
            Ref(
                "ElseClauseSegment",
                optional=True,
                reset_terminators=True,
                terminators=[Ref.keyword("END")],
            ),
            Dedent,
            "END",
            # A label can only follow `END CASE`. After a plain `END`, a name is
            # the alias of the expression.
            Sequence(
                "CASE",
                Ref("SingleIdentifierGrammar", optional=True),
                optional=True,
            ),
        ),
        Sequence(
            "CASE",
            # TriggerPredicatesExpressionGrammar is placed first so trigger
            # selector arms (IF/WHEN-style trigger predicates) are parsed
            # by the dedicated trigger grammar. For the simple `CASE <expr>`
            # selector this causes a speculative match attempt: the
            # TriggerPredicatesExpressionGrammar will try to match and then
            # fail for ordinary column references, falling back to
            # `ExpressionSegment`. This speculative check is intentionally
            # acceptable (negligible overhead) and consistent with how IF
            # and WHEN arms are handled.
            OneOf(
                Ref("TriggerPredicatesExpressionGrammar"),
                Ref("ExpressionSegment"),
            ),
            ImplicitIndent,
            AnyNumberOf(
                Ref("WhenClauseSegment", terminators=[Ref.keyword("WHEN")]),
                reset_terminators=True,
                terminators=[Ref.keyword("ELSE"), Ref.keyword("END")],
            ),
            Ref(
                "ElseClauseSegment",
                optional=True,
                reset_terminators=True,
                terminators=[Ref.keyword("END")],
            ),
            Dedent,
            "END",
            Sequence(
                "CASE",
                Ref("SingleIdentifierGrammar", optional=True),
                optional=True,
            ),
        ),
        terminators=[
            Ref("ComparisonOperatorGrammar"),
            Ref("CommaSegment"),
            Ref("BinaryOperatorGrammar"),
        ],
    )


class WhenClauseSegment(BaseSegment):
    """A 'WHEN' clause for a 'CASE' statement.

    https://docs.oracle.com/en/database/oracle/oracle-database/26/sqlrf/CASE-Expressions.html
    """

    type = "when_clause"
    match_grammar: Matchable = Sequence(
        "WHEN",
        # NOTE: The nested sequence here is to ensure the correct
        # placement of the meta segments when templated elements
        # are present.
        # https://github.com/sqlfluff/sqlfluff/issues/3988
        Sequence(
            ImplicitIndent,
            # TriggerPredicatesExpressionGrammar preferred; see IfClauseSegment
            # for an explanation of the ordering trade-off.
            OneOf(
                Ref("TriggerPredicatesExpressionGrammar"),
                Ref("ExpressionSegment"),
            ),
            Dedent,
        ),
        Conditional(Indent, indented_then=True),
        "THEN",
        Conditional(ImplicitIndent, indented_then_contents=True),
        OneOf(Ref("ExpressionSegment"), Ref("OneOrMoreStatementsGrammar")),
        Conditional(Dedent, indented_then_contents=True),
        Conditional(Dedent, indented_then=True),
    )


class ElseClauseSegment(BaseSegment):
    """An 'ELSE' clause for a 'CASE' statement.

    https://docs.oracle.com/en/database/oracle/oracle-database/26/sqlrf/CASE-Expressions.html
    """

    type = "else_clause"
    match_grammar: Matchable = Sequence(
        "ELSE",
        ImplicitIndent,
        OneOf(Ref("ExpressionSegment"), Ref("OneOrMoreStatementsGrammar")),
        Dedent,
    )


class NullStatementSegment(BaseSegment):
    """A `NULL` statement inside a block."""

    type = "null_statement"

    match_grammar = Sequence("NULL")


class MergeUpdateClauseSegment(BaseSegment):
    """`UPDATE` clause within the `MERGE` statement.

    https://docs.oracle.com/en/database/oracle/oracle-database/26/sqlrf/MERGE.html
    """

    type = "merge_update_clause"

    match_grammar: Matchable = Sequence(
        "UPDATE",
        Indent,
        Ref("SetClauseListSegment"),
        Dedent,
        Ref("WhereClauseSegment", optional=True),
        Sequence("DELETE", Ref("WhereClauseSegment"), optional=True),
        Ref("ReturningClauseSegment", optional=True),
    )


class MergeInsertClauseSegment(ansi.MergeInsertClauseSegment):
    """`INSERT` clause within the `MERGE` statement.

    https://docs.oracle.com/en/database/oracle/oracle-database/26/sqlrf/MERGE.html
    """

    match_grammar: Matchable = Sequence(
        "INSERT",
        Indent,
        Ref("BracketedColumnReferenceListGrammar", optional=True),
        Dedent,
        Ref("ValuesClauseSegment"),
        Ref("WhereClauseSegment", optional=True),
    )


class InsertStatementSegment(BaseSegment):
    """An `INSERT` statement.

    https://docs.oracle.com/en/database/oracle/oracle-database/26/sqlrf/INSERT.html
    """

    type = "insert_statement"

    _insert_into_clause = Sequence(
        "INTO",
        Indent,
        OneOf(
            Ref("TableReferenceSegment"),
            Bracketed(
                Sequence(
                    Ref("SelectableGrammar"),
                    Ref("SubqueryRestrictionClauseSegment", optional=True),
                )
            ),
        ),
        Ref("AliasExpressionSegment", optional=True),
        Bracketed(Delimited(Ref("ColumnReferenceSegment")), optional=True),
        Dedent,
    )

    _insert_set_or_values_clause = (
        Sequence(
            OneOf(
                Ref("ValuesClauseSegment"),
                Sequence(
                    "SET",
                    Indent,
                    Delimited(Ref("SetClauseSegment")),
                    Dedent,
                ),
            ),
            Ref("ReturningClauseSegment", optional=True),
            optional=True,
        ),
    )

    _error_logging_clause = Sequence(
        "LOG",
        "ERRORS",
        Sequence("INTO", Ref("TableReferenceSegment"), optional=True),
        Bracketed(Ref("ExpressionSegment"), optional=True),
        Sequence(
            "REJECT",
            "LIMIT",
            OneOf(Ref("NumericLiteralSegment"), "UNLIMITED"),
            optional=True,
        ),
        optional=True,
    )

    _by_name_position_subquery_clause = Sequence(
        Sequence("BY", OneOf("NAME", "POSITION"), optional=True),
        Ref("SelectableGrammar"),
    )

    match_grammar: Matchable = Sequence(
        "INSERT",
        OneOf(
            Sequence(
                _insert_into_clause,
                OneOf(*_insert_set_or_values_clause, _by_name_position_subquery_clause),
                _error_logging_clause,
            ),
            Sequence(
                "ALL",
                AnyNumberOf(
                    Sequence(
                        _insert_into_clause,
                        *_insert_set_or_values_clause,
                        _error_logging_clause,
                    ),
                    min_times=1,
                ),
                _by_name_position_subquery_clause,
            ),
        ),
    )


class ForLoopStatementSegment(BaseSegment):
    """A `FOR LOOP` statement.

    https://docs.oracle.com/en/database/oracle/oracle-database/26/lnpls/FOR-LOOP-statement.html
    """

    type = "for_loop_statement"

    match_grammar: Matchable = Sequence(
        "FOR",
        Delimited(
            Sequence(
                Ref("SingleIdentifierGrammar"),
                OneOf("MUTABLE", "IMMUTABLE", optional=True),
            )
        ),
        "IN",
        Delimited(
            Sequence(
                Ref.keyword("REVERSE", optional=True),
                OneOf(
                    Ref("IterationSteppedControlGrammar"),
                    Sequence(
                        Ref.keyword("REPEAT", optional=True), Ref("ExpressionSegment")
                    ),
                    Sequence(
                        OneOf("VALUES", "INDICES", "PAIRS"),
                        "OF",
                        Ref("SingleIdentifierGrammar"),
                    ),
                    Bracketed(Ref("SelectStatementSegment")),
                ),
                Sequence("WHILE", Ref("ExpressionSegment"), optional=True),
                Sequence("WHEN", Ref("ExpressionSegment"), optional=True),
            )
        ),
        Ref("LoopStatementSegment"),
    )


class WhileLoopStatementSegment(BaseSegment):
    """A `WHILE LOOP` statement.

    https://docs.oracle.com/en/database/oracle/oracle-database/26/lnpls/WHILE-LOOP-statement.html
    """

    type = "while_loop_statement"

    match_grammar: Matchable = Sequence(
        "WHILE",
        Ref("ExpressionSegment"),
        Ref("LoopStatementSegment"),
    )


class LoopStatementSegment(BaseSegment):
    """A `LOOP` statement.

    https://docs.oracle.com/en/database/oracle/oracle-database/26/lnpls/loop-statements.html
    """

    type = "loop_statement"

    match_grammar: Matchable = Sequence(
        Ref(
            "SingleIdentifierGrammar",
            optional=True,
            exclude=Ref.keyword("END"),
        ),
        "LOOP",
        Indent,
        Ref("OneOrMoreStatementsGrammar"),
        Dedent,
        "END",
        "LOOP",
        Ref("SingleIdentifierGrammar", optional=True),
    )


class ForAllStatementSegment(BaseSegment):
    """A `FORALL` statement.

    https://docs.oracle.com/en/database/oracle/oracle-database/26/lnpls/FORALL-statement.html
    """

    type = "forall_statement"

    match_grammar = Sequence(
        "FORALL",
        Ref("NakedIdentifierSegment"),
        "IN",
        OneOf(
            Ref("IterationSteppedControlGrammar"),
            Sequence("VALUES", "OF", Ref("SingleIdentifierGrammar")),
        ),
        Sequence("SAVE", "EXCEPTIONS", optional=True),
        OneOf(
            Ref("DeleteStatementSegment"),
            Ref("InsertStatementSegment"),
            Ref("SelectStatementSegment"),
            Ref("UpdateStatementSegment"),
        ),
    )


class OpenStatementSegment(BaseSegment):
    """An `OPEN` statement.

    https://docs.oracle.com/en/database/oracle/oracle-database/26/lnpls/OPEN-statement.html
    """

    type = "open_statement"

    match_grammar = Sequence(
        "OPEN",
        Ref("SingleIdentifierGrammar"),
        Ref("FunctionContentsSegment", optional=True),
    )


class CloseStatementSegment(BaseSegment):
    """A `CLOSE` statement.

    https://docs.oracle.com/en/database/oracle/oracle-database/26/lnpls/CLOSE-statement.html
    """

    type = "close_statement"

    match_grammar = Sequence(
        "CLOSE",
        OneOf(Ref("SingleIdentifierGrammar"), Ref("BindVariableSegment")),
    )


class OpenForStatementSegment(BaseSegment):
    """An `OPEN FOR` statement.

    https://docs.oracle.com/en/database/oracle/oracle-database/26/lnpls/OPEN-FOR-statement.html
    """

    type = "open_for_statement"

    match_grammar = Sequence(
        "OPEN",
        OneOf(Ref("SingleIdentifierGrammar"), Ref("BindVariableSegment")),
        "FOR",
        OneOf(
            Ref("SingleQuotedIdentifierSegment"),
            Ref("SelectStatementSegment"),
            Ref("SingleIdentifierGrammar"),
        ),
        Sequence(
            "USING",
            Delimited(
                Sequence(
                    OneOf("IN", "OUT", Sequence("IN", "OUT"), optional=True),
                    OneOf(
                        Ref("SingleIdentifierGrammar"),
                        Ref("SingleQuotedIdentifierSegment"),
                    ),
                ),
                optional=True,
            ),
            optional=True,
        ),
    )


class BulkRowcountIndexSegment(BaseSegment):
    """The single index in SQL%BULK_ROWCOUNT(i)."""

    type = "array_accessor"
    match_grammar = Bracketed(Ref("FetchLimitExpressionGrammar"))


class FetchStatementSegment(BaseSegment):
    """A `FETCH` statement.

    https://docs.oracle.com/en/database/oracle/oracle-database/26/lnpls/FETCH-statement.html
    """

    type = "fetch_statement"

    match_grammar = Sequence(
        "FETCH",
        OneOf(Ref("SingleIdentifierGrammar"), Ref("BindVariableSegment")),
        OneOf(
            Ref("IntoClauseSegment"),
            Sequence(
                Ref("BulkCollectIntoClauseSegment"),
                Sequence(
                    "LIMIT",
                    Ref("FetchLimitExpressionGrammar"),
                    # Don't reinterpret a partial LIMIT as a separate PL/SQL call.
                    parse_mode=ParseMode.GREEDY_ONCE_STARTED,
                    terminators=[Ref("DelimiterGrammar")],
                    optional=True,
                ),
            ),
        ),
    )


class IntoClauseSegment(BaseSegment):
    """Into Clause Segment.

    https://docs.oracle.com/en/database/oracle/oracle-database/26/lnpls/RETURNING-INTO-clause.html
    """

    type = "into_clause"

    match_grammar = Sequence(
        "INTO",
        Delimited(
            Ref("SingleIdentifierGrammar"),
            Ref("ObjectReferenceSegment"),
            Ref("BindVariableSegment"),
        ),
    )


class BulkCollectIntoClauseSegment(BaseSegment):
    """A `BULK COLLECT INTO` Clause Segment.

    https://docs.oracle.com/en/database/oracle/oracle-database/26/lnpls/RETURNING-INTO-clause.html
    """

    type = "bulk_collect_into_clause"

    match_grammar = Sequence(
        "BULK",
        "COLLECT",
        "INTO",
        ImplicitIndent,
        Delimited(OneOf(Ref("SingleIdentifierGrammar"), Ref("BindVariableSegment"))),
        Dedent,
    )


class ExitStatementSegment(BaseSegment):
    """An `EXIT` statement.

    https://docs.oracle.com/en/database/oracle/oracle-database/26/lnpls/EXIT-statement.html
    """

    type = "exit_statement"

    match_grammar = Sequence(
        "EXIT",
        Ref("SingleIdentifierGrammar", optional=True),
        Sequence("WHEN", Ref("ExpressionSegment"), optional=True),
    )


class ContinueStatementSegment(BaseSegment):
    """A `CONTINUE` statement.

    https://docs.oracle.com/en/database/oracle/oracle-database/26/lnpls/CONTINUE-statement.html
    """

    type = "continue_statement"

    match_grammar = Sequence(
        "CONTINUE",
        Ref("SingleIdentifierGrammar", optional=True),
        Sequence("WHEN", Ref("ExpressionSegment"), optional=True),
    )


class RaiseStatementSegment(BaseSegment):
    """A `RAISE` statement.

    https://docs.oracle.com/en/database/oracle/oracle-database/26/lnpls/RAISE-statement.html
    """

    type = "raise_statement"

    match_grammar = Sequence(
        "RAISE",
        Ref("SingleIdentifierGrammar", optional=True),
    )


class ReturnStatementSegment(BaseSegment):
    """A RETURN statement.

    https://docs.oracle.com/en/database/oracle/oracle-database/26/lnpls/RETURN-statement.html
    """

    type = "return_statement"

    match_grammar = Sequence(
        "RETURN",
        Ref("ExpressionSegment", optional=True),
    )


class CreateSequenceStatementSegment(BaseSegment):
    """A `CREATE SEQUENCE` statement.

    Extends the ANSI grammar to support the `IF NOT EXISTS` clause,
    available from Oracle Database 19c Release Update 19.28 onwards.

    https://docs.oracle.com/en/database/oracle/oracle-database/23/sqlrf/CREATE-SEQUENCE.html
    """

    type = "create_sequence_statement"

    match_grammar: Matchable = Sequence(
        "CREATE",
        "SEQUENCE",
        Ref("IfNotExistsGrammar", optional=True),
        Ref("SequenceReferenceSegment"),
        AnyNumberOf(Ref("CreateSequenceOptionsSegment"), optional=True),
    )


class CreateUserStatementSegment(BaseSegment):
    """A `CREATE USER` statement.

    https://docs.oracle.com/en/database/oracle/oracle-database/26/sqlrf/CREATE-USER.html
    """

    type = "create_user_statement"
    match_grammar: Matchable = Sequence(
        "CREATE",
        "USER",
        Ref("IfNotExistsGrammar", optional=True),
        Ref("RoleReferenceSegment"),
        OneOf(
            Sequence(
                "IDENTIFIED",
                OneOf(
                    Sequence(
                        "BY",
                        Ref("SingleIdentifierGrammar"),
                        Sequence(
                            Ref.keyword("HTTP", optional=True),
                            "DIGEST",
                            OneOf("ENABLE", "DISABLE"),
                            optional=True,
                        ),
                    ),
                    Sequence(
                        OneOf("EXTERNALLY", "GLOBALLY"),
                        Sequence(
                            "AS",
                            OneOf(
                                Ref("QuotedIdentifierSegment"),
                                Ref("SingleQuotedIdentifierSegment"),
                            ),
                            optional=True,
                        ),
                    ),
                ),
            ),
            Sequence("NO", "AUTHENTICATION"),
        ),
        AnyNumberOf(
            Ref("DefaultCollationClauseGrammar"),
            Sequence(
                OneOf(
                    Sequence("DEFAULT", "TABLESPACE"),
                    Sequence(
                        Ref.keyword("LOCAL", optional=True), "TEMPORARY", "TABLESPACE"
                    ),
                    Sequence(
                        "QUOTA", OneOf(Ref("SizeClauseGrammar"), "UNLIMITED"), "ON"
                    ),
                ),
                Ref("ObjectReferenceSegment"),
            ),
            Sequence("PROFILE", OneOf("DEFAULT", Ref("ObjectReferenceSegment"))),
            Sequence("PASSWORD", "EXPIRE"),
            Sequence("ACCOUNT", OneOf("LOCK", "UNLOCK")),
            Sequence("ENABLE", "EDITIONS"),
            Sequence("CONTAINER", Ref("EqualsSegment"), OneOf("CURRENT", "ALL")),
            Sequence("READ", OneOf("ONLY", "WRITE")),
        ),
    )


class ReturningClauseSegment(BaseSegment):
    """A `RETURNING` clause.

    https://docs.oracle.com/en/database/oracle/oracle-database/26/lnpls/RETURNING-INTO-clause.html
    """

    type = "returning_clause"

    match_grammar: Matchable = Sequence(
        OneOf("RETURNING", "RETURN"),
        Delimited(
            Sequence(
                OneOf("OLD", "NEW", optional=True),
                OneOf(Ref("SingleIdentifierGrammar"), Ref("ExpressionSegment")),
            ),
        ),
        OneOf(Ref("IntoClauseSegment"), Ref("BulkCollectIntoClauseSegment")),
    )


class UpdateStatementSegment(ansi.UpdateStatementSegment):
    """An `Update` statement.

    https://docs.oracle.com/en/database/oracle/oracle-database/19/sqlrf/UPDATE.html
    """

    match_grammar: Matchable = Sequence(
        "UPDATE",
        Indent,
        OneOf(
            Ref("TableReferenceSegment"),
            Bracketed(
                Sequence(
                    Ref("SelectableGrammar"),
                    Ref("SubqueryRestrictionClauseSegment", optional=True),
                )
            ),
        ),
        Ref("AliasExpressionSegment", exclude=Ref.keyword("SET"), optional=True),
        Dedent,
        Ref("SetClauseListSegment"),
        Ref("FromClauseSegment", optional=True),
        Ref("WhereClauseSegment", optional=True),
        Ref("ReturningClauseSegment", optional=True),
    )


class DeleteFromClauseSegment(ansi.FromClauseSegment):
    """The target of a `DELETE` statement, where `FROM` is optional.

    https://docs.oracle.com/en/database/oracle/oracle-database/26/sqlrf/DELETE.html
    """

    type = "from_clause"
    match_grammar: Matchable = Sequence(
        Ref.keyword("FROM", optional=True),
        Ref("FromExpressionSegment"),
    )


class DeleteStatementSegment(ansi.DeleteStatementSegment):
    """A `DELETE` statement.

    https://docs.oracle.com/en/database/oracle/oracle-database/26/sqlrf/DELETE.html
    """

    match_grammar: Matchable = Sequence(
        "DELETE",
        Ref("DeleteFromClauseSegment"),
        Ref("WhereClauseSegment", optional=True),
        Ref("ReturningClauseSegment", optional=True),
    )


class DatabaseLinkReferenceSegment(ansi.ObjectReferenceSegment):
    """A reference to a database link."""

    type = "database_link_reference"
    match_grammar: Matchable = Delimited(
        Ref("SingleIdentifierGrammar"), delimiter=Ref("DotSegment")
    )


class CreateDatabaseLinkStatementSegment(BaseSegment):
    """A `CREATE DATABASE LINK` statement.

    https://docs.oracle.com/en/database/oracle/oracle-database/26/sqlrf/CREATE-DATABASE-LINK.html
    """

    type = "create_database_link_statement"

    match_grammar: Matchable = Sequence(
        "CREATE",
        Ref.keyword("SHARED", optional=True),
        Ref.keyword("PUBLIC", optional=True),
        "DATABASE",
        "LINK",
        Ref("IfNotExistsGrammar", optional=True),
        Ref("DatabaseLinkReferenceSegment"),
        Sequence(
            OneOf(
                Sequence(
                    "CONNECT",
                    OneOf(
                        Sequence(
                            "TO",
                            OneOf(
                                "CURRENT_USER",
                                Sequence(
                                    Ref("RoleReferenceSegment"),
                                    "IDENTIFIED",
                                    "BY",
                                    Ref("SingleIdentifierGrammar"),
                                    Ref("DBLinkAuthenticationGrammar", optional=True),
                                ),
                            ),
                        ),
                        Sequence("WITH", Ref("SingleIdentifierGrammar")),
                    ),
                ),
                Ref("DBLinkAuthenticationGrammar"),
            ),
            optional=True,
        ),
        Sequence("USING", Ref("SingleQuotedIdentifierSegment"), optional=True),
    )


class DropDatabaseLinkStatementSegment(BaseSegment):
    """A `DROP DATABASE LINK` statement.

    https://docs.oracle.com/en/database/oracle/oracle-database/26/sqlrf/DROP-DATABASE-LINK.html
    """

    type = "drop_database_link_statement"

    match_grammar: Matchable = Sequence(
        "DROP",
        Ref.keyword("PUBLIC", optional=True),
        "DATABASE",
        "LINK",
        Ref("IfExistsGrammar", optional=True),
        Ref("DatabaseLinkReferenceSegment"),
    )


class AlterDatabaseLinkStatementSegment(BaseSegment):
    """An `ALTER DATABASE LINK` statement.

    https://docs.oracle.com/en/database/oracle/oracle-database/26/sqlrf/ALTER-DATABASE-LINK.html
    """

    type = "alter_database_link_statement"

    match_grammar: Matchable = Sequence(
        "ALTER",
        Ref.keyword("SHARED", optional=True),
        Ref.keyword("PUBLIC", optional=True),
        "DATABASE",
        "LINK",
        Ref("IfExistsGrammar", optional=True),
        Ref("DatabaseLinkReferenceSegment"),
        OneOf(
            Sequence(
                "CONNECT",
                OneOf(
                    Sequence(
                        "TO",
                        Ref("RoleReferenceSegment"),
                        "IDENTIFIED",
                        "BY",
                        Ref("SingleIdentifierGrammar"),
                        Ref("DBLinkAuthenticationGrammar", optional=True),
                    ),
                    Sequence("WITH", Ref("SingleIdentifierGrammar")),
                ),
            ),
            Ref("DBLinkAuthenticationGrammar"),
        ),
    )


class CreateSynonymStatementSegment(BaseSegment):
    """A `CREATE SYNONYM` statement.

    https://docs.oracle.com/en/database/oracle/oracle-database/26/sqlrf/CREATE-SYNONYM.html
    """

    type = "create_synonym_statement"

    match_grammar: Matchable = Sequence(
        "CREATE",
        Ref("OrReplaceGrammar", optional=True),
        OneOf("EDITIONABLE", "NONEDITIONABLE", optional=True),
        Ref.keyword("PUBLIC", optional=True),
        "SYNONYM",
        Ref("IfNotExistsGrammar", optional=True),
        Ref("ObjectReferenceSegment"),
        Ref("SharingClauseGrammar", optional=True),
        "FOR",
        Ref("ObjectReferenceSegment"),
        Sequence(
            Ref("AtSignSegment"), Ref("DatabaseLinkReferenceSegment"), optional=True
        ),
    )


class DropSynonymStatementSegment(BaseSegment):
    """A `DROP SYNONYM` statement.

    https://docs.oracle.com/en/database/oracle/oracle-database/26/sqlrf/DROP-SYNONYM.html
    """

    type = "drop_synonym_statement"

    match_grammar: Matchable = Sequence(
        "DROP",
        Ref.keyword("PUBLIC", optional=True),
        "SYNONYM",
        Ref("IfExistsGrammar", optional=True),
        Ref("ObjectReferenceSegment"),
        Ref.keyword("FORCE", optional=True),
    )


class AlterSynonymStatementSegment(BaseSegment):
    """An `ALTER SYNONYM` statement.

    https://docs.oracle.com/en/database/oracle/oracle-database/26/sqlrf/ALTER-SYNONYM.html
    """

    type = "alter_synonym_statement"

    match_grammar: Matchable = Sequence(
        "ALTER",
        Ref.keyword("PUBLIC", optional=True),
        "SYNONYM",
        Ref("IfExistsGrammar", optional=True),
        Ref("ObjectReferenceSegment"),
        OneOf("EDITIONABLE", "NONEDITIONABLE", "COMPILE"),
    )


class DropUserStatementSegment(ansi.DropUserStatementSegment):
    """A `DROP USER` statement.

    Extends ANSI to support Oracle's optional ``CASCADE`` clause, which drops
    all objects in the user's schema before removing the user.

    https://docs.oracle.com/en/database/oracle/oracle-database/23/sqlrf/DROP-USER.html
    """

    type = "drop_user_statement"

    match_grammar: Matchable = Sequence(
        "DROP",
        "USER",
        Ref("IfExistsGrammar", optional=True),
        Ref("RoleReferenceSegment"),
        Ref.keyword("CASCADE", optional=True),
    )


class DropProfileStatementSegment(BaseSegment):
    """A `DROP PROFILE` statement.

    ``CASCADE`` deassigns the profile from any users to whom it is assigned,
    reassigning them to the ``DEFAULT`` profile.  Required when the profile is
    currently assigned to one or more users.

    https://docs.oracle.com/en/database/oracle/oracle-database/23/sqlrf/DROP-PROFILE.html
    """

    type = "drop_profile_statement"

    match_grammar: Matchable = Sequence(
        "DROP",
        "PROFILE",
        Ref("IfExistsGrammar", optional=True),
        Ref("SingleIdentifierGrammar"),
        Ref.keyword("CASCADE", optional=True),
    )


class DropClusterStatementSegment(BaseSegment):
    """A `DROP CLUSTER` statement.

    ``INCLUDING TABLES`` drops all tables that belong to the cluster.
    ``CASCADE CONSTRAINTS`` (only valid after ``INCLUDING TABLES``) drops
    referential integrity constraints from tables in other schemas that
    reference primary/unique keys in the cluster's tables.

    https://docs.oracle.com/en/database/oracle/oracle-database/23/sqlrf/DROP-CLUSTER.html
    """

    type = "drop_cluster_statement"

    match_grammar: Matchable = Sequence(
        "DROP",
        "CLUSTER",
        Ref("IfExistsGrammar", optional=True),
        Ref("ObjectReferenceSegment"),
        Sequence(
            "INCLUDING",
            "TABLES",
            Sequence("CASCADE", "CONSTRAINTS", optional=True),
            optional=True,
        ),
    )


class AccessPermissionSegment(ansi.AccessPermissionSegment):
    """An access permission."""

    match_grammar: Matchable = OneOf(
        "ADMINISTER",
        "ADVISOR",
        "ALL",
        "ALTER",
        "ANALYZE",
        "AUDIT",
        "BACKUP",
        Sequence("BECOME", "USER"),
        Sequence("CHANGE", "NOTIFICATION"),
        "COMMENT",
        "CONNECT",
        "CREATE",
        "DEBUG",
        "DELETE",
        "DROP",
        Sequence("ENABLE", "DIAGNOSTICS"),
        "EXECUTE",
        "EXEMPT",
        Sequence(
            "FLASHBACK",
            Ref.keyword("ARCHIVE", optional=True),
            Ref.keyword("ADMINISTER", optional=True),
        ),
        "FORCE",
        "GRANT",
        "INDEX",
        "INHERIT",
        "INSERT",
        "KEEP",
        "LOCK",
        "LOGMINING",
        "MANAGE",
        "MERGE",
        Sequence("ON", "COMMIT", "REFRESH"),
        "PURGE",
        Sequence(Ref.keyword("GLOBAL", optional=True), "QUERY", "REWRITE"),
        "READ",
        "REDEFINE",
        "REFERENCES",
        "RESOURCE",
        "RESTRICTED",
        "RESUMABLE",
        "SELECT",
        "SET",
        "SIGN",
        Sequence("TABLE", "RETENTION"),
        "TRANSLATE",
        "TRIGGER",
        "UNDER",
        "UNLIMITED",
        "UPDATE",
        "USE",
        "WRITE",
    )


class AccessPermissionsSegment(ansi.AccessPermissionsSegment):
    """An access permission set."""

    match_grammar: Matchable = Delimited(
        Sequence(
            Ref("AccessPermissionSegment"),
            OneOf("ANY", "PUBLIC", optional=True),
            Ref("AccessObjectSegment", optional=True),
        ),
        Ref("RoleReferenceSegment"),
        Sequence(
            Ref("AccessPermissionSegment"),
            OneOf("ANY", "PUBLIC", optional=True),
            Ref("AccessObjectSegment", optional=True),
            Bracketed(Delimited(Ref("ColumnReferenceSegment")), optional=True),
        ),
    )


class AccessObjectSegment(ansi.AccessObjectSegment):
    """An access object."""

    match_grammar: Matchable = OneOf(
        Sequence("ACCESS", "POLICY"),
        Sequence("ANALYTIC", "VIEW"),
        Sequence("ATTRIBUTE", "DIMENSION"),
        "CLASS",
        "CLUSTER",
        Sequence("CONNECT", "SESSION"),
        "CONTAINER",
        "CONTEXT",
        Sequence(
            "CUBE", OneOf("DIMENSION", Sequence("BUILD", "PROCESS"), optional=True)
        ),
        Sequence("DATABASE", OneOf("LINK", "TRIGGER", optional=True)),
        Sequence("DATE", "TIME"),
        "DBA_RECYCLEBIN",
        "DICTIONARY",
        "DIMENSION",
        "DIRECTIVE",
        "DIRECTORY",
        "DOMAIN",
        "EDITION",
        Sequence("FINE", "GRAINED", "AUDIT", "POLICY"),
        "HIERARCHY",
        "INDEX",
        "INDEXTYPE",
        Sequence(
            Ref.keyword("EXTERNAL", optional=True),
            "JOB",
            Ref.keyword("RESOURCE", optional=True),
        ),
        Sequence("KEY", "MANAGEMENT"),
        "LIBRARY",
        Sequence("LOCKDOWN", "PROFILE"),
        Sequence("MATERIALIZED", "VIEW"),
        Sequence("MEASURE", "FOLDER"),
        Sequence("MINING", "MODEL"),
        Sequence("OBJECT", Ref.keyword("PRIVILEGE", optional=True)),
        "OPERATOR",
        "OUTLINE",
        Sequence("LOCKDOWN", "PROFILE"),
        Sequence("PLUGGABLE", "DATABASE"),
        "PRIVILEGE",
        "PRIVILEGES",
        "PROCEDURE",
        "PROFILE",
        "PROGRAM",
        Sequence("PROPERTY", "GRAPH"),
        Sequence("REDACTION", "POLICY"),
        Sequence(Ref.keyword("REMOTE", optional=True), "PRIVILEGES"),
        Sequence("RESOURCE", "COST"),
        "ROLE",
        Sequence("ROLLBACK", "SEGMENT"),
        Sequence("ROW", "LEVEL", "SECURITY", "POLICY"),
        "SCHEDULER",
        "SEQUENCE",
        "SESSION",
        Sequence(
            "SQL",
            OneOf(
                "FIREWALL",
                Sequence("MANAGEMENT", "OBJECT"),
                "PROFILE",
                Sequence("TRANSLATION", "PROFILE"),
                Sequence("TUNING", "SET"),
                optional=True,
            ),
        ),
        "SYNONYM",
        "SYSGUID",
        "SYSTEM",
        "TABLE",
        "TABLESPACE",
        "TRANSACTION",
        "TRIGGER",
        "TYPE",
        "USER",
        "VIEW",
    )


class AccessTargetSegment(ansi.AccessTargetSegment):
    """An access target."""

    match_grammar: Matchable = OneOf(
        Sequence(
            OneOf("FUNCTION", "PROCEDURE", "PACKAGE"),
            Sequence(Ref("SchemaReferenceSegment"), Ref("DotSegment"), optional=True),
            Ref("FunctionNameSegment"),
        ),
        Delimited(
            Sequence(
                Sequence(
                    Ref("SchemaReferenceSegment"), Ref("DotSegment"), optional=True
                ),
                Ref("ObjectReferenceSegment"),
            ),
        ),
        Delimited(Ref("RoleReferenceSegment"), "PUBLIC"),
    )


class GrantStatementSegment(ansi.GrantStatementSegment):
    """A `GRANT` statement."""

    match_grammar: Matchable = Sequence(
        "GRANT",
        OneOf(
            Sequence(
                OneOf(
                    Sequence(
                        Ref("AccessPermissionsSegment"),
                        Sequence(
                            "ON", "SCHEMA", Ref("SchemaReferenceSegment"), optional=True
                        ),
                        "TO",
                        OneOf(
                            Ref("AccessTargetSegment"),
                            Sequence(
                                Ref("AccessTargetSegment"),
                                "IDENTIFIED",
                                "BY",
                                Delimited(Ref("SingleIdentifierGrammar")),
                            ),
                        ),
                        Sequence(
                            "WITH", OneOf("ADMIN", "DELEGATE"), "OPTION", optional=True
                        ),
                    ),
                    Sequence(
                        Ref("AccessPermissionsSegment"),
                        "ON",
                        Sequence(
                            OneOf(
                                "USER",
                                "DIRECTORY",
                                "EDITION",
                                Sequence("MINING", "MODEL"),
                                Sequence("JAVA", OneOf("SOURCE", "RESOURCE")),
                                Sequence("SQL", "TRANSLATION", "PROFILE"),
                                optional=True,
                            ),
                            Delimited(
                                Sequence(
                                    Sequence(
                                        Ref("SchemaReferenceSegment"),
                                        Ref("DotSegment"),
                                        optional=True,
                                    ),
                                    Ref("ObjectReferenceSegment"),
                                ),
                            ),
                        ),
                        "TO",
                        Ref("AccessTargetSegment"),
                        Sequence("WITH", "HIERARCHY", "OPTION", optional=True),
                        Sequence("WITH", "GRANT", "OPTION", optional=True),
                        OneOf(
                            Sequence("CASCADE", "CONSTRAINTS"), "FORCE", optional=True
                        ),
                    ),
                ),
                Sequence(
                    "CONTAINER",
                    Ref("EqualsSegment"),
                    OneOf("CURRENT", "ALL"),
                    optional=True,
                ),
            ),
            Sequence(
                Ref("AccessPermissionsSegment"),
                "TO",
                Ref("AccessTargetSegment"),
            ),
        ),
    )


class RevokeStatementSegment(ansi.RevokeStatementSegment):
    """A `REVOKE` statement."""

    match_grammar: Matchable = Sequence(
        "REVOKE",
        OneOf(
            Sequence(
                OneOf(
                    Sequence(
                        Ref("AccessPermissionsSegment"),
                        Sequence(
                            "ON", "SCHEMA", Ref("SchemaReferenceSegment"), optional=True
                        ),
                        "FROM",
                        OneOf(
                            Ref("AccessTargetSegment"),
                            Sequence(
                                Ref("AccessTargetSegment"),
                                "IDENTIFIED",
                                "BY",
                                Delimited(Ref("SingleIdentifierGrammar")),
                            ),
                        ),
                    ),
                    Sequence(
                        Ref("AccessPermissionsSegment"),
                        "ON",
                        Sequence(
                            OneOf(
                                "USER",
                                "DIRECTORY",
                                "EDITION",
                                Sequence("MINING", "MODEL"),
                                Sequence("JAVA", OneOf("SOURCE", "RESOURCE")),
                                Sequence("SQL", "TRANSLATION", "PROFILE"),
                                optional=True,
                            ),
                            Delimited(
                                Sequence(
                                    Sequence(
                                        Ref("SchemaReferenceSegment"),
                                        Ref("DotSegment"),
                                        optional=True,
                                    ),
                                    Ref("ObjectReferenceSegment"),
                                ),
                            ),
                        ),
                        "FROM",
                        Ref("AccessTargetSegment"),
                        OneOf(
                            Sequence("CASCADE", "CONSTRAINTS"), "FORCE", optional=True
                        ),
                    ),
                ),
                Sequence(
                    "CONTAINER",
                    Ref("EqualsSegment"),
                    OneOf("CURRENT", "ALL"),
                    optional=True,
                ),
            ),
            Sequence(
                Delimited(Ref("RoleReferenceSegment")),
                "FROM",
                Ref("AccessTargetSegment"),
            ),
        ),
    )


class ValuesClauseSegment(BaseSegment):
    """A `VALUES` clause like in `INSERT`."""

    type = "values_clause"

    match_grammar: Matchable = Sequence(
        OneOf("VALUE", "VALUES"),
        Indent,
        OptionallyBracketed(
            Delimited(
                "DEFAULT",
                Ref("LiteralGrammar"),
                Ref("ExpressionSegment"),
            ),
        ),
        Dedent,
    )
