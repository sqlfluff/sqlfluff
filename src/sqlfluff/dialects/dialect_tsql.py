"""The MSSQL T-SQL dialect.

https://docs.microsoft.com/en-us/sql/t-sql/language-elements/language-elements-transact-sql
"""

from typing import Optional

from sqlfluff.core.dialects import load_raw_dialect
from sqlfluff.core.parser import (
    AnyNumberOf,
    AnySetOf,
    Anything,
    BaseFileSegment,
    BaseSegment,
    Bracketed,
    CodeSegment,
    CommentSegment,
    CompositeBinaryOperatorSegment,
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
    StringParser,
    SymbolSegment,
    TypedParser,
    WhitespaceSegment,
    WordSegment,
)
from sqlfluff.core.parser.context import ParseContext
from sqlfluff.core.parser.types import SimpleHintType
from sqlfluff.dialects import dialect_ansi as ansi
from sqlfluff.dialects.dialect_tsql_keywords import (
    BUILTIN_DATA_TYPES,
    DATATYPE_METHODS,
    FUTURE_RESERVED_KEYWORDS,
    RESERVED_KEYWORDS,
    UNRESERVED_KEYWORDS,
)

ansi_dialect = load_raw_dialect("ansi")
tsql_dialect = ansi_dialect.copy_as(
    "tsql",
    formatted_name="Microsoft T-SQL",
    docstring="""The dialect for `T-SQL`_ (aka Transact-SQL).

Service Broker ``END CONVERSATION`` statements support normal completion,
``WITH CLEANUP``, and ``WITH ERROR ... DESCRIPTION ...``. Handles can be
variables, ordinary string literals, or Unicode (``N'...'``) string literals.

.. _`T-SQL`: https://docs.microsoft.com/en-us/sql/t-sql/language-reference""",
)

tsql_dialect.sets("reserved_keywords").clear()
tsql_dialect.sets("unreserved_keywords").clear()
tsql_dialect.sets("future_reserved_keywords").clear()
tsql_dialect.sets("datatype_methods").clear()
tsql_dialect.sets("reserved_keywords").update(RESERVED_KEYWORDS)
tsql_dialect.sets("unreserved_keywords").update(UNRESERVED_KEYWORDS)
tsql_dialect.sets("future_reserved_keywords").update(FUTURE_RESERVED_KEYWORDS)
tsql_dialect.sets("datatype_methods").update(DATATYPE_METHODS)
tsql_dialect.sets("builtin_data_types").update(BUILTIN_DATA_TYPES)

# Set the datetime units
tsql_dialect.sets("datetime_units").clear()
tsql_dialect.sets("datetime_units").update(
    [
        "D",
        "DAY",
        "DAYS",
        "DAYOFYEAR",
        "DD",
        "DW",
        "DY",
        "HH",
        "HOUR",
        "ISO_WEEK",
        "ISOWK",
        "ISOWW",
        "INFINITE",
        "M",
        "MCS",
        "MI",
        "MICROSECOND",
        "MILLISECOND",
        "MINUTE",
        "MM",
        "MONTH",
        "MONTHS",
        "MS",
        "N",
        "NANOSECOND",
        "NS",
        "Q",
        "QQ",
        "QUARTER",
        "S",
        "SECOND",
        "SS",
        "TZ",
        "TZOFFSET",
        "W",
        "WEEK",
        "WEEKS",
        "WEEKDAY",
        "WK",
        "WW",
        "YEAR",
        "YEARS",
        "Y",
        "YY",
        "YYYY",
    ]
)

tsql_dialect.sets("date_part_function_name").clear()
tsql_dialect.sets("date_part_function_name").update(
    ["DATEADD", "DATEDIFF", "DATEDIFF_BIG", "DATENAME", "DATEPART", "DATETRUNC"]
)

tsql_dialect.sets("date_format").clear()
tsql_dialect.sets("date_format").update(
    [
        "mdy",
        "dmy",
        "ymd",
        "ydm",
        "myd",
        "dym",
    ]
)

tsql_dialect.sets("bare_functions").update(
    ["CURRENT_USER", "SESSION_USER", "SYSTEM_USER", "USER"]
)

tsql_dialect.sets("sqlcmd_operators").clear()
tsql_dialect.sets("sqlcmd_operators").update(["r", "setvar"])

tsql_dialect.sets("file_compression").clear()
tsql_dialect.sets("file_compression").update(
    [
        "'org.apache.hadoop.io.compress.GzipCodec'",
        "'org.apache.hadoop.io.compress.DefaultCodec'",
        "'org.apache.hadoop.io.compress.SnappyCodec'",
    ]
)

tsql_dialect.sets("file_encoding").clear()
tsql_dialect.sets("file_encoding").update(
    [
        "'UTF8'",
        "'UTF16'",
    ]
)

tsql_dialect.sets("serde_method").clear()
tsql_dialect.sets("serde_method").update(
    [
        "'org.apache.hadoop.hive.serde2.columnar.LazyBinaryColumnarSerDe'",
        "'org.apache.hadoop.hive.serde2.columnar.ColumnarSerDe'",
    ]
)

tsql_dialect.sets("currency_symbols").clear()
tsql_dialect.sets("currency_symbols").update(
    [
        "\u0024",  # $	Dollar sign
        "\u00a2",  # ¢	Cent sign
        "\u00a3",  # £	Pound sign
        "\u00a4",  # ¤	Currency sign
        "\u00a5",  # ¥	Yen sign
        "\u09f2",  # ৲	Bengali Rupee mark
        "\u09f3",  # ৳	Bengali Rupee sign
        "\u0e3f",  # ฿	Thai Baht currency symbol
        "\u17db",  # ៛	Khmer Riel currency symbol
        "\u20a0",  # ₠	Euro currency sign
        "\u20a1",  # ₡	Colon sign
        "\u20a2",  # ₢	Cruzeiro sign
        "\u20a3",  # ₣	French Franc sign
        "\u20a4",  # ₤	Lira sign
        "\u20a5",  # ₥	Mill sign
        "\u20a6",  # ₦	Naira sign
        "\u20a7",  # ₧	Peseta sign
        "\u20a8",  # ₨	Rupee sign
        "\u20a9",  # ₩	Won sign
        "\u20aa",  # ₪	New Sheqel sign
        "\u20ab",  # ₫	Dong sign
        "\u20ac",  # €	Euro sign
        "\u20ad",  # ₭	Kip sign
        "\u20ae",  # ₮	Tugrik sign
        "\u20af",  # ₯	Drachma sign
        "\u20b0",  # ₰	German Penny sign
        "\u20b1",  # ₱	Peso sign
        "\ufdfc",  # ﷼	Rial sign
        "\ufe69",  # ﹩	Small Dollar sign
        "\uff04",  # ＄	Full-width Dollar sign
        "\uffe0",  # ￠	Full-width Cent sign
        "\uffe1",  # ￡	Full-width Pound sign
        "\uffe5",  # ￥	Full-width Yen sign
        "\uffe6",  # ￦	Full-width Won sign
    ]
)


tsql_dialect.insert_lexer_matchers(
    [
        # According to Microsoft spec, subsequent characters in identifiers can include
        # @, $, #, _ in addition to letters (Unicode 3.2) and numbers
        # https://learn.microsoft.com/en-us/sql/relational-databases/databases/database-identifiers
        RegexLexer(
            "atsign",
            r"[@][a-zA-Z0-9_@$#\p{L}]+",
            CodeSegment,
        ),
        # Note: $ can only appear in subsequent positions of identifiers, not as prefix
        # $ACTION is handled separately by ActionParameterSegment parser
        # A bracketed identifier can hold any character, and a right bracket in it
        # is written twice: QUOTENAME('abc[]def') returns [abc[]]def].
        # https://learn.microsoft.com/en-us/sql/t-sql/functions/quotename-transact-sql
        RegexLexer(
            "square_quote",
            r"\[[^\]]*(?:\]\][^\]]*)*\]",
            CodeSegment,
            segment_kwargs={
                "quoted_value": (r"\[([^\]]*(?:\]\][^\]]*)*)\]", 1),
                "escape_replacements": [(r"\]\]", "]")],
            },
        ),
        # T-SQL unicode strings
        RegexLexer(
            "single_quote_with_n",
            r"N'([^']|'')*'",
            CodeSegment,
            segment_kwargs={
                "quoted_value": (r"N'((?:[^']|'')*)'", 1),
            },
        ),
        RegexLexer(
            "hash_prefix",
            r"[#][#]?[a-zA-Z0-9_@$#]+",
            CodeSegment,
        ),
        RegexLexer(
            "unquoted_relative_sql_file_path",
            # currently there is no way to pass `regex.IGNORECASE` flag to `RegexLexer`
            r"[.\w\\/#-]+\.[sS][qQ][lL]\b",
            CodeSegment,
        ),
    ],
    before="back_quote",
)

# Add hexadecimal literal lexer matcher before word matcher to ensure
# patterns like 0x0, 0xAE are tokenized as numeric literals, not words
# handle money literals with $ and other supported currency symbols
# https://learn.microsoft.com/en-us/sql/t-sql/data-types/money-and-smallmoney-transact-sql
tsql_dialect.insert_lexer_matchers(
    [
        RegexLexer(
            "numeric_literal",
            (
                r"([xX]'([\da-fA-F][\da-fA-F])+'"
                r"|0[xX][\da-fA-F]*"
                r"|[+-]*["
                + "".join(sorted(tsql_dialect.sets("currency_symbols")))
                + r"]"
                r"[" + "".join(sorted(tsql_dialect.sets("currency_symbols"))) + r"+-]*"
                r"(?>\d+\.\d+|\d+\.(?![\.\w])|\.\d+|\d+))"
            ),
            LiteralSegment,
        ),
    ],
    before="word",
)

tsql_dialect.patch_lexer_matchers(
    [
        # Patching single_quote to allow for TSQL-style escaped quotes.
        # segment_kwargs mirror the ansi single_quote lexer so that
        # raw_normalized() still strips the delimiters and unescapes, minus
        # the backslash escapes which T-SQL does not have ('' is the only
        # escape). Without them, rules comparing normalized identifiers
        # (e.g. RF05 on a single-quoted alias) see the delimiters as part
        # of the name.
        RegexLexer(
            "single_quote",
            r"'([^']|'')*'",
            CodeSegment,
            segment_kwargs={
                "quoted_value": (r"'((?:[^']|'')*)'", 1),
                "escape_replacements": [(r"''", "'")],
            },
        ),
        # Patching double_quote the same way. A double-quoted identifier can
        # hold any character, and a double quote in it is written twice:
        # "t""1" names t"1. That's its only escape, so a backslash is an
        # ordinary character and "a\" is a complete identifier.
        # https://learn.microsoft.com/en-us/sql/relational-databases/databases/database-identifiers#double-quote-delimited-identifiers
        RegexLexer(
            "double_quote",
            r'"([^"]|"")*"',
            CodeSegment,
            segment_kwargs={
                "quoted_value": (r'"((?:[^"]|"")*)"', 1),
                "escape_replacements": [(r'""', '"')],
            },
        ),
        # Patching comments to remove hash comments
        RegexLexer(
            "inline_comment",
            r"(--)[^\n]*",
            CommentSegment,
            segment_kwargs={"trim_start": ("--",)},
        ),
        # Patching block comments to account for nested blocks.
        # N.B. this syntax is only possible via the non-standard-library
        # (but still backwards compatible) `regex` package.
        # https://pypi.org/project/regex/
        # Pattern breakdown:
        # /\*                    Match opening slash.
        #   (?>                  Atomic grouping
        #                        (https://www.regular-expressions.info/atomic.html).
        #       [^*/]+           Non forward-slash or asterisk characters.
        #       |\*(?!\/)        Negative lookahead assertion to match
        #                        asterisks not followed by a forward-slash.
        #       |/[^*]           Match lone forward-slashes not followed by an asterisk.
        #   )*                   Match any number of the atomic group contents.
        #   (?>
        #       (?R)             Recursively match the block comment pattern
        #                        to match nested block comments.
        #       (?>
        #           [^*/]+
        #           |\*(?!\/)
        #           |/[^*]
        #       )*
        #   )*
        # \*/                    Match closing slash.
        RegexLexer(
            "block_comment",
            r"/\*(?>[^*/]+|\*(?!\/)|/[^*])*(?>(?R)(?>[^*/]+|\*(?!\/)|/[^*])*)*\*/",
            CommentSegment,
            subdivider=RegexLexer(
                "newline",
                r"\r\n|\n",
                NewlineSegment,
            ),
            trim_post_subdivide=RegexLexer(
                "whitespace",
                r"[^\S\r\n]+",
                WhitespaceSegment,
            ),
        ),
        # Patch word lexer to allow @, $, # in identifiers (subsequent positions)
        # According to Microsoft spec, these can appear anywhere in identifier
        # except $ cannot be first character (first must be letter, _, @, or #)
        # The special prefix lexers (atsign, hash_prefix) will match first for
        # @, # prefixed identifiers which have semantic meaning (variables, temp tables)
        RegexLexer("word", r"[0-9a-zA-Z_#@$\p{L}]+", WordSegment),
    ]
)


class SquareQuotedIdentifierSegment(IdentifierSegment):
    """A name in square brackets that grammar matched by its text.

    A quoted name matched by its token type keeps the token's type, so it is
    a square_quote as well as an identifier. Matched by its text, it would
    lose that; this class puts it back, so `[int]` carries the same types as
    any other bracketed name.
    """

    type = "square_quote"


class DoubleQuotedIdentifierSegment(IdentifierSegment):
    """A name in double quotes that grammar matched by its text.

    The double_quote counterpart of SquareQuotedIdentifierSegment.
    """

    type = "double_quote"


def _optionally_quoted_name_in_set(
    *names: str,
    bare_type: str,
    bare_class: type[CodeSegment] = CodeSegment,
) -> OneOf:
    """Match one of these names, bare, in brackets or in double quotes.

    T-SQL treats `int`, `[int]` and `"INT"` as the same name. `[int]` and
    `"INT"` become quoted_identifier segments that keep their quote type,
    like any other quoted name. `int` becomes whatever type the caller
    asks for in bare_type.

    Args:
        names: The names to match.
        bare_type: The type for a bare match, e.g. "data_type_identifier".
        bare_class: The segment class for a bare match.
    """
    if not names:
        # An empty set, e.g. from a typo in a dialect.sets() label, would
        # otherwise match nothing, silently.
        raise ValueError("_optionally_quoted_name_in_set needs at least one name.")
    sorted_names = sorted(names)
    return OneOf(
        MultiStringParser(
            sorted_names,
            bare_class,
            type=bare_type,
            casefold=str.upper,
        ),
        MultiStringParser(
            [f"[{name}]" for name in sorted_names],
            SquareQuotedIdentifierSegment,
            type="quoted_identifier",
            casefold=str.upper,
        ),
        MultiStringParser(
            [f'"{name}"' for name in sorted_names],
            DoubleQuotedIdentifierSegment,
            type="quoted_identifier",
            casefold=str.upper,
        ),
    )


tsql_dialect.add(
    # A built-in data type name: `int`, `[int]` or `"int"`. Names, not
    # keywords; see BUILTIN_DATA_TYPES. A quoted spelling is a
    # quoted_identifier, like any other quoted name, and the primitive_type
    # around it says it's a built-in type.
    BuiltinDataTypeNameGrammar=SegmentGenerator(
        lambda dialect: _optionally_quoted_name_in_set(
            *dialect.sets("builtin_data_types"), bare_type="data_type_identifier"
        )
    ),
    BuiltinXmlTypeNameGrammar=_optionally_quoted_name_in_set(
        "XML", bare_type="data_type_identifier"
    ),
    # Built-in types live in the sys schema, so `sys.int` is the built-in
    # type and `dbo.int` is a user-defined type named int. Microsoft's
    # parser checks the schema the same way (IsSys in scalarDataType).
    BuiltinTypeSchemaGrammar=Sequence(
        _optionally_quoted_name_in_set(
            "SYS", bare_type="naked_identifier", bare_class=IdentifierSegment
        ),
        Ref("DotSegment"),
        allow_gaps=False,
    ),
    PercentSegment=TypedParser(
        "percent",
        CodeSegment,
        type="percent",
    ),
    BracketedIdentifierSegment=TypedParser(
        "square_quote",
        IdentifierSegment,
        type="quoted_identifier",
        casefold=str.upper,
    ),
    HashIdentifierSegment=TypedParser(
        "hash_prefix",
        IdentifierSegment,
        type="hash_identifier",
        casefold=str.upper,
    ),
    BatchDelimiterGrammar=Ref("GoStatementSegment"),
    QuotedLiteralSegmentWithN=TypedParser(
        "single_quote_with_n", LiteralSegment, type="quoted_literal"
    ),
    QuotedLiteralSegmentOptWithN=OneOf(
        Ref("QuotedLiteralSegment"),
        Ref("QuotedLiteralSegmentWithN"),
    ),
    IntegerLiteralSegment=RegexParser(
        r"(?<!\.)\b\d+\b(?!\.\d)",
        LiteralSegment,
        type="integer_literal",
    ),
    BinaryLiteralSegment=RegexParser(
        r"0[xX][\da-fA-F]*",
        LiteralSegment,
        type="binary_literal",
    ),
    TransactionGrammar=OneOf(
        "TRANSACTION",
        "TRAN",
    ),
    SystemVariableSegment=RegexParser(
        r"@@[A-Za-z0-9_]+", CodeSegment, type="system_variable"
    ),
    StatementAndDelimiterGrammar=OneOf(
        Sequence(
            Ref("StatementSegment"),
            Ref("DelimiterGrammar", optional=True),
        ),
        Ref("DelimiterGrammar"),
    ),
    # Batch-level recovery only. Procedure, function, and BEGIN/END bodies keep
    # the stricter grammar so valid constructs such as BEGIN ATOMIC and
    # EXTERNAL NAME are not claimed as unparsable statements.
    BatchStatementAndDelimiterGrammar=OneOf(
        Sequence(
            Ref("StatementSegment"),
            Ref("DelimiterGrammar", optional=True),
        ),
        Ref("DelimiterGrammar"),
        Sequence(
            Ref(
                "RecoveredUnparsableStatementSegment",
                exclude=Ref("StatementSegment"),
            ),
            Ref("DelimiterGrammar", optional=True),
        ),
    ),
    OneOrMoreStatementsGrammar=AnyNumberOf(
        Ref("StatementAndDelimiterGrammar"),
        min_times=1,
    ),
    OneOrMoreBatchStatementsGrammar=AnyNumberOf(
        Ref("BatchStatementAndDelimiterGrammar"),
        min_times=1,
    ),
    TopPercentGrammar=Sequence(
        "TOP",
        OptionallyBracketed(Ref("ExpressionSegment")),
        Ref.keyword("PERCENT", optional=True),
    ),
    CursorNameGrammar=OneOf(
        Sequence(Ref.keyword("GLOBAL", optional=True), Ref("NakedIdentifierSegment")),
        Ref("ParameterNameSegment"),
    ),
    CredentialGrammar=Sequence(
        "IDENTITY",
        Ref("EqualsSegment"),
        Ref("QuotedLiteralSegmentOptWithN"),
        Sequence(
            Ref("CommaSegment"),
            "SECRET",
            Ref("EqualsSegment"),
            Ref("QuotedLiteralSegmentOptWithN"),
            optional=True,
        ),
    ),
    # Options of CREATE EXTERNAL MODEL and ALTER EXTERNAL MODEL
    # https://learn.microsoft.com/en-us/sql/t-sql/statements/create-external-model-transact-sql
    ExternalModelOptionsGrammar=Bracketed(
        Delimited(
            Sequence(
                OneOf(
                    "LOCATION",
                    "API_FORMAT",
                    "MODEL",
                    "PARAMETERS",
                    "LOCAL_RUNTIME_PATH",
                ),
                Ref("EqualsSegment"),
                Ref("QuotedLiteralSegmentOptWithN"),
            ),
            Sequence("MODEL_TYPE", Ref("EqualsSegment"), "EMBEDDINGS"),
            Sequence(
                "CREDENTIAL",
                Ref("EqualsSegment"),
                Ref("ObjectReferenceSegment"),
            ),
        ),
    ),
    AzureBlobStoragePath=RegexParser(
        r"'https://[a-z0-9][a-z0-9-]{1,61}[a-z0-9]\.blob\.core\.windows\.net/[a-z0-9]"
        r"[a-z0-9\.-]{1,61}[a-z0-9](?:/.+)?'",
        CodeSegment,
        type="external_location",
    ),
    AzureDataLakeStorageGen2Path=RegexParser(
        r"'https://[a-z0-9][a-z0-9-]{1,61}[a-z0-9]\.dfs\.core\.windows\.net/[a-z0-9]"
        r"[a-z0-9\.-]{1,61}[a-z0-9](?:/.+)?'",
        CodeSegment,
        type="external_location",
    ),
    SqlcmdOperatorSegment=SegmentGenerator(
        lambda dialect: MultiStringParser(
            dialect.sets("sqlcmd_operators"),
            CodeSegment,
            type="sqlcmd_operator",
        )
    ),
    SqlcmdFilePathSegment=TypedParser(
        "unquoted_relative_sql_file_path",
        CodeSegment,
        type="unquoted_relative_sql_file_path",
    ),
    FileCompressionSegment=SegmentGenerator(
        lambda dialect: MultiStringParser(
            dialect.sets("file_compression"),
            CodeSegment,
            type="file_compression",
        )
    ),
    FileEncodingSegment=SegmentGenerator(
        lambda dialect: MultiStringParser(
            dialect.sets("file_encoding"),
            CodeSegment,
            type="file_encoding",
        )
    ),
    SerdeMethodSegment=SegmentGenerator(
        lambda dialect: MultiStringParser(
            dialect.sets("serde_method"),
            CodeSegment,
            type="serde_method",
        )
    ),
    ProcedureParameterGrammar=Sequence(
        Ref("ParameterNameSegment", optional=True),
        Sequence("AS", optional=True),
        Ref("DatatypeSegment"),
        AnySetOf("VARYING", Sequence("NOT", optional=True), "NULL"),
        Sequence(Ref("EqualsSegment"), Ref("ExpressionSegment"), optional=True),
    ),
    DateFormatSegment=SegmentGenerator(
        lambda dialect: MultiStringParser(
            dialect.sets("date_format"),
            CodeSegment,
            type="date_format",
        )
    ),
    # Here we add a special case for a DotSegment where we don't want to apply
    # LT01's respace rule.
    LeadingDotSegment=StringParser(".", SymbolSegment, type="leading_dot"),
    HexadecimalLiteralSegment=RegexParser(
        r"([xX]'([\da-fA-F][\da-fA-F])+'|0[xX][\da-fA-F]*)",
        LiteralSegment,
        type="numeric_literal",
    ),
    PlusComparisonSegment=StringParser(
        "+", SymbolSegment, type="raw_comparison_operator"
    ),
    MinusComparisonSegment=StringParser(
        "-", SymbolSegment, type="raw_comparison_operator"
    ),
    MultiplyComparisonSegment=StringParser(
        "*", SymbolSegment, type="raw_comparison_operator"
    ),
    DivideComparisonSegment=StringParser(
        "/", SymbolSegment, type="raw_comparison_operator"
    ),
    ModuloComparisonSegment=StringParser(
        "%", SymbolSegment, type="raw_comparison_operator"
    ),
    SizeLiteralSegment=RegexParser(
        r"\b\d+\s*?(KB|MB|GB|TB)\b",
        LiteralSegment,
        type="size_literal",
    ),
    NakedOrQuotedIdentifierGrammar=OneOf(
        Ref("NakedIdentifierSegment"),
        Ref("QuotedIdentifierSegment"),
        Ref("BracketedIdentifierSegment"),
    ),
    ActionParameterSegment=RegexParser(
        r"\$ACTION", CodeSegment, type="action_parameter"
    ),
    # XML namespace prefixes are case-sensitive, even in a case-insensitive
    # database, so they aren't identifiers which CP02 could recase.
    XmlNamespacePrefixSegment=RegexParser(
        r"[A-Z_\p{L}][A-Z0-9_\p{L}]*", CodeSegment, type="xml_namespace_prefix"
    ),
    # $PARTITION.<partition_function>(), parsed as a function name prefix.
    PartitionFunctionPrefixSegment=RegexParser(
        r"\$PARTITION", CodeSegment, type="partition_function_prefix"
    ),
    DatatypeMethodNameIdentifierSegment=SegmentGenerator(
        lambda dialect: RegexParser(
            r"^(" + r"|".join(sorted(dialect.sets("datatype_methods"))) + r")$",
            CodeSegment,
            type="datatype_method_name_identifier",
            ignore_case=False,
        )
    ),
    # SELECT allows FOR before OPTION. Keep accepting the reverse order
    # for compatibility, and keep FOR BROWSE out of cursor declarations.
    SelectTrailingClausesGrammar=AnySetOf(
        Ref("ForClauseSegment"),
        Ref("OptionClauseSegment"),
    ),
    CursorSelectTrailingClausesGrammar=AnySetOf(
        Ref("CursorForClauseSegment"),
        Ref("OptionClauseSegment"),
    ),
    CursorSelectableGrammar=OneOf(
        OptionallyBracketed(Ref("CursorWithCompoundStatementSegment")),
        Ref("CursorNonWithSelectableGrammar"),
        Bracketed(Ref("CursorSelectableGrammar")),
    ),
    CursorNonWithSelectableGrammar=OneOf(
        Ref("CursorSetExpressionSegment"),
        OptionallyBracketed(Ref("CursorSelectStatementSegment")),
        Ref("CursorNonSetSelectableGrammar"),
    ),
    CursorNonSetSelectableGrammar=OneOf(
        Ref("ValuesClauseSegment"),
        Ref("CursorUnorderedSelectStatementSegment"),
        Bracketed(Ref("CursorSelectStatementSegment")),
        Bracketed(Ref("CursorWithCompoundStatementSegment")),
        Bracketed(Ref("CursorNonSetSelectableGrammar")),
        Ref("CursorBracketedSetExpressionGrammar"),
    ),
    CursorUnorderedSetExpressionGrammar=Sequence(
        Ref("CursorNonSetSelectableGrammar"),
        AnyNumberOf(
            Sequence(
                Ref("SetOperatorSegment"),
                Ref("CursorNonSetSelectableGrammar"),
            ),
            min_times=1,
        ),
    ),
    CursorBracketedSetExpressionGrammar=Bracketed(
        Ref("CursorUnorderedSetExpressionGrammar")
    ),
    # AliasExpressionSegment that excludes label patterns (identifier followed by
    # colon). Used wherever an alias can trail a statement-final expression so
    # that a next-line label is not swallowed as an alias.
    LabelSafeAliasExpressionGrammar=Ref(
        "AliasExpressionSegment", exclude=Ref("LabelStatementSegment")
    ),
)

# A bare T-SQL name: the characters of Microsoft's Identifier token,
# FirstLetter (Letter | Digit)* in ScriptDOM's TSql170.g. Every kind of name
# is built from that one rule (identifier, multiPartIdentifier,
# dataTypeSchemaObjectName), so table, column, function and type names all
# use this pattern. Keep them on this one constant: each used to have its own
# copy, and the function and type name copies froze at ANSI's 2022 pattern
# while ANSI later allowed a leading underscore (#4377, #4959). Non-ASCII
# letters are \p{L}: ScriptDOM's lexer takes any non-whitespace character
# there, and its own comment says the engine uses Unicode letter classes.
_BARE_NAME_PATTERN = r"[A-Z_\p{L}][A-Z0-9_@$#\p{L}]*"


tsql_dialect.replace(
    # Overriding to cover TSQL allowed identifier name characters
    # https://docs.microsoft.com/en-us/sql/relational-databases/databases/database-identifiers
    # T-SQL allows unreserved keywords as identifiers, so only block reserved keywords
    NakedIdentifierSegment=SegmentGenerator(
        # Generate the anti template from the set of reserved keywords only
        lambda dialect: RegexParser(
            _BARE_NAME_PATTERN,
            IdentifierSegment,
            type="naked_identifier",
            anti_template=r"^("
            + r"|".join(sorted(dialect.sets("reserved_keywords")))
            + r")$",
            casefold=str.upper,
        )
    ),
    QuotedIdentifierSegment=TypedParser(
        "double_quote",
        IdentifierSegment,
        type="quoted_identifier",
        casefold=str.upper,
    ),
    # Overring ANSI BaseExpressionElement to remove Interval Expression Segment
    BaseExpressionElementGrammar=ansi_dialect.get_grammar(
        "BaseExpressionElementGrammar"
    ).copy(
        insert=[
            Ref("ActionParameterSegment"),
        ],
        remove=[
            Ref("IntervalExpressionSegment"),
        ],
    ),
    SingleIdentifierGrammar=OneOf(
        Ref("NakedIdentifierSegment"),
        Ref("QuotedIdentifierSegment"),
        Ref("BracketedIdentifierSegment"),
        Ref("HashIdentifierSegment"),
        Ref("ParameterNameSegment"),
    ),
    NumericLiteralSegment=OneOf(
        # Try integer first, then fallback to the original numeric
        TypedParser("integer_literal", LiteralSegment, type="numeric_literal"),
        TypedParser("numeric_literal", LiteralSegment, type="numeric_literal"),
    ),
    LiteralGrammar=ansi_dialect.get_grammar("LiteralGrammar")
    .copy(
        insert=[
            Ref("QuotedLiteralSegmentWithN"),
            Ref("IntegerLiteralSegment"),
            Ref("BinaryLiteralSegment"),
        ],
        before=Ref("NumericLiteralSegment"),
        remove=[
            Ref("ArrayLiteralSegment"),
            Ref("ObjectLiteralSegment"),
        ],
    )
    .copy(
        insert=[
            Ref("ParameterNameSegment"),
            Ref("SystemVariableSegment"),
        ],
    ),
    ParameterNameSegment=RegexParser(
        r"@(?!@)[A-Za-z0-9_@$#\p{L}]+", CodeSegment, type="parameter"
    ),
    FunctionParameterGrammar=Sequence(
        Ref("ParameterNameSegment", optional=True),
        Sequence("AS", optional=True),
        Ref("DatatypeSegment"),
        Sequence("NULL", optional=True),
        Sequence(Ref("EqualsSegment"), Ref("ExpressionSegment"), optional=True),
    ),
    FunctionNameIdentifierSegment=SegmentGenerator(
        # Generate the anti template from the set of reserved keywords
        # minus the function names that are reserved words.
        # T-SQL allows unreserved keywords as function names
        # A function name is an ordinary name (see _BARE_NAME_PATTERN), so
        # dbo._f(1) and dbo.f$x(1) are calls. UPDATE is the reserved word
        # allowed: UPDATE(column) is a function in triggers (updateCall in
        # ScriptDOM's TSql170.g).
        lambda dialect: RegexParser(
            _BARE_NAME_PATTERN,
            CodeSegment,
            type="function_name_identifier",
            anti_template=r"^("
            + r"|".join(
                sorted(dialect.sets("reserved_keywords").difference({"UPDATE"}))
            )
            + r")$",
        )
    ),
    NanLiteralSegment=Nothing(),
    DatatypeIdentifierSegment=SegmentGenerator(
        # Generate the anti template reserved keywords
        # T-SQL allows unreserved keywords as data type identifiers
        # A user-defined type name is an ordinary name (see
        # _BARE_NAME_PATTERN), so _mytype and dbo.t$x are type names.
        lambda dialect: OneOf(
            RegexParser(
                _BARE_NAME_PATTERN,
                CodeSegment,
                type="data_type_identifier",
                anti_template=r"^("
                + r"|".join(sorted(dialect.sets("reserved_keywords")))
                + r")$",
            ),
            # Every quoted user-defined type name is a quoted_identifier,
            # bracketed or double-quoted, whatever characters it holds, as in
            # other dialects.
            Ref("SingleIdentifierGrammar", exclude=Ref("NakedIdentifierSegment")),
        ),
    ),
    PrimaryKeyGrammar=Sequence(
        OneOf(
            Sequence(
                "PRIMARY",
                "KEY",
            ),
            "UNIQUE",
        ),
        OneOf(
            "CLUSTERED",
            "NONCLUSTERED",
            optional=True,
        ),
        Ref.keyword("HASH", optional=True),
    ),
    FromClauseTerminatorGrammar=OneOf(
        "WHERE",
        Sequence("GROUP", "BY"),
        Sequence("ORDER", "BY"),
        "HAVING",
        "QUALIFY",
        Ref("SetOperatorSegment"),
        Ref("WithNoSchemaBindingClauseSegment"),
        Ref("DelimiterGrammar"),
        "WINDOW",
    ),
    GroupByClauseTerminatorGrammar=OneOf(
        Sequence("ORDER", "BY"),
        "HAVING",
        "QUALIFY",
        "WINDOW",
        "OPTION",
        "FOR",
        Ref("SetOperatorSegment"),
        Ref("DelimiterGrammar"),
    ),
    # Replace ANSI LikeGrammar to remove TSQL non-keywords RLIKE and ILIKE
    LikeGrammar=Sequence(
        "LIKE",
    ),
    # Replace ANSI FunctionContentsGrammar to remove TSQL non-keyword Separator
    # TODO: fully represent TSQL functionality
    FunctionContentsGrammar=AnyNumberOf(
        Ref("ExpressionSegment"),
        # A Cast-like function
        Sequence(Ref("ExpressionSegment"), "AS", Ref("DatatypeSegment")),
        # An extract-like or substring-like function
        Sequence(
            OneOf(Ref("DatetimeUnitSegment"), Ref("ExpressionSegment")),
            "FROM",
            Ref("ExpressionSegment"),
        ),
        Sequence(
            # Allow an optional distinct keyword here.
            Ref.keyword("DISTINCT", optional=True),
            OneOf(
                # Most functions will be using the delimited route
                # but for COUNT(*) or similar we allow the star segment
                # here.
                Ref("StarSegment"),
                Delimited(Ref("FunctionContentsExpressionGrammar")),
            ),
        ),
        Ref("OrderByClauseSegment"),
        # used by string_agg (postgres), group_concat (exasol),listagg (snowflake)...
        # like a function call: POSITION ( 'QL' IN 'SQL')
        Sequence(
            OneOf(
                Ref("QuotedLiteralSegment"),
                Ref("SingleIdentifierGrammar"),
                Ref("ColumnReferenceSegment"),
            ),
            "IN",
            OneOf(
                Ref("QuotedLiteralSegment"),
                Ref("SingleIdentifierGrammar"),
                Ref("ColumnReferenceSegment"),
            ),
        ),
        Sequence(OneOf("IGNORE", "RESPECT"), "NULLS"),
    ),
    JoinTypeKeywordsGrammar=Sequence(
        OneOf(
            "INNER",
            Sequence(
                OneOf(
                    "FULL",
                    "LEFT",
                    "RIGHT",
                ),
                Ref.keyword("OUTER", optional=True),
            ),
        ),
        OneOf(
            "LOOP",
            "HASH",
            "MERGE",
            optional=True,
        ),
        optional=True,
    ),
    JoinKeywordsGrammar=OneOf("JOIN", "APPLY"),
    ConditionalCrossJoinKeywordsGrammar=Nothing(),
    NaturalJoinKeywordsGrammar=Ref.keyword("CROSS"),
    ExtendedNaturalJoinKeywordsGrammar=Sequence("OUTER", "APPLY"),
    NestedJoinGrammar=Sequence(
        Indent,
        Ref("JoinClauseSegment"),
        Dedent,
    ),
    # Replace Expression_D_Grammar to remove casting syntax invalid in TSQL
    Expression_D_Grammar=Sequence(
        OneOf(
            Ref("BareFunctionSegment"),
            Ref("FunctionSegment"),
            Ref("FullTextPredicateSegment"),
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
                    ),
                ),
                parse_mode=ParseMode.GREEDY,
            ),
            # Allow potential select statement without brackets
            Ref("SelectStatementSegment"),
            Ref("LiteralGrammar"),
            Ref("ColumnReferenceSegment"),
            Ref("TypedArrayLiteralSegment"),
            Ref("ArrayLiteralSegment"),
            "DEFAULT",
            Ref("ActionParameterSegment"),
        ),
        Ref("AccessorGrammar", optional=True),
        allow_gaps=True,
    ),
    MergeIntoLiteralGrammar=Sequence(
        "MERGE",
        Ref("TopPercentGrammar", optional=True),
        Ref.keyword("INTO", optional=True),
    ),
    TrimParametersGrammar=Nothing(),
    TemporaryGrammar=Nothing(),
    JoinLikeClauseGrammar=AnySetOf(
        Ref("PivotUnpivotStatementSegment"),
        min_times=1,
    ),
    CollateGrammar=Sequence("COLLATE", Ref("CollationReferenceSegment")),
    ArithmeticBinaryOperatorGrammar=ansi_dialect.get_grammar(
        "ArithmeticBinaryOperatorGrammar"
    ).copy(
        insert=[
            Ref("AdditionAssignmentSegment"),
            Ref("SubtractionAssignmentSegment"),
            Ref("MultiplicationAssignmentSegment"),
            Ref("DivisionAssignmentSegment"),
            Ref("ModulusAssignmentSegment"),
        ]
    ),
)


# Level 0
class FileSegment(BaseFileSegment):
    """A segment representing a whole file or script.

    We override default as T-SQL allows concept of several
    batches of commands separated by GO as well as usual
    semicolon-separated statement lines.

    This is also the default "root" segment of the dialect,
    and so is usually instantiated directly. It therefore
    has no match_grammar.
    """

    match_grammar = Sequence(
        AnyNumberOf(
            Ref("BatchSegment"),
        ),
    )


# Level 1
class BatchSegment(BaseSegment):
    """A segment representing a GO batch within a file or script."""

    type = "batch"
    match_grammar = OneOf(
        Sequence(
            Ref("OneOrMoreBatchStatementsGrammar"),
            Ref("BatchDelimiterGrammar", optional=True),
        ),
        Ref("BatchDelimiterGrammar"),
    )


# Level 2
class GoStatementSegment(BaseSegment):
    """GO signals the end of a batch of Transact-SQL statements.

    GO statements are not part of the TSQL language. They are used to signal batch
    statements so that clients know in how batches of statements can be executed.
    """

    type = "go_statement"
    match_grammar = Sequence(
        Ref.keyword("GO"),
        Ref("IntegerLiteralSegment", optional=True),
    )


class RecoveredUnparsableStatementSegment(BaseSegment):
    """Recover from a statement that does not parse.

    T-SQL treats the semicolon as optional, so a batch cannot be split on
    ``;`` before parsing. When a statement fails, this matcher claims the
    tokens up to the next ``;`` or ``GO`` and marks them unparsable, so later
    statements in the same script are still parsed. If the failing statement
    is not itself terminated, the claim runs on to the first ``;`` or ``GO``
    after it, which can span a following unterminated statement; with
    optional semicolons there is no reliable earlier boundary to stop at.

    ``simple()`` returns ``None`` because the grammar starts with
    ``Nothing()``. That empty hint would otherwise let option pruning drop
    this matcher before it can run.
    """

    # The inner GREEDY match already produces an UnparsableSegment. This
    # wrapper exists so the matcher is visible to OneOf pruning.
    type = "statement"
    match_grammar = Sequence(
        Nothing(),
        parse_mode=ParseMode.GREEDY,
        terminators=[
            Ref("DelimiterGrammar"),
            Ref("BatchDelimiterGrammar"),
        ],
    )

    @classmethod
    def simple(
        cls, parse_context: ParseContext, crumbs: Optional[tuple[str, ...]] = None
    ) -> Optional[SimpleHintType]:
        """Always take the full matching path for recovery."""
        return None


class StatementSegment(ansi.StatementSegment):
    """Overriding StatementSegment to allow for additional segment parsing."""

    match_grammar = ansi.StatementSegment.match_grammar.copy(
        insert=[
            # DDL Data Definition Language
            # https://learn.microsoft.com/en-us/sql/t-sql/statements/statements
            # Ref("CreateDatabaseStatementSegment") -> Override
            Ref("AlterDatabaseStatementSegment"),
            Ref("AlterSchemaStatementSegment"),
            Ref("RestoreDatabaseStatementSegment"),
            Ref("BackupStatementSegment"),
            Ref("CheckpointStatementSegment"),
            Ref("ExecuteAsStatementSegment"),
            Ref("RevertStatementSegment"),
            # Ref("DropDatabaseStatementSegment"),
            # Ref("CreateTableStatementSegment"),
            Ref("CreateTableGraphStatementSegment"),
            Ref("AlterTableSwitchStatementSegment"),
            # Ref("DropTableStatementSegment"),
            # Ref("CreateViewStatementSegment"),
            # Ref("AlterViewStatementSegment"),
            # Ref("DropIndexStatementSegment"),
            # Ref("CreateIndexStatementSegment"),
            Ref("AlterIndexStatementSegment"),
            # Ref("DropViewStatementSegment"),
            Ref("CreateProcedureStatementSegment"),
            # Ref("AlterProcedureStatementSegment"),
            Ref("DropProcedureStatementSegment"),
            Ref("DropStatisticsStatementSegment"),
            Ref("DisableTriggerStatementSegment"),
            Ref("EnableTriggerStatementSegment"),
            Ref("CreatePartitionFunctionSegment"),
            Ref("AlterPartitionSchemeSegment"),
            Ref("CreateMasterKeySegment"),
            Ref("AlterMasterKeySegment"),
            Ref("DropMasterKeySegment"),
            Ref("CreateSecurityPolicySegment"),
            Ref("AlterSecurityPolicySegment"),
            Ref("DropSecurityPolicySegment"),
            Ref("AddSensitivityClassificationStatementSegment"),
            Ref("DropSensitivityClassificationStatementSegment"),
            Ref("CreateEventSessionStatementSegment"),
            Ref("AlterEventSessionStatementSegment"),
            Ref("DropEventSessionStatementSegment"),
            Ref("CreateSynonymStatementSegment"),
            Ref("DropSynonymStatementSegment"),
            Ref("CreateServerRoleStatementSegment"),
            Ref("CreateXmlSchemaCollectionStatementSegment"),
            Ref("AlterXmlSchemaCollectionStatementSegment"),
            Ref("DropXmlSchemaCollectionStatementSegment"),
            # DML Data Manipulation Language
            # https://learn.microsoft.com/en-us/sql/t-sql/queries/queries
            Ref("BulkInsertStatementSegment"),
            Ref("MergeStatementSegment"),
            # CFL Control of Flow Language
            # https://learn.microsoft.com/en-us/sql/t-sql/language-elements/control-of-flow
            Ref("BeginEndSegment"),
            Ref("BreakStatement"),
            Ref("ContinueStatement"),
            Ref("GotoStatement"),
            Ref("IfExpressionStatement"),
            Ref("ReturnStatementSegment"),
            Ref("ThrowStatementSegment"),
            Ref("TryCatchSegment"),
            Ref("WaitForStatementSegment"),
            Ref("WhileExpressionStatement"),
            # Cursor statements
            Ref("DeclareCursorStatementSegment"),
            Ref("OpenCursorStatementSegment"),
            Ref("FetchCursorStatementSegment"),
            Ref("CloseCursorStatementSegment"),
            Ref("DeallocateCursorStatementSegment"),
            # Service Broker statements
            Ref("EndConversationStatementSegment"),
            # Other statements
            Ref("PrintStatementSegment"),
            Ref("RaiserrorStatementSegment"),
            Ref("LinenoStatementSegment"),
            Ref("DeclareStatementSegment"),
            Ref("ExecuteScriptSegment"),
            # Ref("PermissionStatementSegment"),
            # Before SetStatementSegment, which also accepts LANGUAGE, so the
            # specific statement wins when both match.
            Ref("SetLanguageStatementSegment"),
            Ref("SetStatementSegment"),
            # Ref("UseStatementSegment"),
            # Unsorted
            Ref("SetLocalVariableStatementSegment"),
            #  Azure Synapse Analytics specific
            Ref("CreateTableAsSelectStatementSegment"),
            # Azure Synapse Analytics specific
            Ref("RenameStatementSegment"),
            Ref("CreateStatisticsStatementSegment"),
            Ref("UpdateStatisticsStatementSegment"),
            Ref("LabelStatementSegment"),
            Ref("CreateTypeStatementSegment"),
            Ref("CreateDatabaseScopedCredentialStatementSegment"),
            Ref("CreateCredentialStatementSegment"),
            Ref("AlterCredentialStatementSegment"),
            Ref("DropCredentialStatementSegment"),
            Ref("CreateExternalDataSourceStatementSegment"),
            Ref("SqlcmdCommandSegment"),
            Ref("CreateExternalFileFormat"),
            Ref("CreateExternalTableStatementSegment"),
            Ref("CreateExternalTableAsSelectStatementSegment"),
            Ref("DropExternalTableStatementSegment"),
            Ref("CreateExternalModelStatementSegment"),
            Ref("AlterExternalModelStatementSegment"),
            Ref("DropExternalModelStatementSegment"),
            Ref("CopyIntoTableStatementSegment"),
            Ref("CreateFullTextIndexStatementSegment"),
            Ref("AlterFullTextIndexStatementSegment"),
            Ref("DropFullTextIndexStatementSegment"),
            Ref("AtomicBeginEndSegment"),
            Ref("ReconfigureStatementSegment"),
            Ref("CreateColumnstoreIndexStatementSegment"),
            Ref("CreatePartitionSchemeSegment"),
            Ref("AlterPartitionFunctionSegment"),
            Ref("OpenSymmetricKeySegment"),
            Ref("DbccStatementSegment"),
            Ref("CreateLoginStatementSegment"),
            Ref("AlterLoginStatementSegment"),
            Ref("DropLoginStatementSegment"),
            Ref("SetContextInfoSegment"),
            Ref("CreateFullTextCatalogStatementSegment"),
            Ref("CreateFullTextStoplistStatementSegment"),
            Ref("AlterAuthorizationStatementSegment"),
            Ref("AlterRoleStatementSegment"),
            Ref("AlterUserStatementSegment"),
            Ref("GrantStatementSegment"),
            Ref("DenyStatementSegment"),
            Ref("RevokeStatementSegment"),
            Ref("AlterDatabaseScopedConfigurationSegment"),
        ],
        remove=[
            Ref("AccessStatementSegment"),
            Ref("CreateCastStatementSegment"),
            Ref("DropCastStatementSegment"),
            Ref("CreateModelStatementSegment"),
            Ref("DropModelStatementSegment"),
            Ref("DescribeStatementSegment"),
            Ref("ExplainStatementSegment"),
        ],
    )


# Level 3


class CreateDatabaseStatementSegment(BaseSegment):
    """A `CREATE DATABASE` statement."""

    _file_group = Sequence(
        "FILEGROUP",
        Ref("NakedOrQuotedIdentifierGrammar"),
        OneOf(
            Sequence(
                Sequence("CONTAINS", "FILESTREAM", optional=True),
                Sequence("DEFAULT", optional=True),
            ),
            Sequence("CONTAINS", "MEMORY_OPTIMIZED_DATA"),
            optional=True,
        ),
        Delimited(Ref("FileSpecSegment")),
    )

    _filestream_option = OneOf(
        Sequence(
            "NON_TRANSACTED_ACCESS",
            Ref("EqualsSegment"),
            OneOf("OFF", "READ_ONLY", "FULL"),
        ),
        Sequence(
            "DIRECTORY_NAME",
            Ref("EqualsSegment"),
            Ref("QuotedLiteralSegment"),
        ),
    )

    _create_database_option = OneOf(
        Sequence(
            "FILESTREAM",
            Bracketed(Delimited(_filestream_option, min_delimiters=1)),
        ),
        Sequence(
            "DEFAULT_FULLTEXT_LANGUAGE",
            Ref("EqualsSegment"),
            OneOf(
                Ref("NumericLiteralSegment"),
                Ref("QuotedLiteralSegment"),
                Ref("NakedIdentifierSegment"),
            ),
        ),
        Sequence(
            "DEFAULT_LANGUAGE",
            Ref("EqualsSegment"),
            OneOf(
                Ref("NumericLiteralSegment"),
                Ref("QuotedLiteralSegment"),
                Ref("NakedIdentifierSegment"),
            ),
        ),
        Sequence(
            "NESTED_TRIGGERS",
            Ref("EqualsSegment"),
            OneOf("OFF", "ON"),
        ),
        Sequence(
            "TRANSFORM_NOISE_WORDS",
            Ref("EqualsSegment"),
            OneOf("OFF", "ON"),
        ),
        Sequence(
            "TWO_DIGIT_YEAR_CUTOFF",
            Ref("EqualsSegment"),
            Ref("NumericLiteralSegment"),
        ),
        Sequence(
            "DB_CHAINING",
            OneOf("OFF", "ON"),
        ),
        Sequence(
            "TRUSTWORTHY",
            OneOf("OFF", "ON"),
        ),
        Sequence(
            "PERSISTENT_LOG_BUFFER",
            Ref("EqualsSegment"),
            "ON",
            Bracketed(
                Sequence(
                    "DIRECTORY_NAME",
                    Ref("EqualsSegment"),
                    Ref("QuotedLiteralSegment"),
                )
            ),
        ),
        Sequence(
            "LEDGER",
            Ref("EqualsSegment"),
            OneOf("ON", "OFF"),
        ),
        Sequence(
            "CATALOG_COLLATION",
            Ref("EqualsSegment"),
            Ref("CollationReferenceSegment"),
        ),
    )

    _create_database_normal = Sequence(
        Sequence(
            "CONTAINMENT",
            Ref("EqualsSegment"),
            OneOf("NONE", "PARTIAL"),
            optional=True,
        ),
        Sequence(
            "ON",
            Sequence("PRIMARY", optional=True),
            Delimited(Ref("FileSpecSegment")),
            Sequence(
                Ref("CommaSegment"),
                Delimited(_file_group, optional=True),
                optional=True,
            ),
            Sequence(
                "LOG",
                "ON",
                Delimited(Ref("FileSpecSegment")),
                optional=True,
            ),
            optional=True,
        ),
        Sequence(
            "COLLATE",
            Ref("CollationReferenceSegment"),
            optional=True,
        ),
        Sequence(
            "WITH",
            Delimited(_create_database_option),
            optional=True,
        ),
    )

    _attach_database_option = OneOf(
        # Service broker options
        "ENABLE_BROKER",
        "NEW_BROKER",
        "ERROR_BROKER_CONVERSATIONS",
        "RESTRICTED_USER",
        Sequence(
            "FILESTREAM",
            Bracketed(
                Sequence(
                    "DIRECTORY_NAME",
                    Ref("EqualsSegment"),
                    OneOf(
                        Ref("QuotedLiteralSegment"),
                        "NULL",
                    ),
                )
            ),
        ),
    )

    _create_database_attach = Sequence(
        "ON",
        Delimited(Ref("FileSpecSegment")),
        "FOR",
        OneOf(
            Sequence(
                "ATTACH",
                Sequence(
                    "WITH",
                    _attach_database_option,
                    optional=True,
                ),
            ),
            "ATTACH_REBUILD_LOG",
        ),
    )

    _create_database_snapshot = Sequence(
        "ON",
        Delimited(
            Bracketed(
                Sequence(
                    Ref("LogicalFileNameSegment", optional=True),
                    Ref("FileSpecFileNameSegment"),
                ),
            ),
            min_delimiters=1,
        ),
        "AS",
        "SNAPSHOT",
        "OF",
        Ref("NakedIdentifierSegment"),
    )

    type = "create_database_statement"
    # https://learn.microsoft.com/en-us/sql/t-sql/statements/create-database-transact-sql
    match_grammar: Matchable = Sequence(
        "CREATE",
        "DATABASE",
        Ref("DatabaseReferenceSegment"),
        OneOf(
            _create_database_normal,
            _create_database_attach,
            _create_database_snapshot,
            optional=True,
        ),
    )


class RestoreDatabaseStatementSegment(BaseSegment):
    """A `RESTORE DATABASE` statement.

    https://learn.microsoft.com/en-us/sql/t-sql/statements/restore-statements-transact-sql
    """

    # Backup device grammar (shared with BACKUP statements)
    _backup_device = OneOf(
        Sequence(
            OneOf("DISK", "TAPE", "URL"),
            Ref("EqualsSegment"),
            OneOf(
                Ref("QuotedLiteralSegmentOptWithN"),
                Ref("ParameterNameSegment"),
            ),
        ),
        OneOf(
            Ref("NakedIdentifierSegment"),
            Ref("ParameterNameSegment"),
        ),
    )

    # Files or filegroups grammar (shared with BACKUP statements)
    _files_or_filegroups = OneOf(
        Sequence(
            "FILE",
            Ref("EqualsSegment"),
            OneOf(
                Ref("QuotedLiteralSegment"),
                Ref("NakedIdentifierSegment"),
                Ref("ParameterNameSegment"),
            ),
        ),
        Sequence(
            "FILEGROUP",
            Ref("EqualsSegment"),
            OneOf(
                Ref("QuotedLiteralSegment"),
                Ref("NakedIdentifierSegment"),
                Ref("ParameterNameSegment"),
            ),
        ),
        "READ_WRITE_FILEGROUPS",
    )

    # General WITH options grammar (shared with BACKUP statements)
    _general_WITH_options = OneOf(
        # Recovery options
        "RECOVERY",
        "NORECOVERY",
        Sequence(
            "STANDBY",
            Ref("EqualsSegment"),
            OneOf(
                Ref("QuotedLiteralSegment"),
                Ref("ParameterNameSegment"),
            ),
        ),
        # Restore operation options
        Sequence(
            "MOVE",
            Ref("QuotedLiteralSegment"),
            "TO",
            Ref("QuotedLiteralSegment"),
        ),
        "REPLACE",
        "RESTART",
        "RESTRICTED_USER",
        Sequence(
            "CREDENTIAL",
            Sequence(
                Ref("EqualsSegment"),
                OneOf(
                    Ref("QuotedLiteralSegmentOptWithN"),
                    Ref("ParameterNameSegment"),
                ),
                optional=True,
            ),
        ),
        # Backup set options
        Sequence(
            "FILE",
            Ref("EqualsSegment"),
            OneOf(
                Ref("NumericLiteralSegment"),
                Ref("ParameterNameSegment"),
            ),
        ),
        Sequence(
            "PASSWORD",
            Ref("EqualsSegment"),
            OneOf(
                Ref("QuotedLiteralSegment"),
                Ref("ParameterNameSegment"),
            ),
        ),
        # Media set options
        Sequence(
            "MEDIANAME",
            Ref("EqualsSegment"),
            OneOf(
                Ref("QuotedLiteralSegment"),
                Ref("ParameterNameSegment"),
            ),
        ),
        Sequence(
            "MEDIAPASSWORD",
            Ref("EqualsSegment"),
            OneOf(
                Ref("QuotedLiteralSegment"),
                Ref("ParameterNameSegment"),
            ),
        ),
        Sequence(
            "BLOCKSIZE",
            Ref("EqualsSegment"),
            OneOf(
                Ref("NumericLiteralSegment"),
                Ref("ParameterNameSegment"),
            ),
        ),
        # Data transfer options
        Sequence(
            "BUFFERCOUNT",
            Ref("EqualsSegment"),
            OneOf(
                Ref("NumericLiteralSegment"),
                Ref("ParameterNameSegment"),
            ),
        ),
        Sequence(
            "MAXTRANSFERSIZE",
            Ref("EqualsSegment"),
            OneOf(
                Ref("NumericLiteralSegment"),
                Ref("ParameterNameSegment"),
            ),
        ),
        # Error management options
        "CHECKSUM",
        "NO_CHECKSUM",
        "STOP_ON_ERROR",
        "CONTINUE_AFTER_ERROR",
        # Monitoring options
        Sequence(
            "STATS",
            Sequence(
                Ref("EqualsSegment"),
                Ref("NumericLiteralSegment"),
                optional=True,
            ),
        ),
        # Tape options
        "REWIND",
        "NOREWIND",
        "UNLOAD",
        "NOUNLOAD",
        # Related options
        "NO_TRUNCATE",
        # Enable broker options
        "ENABLE_BROKER",
        "ERROR_BROKER_CONVERSATIONS",
        "NEW_BROKER",
    )

    type = "restore_database_statement"
    match_grammar: Matchable = Sequence(
        "RESTORE",
        "DATABASE",
        OneOf(
            Ref("DatabaseReferenceSegment"),
            Ref("ParameterNameSegment"),
        ),
        # Optional files or filegroups
        Sequence(
            Delimited(_files_or_filegroups),
            optional=True,
        ),
        # Optional FROM clause
        Sequence(
            "FROM",
            Delimited(_backup_device),
            optional=True,
        ),
        # Optional WITH clause
        Sequence(
            "WITH",
            Delimited(_general_WITH_options),
            optional=True,
        ),
    )


class BackupStatementSegment(BaseSegment):
    """A `BACKUP DATABASE` or `BACKUP LOG` statement.

    https://learn.microsoft.com/en-us/sql/t-sql/statements/backup-transact-sql
    """

    _string_or_parameter = OneOf(
        Ref("QuotedLiteralSegmentOptWithN"),
        Ref("ParameterNameSegment"),
    )

    # Options only BACKUP takes. The ones it shares with RESTORE (CHECKSUM,
    # STATS, NORECOVERY, MEDIANAME and so on) come from that statement.
    _backup_WITH_options = OneOf(
        "DIFFERENTIAL",
        "COPY_ONLY",
        Sequence(
            "COMPRESSION",
            Bracketed(
                Sequence(
                    "ALGORITHM",
                    Ref("EqualsSegment"),
                    Ref("NakedIdentifierSegment"),
                ),
                optional=True,
            ),
        ),
        "NO_COMPRESSION",
        "INIT",
        "NOINIT",
        "SKIP",
        "NOSKIP",
        "FORMAT",
        "NOFORMAT",
        "FILE_SNAPSHOT",
        Sequence(
            OneOf("NAME", "DESCRIPTION", "MEDIADESCRIPTION", "EXPIREDATE"),
            Ref("EqualsSegment"),
            _string_or_parameter,
        ),
        Sequence(
            "RETAINDAYS",
            Ref("EqualsSegment"),
            OneOf(Ref("NumericLiteralSegment"), Ref("ParameterNameSegment")),
        ),
        Sequence(
            "ENCRYPTION",
            Bracketed(
                Delimited(
                    Sequence(
                        "ALGORITHM",
                        Ref("EqualsSegment"),
                        Ref("NakedIdentifierSegment"),
                    ),
                    Sequence(
                        "SERVER",
                        OneOf("CERTIFICATE", Sequence("ASYMMETRIC", "KEY")),
                        Ref("EqualsSegment"),
                        Ref("ObjectReferenceSegment"),
                    ),
                )
            ),
        ),
    )

    type = "backup_statement"
    match_grammar: Matchable = Sequence(
        "BACKUP",
        OneOf("DATABASE", "LOG"),
        OneOf(
            Ref("DatabaseReferenceSegment"),
            Ref("ParameterNameSegment"),
        ),
        Sequence(
            Delimited(RestoreDatabaseStatementSegment._files_or_filegroups),
            optional=True,
        ),
        "TO",
        Delimited(RestoreDatabaseStatementSegment._backup_device),
        AnyNumberOf(
            Sequence(
                "MIRROR",
                "TO",
                Delimited(RestoreDatabaseStatementSegment._backup_device),
            ),
        ),
        Sequence(
            "WITH",
            Delimited(
                OneOf(
                    _backup_WITH_options,
                    RestoreDatabaseStatementSegment._general_WITH_options,
                )
            ),
            optional=True,
        ),
    )


class CheckpointStatementSegment(BaseSegment):
    """A `CHECKPOINT` statement.

    https://learn.microsoft.com/en-us/sql/t-sql/language-elements/checkpoint-transact-sql
    """

    type = "checkpoint_statement"
    match_grammar: Matchable = Sequence(
        "CHECKPOINT",
        Ref("NumericLiteralSegment", optional=True),
    )


class ExecuteAsStatementSegment(BaseSegment):
    """An `EXECUTE AS` statement, which switches the session's context.

    https://learn.microsoft.com/en-us/sql/t-sql/statements/execute-as-transact-sql
    """

    type = "execute_as_statement"
    match_grammar: Matchable = Sequence(
        OneOf("EXEC", "EXECUTE"),
        "AS",
        OneOf(
            Sequence(
                OneOf("LOGIN", "USER"),
                Ref("EqualsSegment"),
                Ref("QuotedLiteralSegmentOptWithN"),
                Sequence(
                    "WITH",
                    OneOf(
                        Sequence("NO", "REVERT"),
                        Sequence("COOKIE", "INTO", Ref("ParameterNameSegment")),
                    ),
                    optional=True,
                ),
            ),
            "CALLER",
        ),
    )


class RevertStatementSegment(BaseSegment):
    """A `REVERT` statement.

    https://learn.microsoft.com/en-us/sql/t-sql/statements/revert-transact-sql
    """

    type = "revert_statement"
    match_grammar: Matchable = Sequence(
        "REVERT",
        Sequence(
            "WITH",
            "COOKIE",
            Ref("EqualsSegment"),
            Ref("ParameterNameSegment"),
            optional=True,
        ),
    )


class AlterDatabaseStatementSegment(BaseSegment):
    """An `ALTER DATABASE` statement."""

    # https://learn.microsoft.com/en-us/sql/t-sql/statements/alter-database-transact-sql

    _modify_name = Sequence(
        "MODIFY",
        "NAME",
        Ref("EqualsSegment"),
        Ref("DatabaseReferenceSegment"),
    )

    _add_or_modify_files = OneOf(
        Sequence(
            "ADD",
            "FILE",
            Delimited(Ref("FileSpecSegmentInAlterDatabase")),
            Sequence(
                "TO",
                "FILEGROUP",
                Ref("NakedOrQuotedIdentifierGrammar", optional=True),
                optional=True,
            ),
        ),
        Sequence(
            "ADD",
            "LOG",
            "FILE",
            Delimited(Ref("FileSpecSegmentInAlterDatabase")),
        ),
        Sequence(
            "REMOVE",
            "FILE",
            Ref("NakedOrQuotedIdentifierGrammar"),
        ),
        Sequence(
            "MODIFY",
            "FILE",
            Ref("FileSpecSegmentInAlterDatabase"),
        ),
    )

    _add_or_modify_filegroups = OneOf(
        Sequence(
            "ADD",
            "FILEGROUP",
            Ref("NakedOrQuotedIdentifierGrammar"),
            Sequence(
                "CONTAINS",
                OneOf("FILESTREAM", "MEMORY_OPTIMIZED_DATA"),
                optional=True,
            ),
        ),
        Sequence(
            "REMOVE",
            "FILEGROUP",
            Ref("NakedOrQuotedIdentifierGrammar"),
        ),
        Sequence(
            "MODIFY",
            "FILEGROUP",
            Ref("NakedOrQuotedIdentifierGrammar"),
            OneOf(
                "READONLY",
                "READWRITE",
                "READ_ONLY",
                "READ_WRITE",
                "DEFAULT",
                Sequence(
                    "NAME",
                    Ref("EqualsSegment"),
                    Ref("NakedOrQuotedIdentifierGrammar"),
                ),
                "AUTOGROW_SINGLE_FILE",
                "AUTOGROW_ALL_FILES",
            ),
        ),
    )

    _accelerated_database_recovery = Sequence(
        "ACCELERATED_DATABASE_RECOVERY",
        OneOf("ON", "OFF"),
        Bracketed(
            "PERSISTENT_VERSION_STORE_FILEGROUP",
            Ref("EqualsSegment"),
            Ref("NakedOrQuotedIdentifierGrammar"),
        ),
    )

    _recovery_options = Sequence(
        "RECOVERY",
        OneOf("FULL", "SIMPLE", "BULK_LOGGED"),
    )

    _filestream_option = Sequence(
        "FILESTREAM",
        OptionallyBracketed(
            OneOf(
                Sequence(
                    "NON_TRANSACTED_ACCESS",
                    Ref("EqualsSegment"),
                    OneOf("OFF", "READ_ONLY", "FULL"),
                ),
                Sequence(
                    "DIRECTORY_NAME",
                    Ref("EqualsSegment"),
                    Ref("QuotedLiteralSegment"),
                ),
            ),
        ),
    )

    _set_option = Sequence(
        "SET",
        OneOf(
            OptionallyBracketed(
                Delimited(
                    OneOf(
                        Ref("CompatibilityLevelSegment"),
                        Ref("AutoOptionSegment"),
                        _accelerated_database_recovery,
                        _filestream_option,
                        # catch-all for all ON | OFF
                        # if needed, more specific grammar can be added
                        Sequence(
                            Ref("NakedIdentifierSegment"),
                            Ref("EqualsSegment", optional=True),
                            OneOf(
                                "ON", "OFF", "LOCAL", "NONE", "DISABLED", optional=True
                            ),
                        ),
                        # catch all for size settings
                        Sequence(
                            Ref("NakedIdentifierSegment"),
                            Ref("EqualsSegment"),
                            Ref("NumericLiteralSegment"),
                            OneOf("KB", "MB", "GB", "TB", optional=True),
                        ),
                    ),
                ),
            ),
            _recovery_options,
        ),
        # Optional WITH termination clause
        # https://learn.microsoft.com/en-us/sql/t-sql/statements/alter-database-transact-sql-set-options
        Sequence(
            "WITH",
            OneOf(
                Sequence(
                    "ROLLBACK",
                    "AFTER",
                    Ref("NumericLiteralSegment"),
                    OneOf("SECONDS", optional=True),
                ),
                Sequence("ROLLBACK", "IMMEDIATE"),
                "NO_WAIT",
            ),
            optional=True,
        ),
    )

    _add_secondary_option = OneOf(
        Ref("AllowConnectionsSegment"), Ref("ServiceObjectiveSegment")
    )

    _secondary_server_option = Sequence(
        OneOf("ADD", "REMOVE"),
        "SECONDARY",
        "ON",
        "SERVER",
        Ref("NakedOrQuotedIdentifierGrammar"),
        Sequence(
            "WITH",
            Bracketed(
                Delimited(
                    _add_secondary_option,
                )
            ),
            optional=True,
        ),
    )

    _modify_options = Sequence(
        "MODIFY",
        Bracketed(
            Delimited(
                OneOf(
                    Ref("FileSpecMaxSizeSegment"),
                    Ref("EditionSegment"),
                    Ref("ServiceObjectiveSegment"),
                ),
            )
        ),
        Sequence("WITH", "MANUAL_CUTOVER", optional=True),
    )

    _modify_backup_storage = Sequence(
        "MODIFY",
        Ref("BackupStorageRedundancySegment"),
    )

    type = "alter_database_statement"
    match_grammar: Matchable = Sequence(
        "ALTER",
        "DATABASE",
        OneOf(
            Ref("DatabaseReferenceSegment"),
            "CURRENT",
        ),
        OneOf(
            _modify_name,
            _modify_backup_storage,
            _add_or_modify_files,
            _add_or_modify_filegroups,
            _modify_options,
            Ref("CollateGrammar"),
            _set_option,
            _secondary_server_option,
            "PERFORM_CUTOVER",
            "FAILOVER",
            "FORCE_FAILOVER_ALLOW_DATA_LOSS",
            optional=True,
        ),
    )


class AlterDatabaseScopedConfigurationSegment(BaseSegment):
    """An `ALTER DATABASE SCOPED CONFIGURATION` statement.

    https://learn.microsoft.com/en-us/sql/t-sql/statements/alter-database-scoped-configuration-transact-sql
    """

    type = "alter_database_scoped_configuration_statement"

    _elevate_option = Sequence(
        OneOf("ELEVATE_ONLINE", "ELEVATE_RESUMABLE"),
        Ref("EqualsSegment"),
        OneOf("OFF", "WHEN_SUPPORTED", "FAIL_UNSUPPORTED"),
    )

    _set_option = Sequence(
        Ref("NakedIdentifierSegment"),
        Ref("EqualsSegment"),
        OneOf(
            "ON",
            "OFF",
            "PRIMARY",
            Ref("NumericLiteralSegment"),
            Ref("QuotedLiteralSegment"),
        ),
    )

    match_grammar: Matchable = Sequence(
        "ALTER",
        "DATABASE",
        "SCOPED",
        "CONFIGURATION",
        OneOf(
            # CLEAR PROCEDURE_CACHE [plan_handle]
            Sequence(
                "CLEAR",
                "PROCEDURE_CACHE",
                Ref("NumericLiteralSegment", optional=True),
            ),
            # [FOR SECONDARY] SET <option> = <value>
            Sequence(
                Sequence("FOR", "SECONDARY", optional=True),
                "SET",
                OneOf(
                    _elevate_option,
                    _set_option,
                ),
            ),
        ),
    )


# Shared grammars
class GreaterThanOrEqualToSegment(CompositeComparisonOperatorSegment):
    """Greater than or equal to operator.

    N.B. Patching to add !< and
    to allow spaces between operators.
    """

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
    """Greater than or equal to operator.

    N.B. Patching to add !> and
    to allow spaces between operators.
    """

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


class FunctionNameSegment(BaseSegment):
    """Function name, including any prefix bits, e.g. project or schema.

    Override in TSQL to exclude DatatypeMethodNameIdentifierSegment
    """

    type = "function_name"
    match_grammar: Matchable = Sequence(
        # Project name, schema identifier, etc.
        AnyNumberOf(
            Sequence(
                OneOf(
                    Ref("PartitionFunctionPrefixSegment"),
                    Ref("SingleIdentifierGrammar"),
                ),
                Ref("DotSegment"),
            ),
            terminators=[Ref("BracketedSegment")],
        ),
        # Base function name. A quoted name, bracketed or double-quoted, is a
        # quoted_identifier whatever characters it holds, as in other dialects.
        OneOf(
            Ref("FunctionNameIdentifierSegment"),
            Ref("BracketedIdentifierSegment"),
            Ref("QuotedIdentifierSegment"),
            exclude=Ref("DatatypeMethodNameIdentifierSegment"),
            terminators=[Ref("BracketedSegment")],
        ),
        allow_gaps=False,
    )


class NotEqualToSegment(CompositeComparisonOperatorSegment):
    """Not equal to operator.

    N.B. Patching to allow spaces between operators.
    """

    match_grammar = OneOf(
        Sequence(Ref("RawNotSegment"), Ref("RawEqualsSegment")),
        Sequence(Ref("RawLessThanSegment"), Ref("RawGreaterThanSegment")),
    )


class LogicalFileNameSegment(BaseSegment):
    """A logical file name for CREATE DATABASE and CREATE DATABASE statements.

    https://learn.microsoft.com/en-us/sql/t-sql/statements/create-database-transact-sql
    """

    type = "logical_file_name"
    match_grammar = Sequence(
        "NAME",
        Ref("EqualsSegment"),
        OneOf(
            Ref("NakedOrQuotedIdentifierGrammar"),
            Ref("QuotedLiteralSegmentOptWithN"),
        ),
    )


class FileSpecFileNameSegment(BaseSegment):
    """FILENAME specification segment."""

    type = "file_spec_file_name"
    match_grammar = Sequence(
        Ref("CommaSegment", optional=True),
        "FILENAME",
        Ref("EqualsSegment"),
        Ref("QuotedLiteralSegmentOptWithN"),
    )


class FileSpecNewNameSegment(BaseSegment):
    """NEWNAME specification segment."""

    type = "file_spec_new_name"
    match_grammar = Sequence(
        Ref("CommaSegment"),
        "NEWNAME",
        Ref("EqualsSegment"),
        OneOf(
            Ref("NakedOrQuotedIdentifierGrammar"),
            Ref("QuotedLiteralSegmentOptWithN"),
        ),
    )


class FileSpecSizeSegment(BaseSegment):
    """File SIZE specification segment."""

    type = "file_spec_size"
    match_grammar = Sequence(
        Ref("CommaSegment"),
        "SIZE",
        Ref("EqualsSegment"),
        OneOf(
            Ref("SizeLiteralSegment"),
            Sequence(
                Ref("NumericLiteralSegment"),
                OneOf("KB", "MB", "GB", "TB", optional=True),
            ),
        ),
    )


class FileSpecMaxSizeSegment(BaseSegment):
    """MAXSIZE specification segment."""

    type = "file_spec_max_size"
    match_grammar = Sequence(
        Ref("CommaSegment", optional=True),
        "MAXSIZE",
        Ref("EqualsSegment"),
        OneOf(
            Ref("SizeLiteralSegment"),
            Sequence(
                Ref("NumericLiteralSegment"),
                OneOf("KB", "MB", "GB", "TB", optional=True),
            ),
            "UNLIMITED",
        ),
    )


class FileSpecFileGrowthSegment(BaseSegment):
    """FILEGROWTH specification segment."""

    type = "file_spec_file_growth"
    match_grammar = Sequence(
        Ref("CommaSegment"),
        "FILEGROWTH",
        Ref("EqualsSegment"),
        OneOf(
            Ref("SizeLiteralSegment"),
            Sequence(
                Ref("NumericLiteralSegment"),
                OneOf("KB", "MB", "GB", "TB", Ref("PercentSegment"), optional=True),
            ),
        ),
    )


class UnbracketedFileSpecSegment(BaseSegment):
    """A file specification without brackets.

    Used at CREATE DATABASE statement
    """

    type = "file_spec_without_bracket"
    match_grammar = Sequence(
        Ref("LogicalFileNameSegment", optional=True),
        Ref("FileSpecFileNameSegment"),
        Ref("FileSpecSizeSegment", optional=True),
        Ref("FileSpecMaxSizeSegment", optional=True),
        Ref("FileSpecFileGrowthSegment", optional=True),
    )


class FileSpecSegment(BaseSegment):
    """A file specification for CREATE DATABASE statements.

    https://learn.microsoft.com/en-us/sql/t-sql/statements/create-database-transact-sql
    """

    type = "file_spec"
    match_grammar = Bracketed(Ref("UnbracketedFileSpecSegment"))


class FileSpecSegmentInAlterDatabase(BaseSegment):
    """A file specification for ALTER DATABASE statements."""

    # make FILENAME optional and add NEWNAME segment and OFFLINE
    _inner = UnbracketedFileSpecSegment.match_grammar.copy(
        remove=[Ref("FileSpecFileNameSegment")],
        insert=[
            Ref("FileSpecNewNameSegment", optional=True),
            Ref("FileSpecFileNameSegment", optional=True),
        ],
        before=Ref("FileSpecSizeSegment", optional=True),
    ).copy(
        insert=[Sequence(Ref("CommaSegment"), "OFFLINE", optional=True)],
    )

    type = "file_spec"
    match_grammar = Bracketed(_inner)


class CollationReferenceSegment(ansi.ObjectReferenceSegment):
    """A reference to a collation."""

    type = "collation_reference"
    # https://learn.microsoft.com/en-us/sql/t-sql/statements/collations
    match_grammar: Matchable = OneOf(
        Ref("QuotedLiteralSegment"), Ref("NakedIdentifierSegment"), "DATABASE_DEFAULT"
    )


class CompatibilityLevelSegment(BaseSegment):
    """COMPATIBILITY_LEVEL specification segment."""

    type = "compatibility_level"
    match_grammar: Matchable = Sequence(
        "COMPATIBILITY_LEVEL", Ref("EqualsSegment"), Ref("NumericLiteralSegment")
    )


class AutoOptionSegment(BaseSegment):
    """AUTO options segment."""

    _auto_options = Sequence(
        OneOf(
            "AUTO_CLOSE",
            "AUTO_SHRINK",
            "AUTO_UPDATE_STATISTICS",
            "AUTO_UPDATE_STATISTICS_ASYNC",
        ),
        OneOf("ON", "OFF"),
    )

    _auto_create_statistics = Sequence(
        "AUTO_CREATE_STATISTICS",
        OneOf(
            "ON",
            "OFF",
            Bracketed(
                "INCREMENTAL",
                Ref("EqualsSegment"),
                OneOf(
                    "ON",
                    "OFF",
                ),
                optional=True,
            ),
        ),
    )

    type = "auto_option"
    match_grammar: Matchable = OneOf(
        _auto_options,
        _auto_create_statistics,
    )


class ServiceObjectiveSegment(BaseSegment):
    """SERVICE_OBJECTIVE specification segment."""

    type = "service_objective"
    match_grammar: Matchable = Sequence(
        "SERVICE_OBJECTIVE",
        Ref("EqualsSegment"),
        OneOf(
            Ref("QuotedLiteralSegment"),
            Sequence(
                "ELASTIC_POOL",
                Bracketed(
                    "NAME",
                    Ref("EqualsSegment"),
                    Ref("NakedOrQuotedIdentifierGrammar"),
                ),
            ),
        ),
    )


class EditionSegment(BaseSegment):
    """EDITION specification segment."""

    type = "edition"
    match_grammar: Matchable = Sequence(
        "EDITION",
        Ref("EqualsSegment"),
        Ref("QuotedLiteralSegment"),
    )


class AllowConnectionsSegment(BaseSegment):
    """ALLOW_CONNECTIONS specification segment."""

    type = "allow_connections"
    match_grammar: Matchable = Sequence(
        "ALLOW_CONNECTIONS",
        Ref("EqualsSegment"),
        OneOf("ALL", "NO", "READ_ONLY", "READ_WRITE"),
    )


class BackupStorageRedundancySegment(BaseSegment):
    """BACKUP_STORAGE_REDUNDANCY specification segment."""

    type = "backup_storage_redundancy"
    match_grammar: Matchable = Sequence(
        "BACKUP_STORAGE_REDUNDANCY",
        Ref("EqualsSegment"),
        Ref("QuotedLiteralSegment"),
    )


class CursorDefinitionSegment(BaseSegment):
    """A cursor definition.

    https://learn.microsoft.com/en-us/sql/t-sql/language-elements/cursors
    """

    type = "cursor_definition"
    match_grammar: Matchable = Sequence(
        "CURSOR",
        AnySetOf(
            OneOf("LOCAL", "GLOBAL", optional=True),
            OneOf("FORWARD_ONLY", "SCROLL", optional=True),
            OneOf("STATIC", "KEYSET", "DYNAMIC", "FAST_FORWARD", optional=True),
            OneOf("READ_ONLY", "SCROLL_LOCKS", "OPTIMISTIC", optional=True),
            Sequence("TYPE_WARNING", optional=True),
        ),
        "FOR",
        Ref("CursorSelectableGrammar"),
        Sequence(
            "FOR",
            "UPDATE",
            Sequence(
                "OF",
                Delimited(Ref("ColumnReferenceSegment")),
                optional=True,
            ),
            optional=True,
        ),
    )


class OnPartitionsSegment(BaseSegment):
    """ON PARTITIONS clause.

    https://docs.microsoft.com/en-us/sql/t-sql/statements/create-index-transact-sql
    """

    type = "on_partitions_clause"
    match_grammar = Sequence(
        "ON",
        "PARTITIONS",
        Bracketed(
            Delimited(
                Sequence(
                    Ref("NumericLiteralSegment"),
                    Sequence(
                        "TO",
                        Ref("NumericLiteralSegment"),
                        optional=True,
                    ),
                ),
            ),
        ),
    )


# Originals


class SelectVariableAssignmentSegment(BaseSegment):
    """A variable assignment in a SELECT statement.

    https://learn.microsoft.com/en-us/sql/t-sql/language-elements/select-local-variable-transact-sql
    """

    type = "select_variable_assignment"
    match_grammar = Sequence(
        Ref("ParameterNameSegment"),
        Ref("AssignmentOperatorSegment"),
        Ref("ExpressionSegment"),
    )


class SelectClauseElementSegment(ansi.SelectClauseElementSegment):
    """An element in the targets of a select statement.

    Overriding ANSI to remove greedy logic which assumes statements have been
    delimited and to support SELECT @variable = expression syntax.

    Also adding support for IDENTITY(type,seed,inc) function which is
    valid when using an INTO clause

    """

    # Important to split elements before parsing, otherwise debugging is really hard.
    match_grammar = OneOf(
        # *, blah.*, blah.blah.*, etc.
        Ref("WildcardExpressionSegment"),
        # SELECT @variable = expression (variable assignment)
        Ref("SelectVariableAssignmentSegment"),
        Sequence(
            Ref("AltAliasExpressionSegment"),
            Ref("BaseExpressionElementGrammar"),
        ),
        Sequence(
            "IDENTITY",
            Ref("IdentityFunctionContentsSegment"),
            Ref("AliasExpressionSegment"),
        ),
        Sequence(
            Ref("BaseExpressionElementGrammar"),
            Ref("LabelSafeAliasExpressionGrammar", optional=True),
        ),
    )


class IdentityFunctionContentsSegment(BaseSegment):
    """`IDENTITY()` function contents, used with `SELECT ... INTO`.

    Typed as function contents so that layout rules treat these brackets like
    the brackets of any other function, i.e. `IDENTITY(` rather than
    `IDENTITY (`.

    https://learn.microsoft.com/en-us/sql/t-sql/functions/identity-function-transact-sql
    """

    type = "function_contents"

    match_grammar = Bracketed(
        Ref("DatatypeSegment"),
        Sequence(
            Ref("CommaSegment"),
            Ref("SignedSegmentGrammar", optional=True),
            Ref("NumericLiteralSegment"),
            Ref("CommaSegment"),
            Ref("SignedSegmentGrammar", optional=True),
            Ref("NumericLiteralSegment"),
            optional=True,
        ),
    )


class AliasColumnListSegment(BaseSegment):
    """A bracketed column list belonging to a T-SQL table alias."""

    type = "alias_column_list"
    match_grammar: Matchable = Bracketed(Ref("SingleIdentifierListSegment"))


class AliasExpressionSegment(ansi.AliasExpressionSegment):
    """A T-SQL alias, optionally followed by a column alias list."""

    # Mirrors ANSI's alias grammar except for the typed column-list segment.
    # Keep this override synchronized with ansi.AliasExpressionSegment.
    match_grammar: Matchable = Sequence(
        Indent,
        Ref("AsAliasOperatorSegment", optional=True),
        OneOf(
            Sequence(
                Ref("SingleIdentifierGrammar"),
                Ref("AliasColumnListSegment", optional=True),
            ),
            Ref("SingleQuotedIdentifierSegment"),
        ),
        Dedent,
    )


class AltAliasExpressionSegment(BaseSegment):
    """An alternative alias clause as used by tsql using `=`."""

    type = "alias_expression"
    match_grammar = Sequence(
        OneOf(
            Ref("NakedIdentifierSegment"),
            Ref("QuotedIdentifierSegment"),
            Ref("BracketedIdentifierSegment"),
            Ref("SingleQuotedIdentifierSegment"),
        ),
        Indent,
        Ref("EqualAliasOperatorSegment"),
        Dedent,
    )


class EqualAliasOperatorSegment(BaseSegment):
    """The as alias expression operator."""

    type = "alias_operator"
    match_grammar: Matchable = Sequence(Ref("RawEqualsSegment"))


class SelectClauseModifierSegment(BaseSegment):
    """Things that come after SELECT but before the columns."""

    type = "select_clause_modifier"
    match_grammar = AnyNumberOf(
        "DISTINCT",
        "ALL",
        Sequence(
            # https://docs.microsoft.com/en-us/sql/t-sql/queries/top-transact-sql
            "TOP",
            OptionallyBracketed(Ref("ExpressionSegment")),
            Sequence("PERCENT", optional=True),
            Sequence("WITH", "TIES", optional=True),
        ),
    )


class SelectClauseSegment(BaseSegment):
    """A group of elements in a select target statement.

    Overriding ANSI to remove greedy logic which assumes statements have been
    delimited
    """

    type = "select_clause"
    match_grammar: Matchable = Sequence(
        "SELECT",
        Ref("SelectClauseModifierSegment", optional=True),
        Indent,
        # NOTE: Don't allow trailing.
        Delimited(Ref("SelectClauseElementSegment")),
        Dedent,
        # NOTE: In TSQL - this grammar is NOT greedy.
    )


class UnorderedSelectStatementSegment(BaseSegment):
    """A `SELECT` statement without an OPTION clause or later.

    ORDER BY has to be allowed for T-SQL since with TOP clause
    they are allowed in derived tables and select set segments.

    We need to change ANSI slightly to remove LimitClauseSegment
    and NamedWindowSegment which don't exist in T-SQL.

    We also need to get away from ANSI's use of terminators.
    There's not a clean list of terminators that can be used
    to identify the end of a TSQL select statement.  Semi-colon is optional.
    """

    type = "select_statement"
    match_grammar = Sequence(
        Ref("SelectClauseSegment"),
        Ref("IntoTableSegment", optional=True),
        Ref("FromClauseSegment", optional=True),
        Ref("WhereClauseSegment", optional=True),
        Ref("GroupByClauseSegment", optional=True),
        Ref("HavingClauseSegment", optional=True),
        Ref("QualifyClauseSegment", optional=True),
        Ref("NamedWindowSegment", optional=True),
        Ref("OrderByClauseSegment", optional=True),
    )


class InsertStatementSegment(BaseSegment):
    """An `INSERT` statement.

    Overriding ANSI definition to remove terminator logic that doesn't handle optional
    delimitation well.
    https://learn.microsoft.com/en-us/sql/t-sql/statements/insert-transact-sql
    """

    type = "insert_statement"
    match_grammar = Sequence(
        "INSERT",
        Ref("TopPercentGrammar", optional=True),
        Ref.keyword("INTO", optional=True),
        Indent,
        OneOf(
            Ref("TableReferenceSegment"),
            Ref("OpenQuerySegment"),
        ),
        Ref("PostTableExpressionGrammar", optional=True),
        Dedent,
        Sequence(
            Indent,
            Ref("BracketedColumnReferenceListGrammar"),
            Dedent,
            optional=True,
        ),
        Ref("OutputClauseSegment", optional=True),
        OneOf(
            Ref("SelectableGrammar"),
            Ref("ExecuteScriptSegment"),
            Ref("DefaultValuesGrammar"),
        ),
    )


class BulkInsertStatementSegment(BaseSegment):
    """A `BULK INSERT` statement.

    https://learn.microsoft.com/en-us/sql/t-sql/statements/bulk-insert-transact-sql
    """

    type = "bulk_insert_statement"
    match_grammar = Sequence(
        "BULK",
        "INSERT",
        Indent,
        Ref("TableReferenceSegment"),
        Dedent,
        "FROM",
        Ref("QuotedLiteralSegment"),
        Ref("BulkInsertStatementWithSegment", optional=True),
    )


class BulkInsertStatementWithSegment(BaseSegment):
    """A `WITH` segment in the BULK INSERT statement.

    https://learn.microsoft.com/en-us/sql/t-sql/statements/bulk-insert-transact-sql
    """

    type = "bulk_insert_with_segment"
    match_grammar = Sequence(
        "WITH",
        Bracketed(
            Delimited(
                AnyNumberOf(
                    Sequence(
                        OneOf(
                            "BATCHSIZE",
                            "FIRSTROW",
                            "KILOBYTES_PER_BATCH",
                            "LASTROW",
                            "MAXERRORS",
                            "ROWS_PER_BATCH",
                        ),
                        Ref("EqualsSegment"),
                        Ref("NumericLiteralSegment"),
                    ),
                    Sequence(
                        OneOf(
                            "CODEPAGE",
                            "DATAFILETYPE",
                            "DATA_SOURCE",
                            "ERRORFILE",
                            "ERRORFILE_DATA_SOURCE",
                            "FORMATFILE_DATA_SOURCE",
                            "ROWTERMINATOR",
                            "FORMAT",
                            "FIELDQUOTE",
                            "FORMATFILE",
                            "FIELDTERMINATOR",
                        ),
                        Ref("EqualsSegment"),
                        Ref("QuotedLiteralSegment"),
                    ),
                    Sequence(
                        "ORDER",
                        Bracketed(
                            Delimited(
                                Sequence(
                                    Ref("ColumnReferenceSegment"),
                                    OneOf("ASC", "DESC", optional=True),
                                ),
                            ),
                        ),
                    ),
                    "CHECK_CONSTRAINTS",
                    "FIRE_TRIGGERS",
                    "KEEPIDENTITY",
                    "KEEPNULLS",
                    "TABLOCK",
                )
            )
        ),
    )


class XmlNamespacesClauseSegment(BaseSegment):
    """An `XMLNAMESPACES` clause, which comes first in a `WITH` clause.

    https://learn.microsoft.com/en-us/sql/t-sql/xml/with-xmlnamespaces
    """

    type = "xml_namespaces_clause"
    match_grammar = Sequence(
        "XMLNAMESPACES",
        Bracketed(
            Delimited(
                OneOf(
                    Sequence(
                        Ref("QuotedLiteralSegmentOptWithN"),
                        "AS",
                        OneOf(
                            Ref("XmlNamespacePrefixSegment"),
                            Ref("QuotedIdentifierSegment"),
                            Ref("BracketedIdentifierSegment"),
                        ),
                    ),
                    Sequence(
                        "DEFAULT",
                        Ref("QuotedLiteralSegmentOptWithN"),
                    ),
                ),
            ),
        ),
    )


class WithCompoundStatementSegment(BaseSegment):
    """A `SELECT` statement preceded by a selection of `WITH` clauses.

    `WITH tab (col1,col2) AS (SELECT a,b FROM x)`

    Overriding ANSI to remove the greedy use of terminators and to allow
    `XMLNAMESPACES`.
    """

    type = "with_compound_statement"
    # match grammar
    match_grammar = Sequence(
        "WITH",
        Ref.keyword("RECURSIVE", optional=True),
        Conditional(Indent, indented_ctes=True),
        Delimited(
            OneOf(
                Ref("XmlNamespacesClauseSegment"),
                Ref("CTEDefinitionSegment"),
            ),
            terminators=["SELECT"],
        ),
        Conditional(Dedent, indented_ctes=True),
        OneOf(
            Ref("NonWithSelectableGrammar"),
            Ref("NonWithNonSelectableGrammar"),
            Ref("MergeStatementSegment"),
        ),
    )


class CursorWithCompoundStatementSegment(BaseSegment):
    """A cursor SELECT statement preceded by CTEs.

    Cursor declarations allow WITH + SELECT forms, but not the broader T-SQL
    WITH forms that introduce DML or MERGE.
    """

    type = "with_compound_statement"
    match_grammar = Sequence(
        "WITH",
        Ref.keyword("RECURSIVE", optional=True),
        Conditional(Indent, indented_ctes=True),
        Delimited(
            OneOf(
                Ref("XmlNamespacesClauseSegment"),
                Ref("CTEDefinitionSegment"),
            ),
            terminators=["SELECT"],
        ),
        Conditional(Dedent, indented_ctes=True),
        Ref("CursorNonWithSelectableGrammar"),
    )


class CursorUnorderedSelectStatementSegment(BaseSegment):
    """A cursor SELECT body before OPTION or FOR clauses.

    Cursor declarations disallow SELECT INTO.
    """

    type = "select_statement"
    match_grammar = Sequence(
        Ref("SelectClauseSegment"),
        Ref("FromClauseSegment", optional=True),
        Ref("WhereClauseSegment", optional=True),
        Ref("GroupByClauseSegment", optional=True),
        Ref("HavingClauseSegment", optional=True),
        Ref("NamedWindowSegment", optional=True),
        Ref("OrderByClauseSegment", optional=True),
    )


class CursorSelectStatementSegment(BaseSegment):
    """A cursor SELECT statement.

    Cursor declarations accept standard SELECT statements but exclude SELECT INTO
    and FOR BROWSE.
    """

    type = "select_statement"
    match_grammar = CursorUnorderedSelectStatementSegment.match_grammar.copy(
        insert=[Ref("CursorSelectTrailingClausesGrammar", optional=True)]
    )


class SelectStatementSegment(BaseSegment):
    """A `SELECT` statement.

    We need to change ANSI slightly to remove LimitClauseSegment
    and NamedWindowSegment which don't exist in T-SQL.

    ORDER BY was moved from here to UnorderedSelectStatementSegment
    as T-SQL optional does allow ORDER BY in derived tables and
    select set segments.

    We also need to get away from ANSI's use of terminators.
    There's not a clean list of terminators that can be used
    to identify the end of a TSQL select statement.  Semi-colon is optional.
    """

    type = "select_statement"
    # Remove the Limit and Window statements from ANSI
    match_grammar = UnorderedSelectStatementSegment.match_grammar.copy(
        insert=[Ref("SelectTrailingClausesGrammar", optional=True)]
    )


class IntoTableSegment(BaseSegment):
    """`INTO` clause within `SELECT`.

    https://docs.microsoft.com/en-us/sql/t-sql/queries/select-into-clause-transact-sql
    """

    type = "into_table_clause"
    match_grammar = Sequence("INTO", Ref("ObjectReferenceSegment"))


class WhereClauseSegment(BaseSegment):
    """A `WHERE` clause like in `SELECT` or `INSERT`.

    Overriding ANSI in order to get away from the use of
    terminators. There's not a clean list of terminators that can be used
    to identify the end of a TSQL select statement.  Semi-colon is optional.
    """

    type = "where_clause"
    match_grammar = Sequence(
        "WHERE",
        ImplicitIndent,
        OptionallyBracketed(Ref("ExpressionSegment")),
        Dedent,
    )


class CreateIndexStatementSegment(BaseSegment):
    """A `CREATE INDEX` statement.

    https://docs.microsoft.com/en-us/sql/t-sql/statements/create-index-transact-sql
    """

    type = "create_index_statement"
    match_grammar = Sequence(
        "CREATE",
        Ref("OrReplaceGrammar", optional=True),
        Sequence("UNIQUE", optional=True),
        OneOf("CLUSTERED", "NONCLUSTERED", optional=True),
        "INDEX",
        Ref("IfNotExistsGrammar", optional=True),
        Ref("IndexReferenceSegment"),
        Indent,
        "ON",
        Ref("TableReferenceSegment"),
        Ref("BracketedIndexColumnListGrammar"),
        Sequence(
            "INCLUDE",
            Ref("BracketedColumnReferenceListGrammar"),
            optional=True,
        ),
        Ref("WhereClauseSegment", optional=True),
        Ref("RelationalIndexOptionsSegment", optional=True),
        Ref("OnPartitionOrFilegroupOptionSegment", optional=True),
        Ref("FilestreamOnOptionSegment", optional=True),
        Dedent,
    )


class CreateColumnstoreIndexStatementSegment(BaseSegment):
    """A `CREATE COLUMNSTORE INDEX` statement.

    https://learn.microsoft.com/en-us/sql/t-sql/statements/create-columnstore-index-transact-sql
    """

    type = "create_columnstore_index_statement"

    match_grammar = Sequence(
        "CREATE",
        OneOf("CLUSTERED", "NONCLUSTERED", optional=True),
        "COLUMNSTORE",
        "INDEX",
        Ref("IndexReferenceSegment"),
        "ON",
        Ref("TableReferenceSegment"),
        Ref("BracketedIndexColumnListGrammar", optional=True),
        Sequence(
            "ORDER",
            Bracketed(
                Delimited(
                    Ref("ColumnReferenceSegment"),
                ),
            ),
            optional=True,
        ),
        Ref("WhereClauseSegment", optional=True),
        Sequence(
            "WITH",
            Bracketed(
                OneOf(
                    Sequence(
                        "DROP_EXISTING",
                        Ref("EqualsSegment", optional=True),
                        OneOf(
                            "ON",
                            "OFF",
                        ),
                    ),
                    Sequence(
                        "MAXDOP",
                        Ref("EqualsSegment", optional=True),
                        Ref("NumericLiteralSegment"),
                    ),
                    Sequence(
                        "ONLINE",
                        Ref("EqualsSegment", optional=True),
                        OneOf(
                            "ON",
                            "OFF",
                        ),
                    ),
                    Sequence(
                        "COMPRESSION_DELAY",
                        Ref("EqualsSegment", optional=True),
                        Ref("NumericLiteralSegment"),
                        "MINUTES",
                    ),
                    Sequence(
                        "DATA_COMPRESSION",
                        Ref("EqualsSegment", optional=True),
                        OneOf(
                            "COLUMNSTORE",
                            "COLUMNSTORE_ARCHIVE",
                        ),
                        Sequence(
                            Sequence(
                                "ON",
                                "PARTITIONS",
                            ),
                            Bracketed(
                                Delimited(
                                    Ref("NumericLiteralSegment"),
                                ),
                                Sequence(
                                    "TO",
                                    Ref("NumericLiteralSegment"),
                                    optional=True,
                                ),
                            ),
                            optional=True,
                        ),
                    ),
                ),
            ),
            optional=True,
        ),
        Ref("OnPartitionOrFilegroupOptionSegment", optional=True),
    )


class CreateFullTextIndexStatementSegment(BaseSegment):
    """A `CREATE FULLTEXT INDEX` statement.

    https://learn.microsoft.com/fr-fr/sql/t-sql/statements/create-fulltext-index-transact-sql
    """

    type = "create_fulltext_index_statement"

    _catalog_filegroup_option = Sequence(
        "ON",
        OneOf(
            # Documented forms
            Ref("ObjectReferenceSegment"),
            Bracketed(
                Delimited(
                    AnySetOf(
                        Ref("ObjectReferenceSegment"),
                        Sequence(
                            "FILEGROUP",
                            Ref("ObjectReferenceSegment"),
                        ),
                    ),
                )
            ),
            # Backward-compatible non-bracketed legacy form
            Delimited(
                AnySetOf(
                    Ref("ObjectReferenceSegment"),
                    Sequence(
                        "FILEGROUP",
                        Ref("ObjectReferenceSegment"),
                    ),
                ),
                allow_trailing=True,
            ),
        ),
        optional=True,
    )

    # NOTE: Per the official syntax, NO POPULATION is only valid as a suffix
    # of CHANGE_TRACKING OFF (i.e. OFF [, NO POPULATION]). We model it as a
    # separate delimited element so that it survives the comma-delimited WITH
    # list used by both parenthesized and unparenthesized forms.  This means
    # the parser is intentionally lenient and will accept NO POPULATION
    # without a preceding CHANGE_TRACKING OFF.
    _with_option_element = OneOf(
        Sequence(
            "CHANGE_TRACKING",
            Ref("EqualsSegment", optional=True),
            OneOf(
                "MANUAL",
                "AUTO",
                "OFF",
            ),
        ),
        Sequence(
            "STOPLIST",
            Ref("EqualsSegment", optional=True),
            OneOf(
                "OFF",
                "SYSTEM",
                Ref("ObjectReferenceSegment"),
            ),
        ),
        Sequence(
            "SEARCH",
            "PROPERTY",
            "LIST",
            Ref("EqualsSegment", optional=True),
            Ref("ObjectReferenceSegment"),
        ),
        Sequence(
            "NO",
            "POPULATION",
        ),
    )

    _with_option_list = Delimited(_with_option_element)

    _with_option = OneOf(
        Sequence(
            "WITH",
            Bracketed(_with_option_list),
        ),
        Sequence(
            "WITH",
            _with_option_list,
        ),
        optional=True,
    )

    match_grammar = Sequence(
        "CREATE",
        "FULLTEXT",
        "INDEX",
        "ON",
        Ref("TableReferenceSegment"),
        Bracketed(
            Delimited(
                Sequence(
                    Ref("ColumnReferenceSegment"),
                    AnySetOf(
                        Sequence(
                            "TYPE",
                            "COLUMN",
                            Ref("SingleIdentifierGrammar"),
                        ),
                        Sequence(
                            "LANGUAGE",
                            OneOf(
                                Ref("NumericLiteralSegment"),
                                Ref("HexadecimalLiteralSegment"),
                                Ref("QuotedLiteralSegment"),
                            ),
                        ),
                        "STATISTICAL_SEMANTICS",
                    ),
                ),
            ),
        ),
        Sequence(
            "KEY",
            "INDEX",
            Ref("ObjectReferenceSegment"),
            _catalog_filegroup_option,
        ),
        _with_option,
    )


class AlterFullTextIndexStatementSegment(BaseSegment):
    """An `ALTER FULLTEXT INDEX` statement.

    https://learn.microsoft.com/en-us/sql/t-sql/statements/alter-fulltext-index-transact-sql
    """

    type = "alter_fulltext_index_statement"

    _column_with_options = Sequence(
        Ref("ColumnReferenceSegment"),
        AnySetOf(
            Sequence(
                "TYPE",
                "COLUMN",
                Ref("SingleIdentifierGrammar"),
            ),
            Sequence(
                "LANGUAGE",
                OneOf(
                    Ref("NumericLiteralSegment"),
                    Ref("HexadecimalLiteralSegment"),
                    Ref("QuotedLiteralSegment"),
                ),
            ),
            "STATISTICAL_SEMANTICS",
        ),
    )

    _with_no_population = Sequence("WITH", "NO", "POPULATION", optional=True)

    match_grammar = Sequence(
        "ALTER",
        "FULLTEXT",
        "INDEX",
        "ON",
        Ref("TableReferenceSegment"),
        OneOf(
            Ref.keyword("ENABLE"),
            Ref.keyword("DISABLE"),
            Sequence(
                "SET",
                "CHANGE_TRACKING",
                Ref("EqualsSegment", optional=True),
                OneOf("MANUAL", "AUTO", "OFF"),
            ),
            Sequence(
                "ADD",
                Bracketed(Delimited(_column_with_options)),
                _with_no_population,
            ),
            Sequence(
                "ALTER",
                "COLUMN",
                Ref("ColumnReferenceSegment"),
                OneOf("ADD", "DROP"),
                "STATISTICAL_SEMANTICS",
                _with_no_population,
            ),
            Sequence(
                "DROP",
                Bracketed(Delimited(Ref("ColumnReferenceSegment"))),
                _with_no_population,
            ),
            Sequence(
                "START",
                OneOf("FULL", "INCREMENTAL", "UPDATE"),
                "POPULATION",
            ),
            Sequence(
                OneOf("STOP", "PAUSE", "RESUME"),
                "POPULATION",
            ),
            Sequence(
                "SET",
                "STOPLIST",
                Ref("EqualsSegment", optional=True),
                OneOf(
                    "OFF",
                    "SYSTEM",
                    Ref("ObjectReferenceSegment"),
                ),
                _with_no_population,
            ),
            Sequence(
                "SET",
                "SEARCH",
                "PROPERTY",
                "LIST",
                Ref("EqualsSegment", optional=True),
                OneOf(
                    "OFF",
                    Ref("ObjectReferenceSegment"),
                ),
                _with_no_population,
            ),
        ),
    )


class DropFullTextIndexStatementSegment(BaseSegment):
    """A `DROP FULLTEXT INDEX` statement.

    https://learn.microsoft.com/en-us/sql/t-sql/statements/drop-fulltext-index-transact-sql
    """

    type = "drop_fulltext_index_statement"
    match_grammar = Sequence(
        "DROP",
        "FULLTEXT",
        "INDEX",
        "ON",
        Ref("TableReferenceSegment"),
    )


class AlterIndexStatementSegment(BaseSegment):
    """An ALTER INDEX statement.

    As per.
    https://learn.microsoft.com/en-us/sql/t-sql/statements/alter-index-transact-sql
    """

    type = "alter_index_statement"

    _low_priority_lock_wait = Sequence(
        "WAIT_AT_LOW_PRIORITY",
        Bracketed(
            Sequence(
                "MAX_DURATION",
                Ref("EqualsSegment"),
                Ref("NumericLiteralSegment"),
                Ref.keyword("MINUTES", optional=True),
            ),
            Ref("CommaSegment"),
            Sequence(
                "ABORT_AFTER_WAIT",
                Ref("EqualsSegment"),
                OneOf(
                    "NONE",
                    "SELF",
                    "BLOCKERS",
                ),
            ),
        ),
    )

    _rebuild_index_option = AnyNumberOf(
        Sequence(
            OneOf(
                "PAD_INDEX",
                "SORT_IN_TEMPDB",
                "IGNORE_DUP_KEY",
                "STATISTICS_NORECOMPUTE",
                "STATISTICS_INCREMENTAL",
                "RESUMABLE",
                "ALLOW_ROW_LOCKS",
                "ALLOW_PAGE_LOCKS",
            ),
            Ref("EqualsSegment"),
            OneOf(
                "ON",
                "OFF",
            ),
        ),
        Sequence(
            OneOf(
                "MAXDOP",
                "FILLFACTOR",
                "MAX_DURATION",
            ),
            Ref("EqualsSegment"),
            Ref("NumericLiteralSegment"),
            Ref.keyword("MINUTES", optional=True),
        ),
        Sequence(
            "ONLINE",
            Ref("EqualsSegment"),
            OneOf(
                Sequence(
                    "ON",
                    Bracketed(
                        _low_priority_lock_wait,
                        optional=True,
                    ),
                ),
                "OFF",
            ),
        ),
        Sequence(
            "DATA_COMPRESSION",
            Ref("EqualsSegment"),
            OneOf(
                "NONE",
                "ROW",
                "PAGE",
                "COLUMNSTORE",
                "COLUMNSTORE_ARCHIVE",
            ),
            Ref("OnPartitionsSegment", optional=True),
        ),
        Sequence(
            "XML_COMPRESSION",
            Ref("EqualsSegment"),
            OneOf(
                "ON",
                "OFF",
            ),
            Ref("OnPartitionsSegment", optional=True),
        ),
    )

    _single_partition_rebuild_index_option = AnyNumberOf(
        Sequence(
            OneOf(
                "XML_COMPRESSION",
                "SORT_IN_TEMPDB",
                "RESUMABLE",
            ),
            Ref("EqualsSegment"),
            OneOf(
                "ON",
                "OFF",
            ),
        ),
        Sequence(
            OneOf(
                "MAXDOP",
                "MAX_DURATION",
            ),
            Ref("EqualsSegment"),
            Ref("NumericLiteralSegment"),
            Ref.keyword("MINUTES", optional=True),
        ),
        Sequence(
            "DATA_COMPRESSION",
            Ref("EqualsSegment"),
            OneOf(
                "NONE",
                "ROW",
                "PAGE",
                "COLUMNSTORE",
                "COLUMNSTORE_ARCHIVE",
            ),
        ),
        Sequence(
            "ONLINE",
            Ref("EqualsSegment"),
            OneOf(
                Sequence(
                    "ON",
                    Bracketed(
                        _low_priority_lock_wait,
                        optional=True,
                    ),
                ),
                "OFF",
            ),
        ),
    )

    match_grammar = Sequence(
        "ALTER",
        "INDEX",
        OneOf(
            Ref("ObjectReferenceSegment"),
            "ALL",
        ),
        "ON",
        Ref("TableReferenceSegment"),
        OneOf(
            Sequence(
                "REBUILD",
                OneOf(
                    Sequence(
                        Sequence(
                            "PARTITION",
                            Ref("EqualsSegment"),
                            "ALL",
                            optional=True,
                        ),
                        Sequence(
                            "WITH",
                            Bracketed(
                                Delimited(
                                    _rebuild_index_option,
                                )
                            ),
                            optional=True,
                        ),
                    ),
                    Sequence(
                        Sequence(
                            "PARTITION",
                            Ref("EqualsSegment"),
                            Ref("NumericLiteralSegment"),
                            optional=True,
                        ),
                        Sequence(
                            "WITH",
                            Bracketed(
                                Delimited(
                                    _single_partition_rebuild_index_option,
                                ),
                            ),
                            optional=True,
                        ),
                    ),
                    optional=True,
                ),
            ),
            "DISABLE",
            Sequence(
                "REORGANIZE",
                Sequence(
                    "PARTITION",
                    Ref("EqualsSegment"),
                    Ref("NumericLiteralSegment"),
                    optional=True,
                ),
                Sequence(
                    "WITH",
                    Bracketed(
                        Sequence(
                            OneOf(
                                "LOB_COMPACTION",
                                "COMPRESS_ALL_ROW_GROUPS",
                            ),
                            Ref("EqualsSegment"),
                            OneOf(
                                "ON",
                                "OFF",
                            ),
                        ),
                    ),
                    optional=True,
                ),
            ),
            Sequence(
                "SET",
                Bracketed(
                    Delimited(
                        AnyNumberOf(
                            Sequence(
                                OneOf(
                                    "ALLOW_ROW_LOCKS",
                                    "ALLOW_PAGE_LOCKS",
                                    "OPTIMIZE_FOR_SEQUENTIAL_KEY",
                                    "IGNORE_DUP_KEY",
                                    "STATISTICS_NORECOMPUTE",
                                ),
                                Ref("EqualsSegment"),
                                OneOf(
                                    "ON",
                                    "OFF",
                                ),
                            ),
                            Sequence(
                                "COMPRESSION_DELAY",
                                Ref("EqualsSegment"),
                                Ref("NumericLiteralSegment"),
                                Ref.keyword("MINUTES", optional=True),
                            ),
                        ),
                    ),
                ),
            ),
            Sequence(
                "RESUME",
                Sequence(
                    "WITH",
                    Bracketed(
                        Delimited(
                            Sequence(
                                OneOf(
                                    "MAX_DURATION",
                                    "MAXDOP",
                                ),
                                Ref("EqualsSegment"),
                                Ref("NumericLiteralSegment"),
                                Ref.keyword("MINUTES", optional=True),
                            ),
                            _low_priority_lock_wait,
                        ),
                    ),
                    optional=True,
                ),
            ),
            "PAUSE",
            "ABORT",
        ),
    )


class OnPartitionOrFilegroupOptionSegment(BaseSegment):
    """ON partition scheme or filegroup option.

    https://docs.microsoft.com/en-us/sql/t-sql/statements/create-index-transact-sql
    https://docs.microsoft.com/en-us/sql/t-sql/statements/create-table-transact-sql
    """

    type = "on_partition_or_filegroup_statement"
    match_grammar = OneOf(
        Ref("PartitionSchemeClause"),
        Ref("FilegroupClause"),
        Ref("LiteralGrammar"),  # for "default" value
    )


class FilestreamOnOptionSegment(BaseSegment):
    """FILESTREAM_ON index option in `CREATE INDEX` and 'CREATE TABLE' statements.

    https://docs.microsoft.com/en-us/sql/t-sql/statements/create-index-transact-sql
    https://docs.microsoft.com/en-us/sql/t-sql/statements/create-table-transact-sql
    """

    type = "filestream_on_option_statement"
    match_grammar = Sequence(
        "FILESTREAM_ON",
        OneOf(
            Ref("FilegroupNameSegment"),
            Ref("PartitionSchemeNameSegment"),
            OneOf(
                "NULL",
                Ref("LiteralGrammar"),  # for "default" value
            ),
        ),
    )


class TextimageOnOptionSegment(BaseSegment):
    """TEXTIMAGE ON option in `CREATE TABLE` statement.

    https://docs.microsoft.com/en-us/sql/t-sql/statements/create-table-transact-sql
    """

    type = "textimage_on_option_statement"
    match_grammar = Sequence(
        "TEXTIMAGE_ON",
        OneOf(
            Ref("FilegroupNameSegment"),
            Ref("LiteralGrammar"),  # for "default" value
        ),
    )


class TableOptionSegment(BaseSegment):
    """TABLE option in `CREATE TABLE` statement.

    https://learn.microsoft.com/en-us/sql/t-sql/statements/create-table-transact-sql
    """

    _ledger_view_option = Delimited(
        Sequence(
            OneOf(
                "TRANSACTION_ID_COLUMN_NAME",
                "SEQUENCE_NUMBER_COLUMN_NAME",
                "OPERATION_TYPE_COLUMN_NAME",
                "OPERATION_TYPE_DESC_COLUMN_NAME",
            ),
            Ref("EqualsSegment"),
            Ref("ColumnReferenceSegment"),
            optional=True,
        ),
    )

    type = "table_option_statement"

    match_grammar = Sequence(
        "WITH",
        Bracketed(
            Delimited(
                AnyNumberOf(
                    Sequence("MEMORY_OPTIMIZED", Ref("EqualsSegment"), "ON"),
                    Sequence(
                        "DURABILITY",
                        Ref("EqualsSegment"),
                        OneOf("SCHEMA_ONLY", "SCHEMA_AND_DATA"),
                    ),
                    Sequence(
                        "SYSTEM_VERSIONING",
                        Ref("EqualsSegment"),
                        "ON",
                        Bracketed(
                            Delimited(
                                AnyNumberOf(
                                    Sequence(
                                        "HISTORY_TABLE",
                                        Ref("EqualsSegment"),
                                        Ref("TableReferenceSegment"),
                                    ),
                                    Sequence(
                                        "HISTORY_RETENTION_PERIOD",
                                        Ref("EqualsSegment"),
                                        OneOf(
                                            "INFINITE",
                                            Sequence(
                                                Ref(
                                                    "NumericLiteralSegment",
                                                    optional=True,
                                                ),
                                                OneOf(
                                                    "DAYS",
                                                    "WEEKS",
                                                    "MONTHS",
                                                    "YEARS",
                                                ),
                                                optional=True,
                                            ),
                                        ),
                                    ),
                                    Sequence(
                                        Ref("CommaSegment"),
                                        "DATA_CONSISTENCY_CHECK",
                                        Ref("EqualsSegment"),
                                        OneOf("ON", "OFF"),
                                    ),
                                ),
                            ),
                            # SQL Server auto-names the history table when this
                            # is left out, so plain `SYSTEM_VERSIONING = ON`
                            # with no options is valid on its own.
                            optional=True,
                        ),
                    ),
                    Sequence(
                        "DATA_COMPRESSION",
                        Ref("EqualsSegment"),
                        OneOf(
                            "NONE",
                            "ROW",
                            "PAGE",
                        ),
                        Ref("OnPartitionsSegment", optional=True),
                    ),
                    Sequence(
                        "XML_COMPRESSION",
                        Ref("EqualsSegment"),
                        OneOf("ON", "OFF"),
                        Ref("OnPartitionsSegment", optional=True),
                    ),
                    Sequence(
                        "FILETABLE_DIRECTORY",
                        Ref("EqualsSegment"),
                        Ref("LiteralGrammar"),
                    ),
                    Sequence(
                        OneOf(
                            "FILETABLE_COLLATE_FILENAME",
                            "FILETABLE_PRIMARY_KEY_CONSTRAINT_NAME",
                            "FILETABLE_STREAMID_UNIQUE_CONSTRAINT_NAME",
                            "FILETABLE_FULLPATH_UNIQUE_CONSTRAINT_NAME",
                        ),
                        Ref("EqualsSegment"),
                        Ref("ObjectReferenceSegment"),
                    ),
                    Sequence(
                        "REMOTE_DATA_ARCHIVE",
                        Ref("EqualsSegment"),
                        OneOf(
                            Sequence(
                                "ON",
                                Bracketed(
                                    Delimited(
                                        Sequence(
                                            "FILTER_PREDICATE",
                                            Ref("EqualsSegment"),
                                            OneOf(
                                                "NULL",
                                                Ref("FunctionNameSegment"),
                                            ),
                                            optional=True,
                                        ),
                                        Sequence(
                                            "MIGRATION_STATE",
                                            Ref("EqualsSegment"),
                                            OneOf("OUTBOUND", "INBOUND", "PAUSED"),
                                        ),
                                    ),
                                    optional=True,
                                ),
                            ),
                            Sequence(
                                "OFF",
                                Bracketed(
                                    "MIGRATION_STATE",
                                    Ref("EqualsSegment"),
                                    "PAUSED",
                                ),
                            ),
                        ),
                    ),
                    Sequence(
                        "DATA_DELETION",
                        Ref("EqualsSegment"),
                        "ON",
                        Bracketed(
                            "FILTER_COLUMN",
                            Ref("EqualsSegment"),
                            Ref("ColumnReferenceSegment"),
                            Ref("CommaSegment"),
                            "RETENTION_PERIOD",
                            Ref("EqualsSegment"),
                            Ref("NumericLiteralSegment", optional=True),
                            Ref("DatetimeUnitSegment"),
                        ),
                    ),
                    Sequence(
                        "LEDGER",
                        Ref("EqualsSegment"),
                        OneOf(
                            Sequence(
                                "ON",
                                Bracketed(
                                    Delimited(
                                        Sequence(
                                            "LEDGER_VIEW",
                                            Ref("EqualsSegment"),
                                            Ref("TableReferenceSegment"),
                                            Bracketed(
                                                _ledger_view_option, optional=True
                                            ),
                                            optional=True,
                                        ),
                                        Sequence(
                                            "APPEND_ONLY",
                                            Ref("EqualsSegment"),
                                            OneOf("ON", "OFF"),
                                            optional=True,
                                        ),
                                    ),
                                    optional=True,
                                ),
                            ),
                            "OFF",
                        ),
                    ),
                )
            )
        ),
    )


class ReferencesConstraintGrammar(BaseSegment):
    """REFERENCES constraint option in `CREATE TABLE` statement.

    https://docs.microsoft.com/en-us/sql/t-sql/statements/create-table-transact-sql
    """

    type = "references_constraint_grammar"
    match_grammar = Sequence(
        # REFERENCES reftable [ ( refcolumn) ]
        "REFERENCES",
        Ref("TableReferenceSegment"),
        # Foreign columns making up FOREIGN KEY constraint
        Ref("BracketedColumnReferenceListGrammar", optional=True),
        AnySetOf(
            Sequence("ON", "DELETE", Ref("ReferentialActionGrammar")),
            Sequence("ON", "UPDATE", Ref("ReferentialActionGrammar")),
            Sequence("NOT", "FOR", "REPLICATION"),
        ),
    )


class CheckConstraintGrammar(BaseSegment):
    """CHECK constraint option in `CREATE TABLE` statement.

    https://docs.microsoft.com/en-us/sql/t-sql/statements/create-table-transact-sql
    """

    type = "check_constraint_grammar"
    match_grammar = Sequence(
        "CHECK",
        Sequence("NOT", "FOR", "REPLICATION", optional=True),
        Bracketed(
            Ref("ExpressionSegment"),
        ),
    )


class ConnectionConstraintGrammar(BaseSegment):
    """CONNECTION constraint option in `CREATE TABLE` statement.

    https://learn.microsoft.com/en-us/sql/t-sql/statements/create-table-sql-graph
    """

    type = "connection_constraint_grammar"
    match_grammar = Sequence(
        "CONNECTION",
        Bracketed(
            Delimited(
                Sequence(
                    Ref("TableReferenceSegment"),
                    "TO",
                    Ref("TableReferenceSegment"),
                    optional=True,
                ),
                allow_trailing=True,
            )
        ),
        AnySetOf(
            Sequence("ON", "DELETE", OneOf(Sequence("NO", "ACTION"), "CASCADE")),
            Sequence("ON", "UPDATE", OneOf(Sequence("NO", "ACTION"), "CASCADE")),
        ),
    )


class RelationalIndexOptionsSegment(BaseSegment):
    """A relational index options in `CREATE INDEX` statement.

    https://docs.microsoft.com/en-us/sql/t-sql/statements/create-index-transact-sql
    """

    type = "relational_index_options"
    match_grammar = Sequence(
        "WITH",
        OptionallyBracketed(
            Delimited(
                AnyNumberOf(
                    Sequence(
                        OneOf(
                            "PAD_INDEX",
                            "FILLFACTOR",
                            "SORT_IN_TEMPDB",
                            "IGNORE_DUP_KEY",
                            "STATISTICS_NORECOMPUTE",
                            "STATISTICS_INCREMENTAL",
                            "DROP_EXISTING",
                            "RESUMABLE",
                            "ALLOW_ROW_LOCKS",
                            "ALLOW_PAGE_LOCKS",
                            "OPTIMIZE_FOR_SEQUENTIAL_KEY",
                            "MAXDOP",
                            "BUCKET_COUNT",
                        ),
                        Ref("EqualsSegment"),
                        OneOf(
                            "ON",
                            "OFF",
                            Ref("LiteralGrammar"),
                        ),
                    ),
                    Ref("MaxDurationSegment"),
                    Sequence(
                        "ONLINE",
                        Ref("EqualsSegment"),
                        OneOf(
                            "OFF",
                            Sequence(
                                "ON",
                                Bracketed(
                                    Sequence(
                                        "WAIT_AT_LOW_PRIORITY",
                                        Bracketed(
                                            Delimited(
                                                Ref("MaxDurationSegment"),
                                                Sequence(
                                                    "ABORT_AFTER_WAIT",
                                                    Ref("EqualsSegment"),
                                                    OneOf(
                                                        "NONE",
                                                        "SELF",
                                                        "BLOCKERS",
                                                    ),
                                                ),
                                            ),
                                        ),
                                    ),
                                    optional=True,
                                ),
                            ),
                        ),
                    ),
                    # for table constrains
                    Sequence(
                        "COMPRESSION_DELAY",
                        Ref("EqualsSegment"),
                        Ref("NumericLiteralSegment"),
                        Sequence(
                            "MINUTES",
                            optional=True,
                        ),
                    ),
                    Sequence(
                        "DATA_COMPRESSION",
                        Ref("EqualsSegment"),
                        OneOf(
                            "NONE",
                            "ROW",
                            "PAGE",
                            "COLUMNSTORE",  # for table constrains
                            "COLUMNSTORE_ARCHIVE",  # for table constrains
                        ),
                        Ref("OnPartitionsSegment", optional=True),
                    ),
                    min_times=1,
                ),
            ),
        ),
    )


class MaxDurationSegment(BaseSegment):
    """A `MAX DURATION` clause.

    https://docs.microsoft.com/en-us/sql/t-sql/statements/create-index-transact-sql
    """

    type = "max_duration"
    match_grammar = Sequence(
        "MAX_DURATION",
        Ref("EqualsSegment"),
        Ref("NumericLiteralSegment"),
        Sequence(
            "MINUTES",
            optional=True,
        ),
    )


class DropIndexStatementSegment(ansi.DropIndexStatementSegment):
    """A `DROP INDEX` statement.

    Overriding ANSI to include required ON clause.
    """

    match_grammar = Sequence(
        "DROP",
        "INDEX",
        Ref("IfExistsGrammar", optional=True),
        Ref("IndexReferenceSegment"),
        "ON",
        Ref("TableReferenceSegment"),
    )


class DropSequenceStatementSegment(ansi.DropSequenceStatementSegment):
    """A `DROP SEQUENCE` statement."""

    match_grammar = Sequence(
        "DROP",
        "SEQUENCE",
        Ref("IfExistsGrammar", optional=True),
        Delimited(Ref("SequenceReferenceSegment")),
    )


class DropStatisticsStatementSegment(BaseSegment):
    """A `DROP STATISTICS` statement."""

    type = "drop_statement"
    # DROP INDEX <Index name> [CONCURRENTLY] [IF EXISTS] {RESTRICT | CASCADE}
    match_grammar = Sequence(
        "DROP",
        OneOf("STATISTICS"),
        Ref("IndexReferenceSegment"),
    )


class CreateStatisticsStatementSegment(BaseSegment):
    """A `CREATE STATISTICS` statement.

    https://learn.microsoft.com/en-us/sql/t-sql/statements/create-statistics-transact-sql
    """

    type = "create_statistics_statement"
    match_grammar = Sequence(
        "CREATE",
        "STATISTICS",
        Ref("IndexReferenceSegment"),
        Indent,
        "ON",
        Ref("TableReferenceSegment"),
        Ref("BracketedIndexColumnListGrammar"),
        Ref("WhereClauseSegment", optional=True),
        Ref("StatisticsOptionsSegment", optional=True),
        Dedent,
    )


class UpdateStatisticsStatementSegment(BaseSegment):
    """An `UPDATE STATISTICS` statement.

    https://docs.microsoft.com/en-us/sql/t-sql/statements/update-statistics-transact-sql
    """

    type = "update_statistics_statement"
    match_grammar = Sequence(
        "UPDATE",
        "STATISTICS",
        Ref("ObjectReferenceSegment"),
        OneOf(
            Ref("SingleIdentifierGrammar"),
            Bracketed(
                Delimited(
                    Ref("SingleIdentifierGrammar"),
                ),
            ),
            optional=True,
        ),
        Ref("StatisticsOptionsSegment", optional=True),
    )


class StatisticsOptionsSegment(BaseSegment):
    """The `WITH` options of `CREATE STATISTICS` and `UPDATE STATISTICS`.

    https://learn.microsoft.com/en-us/sql/t-sql/statements/create-statistics-transact-sql
    https://learn.microsoft.com/en-us/sql/t-sql/statements/update-statistics-transact-sql
    """

    type = "statistics_options"
    _option = OneOf(
        "FULLSCAN",
        Sequence("SAMPLE", Ref("NumericLiteralSegment"), OneOf("PERCENT", "ROWS")),
        Sequence("RESAMPLE", Ref("OnPartitionsSegment", optional=True)),
        "ALL",
        "COLUMNS",
        "INDEX",
        "NORECOMPUTE",
        Sequence(
            OneOf("PERSIST_SAMPLE_PERCENT", "INCREMENTAL", "AUTO_DROP"),
            Ref("EqualsSegment"),
            OneOf("ON", "OFF"),
        ),
        Sequence(
            OneOf("STATS_STREAM", "ROWCOUNT", "PAGECOUNT", "MAXDOP"),
            Ref("EqualsSegment"),
            Ref("LiteralGrammar"),
        ),
    )
    # The docs write the separator as `[ , ]`: the comma is optional.
    match_grammar = Sequence(
        "WITH",
        _option,
        AnyNumberOf(Sequence(Ref("CommaSegment", optional=True), _option)),
    )


class ReconfigureStatementSegment(BaseSegment):
    """Reconfigure statement.

    https://learn.microsoft.com/en-us/sql/t-sql/language-elements/reconfigure-transact-sql
    """

    type = "reconfigure_statement"

    match_grammar = Sequence(
        "RECONFIGURE",
        Sequence(
            "WITH",
            "OVERRIDE",
            optional=True,
        ),
    )


class ObjectReferenceSegment(ansi.ObjectReferenceSegment):
    """A reference to an object.

    Update ObjectReferenceSegment to only allow dot separated SingleIdentifierGrammar
    So Square Bracketed identifiers can be matched.
    And add support for datatype methods
    """

    # match grammar (allow whitespace)
    match_grammar: Matchable = Sequence(
        Ref("SingleIdentifierGrammar"),
        AnyNumberOf(
            OneOf(
                Ref("DatatypeMethodSegment"),
                Sequence(
                    Ref("DotSegment"),
                    Ref("SingleIdentifierGrammar", optional=True),
                ),
            ),
        ),
    )


class TableReferenceSegment(ObjectReferenceSegment):
    """A reference to an table, CTE, subquery or alias.

    Overriding to capture TSQL's override of ObjectReferenceSegment
    """

    type = "table_reference"
    match_grammar: Matchable = OneOf(
        Sequence(
            Ref("SingleIdentifierGrammar"),
            AnyNumberOf(
                OneOf(
                    Ref("DatatypeMethodSegment"),
                    Sequence(
                        Ref("DotSegment"),
                        Ref("SingleIdentifierGrammar", optional=True),
                    ),
                ),
                min_times=0,
                max_times=4,
            ),
        ),
        # This can have a leading number of dots. If the table reference starts with a
        # dot segment, apply a special type of DotSegment to prevent removal of spaces
        Sequence(
            Ref("LeadingDotSegment"),
            AnyNumberOf(
                Sequence(
                    Ref("SingleIdentifierGrammar", optional=True),
                    Ref("DotSegment"),
                ),
                min_times=0,
                max_times=2,
            ),
            Ref("SingleIdentifierGrammar"),
        ),
    )


class SchemaReferenceSegment(ObjectReferenceSegment):
    """A reference to a schema.

    Overriding to capture TSQL's override of ObjectReferenceSegment
    """

    type = "schema_reference"


class DatabaseReferenceSegment(ObjectReferenceSegment):
    """A reference to a database.

    Overriding to capture TSQL's override of ObjectReferenceSegment
    """

    type = "database_reference"


class IndexReferenceSegment(ObjectReferenceSegment):
    """A reference to an index.

    Overriding to capture TSQL's override of ObjectReferenceSegment
    """

    type = "index_reference"


class ExtensionReferenceSegment(ObjectReferenceSegment):
    """A reference to an extension.

    Overriding to capture TSQL's override of ObjectReferenceSegment
    """

    type = "extension_reference"


class ColumnReferenceSegment(ObjectReferenceSegment):
    """A reference to column, field or alias.

    Overriding to capture TSQL's override of ObjectReferenceSegment
    """

    type = "column_reference"


class SequenceReferenceSegment(ObjectReferenceSegment):
    """A reference to a sequence.

    Overriding to capture TSQL's override of ObjectReferenceSegment
    """

    type = "sequence_reference"


class PivotColumnReferenceSegment(ObjectReferenceSegment):
    """A reference to a PIVOT column.

    Used to differentiate it from a regular column reference.
    """

    type = "pivot_column_reference"


class PivotUnpivotStatementSegment(BaseSegment):
    """Declaration of a variable.

    https://docs.microsoft.com/en-us/sql/t-sql/queries/from-using-pivot-and-unpivot
    """

    type = "from_pivot_expression"
    match_grammar = Sequence(
        OneOf(
            Sequence(
                "PIVOT",
                OptionallyBracketed(
                    Sequence(
                        OptionallyBracketed(Ref("FunctionSegment")),
                        "FOR",
                        Ref("ColumnReferenceSegment"),
                        "IN",
                        Bracketed(Delimited(Ref("PivotColumnReferenceSegment"))),
                    )
                ),
            ),
            Sequence(
                "UNPIVOT",
                OptionallyBracketed(
                    Sequence(
                        OptionallyBracketed(Ref("ColumnReferenceSegment")),
                        "FOR",
                        Ref("ColumnReferenceSegment"),
                        "IN",
                        Bracketed(Delimited(Ref("PivotColumnReferenceSegment"))),
                    )
                ),
            ),
        ),
        Sequence("AS", optional=True),
        Ref("TableReferenceSegment"),
    )


class DeclareStatementSegment(BaseSegment):
    """Declaration of a variable.

    https://docs.microsoft.com/en-us/sql/t-sql/language-elements/declare-local-variable-transact-sql
    """

    type = "declare_segment"
    match_grammar = Sequence(
        "DECLARE",
        Indent,
        Delimited(
            Sequence(
                Ref("ParameterNameSegment"),
                Sequence("AS", optional=True),
                OneOf(
                    Sequence(
                        Ref("DatatypeSegment"),
                        Sequence(
                            Ref("EqualsSegment"),
                            Ref("ExpressionSegment"),
                            optional=True,
                        ),
                    ),
                    "CURSOR",
                    Sequence(
                        "TABLE",
                        Bracketed(
                            Delimited(
                                Ref("TableConstraintSegment"),
                                Ref("ComputedColumnDefinitionSegment"),
                                Ref("ColumnDefinitionSegment"),
                                Ref("TableIndexSegment"),
                                allow_trailing=True,
                            )
                        ),
                    ),
                ),
            ),
        ),
        Dedent,
    )


class DeclareCursorStatementSegment(BaseSegment):
    """Declaration of a cursor.

    https://docs.microsoft.com/en-us/sql/t-sql/language-elements/declare-cursor-transact-sql
    """

    type = "declare_segment"
    match_grammar = Sequence(
        "DECLARE",
        Ref("CursorNameGrammar"),
        OneOf(
            Ref("CursorDefinitionSegment"),
            Sequence(
                AnySetOf(
                    Ref.keyword("INSENSITIVE", optional=True),
                    Ref.keyword("SCROLL", optional=True),
                ),
                "CURSOR",
                "FOR",
                Ref("CursorSelectableGrammar"),
                Sequence(
                    "FOR",
                    OneOf(
                        "READ_ONLY",
                        Sequence(
                            "UPDATE",
                            Sequence(
                                "OF",
                                Delimited(Ref("ColumnReferenceSegment")),
                                optional=True,
                            ),
                        ),
                    ),
                    optional=True,
                ),
            ),
        ),
    )


class BracketedArguments(ansi.BracketedArguments):
    """A series of bracketed arguments.

    e.g. the bracketed part of numeric(1, 3)
    """

    match_grammar = Bracketed(
        Delimited(
            # TSQL allows optional MAX in some data types
            "MAX",
            # The base type in vector(3, float16) is a name, not a column
            MultiStringParser(
                ["FLOAT16", "FLOAT32"],
                CodeSegment,
                type="data_type_identifier",
            ),
            Ref("ExpressionSegment"),
            # The brackets might be empty for some cases...
            optional=True,
        ),
    )


class PrimitiveTypeSegment(BaseSegment):
    """A built-in T-SQL data type.

    T-SQL reads a data type as a name and looks it up afterwards, so a
    built-in type is matched as a name, quoted or not, and wrapped here to
    tell it apart from a user-defined one. The words
    that do decide structure (DOUBLE PRECISION, NATIONAL, VARYING) stay
    keywords, as they are in Microsoft's grammar.

    Microsoft calls these system data types. The node is primitive_type
    because that's sqlfluff's name for a dialect's own types in other
    dialects too, and rules such as CP01 and CP05 look for it. Here it
    means built in, not simple: TABLE and CURSOR are built in as well.
    https://learn.microsoft.com/en-us/sql/t-sql/data-types/data-types-transact-sql
    """

    type = "primitive_type"
    match_grammar = OneOf(
        Sequence("DOUBLE", "PRECISION"),
        # xml(DOCUMENT schema_collection) and xml(CONTENT schema_collection)
        Sequence(
            Ref("BuiltinTypeSchemaGrammar", optional=True),
            Ref("BuiltinXmlTypeNameGrammar"),
            Bracketed(
                OneOf("DOCUMENT", "CONTENT", optional=True),
                Ref("ObjectReferenceSegment"),
            ),
        ),
        # NATIONAL and VARYING are accepted around any built-in name, so this
        # is looser than the server: `national int` parses here. Microsoft's
        # grammar has the same shape (sqlDataTypeWithNational and
        # sqlDataTypeWithoutNational in TSql170.g). Which pairs are valid
        # (national char, char varying, binary varying...) is a check on the
        # name afterwards, ProcessNationalAndVarying in
        # TSql80ParserBaseInternal.cs, not grammar structure. Listing those
        # pairs here would mean a second list of type names to keep in step
        # with BUILTIN_DATA_TYPES.
        Sequence(
            Ref.keyword("NATIONAL", optional=True),
            Ref("BuiltinTypeSchemaGrammar", optional=True),
            Ref("BuiltinDataTypeNameGrammar"),
            Ref.keyword("VARYING", optional=True),
            Ref("BracketedArguments", optional=True),
        ),
        # Reserved words, so never names.
        "CURSOR",
        "TABLE",
    )


class DatatypeSegment(BaseSegment):
    """A data type segment.

    Updated for Transact-SQL to comprehensively support all T-SQL data types.
    Based on:
    https://learn.microsoft.com/en-us/sql/t-sql/data-types/data-types-transact-sql

    Every data type is either built in, wrapped in a primitive_type, or
    user-defined. A user-defined type has no marker of its own: it's a
    data_type with no primitive_type in it. That's because no other dialect
    marks user-defined types, so T-SQL doesn't either, and they get the
    same tree here as everywhere else. If a marker is ever wanted, it
    belongs in every dialect, not only this one.
    """

    type = "data_type"
    match_grammar = Sequence(
        OneOf(
            # Takes its own optional sys qualifier.
            Ref("PrimitiveTypeSegment"),
            Sequence(
                # User-defined data types & type identifiers (e.g., [sys].[sysname])
                Sequence(
                    Ref("SingleIdentifierGrammar"),
                    Ref("DotSegment"),
                    allow_gaps=False,
                    optional=True,
                ),
                Ref("DatatypeIdentifierSegment"),
                Ref("BracketedArguments", optional=True),
            ),
        ),
        # Character set grammar for character types
        Ref("CharCharacterSetGrammar", optional=True),
    )


class CreateSequenceOptionsSegment(BaseSegment):
    """Options for Create Sequence statement.

    https://docs.microsoft.com/en-us/sql/t-sql/statements/create-sequence-transact-sql
    """

    type = "create_sequence_options_segment"

    match_grammar = OneOf(
        Sequence(
            "AS",
            Ref("DatatypeSegment"),
        ),
        Sequence(
            "START",
            "WITH",
            Ref("SignedSegmentGrammar", optional=True),
            Ref("NumericLiteralSegment"),
        ),
        Sequence(
            "INCREMENT",
            "BY",
            Ref("SignedSegmentGrammar", optional=True),
            Ref("NumericLiteralSegment"),
        ),
        Sequence(
            "MINVALUE",
            Ref("SignedSegmentGrammar", optional=True),
            Ref("NumericLiteralSegment"),
        ),
        Sequence("NO", "MINVALUE"),
        Sequence(
            "MAXVALUE",
            Ref("SignedSegmentGrammar", optional=True),
            Ref("NumericLiteralSegment"),
        ),
        Sequence("NO", "MAXVALUE"),
        Sequence(
            Sequence("NO", optional=True),
            "CYCLE",
        ),
        Sequence(
            "CACHE",
            Ref("NumericLiteralSegment", optional=True),
        ),
        Sequence(
            "NO",
            "CACHE",
        ),
    )


class AlterSequenceOptionsSegment(ansi.AlterSequenceOptionsSegment):
    """Options for Alter Sequence statement.

    https://learn.microsoft.com/en-us/sql/t-sql/statements/alter-sequence-transact-sql
    """

    match_grammar = OneOf(
        Sequence(
            "RESTART",
            Sequence(
                "WITH",
                Ref("SignedSegmentGrammar", optional=True),
                Ref("NumericLiteralSegment"),
                optional=True,
            ),
        ),
        Sequence(
            "INCREMENT",
            "BY",
            Ref("SignedSegmentGrammar", optional=True),
            Ref("NumericLiteralSegment"),
        ),
        Sequence(
            "MINVALUE",
            Ref("SignedSegmentGrammar", optional=True),
            Ref("NumericLiteralSegment"),
        ),
        Sequence("NO", "MINVALUE"),
        Sequence(
            "MAXVALUE",
            Ref("SignedSegmentGrammar", optional=True),
            Ref("NumericLiteralSegment"),
        ),
        Sequence("NO", "MAXVALUE"),
        Sequence(
            Sequence("NO", optional=True),
            "CYCLE",
        ),
        Sequence(
            "CACHE",
            Ref("NumericLiteralSegment", optional=True),
        ),
        Sequence(
            "NO",
            "CACHE",
        ),
    )


class NextValueSequenceSegment(BaseSegment):
    """Segment to get next value from a sequence.

    https://learn.microsoft.com/en-us/sql/t-sql/functions/next-value-for-transact-sql
    """

    type = "sequence_next_value"
    match_grammar = Sequence(
        "NEXT",
        "VALUE",
        "FOR",
        Ref("ObjectReferenceSegment"),
        Sequence(
            "OVER",
            Bracketed(Ref("OrderByClauseSegment")),
            optional=True,
        ),
    )


class IfExpressionStatement(BaseSegment):
    """IF-ELSE statement.

    https://docs.microsoft.com/en-us/sql/t-sql/language-elements/if-else-transact-sql
    """

    type = "if_then_statement"

    match_grammar = Sequence(
        Ref("IfClauseSegment"),
        Indent,
        Ref("StatementAndDelimiterGrammar"),
        Dedent,
        AnyNumberOf(
            # ELSE IF included explicitly to allow for correct indentation
            Sequence(
                "ELSE",
                Ref("IfClauseSegment"),
                Indent,
                Ref("StatementAndDelimiterGrammar"),
                Dedent,
            ),
        ),
        Sequence(
            "ELSE",
            Indent,
            Ref("StatementAndDelimiterGrammar"),
            Dedent,
            optional=True,
        ),
    )


class IfClauseSegment(BaseSegment):
    """IF clause."""

    type = "if_clause"

    match_grammar = Sequence(
        "IF",
        Indent,
        Ref("ExpressionSegment"),
        Dedent,
    )


class WhileExpressionStatement(BaseSegment):
    """WHILE statement.

    https://docs.microsoft.com/en-us/sql/t-sql/language-elements/while-transact-sql
    """

    type = "while_statement"

    match_grammar = Sequence(
        "WHILE",
        Ref("ExpressionSegment"),
        Indent,
        Ref("StatementAndDelimiterGrammar"),
        Dedent,
    )


class BreakStatement(BaseSegment):
    """BREAK statement.

    https://docs.microsoft.com/en-us/sql/t-sql/language-elements/break-transact-sql
    """

    type = "break_statement"

    match_grammar = Sequence(
        "BREAK",
    )


class ContinueStatement(BaseSegment):
    """CONTINUE statement.

    https://docs.microsoft.com/en-us/sql/t-sql/language-elements/continue-transact-sql
    """

    type = "continue_statement"

    match_grammar = Sequence(
        "CONTINUE",
    )


class EndConversationStatementSegment(BaseSegment):
    """End a Service Broker conversation.

    https://learn.microsoft.com/en-us/sql/t-sql/statements/end-conversation-transact-sql
    """

    type = "end_conversation_statement"

    match_grammar = Sequence(
        "END",
        "CONVERSATION",
        OneOf(Ref("ParameterNameSegment"), Ref("QuotedLiteralSegmentOptWithN")),
        Sequence(
            "WITH",
            OneOf(
                "CLEANUP",
                Sequence(
                    "ERROR",
                    Ref("EqualsSegment"),
                    Ref("ExpressionSegment"),
                    "DESCRIPTION",
                    Ref("EqualsSegment"),
                    Ref("ExpressionSegment"),
                ),
            ),
            optional=True,
        ),
    )


class WaitForStatementSegment(BaseSegment):
    """WAITFOR statement.

    https://docs.microsoft.com/en-us/sql/t-sql/language-elements/waitfor-transact-sql
    Partially implemented, lacking Receive and Get Conversation Group statements for
    now.
    """

    type = "waitfor_statement"

    match_grammar = Sequence(
        "WAITFOR",
        OneOf(
            Sequence("DELAY", Ref("ExpressionSegment")),
            Sequence("TIME", Ref("ExpressionSegment")),
        ),
        Sequence("TIMEOUT", Ref("NumericLiteralSegment"), optional=True),
    )


class ColumnConstraintSegment(BaseSegment):
    """A column option; each CREATE TABLE column can have 0 or more."""

    type = "column_constraint_segment"
    # Column constraint from
    # https://docs.microsoft.com/en-us/sql/t-sql/statements/create-table-transact-sql
    match_grammar = OneOf(
        Sequence(
            Sequence(
                "CONSTRAINT",
                Ref("ObjectReferenceSegment"),  # Constraint name
                optional=True,
            ),
            OneOf(
                "FILESTREAM",
                Sequence(
                    "COLLATE", Ref("CollationReferenceSegment")
                ),  # [COLLATE collation_name]
                "SPARSE",
                Sequence(
                    "MASKED",
                    "WITH",
                    Bracketed("FUNCTION", Ref("EqualsSegment"), Ref("LiteralGrammar")),
                ),
                Sequence(
                    Sequence(
                        "CONSTRAINT",
                        Ref("ObjectReferenceSegment"),  # Constraint name
                        optional=True,
                    ),
                    # DEFAULT <value>
                    "DEFAULT",
                    OptionallyBracketed(
                        OneOf(
                            OptionallyBracketed(Ref("LiteralGrammar")),  # ((-1))
                            Ref("BareFunctionSegment"),
                            Ref("FunctionSegment"),
                            Ref("NextValueSequenceSegment"),
                            Ref("HexadecimalLiteralSegment"),
                        ),
                    ),
                ),
                Ref("IdentityGrammar"),
                Sequence("NOT", "FOR", "REPLICATION"),
                Sequence(
                    Sequence("GENERATED", "ALWAYS", "AS"),
                    OneOf("ROW", "TRANSACTION_ID", "SEQUENCE_NUMBER"),
                    OneOf("START", "END"),
                    Ref.keyword("HIDDEN", optional=True),
                ),
                Sequence(Ref.keyword("NOT", optional=True), "NULL"),  # NOT NULL or NULL
                "ROWGUIDCOL",
                Ref("EncryptedWithGrammar"),
                # Primary Key without a column list
                Ref("PrimaryKeyGrammar"),
                Ref("RelationalIndexOptionsSegment"),
                Ref("OnPartitionOrFilegroupOptionSegment"),
                # Foreign Key without a column list
                Ref("ForeignKeyGrammar"),
                Ref("ReferencesConstraintGrammar"),
                Ref("CheckConstraintGrammar"),
                Ref("FilestreamOnOptionSegment", optional=True),
                # column_index
                Sequence(
                    "INDEX",
                    Ref("ObjectReferenceSegment"),  # index name
                    OneOf("CLUSTERED", "NONCLUSTERED", optional=True),
                    Ref.keyword("HASH", optional=True),
                    # other optional blocks (RelationalIndexOptionsSegment,
                    # OnIndexOptionSegment,FilestreamOnOptionSegment) are mentioned
                    # above
                ),
                # other optional blocks (RelationalIndexOptionsSegment,
                # OnIndexOptionSegment, ReferencesConstraintGrammar,
                # CheckConstraintGrammar) are mentioned above
            ),
        ),
        # This is used where a PK or FK may have a column list plus additional
        # options set.
        Ref("TableConstraintSegment"),
    )


class FunctionParameterListGrammar(BaseSegment):
    """The parameters for a function ie.

    `(@city_name NVARCHAR(30), @postal_code NVARCHAR(15))`.

    Overriding ANSI (1) to optionally bracket and (2) remove Delimited
    """

    type = "function_parameter_list"
    # Function parameter list
    match_grammar = Bracketed(
        Delimited(
            Sequence(
                Ref("FunctionParameterGrammar"),
                Sequence("READONLY", optional=True),
            ),
            optional=True,
        ),
    )


class CreateFunctionStatementSegment(BaseSegment):
    """A `CREATE FUNCTION` statement.

    This version in the TSQL dialect should be a "common subset" of the
    structure of the code for those dialects.

    Updated to include AS after declaration of RETURNS. Might be integrated in ANSI
    though.

    https://www.postgresql.org/docs/9.1/sql-createfunction.html
    https://docs.snowflake.com/en/sql-reference/sql/create-function.html
    https://cloud.google.com/bigquery/docs/reference/standard-sql/user-defined-functions
    https://docs.microsoft.com/en-us/sql/t-sql/statements/create-function-transact-sql
    https://learn.microsoft.com/en-us/sql/t-sql/statements/alter-function-transact-sql
    """

    type = "create_function_statement"

    match_grammar = Sequence(
        OneOf("CREATE", "ALTER", Sequence("CREATE", "OR", "ALTER")),
        "FUNCTION",
        Ref("ObjectReferenceSegment"),
        Ref("FunctionParameterListGrammar"),
        Sequence(  # Optional function return type
            "RETURNS",
            OneOf(
                Ref("DatatypeSegment"),
                "TABLE",
                Sequence(
                    Ref("ParameterNameSegment"),
                    "TABLE",
                    Bracketed(
                        Delimited(
                            OneOf(
                                Ref("TableConstraintSegment"),
                                Ref("ColumnDefinitionSegment"),
                            ),
                        ),
                    ),
                ),
            ),
            optional=True,
        ),
        Ref("FunctionOptionSegment", optional=True),
        Ref.keyword("AS", optional=True),
        Ref("ProcedureDefinitionGrammar"),
    )


class FunctionOptionSegment(BaseSegment):
    """A function option segment."""

    type = "function_option_segment"
    match_grammar = Sequence(
        "WITH",
        Delimited(
            OneOf(
                "NATIVE_COMPILATION",
                "ENCRYPTION",
                "SCHEMABINDING",
                Sequence(
                    OneOf(
                        Sequence(
                            "RETURNS",
                            "NULL",
                        ),
                        "CALLED",
                    ),
                    "ON",
                    "NULL",
                    "INPUT",
                ),
                Ref("ExecuteAsClauseSegment"),
                Sequence(
                    "INLINE",
                    Ref("EqualsSegment"),
                    OneOf(
                        "ON",
                        "OFF",
                    ),
                ),
            ),
        ),
    )


class DropFunctionStatementSegment(BaseSegment):
    """A `DROP FUNCTION` statement.

    https://docs.microsoft.com/en-us/sql/t-sql/statements/drop-function-transact-sql
    """

    type = "drop_function_statement"

    match_grammar = Sequence(
        "DROP",
        "FUNCTION",
        Ref("IfExistsGrammar", optional=True),
        Delimited(Ref("FunctionNameSegment")),
    )


class ReturnStatementSegment(BaseSegment):
    """A RETURN statement."""

    type = "return_segment"
    match_grammar = Sequence(
        "RETURN",
        Ref("ExpressionSegment", optional=True),
    )


class ExecuteAsClauseSegment(BaseSegment):
    """An EXECUTE AS clause.

    https://docs.microsoft.com/en-us/sql/t-sql/statements/execute-as-clause-transact-sql
    """

    type = "execute_as_clause"
    match_grammar = Sequence(
        OneOf("EXEC", "EXECUTE"),
        "AS",
        OneOf(
            "CALLER",
            "SELF",
            "OWNER",
            Ref("QuotedLiteralSegment"),
        ),
    )


class SetLocalVariableStatementSegment(BaseSegment):
    """A Set Local Variable statement.

    https://docs.microsoft.com/en-us/sql/t-sql/language-elements/set-local-variable-transact-sql
    """

    type = "set_local_variable_segment"
    match_grammar = Sequence(
        "SET",
        Indent,
        Delimited(
            OneOf(
                Sequence(
                    Ref("ParameterNameSegment"),
                    Ref("AssignmentOperatorSegment"),
                    OneOf(
                        Ref("ExpressionSegment"),
                        Ref("SelectableGrammar"),
                    ),
                ),
                Sequence(
                    Ref("ParameterNameSegment"),
                    Ref("EqualsSegment"),
                    OneOf(
                        Ref("ParameterNameSegment"),
                        Ref("NakedIdentifierSegment"),
                        Ref("CursorDefinitionSegment"),
                    ),
                ),
            ),
        ),
        Dedent,
    )


class SetStatementSegment(BaseSegment):
    """A Set statement.

    Setting an already declared variable or global variable.
    https://docs.microsoft.com/en-us/sql/t-sql/statements/set-statements-transact-sql

    """

    type = "set_segment"
    match_grammar = Sequence(
        "SET",
        Indent,
        Delimited(
            OneOf(
                Sequence(
                    "TRANSACTION",
                    "ISOLATION",
                    "LEVEL",
                    OneOf(
                        "SNAPSHOT",
                        "SERIALIZABLE",
                        Sequence(
                            "REPEATABLE",
                            "READ",
                        ),
                        Sequence(
                            "READ",
                            OneOf(
                                "COMMITTED",
                                "UNCOMMITTED",
                            ),
                        ),
                    ),
                ),
                Sequence(
                    "DATEFORMAT",
                    Ref("EqualsSegment", optional=True),
                    OneOf(
                        Ref("DateFormatSegment"),
                        Ref("QuotedLiteralSegmentOptWithN"),
                        Ref("ParameterNameSegment"),
                    ),
                ),
                Sequence("FIPS_FLAGGER", Ref("QuotedLiteralSegment")),
                Sequence(
                    Delimited(
                        "DATEFIRST",
                        "DEADLOCK_PRIORITY",
                        "LOCK_TIMEOUT",
                        "CONCAT_NULL_YIELDS_NULL",
                        "CURSOR_CLOSE_ON_COMMIT",
                        "FIPS_FLAGGER",
                        Sequence("IDENTITY_INSERT", Ref("TableReferenceSegment")),
                        "LANGUAGE",
                        "OFFSETS",
                        "QUOTED_IDENTIFIER",
                        "ARITHABORT",
                        "ARITHIGNORE",
                        "FMTONLY",
                        "NOCOUNT",
                        "NOEXEC",
                        "NUMERIC_ROUNDABORT",
                        "PARSEONLY",
                        "QUERY_GOVERNOR_COST_LIMIT",
                        "RESULT_SET_CACHING",  # Azure Synapse Analytics specific
                        "ROWCOUNT",
                        "TEXTSIZE",
                        "ANSI_DEFAULTS",
                        "ANSI_NULL_DFLT_OFF",
                        "ANSI_NULL_DFLT_ON",
                        "ANSI_NULLS",
                        "ANSI_PADDING",
                        "ANSI_WARNINGS",
                        "FORCEPLAN",
                        "SHOWPLAN_ALL",
                        "SHOWPLAN_TEXT",
                        "SHOWPLAN_XML",
                        Sequence(
                            "STATISTICS",
                            Delimited(
                                "IO",
                                "PROFILE",
                                "TIME",
                                "XML",
                            ),
                        ),
                        "IMPLICIT_TRANSACTIONS",
                        "REMOTE_PROC_TRANSACTIONS",
                        "XACT_ABORT",
                    ),
                    OneOf(
                        "ON",
                        "OFF",
                        Sequence(
                            Ref("EqualsSegment"),
                            Ref("ExpressionSegment"),
                        ),
                        # The below for https://learn.microsoft.com/en-us/sql/t-sql/statements/set-deadlock-priority-transact-sql
                        "LOW",
                        "NORMAL",
                        "HIGH",
                        Ref("ParameterNameSegment"),
                        Ref("NumericLiteralSegment"),
                        Ref("QualifiedNumericLiteralSegment"),
                    ),
                ),
            ),
        ),
        Dedent,
    )


class AssignmentOperatorSegment(BaseSegment):
    """One of the assignment operators.

    Includes simpler equals but also +=, -=, etc.
    """

    type = "assignment_operator"
    match_grammar = OneOf(
        Ref("RawEqualsSegment"),
        Sequence(
            OneOf(
                Ref("PlusSegment"),
                Ref("MinusSegment"),
                Ref("DivideSegment"),
                Ref("MultiplySegment"),
                Ref("ModuloSegment"),
                Ref("BitwiseAndSegment"),
                Ref("BitwiseOrSegment"),
                Ref("BitwiseXorSegment"),
            ),
            Ref("RawEqualsSegment"),
            allow_gaps=False,
        ),
    )


class ProcedureParameterListGrammar(BaseSegment):
    """The parameters for a procedure ie.

    `@city_name NVARCHAR(30), @postal_code NVARCHAR(15)`.
    """

    type = "procedure_parameter_list"
    # Function parameter list
    match_grammar = OptionallyBracketed(
        Delimited(
            Sequence(
                Ref("ProcedureParameterGrammar"),
                OneOf("OUT", "OUTPUT", optional=True),
                Sequence("READONLY", optional=True),
            ),
            optional=True,
        ),
    )


class CreateProcedureStatementSegment(BaseSegment):
    """A `CREATE OR ALTER PROCEDURE` statement.

    https://docs.microsoft.com/en-us/sql/t-sql/statements/create-procedure-transact-sql
    https://learn.microsoft.com/en-us/sql/t-sql/statements/alter-procedure-transact-sql
    """

    type = "create_procedure_statement"

    _procedure_option = Sequence(
        "WITH",
        Delimited(
            AnySetOf(
                "ENCRYPTION",
                "RECOMPILE",
                "NATIVE_COMPILATION",  # natively compiled stored procedure
                "SCHEMABINDING",  # natively compiled stored procedure
                Ref("ExecuteAsClauseSegment", optional=True),
            ),
        ),
        optional=True,
    )

    match_grammar = Sequence(
        OneOf("CREATE", "ALTER", Sequence("CREATE", "OR", "ALTER")),
        OneOf("PROC", "PROCEDURE"),
        Ref("ObjectReferenceSegment"),
        # Not for natively compiled stored procedures
        Sequence(
            Ref("SemicolonSegment"),
            Ref("NumericLiteralSegment"),
            optional=True,
        ),
        Indent,
        Ref("ProcedureParameterListGrammar", optional=True),
        _procedure_option,
        Sequence("FOR", "REPLICATION", optional=True),
        Dedent,
        "AS",
        Ref("ProcedureDefinitionGrammar"),
    )


class DropProcedureStatementSegment(BaseSegment):
    """A `DROP PROCEDURE` statement.

    https://docs.microsoft.com/en-us/sql/t-sql/statements/drop-procedure-transact-sql
    """

    type = "drop_procedure_statement"

    match_grammar = Sequence(
        "DROP",
        OneOf("PROCEDURE", "PROC"),
        Ref("IfExistsGrammar", optional=True),
        Delimited(Ref("ObjectReferenceSegment")),
    )


class ProcedureDefinitionGrammar(BaseSegment):
    """This is the body of a `CREATE OR ALTER PROCEDURE AS` statement.

    This also handles the body of a `CREATE FUNCTION AS` statement.
    """

    type = "procedure_statement"
    name = "procedure_statement"

    match_grammar = OneOf(
        Ref("OneOrMoreStatementsGrammar"),
        Ref("AtomicBeginEndSegment"),
        Sequence(
            "EXTERNAL",
            "NAME",
            Ref("ObjectReferenceSegment"),
        ),
    )


class CreateViewStatementSegment(BaseSegment):
    """A `CREATE VIEW` statement.

    Adjusted to allow CREATE OR ALTER instead of CREATE OR REPLACE.
    https://docs.microsoft.com/en-us/sql/t-sql/statements/create-view-transact-sql#examples
    https://learn.microsoft.com/en-us/sql/t-sql/statements/alter-view-transact-sql#examples
    """

    type = "create_view_statement"
    match_grammar = Sequence(
        OneOf("CREATE", "ALTER", Sequence("CREATE", "OR", "ALTER")),
        "VIEW",
        Ref("ObjectReferenceSegment"),
        Bracketed(
            Delimited(
                Ref("IndexColumnDefinitionSegment"),
            ),
            optional=True,
        ),
        Sequence(
            "WITH",
            Delimited("ENCRYPTION", "SCHEMABINDING", "VIEW_METADATA"),
            optional=True,
        ),
        "AS",
        OptionallyBracketed(Ref("SelectableGrammar")),
        Sequence("WITH", "CHECK", "OPTION", optional=True),
    )


class MLTableExpressionSegment(BaseSegment):
    """A T-SQL PREDICT table expression for machine learning predictions.

    https://learn.microsoft.com/en-us/sql/t-sql/queries/predict-transact-sql
    """

    type = "ml_table_expression"
    match_grammar: Matchable = Sequence(
        "PREDICT",
        Ref("PredictFunctionContentsSegment"),
        # WITH ( result_set_definition )
        "WITH",
        Bracketed(
            Delimited(
                # Each column in the result set
                Sequence(
                    Ref("SingleIdentifierGrammar"),  # column_name
                    Ref("DatatypeSegment"),  # data_type
                    Ref("CollateGrammar", optional=True),
                    Sequence(
                        Ref.keyword("NOT", optional=True),
                        "NULL",
                        optional=True,
                    ),
                ),
            ),
        ),
    )


class PredictFunctionContentsSegment(BaseSegment):
    """`PREDICT()` function contents.

    Typed as function contents so that layout rules treat these brackets like
    the brackets of any other function, i.e. `PREDICT(` rather than
    `PREDICT (`.
    """

    type = "function_contents"

    match_grammar = Bracketed(
        # MODEL = @model or MODEL = model_literal
        Sequence(
            "MODEL",
            Ref("EqualsSegment"),
            OneOf(
                Ref("ParameterNameSegment"),
                Ref("ObjectReferenceSegment"),
            ),
        ),
        Ref("CommaSegment"),
        # DATA = object AS table_alias
        Sequence(
            "DATA",
            Ref("EqualsSegment"),
            OneOf(
                Ref("TableReferenceSegment"),
                Ref("ObjectReferenceSegment"),
            ),
            "AS",
            Ref("SingleIdentifierGrammar"),
        ),
    )


class ConvertFunctionNameSegment(BaseSegment):
    """CONVERT function name segment.

    Need to be able to specify this as type function_name
    so that linting rules identify it properly
    """

    type = "function_name"
    match_grammar = OneOf("CONVERT", "TRY_CONVERT")


class CastFunctionNameSegment(BaseSegment):
    """CAST function name segment.

    Need to be able to specify this as type function_name
    so that linting rules identify it properly
    """

    type = "function_name"
    match_grammar = Sequence("CAST")


class ReplicateFunctionNameSegment(BaseSegment):
    """REPLICATE function name segment.

    https://learn.microsoft.com/en-us/sql/t-sql/functions/replicate-transact-sql

    Need to be able to specify this as type function_name
    so that linting rules identify it properly
    """

    type = "function_name"
    match_grammar = Sequence("REPLICATE")


class JsonFunctionNameSegment(BaseSegment):
    """JSON functions name segment for JSON_OBJECT and JSON_ARRAY.

    https://learn.microsoft.com/en-us/sql/t-sql/functions/json-functions-transact-sql

    Need to be able to specify this as type function_name
    so that linting rules identify it properly
    """

    type = "function_name"
    match_grammar = OneOf(
        "JSON_ARRAY",
        "JSON_OBJECT",
    )


class JsonScalarFunctionNameSegment(BaseSegment):
    """JSON scalar function name segment.

    https://learn.microsoft.com/en-us/sql/t-sql/functions/json-functions-transact-sql

    Need to be able to specify this as type function_name
    so that linting rules identify it properly.
    """

    type = "function_name"
    match_grammar = OneOf(
        "ISJSON",
        "JSON_VALUE",
        "JSON_QUERY",
        "JSON_MODIFY",
        "JSON_PATH_EXISTS",
    )


class JsonAggFunctionNameSegment(BaseSegment):
    """JSON aggregate function name segment.

    https://learn.microsoft.com/en-us/sql/t-sql/functions/json-functions-transact-sql

    For aggregation functions that use the WITHIN GROUP clause.
    Need to be able to specify this as type function_name
    so that linting rules identify it properly
    """

    type = "function_name"
    match_grammar = OneOf("JSON_ARRAYAGG", "JSON_OBJECTAGG")


class AiGenerateEmbeddingsFunctionNameSegment(BaseSegment):
    """AI_GENERATE_EMBEDDINGS function name segment.

    https://learn.microsoft.com/en-us/sql/t-sql/functions/ai-generate-embeddings-transact-sql

    Need to be able to specify this as type function_name
    so that linting rules identify it properly
    """

    type = "function_name"
    match_grammar = Sequence("AI_GENERATE_EMBEDDINGS")


class RankFunctionNameSegment(BaseSegment):
    """Rank function name segment.

    Need to be able to specify this as type function_name
    so that linting rules identify it properly
    """

    type = "function_name"
    match_grammar = OneOf("DENSE_RANK", "NTILE", "RANK", "ROW_NUMBER")


class ReservedKeywordFunctionNameSegment(BaseSegment):
    """Reserved keywords that are also functions.

    Need to be able to specify this as type function_name
    so that linting rules identify it properly
    """

    type = "function_name"
    match_grammar = OneOf(
        "COALESCE",
        "LEFT",
        "NULLIF",
        "RIGHT",
    )


class ReservedKeywordBareFunctionNameSegment(BaseSegment):
    """Reserved keywords that are functions without parentheses.

    Need to be able to specify this as type function_name
    so that linting rules identify it properly
    """

    type = "function_name"
    match_grammar = OneOf(
        "CURRENT_TIMESTAMP",
        "CURRENT_USER",
        "SESSION_USER",
        "SYSTEM_USER",
    )


class WithinGroupFunctionNameSegment(BaseSegment):
    """WITHIN GROUP function name segment.

    For aggregation functions that use the WITHIN GROUP clause.
    https://docs.microsoft.com/en-us/sql/t-sql/functions/string-agg-transact-sql
    https://docs.microsoft.com/en-us/sql/t-sql/functions/percentile-cont-transact-sql
    https://docs.microsoft.com/en-us/sql/t-sql/functions/percentile-disc-transact-sql
    https://learn.microsoft.com/en-us/sql/t-sql/functions/approx-percentile-cont-transact-sql
    https://learn.microsoft.com/en-us/sql/t-sql/functions/approx-percentile-disc-transact-sql

    Need to be able to specify this as type function_name
    so that linting rules identify it properly
    """

    type = "function_name"
    match_grammar = OneOf(
        "STRING_AGG",
        "PERCENTILE_CONT",
        "PERCENTILE_DISC",
        "APPROX_PERCENTILE_CONT",
        "APPROX_PERCENTILE_DISC",
    )


class WithinGroupClause(BaseSegment):
    """WITHIN GROUP clause.

    For a small set of aggregation functions.
    https://docs.microsoft.com/en-us/sql/t-sql/functions/string-agg-transact-sql
    https://docs.microsoft.com/en-us/sql/t-sql/functions/percentile-cont-transact-sql
    """

    type = "within_group_clause"
    match_grammar = Sequence(
        "WITHIN",
        "GROUP",
        Bracketed(
            Ref("AggregateOrderByClause"),
        ),
        Sequence(
            "OVER",
            Bracketed(Ref("PartitionClauseSegment", optional=True)),
            optional=True,
        ),
    )


class PartitionClauseSegment(ansi.PartitionClauseSegment):
    """PARTITION BY clause.

    https://docs.microsoft.com/en-us/sql/t-sql/queries/select-over-clause-transact-sql#partition-by
    """

    type = "partitionby_clause"
    match_grammar = Sequence(
        "PARTITION",
        "BY",
        Delimited(
            OptionallyBracketed(
                OneOf(
                    Ref("ColumnReferenceSegment"),
                    Ref("ExpressionSegment"),
                )
            )
        ),
    )


class PartitionSchemeNameSegment(BaseSegment):
    """Partition Scheme Name."""

    type = "partition_scheme_name"
    match_grammar = Ref("SingleIdentifierGrammar")


class PartitionSchemeClause(BaseSegment):
    """Partition Scheme Clause segment.

    https://docs.microsoft.com/en-us/sql/t-sql/statements/create-index-transact-sql
    """

    type = "partition_scheme_clause"
    match_grammar = Sequence(
        "ON",
        Ref("PartitionSchemeNameSegment"),
        Bracketed(Ref("ColumnReferenceSegment")),
    )


class CastFunctionContentsSegment(BaseSegment):
    """Cast Function contents."""

    type = "function_contents"

    match_grammar = Sequence(
        Bracketed(
            Ref("ExpressionSegment"),
            "AS",
            Ref("DatatypeSegment"),
        ),
    )


class ConvertFunctionContentsSegment(BaseSegment):
    """Convert Function contents."""

    type = "function_contents"

    match_grammar = Sequence(
        Bracketed(
            Ref("DatatypeSegment"),
            Bracketed(Ref("NumericLiteralSegment"), optional=True),
            Ref("CommaSegment"),
            Ref("ExpressionSegment"),
            Sequence(
                Ref("CommaSegment"),
                Ref("ExpressionSegment"),
                optional=True,
            ),
        ),
    )


class ReplicateFunctionContentsSegment(BaseSegment):
    """REPLICATE Function contents."""

    type = "function_contents"

    match_grammar = Sequence(
        Bracketed(
            OneOf(
                Ref("ExpressionSegment"),
                Ref("HexadecimalLiteralSegment"),
            ),
            Ref("CommaSegment"),
            Ref("ExpressionSegment"),
        ),
    )


class AiGenerateEmbeddingsFunctionContentsSegment(BaseSegment):
    """AI_GENERATE_EMBEDDINGS function contents.

    https://learn.microsoft.com/en-us/sql/t-sql/functions/ai-generate-embeddings-transact-sql
    """

    type = "function_contents"

    match_grammar = Bracketed(
        Ref("ExpressionSegment"),  # source
        "USE",
        "MODEL",
        # The model name is a single identifier, kept out of object_reference
        # so that references rules don't treat it as a column.
        Ref("SingleIdentifierGrammar"),
        Sequence(
            "PARAMETERS",
            Ref("ExpressionSegment"),
            optional=True,
        ),
    )


class JsonFunctionContentsSegment(BaseSegment):
    """JSON function contents for JSON_OBJECT and JSON_ARRAY."""

    type = "function_contents"

    _json_null_clause = OneOf(
        Sequence("NULL", "ON", "NULL"),
        Sequence("ABSENT", "ON", "NULL"),
        optional=True,
    )

    _json_key_value = Sequence(
        OneOf(
            Ref("QuotedLiteralSegment"),
            Ref("ParameterNameSegment"),
        ),
        Ref("ColonDelimiterSegment"),
        Sequence(
            OneOf(
                Ref("QuotedLiteralSegment"),
                Ref("LiteralGrammar"),
                Ref("NumericLiteralSegment"),
                Ref("ColumnReferenceSegment"),
                Ref("ParameterNameSegment"),
                Ref("FunctionSegment"),
                Bracketed(Ref("SelectStatementSegment")),
                "NULL",
            ),
            _json_null_clause,
        ),
        allow_gaps=True,
    )

    match_grammar = OneOf(
        Bracketed(
            Delimited(
                AnyNumberOf(
                    Ref("QuotedLiteralSegment"),
                    Ref("NumericLiteralSegment"),
                    Ref("ColumnReferenceSegment"),
                    Ref("ParameterNameSegment"),
                    "NULL",
                    _json_null_clause,
                )
            )
        ),
        Bracketed(
            Delimited(_json_key_value, _json_null_clause),
        ),
    )


class IsjsonFunctionContentsSegment(BaseSegment):
    """ISJSON function contents.

    https://learn.microsoft.com/en-us/sql/t-sql/functions/isjson-transact-sql
    """

    type = "function_contents"

    match_grammar = Bracketed(
        Ref("ExpressionSegment"),  # JSON expression
        Sequence(
            Ref("CommaSegment"),
            OneOf(
                "VALUE",
                "ARRAY",
                "OBJECT",
                "SCALAR",
            ),  # json_type_constraint
            optional=True,
        ),
    )


class JsonValueFunctionContentsSegment(BaseSegment):
    """JSON_VALUE function contents.

    https://learn.microsoft.com/en-us/sql/t-sql/functions/json-value-transact-sql
    """

    type = "function_contents"

    match_grammar = Bracketed(
        Ref("ExpressionSegment"),  # JSON expression
        Ref("CommaSegment"),
        Ref("ExpressionSegment", terminators=["RETURNING"]),  # JSON path
        Sequence(
            "RETURNING",
            Ref("DatatypeSegment"),
            optional=True,
        ),
    )


class JsonQueryFunctionContentsSegment(BaseSegment):
    """JSON_QUERY function contents.

    https://learn.microsoft.com/en-us/sql/t-sql/functions/json-query-transact-sql
    """

    type = "function_contents"

    match_grammar = Bracketed(
        Ref("ExpressionSegment"),  # JSON expression
        Sequence(
            Ref("CommaSegment"),
            Ref("ExpressionSegment"),  # JSON path
            optional=True,
        ),
        Sequence(
            "WITH",
            "ARRAY",
            "WRAPPER",
            optional=True,
        ),
    )


class JsonModifyFunctionContentsSegment(BaseSegment):
    """JSON_MODIFY function contents.

    https://learn.microsoft.com/en-us/sql/t-sql/functions/json-modify-transact-sql
    """

    type = "function_contents"

    match_grammar = Bracketed(
        Ref("ExpressionSegment"),  # JSON expression
        Ref("CommaSegment"),
        Ref("ExpressionSegment"),  # JSON path
        Ref("CommaSegment"),
        Ref("ExpressionSegment"),  # new value
    )


class JsonPathExistsFunctionContentsSegment(BaseSegment):
    """JSON_PATH_EXISTS function contents.

    https://learn.microsoft.com/en-us/sql/t-sql/functions/json-path-exists-transact-sql
    """

    type = "function_contents"

    match_grammar = Bracketed(
        Ref("ExpressionSegment"),  # value_expression
        Ref("CommaSegment"),
        Ref("ExpressionSegment"),  # sql_json_path
    )


class JsonAggFunctionContentsSegment(BaseSegment):
    """JSON aggregate function contents for JSON_ARRAYAGG and JSON_OBJECTAGG.

    https://learn.microsoft.com/en-us/sql/t-sql/functions/json-functions-transact-sql
    """

    type = "function_contents"

    _json_null_clause = OneOf(
        Sequence("NULL", "ON", "NULL"),
        Sequence("ABSENT", "ON", "NULL"),
        optional=True,
    )

    match_grammar = Bracketed(
        Sequence(
            # Single expression OR two expressions separated by colon
            Ref("ExpressionSegment"),
            Sequence(
                Ref("ColonDelimiterSegment"),
                Ref("ExpressionSegment"),
                # Optional for JSON_ARRAYAGG, required for JSON_OBJECTAGG
                optional=True,
            ),
            # Only available for JSON_ARRAYAGG
            Sequence(
                "ORDER",
                "BY",
                Ref("ColumnReferenceSegment"),
                optional=True,
            ),
            _json_null_clause,
            Sequence(
                "RETURNING",
                "JSON",
                optional=True,
            ),
        ),
    )


class RankFunctionContentsSegment(BaseSegment):
    """Rank Function contents."""

    type = "function_contents"

    match_grammar = Sequence(
        Bracketed(
            Ref("NumericLiteralSegment", optional=True),
        ),
    )


class DatatypeMethodSegment(BaseSegment):
    """Datatype Method segment."""

    type = "datatype_method"

    match_grammar: Matchable = Sequence(
        Ref("DotSegment"),
        Ref("DatatypeMethodNameIdentifierSegment"),
        Ref("FunctionContentsSegment"),
    )


class FunctionSegment(BaseSegment):
    """A scalar or aggregate function.

    Maybe in the future we should distinguish between
    aggregate functions and other functions. For now
    we treat them the same because they look the same
    for our purposes.
    """

    type = "function"
    match_grammar = OneOf(
        Ref("ReservedKeywordBareFunctionNameSegment"),
        Sequence(
            # Treat functions which take date parts separately
            # So those functions parse date parts as DatetimeUnitSegment
            # rather than identifiers.
            Ref("DatePartFunctionNameSegment"),
            Ref("DateTimeFunctionContentsSegment"),
        ),
        Sequence(
            Ref("RankFunctionNameSegment"),
            Ref("RankFunctionContentsSegment"),
            Ref("OverClauseSegment"),
        ),
        Sequence(
            # https://docs.microsoft.com/en-us/sql/t-sql/functions/cast-and-convert-transact-sql
            Ref("ConvertFunctionNameSegment"),
            Ref("ConvertFunctionContentsSegment"),
        ),
        Sequence(
            # https://docs.microsoft.com/en-us/sql/t-sql/functions/cast-and-convert-transact-sql
            Ref("CastFunctionNameSegment"),
            Ref("CastFunctionContentsSegment"),
        ),
        Sequence(
            Ref("ReplicateFunctionNameSegment"),
            Ref("ReplicateFunctionContentsSegment"),
        ),
        Sequence(
            Ref("AiGenerateEmbeddingsFunctionNameSegment"),
            Ref("AiGenerateEmbeddingsFunctionContentsSegment"),
        ),
        Sequence(
            Ref("WithinGroupFunctionNameSegment"),
            Ref("FunctionContentsSegment"),
            Ref("WithinGroupClause", optional=True),
        ),
        Sequence(
            OneOf(
                Ref(
                    "FunctionNameSegment",
                    exclude=OneOf(
                        Ref("ValuesClauseSegment"),
                        # List of special functions handled differently
                        Ref("CastFunctionNameSegment"),
                        Ref("ConvertFunctionNameSegment"),
                        Ref("DatePartFunctionNameSegment"),
                        Ref("WithinGroupFunctionNameSegment"),
                        Ref("RankFunctionNameSegment"),
                        Ref("JsonScalarFunctionNameSegment"),
                        Ref("JsonAggFunctionNameSegment"),
                    ),
                ),
                Ref("ReservedKeywordFunctionNameSegment"),
            ),
            Ref("FunctionContentsSegment"),
            Ref("PostFunctionGrammar", optional=True),
        ),
        Sequence(
            Ref("JsonScalarFunctionNameSegment"),
            OneOf(
                Ref("IsjsonFunctionContentsSegment"),
                Ref("JsonValueFunctionContentsSegment"),
                Ref("JsonQueryFunctionContentsSegment"),
                Ref("JsonModifyFunctionContentsSegment"),
                Ref("JsonPathExistsFunctionContentsSegment"),
            ),
        ),
        Sequence(
            Ref("JsonFunctionNameSegment"),
            Ref("JsonFunctionContentsSegment"),
        ),
        Sequence(
            Ref("JsonAggFunctionNameSegment"),
            Ref("JsonAggFunctionContentsSegment"),
            Ref("WithinGroupClause", optional=True),
        ),
    )


class ColumnDefinitionSegment(BaseSegment):
    """A column definition, e.g. for CREATE TABLE or ALTER TABLE.

    Overwote ANSI to add optional TableIndexSegment
    """

    type = "column_definition"
    match_grammar: Matchable = Sequence(
        Ref("SingleIdentifierGrammar"),  # Column name
        Ref("DatatypeSegment"),  # Column type
        AnyNumberOf(
            Ref("ColumnConstraintSegment", optional=True),
            Ref("TableIndexSegment", optional=True),
        ),
    )


class CreateTableStatementSegment(BaseSegment):
    """A `CREATE TABLE` statement."""

    type = "create_table_statement"
    # https://docs.microsoft.com/en-us/sql/t-sql/statements/create-table-transact-sql
    # https://docs.microsoft.com/en-us/sql/t-sql/statements/create-table-azure-sql-data-warehouse?view=aps-pdw-2016-au7
    match_grammar = Sequence(
        "CREATE",
        "TABLE",
        Ref("TableReferenceSegment"),
        OneOf(
            # Columns and comment syntax:
            Bracketed(
                Delimited(
                    Ref("TableConstraintSegment"),
                    Ref("ComputedColumnDefinitionSegment"),
                    Ref("ColumnDefinitionSegment"),
                    Ref("TableIndexSegment"),
                    Ref("PeriodSegment"),
                    allow_trailing=True,
                ),
                optional=True,
            ),
            # Create AS syntax:
            Sequence(
                "AS",
                OptionallyBracketed(Ref("SelectableGrammar")),
            ),
            # Create like syntax
            Sequence("LIKE", Ref("TableReferenceSegment")),
        ),
        Ref(
            "TableDistributionIndexClause", optional=True
        ),  # Azure Synapse Analytics specific
        Ref("OnPartitionOrFilegroupOptionSegment", optional=True),
        Ref("FilestreamOnOptionSegment", optional=True),
        Ref("TextimageOnOptionSegment", optional=True),
        Ref("TableOptionSegment", optional=True),
    )


class CreateTableGraphStatementSegment(BaseSegment):
    """A `CREATE TABLE` GRAPH statement."""

    type = "create_table_graph_statement"
    # https://learn.microsoft.com/en-us/sql/t-sql/statements/create-table-sql-graph
    match_grammar = Sequence(
        "CREATE",
        "TABLE",
        Ref("TableReferenceSegment"),
        Bracketed(
            Delimited(
                Ref("GraphTableConstraintSegment"),
                Ref("ComputedColumnDefinitionSegment"),
                Ref("ColumnDefinitionSegment"),
                Ref("TableIndexSegment"),
                Ref("PeriodSegment"),
                allow_trailing=True,
            ),
            optional=True,
        ),
        # GRAPH
        Sequence(
            "AS",
            OneOf(
                "NODE",
                "EDGE",
            ),
        ),
        Ref("OnPartitionOrFilegroupOptionSegment", optional=True),
    )


class AlterTableStatementSegment(BaseSegment):
    """An `ALTER TABLE` statement.

    https://docs.microsoft.com/en-us/sql/t-sql/statements/alter-table-transact-sql
    Overriding ANSI to remove TSQL non-keywords MODIFY, FIRST
    TODO: Flesh out TSQL-specific functionality
    """

    _rebuild_table_option = OneOf(
        Sequence(
            "DATA_COMPRESSION",
            Ref("EqualsSegment"),
            OneOf(
                "NONE",
                "ROW",
                "PAGE",
                "COLUMNSTORE",
                "COLUMNSTORE_ARCHIVE",
            ),
            Ref("OnPartitionsSegment", optional=True),
        ),
        Sequence(
            "XML_COMPRESSION",
            Ref("EqualsSegment"),
            OneOf(
                "ON",
                "OFF",
            ),
            Ref("OnPartitionsSegment", optional=True),
        ),
    )

    type = "alter_table_statement"
    match_grammar = Sequence(
        "ALTER",
        "TABLE",
        Ref("TableReferenceSegment"),
        OneOf(
            # Table options
            Sequence(
                Ref("ParameterNameSegment"),
                Ref("EqualsSegment", optional=True),
                OneOf(Ref("LiteralGrammar"), Ref("NakedIdentifierSegment")),
            ),
            # https://learn.microsoft.com/en-us/sql/t-sql/statements/alter-table-transact-sql
            # ALTER COLUMN column { ADD | DROP } { ROWGUIDCOL | PERSISTED | ... }
            Sequence(
                "ALTER",
                "COLUMN",
                Ref("SingleIdentifierGrammar"),
                OneOf(
                    Sequence(
                        OneOf("ADD", "DROP"),
                        OneOf(
                            "ROWGUIDCOL",
                            "PERSISTED",
                            Sequence("NOT", "FOR", "REPLICATION"),
                            "SPARSE",
                            "HIDDEN",
                        ),
                    ),
                    Sequence(
                        OneOf("ADD", "DROP"),
                        "MASKED",
                        Sequence(
                            "WITH",
                            Bracketed(
                                "FUNCTION",
                                Ref("EqualsSegment"),
                                Ref("QuotedLiteralSegmentOptWithN"),
                            ),
                            optional=True,
                        ),
                    ),
                ),
            ),
            Sequence(
                "ALTER",
                "COLUMN",
                Ref("ColumnDefinitionSegment"),
            ),
            Sequence(
                "ADD",
                Delimited(
                    Ref("ComputedColumnDefinitionSegment"),
                    Ref("ColumnDefinitionSegment"),
                    Ref("PeriodSegment"),
                ),
            ),
            Sequence(
                "DROP",
                Delimited(
                    Sequence(
                        "COLUMN",
                        Ref("IfExistsGrammar", optional=True),
                        Delimited(Ref("ColumnReferenceSegment")),
                    ),
                ),
            ),
            Sequence(
                "ADD",
                Ref("ColumnConstraintSegment"),
                "FOR",
                Ref("ColumnReferenceSegment"),
            ),
            Sequence(OneOf("ADD", "DROP"), Ref("PeriodSegment")),
            Sequence(
                Sequence(
                    "WITH",
                    OneOf("CHECK", "NOCHECK"),
                    optional=True,
                ),
                "ADD",
                Ref("TableConstraintSegment"),
            ),
            # See for details on check/nocheck constraints
            # https://learn.microsoft.com/en-us/sql/relational-databases/tables/disable-foreign-key-constraints-with-insert-and-update-statements
            Sequence(
                Sequence("WITH", OneOf("CHECK", "NOCHECK"), optional=True),
                OneOf("CHECK", "NOCHECK"),
                "CONSTRAINT",
                OneOf("ALL", Ref("ObjectReferenceSegment")),
            ),
            Sequence(
                OneOf("ENABLE", "DISABLE"),
                "TRIGGER",
                OneOf("ALL", Delimited(Ref("TriggerReferenceSegment"))),
            ),
            Sequence(
                "DROP",
                Delimited(
                    Sequence(
                        Sequence(
                            "CONSTRAINT",
                            Ref("IfExistsGrammar", optional=True),
                            optional=True,
                        ),
                        Ref("ObjectReferenceSegment"),
                    ),
                ),
            ),
            # Rename
            Sequence(
                "RENAME",
                OneOf("AS", "TO", optional=True),
                Ref("TableReferenceSegment"),
            ),
            Sequence(
                "REBUILD",
                Sequence(
                    "PARTITION",
                    Ref("EqualsSegment"),
                    OneOf("ALL", Ref("NumericLiteralSegment")),
                    optional=True,
                ),
                Sequence(
                    "WITH",
                    Bracketed(
                        Delimited(
                            _rebuild_table_option,
                        ),
                    ),
                    optional=True,
                ),
            ),
            Sequence(
                "SET",
                OneOf(
                    Bracketed(
                        Sequence(
                            "FILESTREAM_ON",
                            Ref("EqualsSegment"),
                            OneOf(
                                Ref("FilegroupNameSegment"),
                                Ref("PartitionSchemeNameSegment"),
                                OneOf(
                                    "NULL",
                                    Ref("LiteralGrammar"),  # for "default" value
                                ),
                            ),
                        )
                    ),
                    Bracketed(
                        Sequence(
                            "SYSTEM_VERSIONING",
                            Ref("EqualsSegment"),
                            OneOf("ON", "OFF"),
                            Sequence(
                                Bracketed(
                                    "HISTORY_TABLE",
                                    Ref("EqualsSegment"),
                                    Ref("TableReferenceSegment"),
                                    Sequence(
                                        Ref("CommaSegment"),
                                        "DATA_CONSISTENCY_CHECK",
                                        Ref("EqualsSegment"),
                                        OneOf("ON", "OFF"),
                                        optional=True,
                                    ),
                                    Sequence(
                                        Ref("CommaSegment"),
                                        "HISTORY_RETENTION_PERIOD",
                                        Ref("EqualsSegment"),
                                        Ref("NumericLiteralSegment", optional=True),
                                        Ref("DatetimeUnitSegment"),
                                        optional=True,
                                    ),
                                ),
                                optional=True,
                            ),
                        )
                    ),
                    Bracketed(
                        Sequence(
                            "DATA_DELETION",
                            Ref("EqualsSegment"),
                            OneOf("ON", "OFF"),
                            Sequence(
                                Bracketed(
                                    "FILTER_COLUMN",
                                    Ref("EqualsSegment"),
                                    Ref("ColumnReferenceSegment"),
                                    Sequence(
                                        Ref("CommaSegment"),
                                        "RETENTION_PERIOD",
                                        Ref("EqualsSegment"),
                                        Ref("NumericLiteralSegment", optional=True),
                                        Ref("DatetimeUnitSegment"),
                                        optional=True,
                                    ),
                                ),
                                optional=True,
                            ),
                        ),
                    ),
                ),
            ),
        ),
    )


class TableConstraintSegment(BaseSegment):
    """A table constraint, e.g. for CREATE TABLE."""

    # https://docs.microsoft.com/en-us/sql/t-sql/statements/create-table-transact-sql

    type = "table_constraint"
    match_grammar = Sequence(
        Sequence(  # [ CONSTRAINT <Constraint name> ]
            "CONSTRAINT", Ref("ObjectReferenceSegment"), optional=True
        ),
        OneOf(
            Sequence(
                Ref("PrimaryKeyGrammar"),
                Ref("BracketedIndexColumnListGrammar"),
                Ref("RelationalIndexOptionsSegment", optional=True),
                Ref("OnPartitionOrFilegroupOptionSegment", optional=True),
            ),
            Sequence(  # FOREIGN KEY ( column_name [, ... ] )
                # REFERENCES reftable [ ( refcolumn [, ... ] ) ]
                Ref("ForeignKeyGrammar"),
                # Local columns making up FOREIGN KEY constraint
                Ref("BracketedColumnReferenceListGrammar"),
                # REFERENCES reftable [ ( refcolumn) ] + ON DELETE/ON UPDATE
                Ref("ReferencesConstraintGrammar"),
            ),
            Ref("CheckConstraintGrammar", optional=True),
        ),
    )


class GraphTableConstraintSegment(BaseSegment):
    """A table constraint segment for graph tables, including connection constraints."""

    type = "graph_table_constraint"
    match_grammar = Sequence(
        Sequence(  # [ CONSTRAINT <Constraint name> ]
            "CONSTRAINT", Ref("ObjectReferenceSegment"), optional=True
        ),
        OneOf(
            Sequence(
                Ref("PrimaryKeyGrammar"),
                Ref("BracketedIndexColumnListGrammar"),
                Ref("RelationalIndexOptionsSegment", optional=True),
                Ref("OnPartitionOrFilegroupOptionSegment", optional=True),
            ),
            Sequence(  # FOREIGN KEY ( column_name [, ... ] )
                # REFERENCES reftable [ ( refcolumn [, ... ] ) ]
                Ref("ForeignKeyGrammar"),
                # Local columns making up FOREIGN KEY constraint
                Ref("BracketedColumnReferenceListGrammar"),
                # REFERENCES reftable [ ( refcolumn) ] + ON DELETE/ON UPDATE
                Ref("ReferencesConstraintGrammar"),
            ),
            Ref("ConnectionConstraintGrammar", optional=True),
            Ref("CheckConstraintGrammar", optional=True),
        ),
    )


class TableIndexSegment(BaseSegment):
    """A table index, e.g. for CREATE TABLE."""

    # https://docs.microsoft.com/en-us/sql/t-sql/statements/create-table-transact-sql

    type = "table_index_segment"
    match_grammar = Sequence(
        Sequence("INDEX", Ref("ObjectReferenceSegment"), optional=True),
        OneOf(
            Sequence(
                Sequence("UNIQUE", optional=True),
                OneOf("CLUSTERED", "NONCLUSTERED", optional=True),
                Ref.keyword("HASH", optional=True),
                Ref("BracketedIndexColumnListGrammar"),
            ),
            Sequence("CLUSTERED", "COLUMNSTORE"),
            Sequence(
                Sequence("NONCLUSTERED", optional=True),
                "COLUMNSTORE",
                Ref("BracketedColumnReferenceListGrammar"),
            ),
        ),
        Sequence(
            "INCLUDE",
            Ref("BracketedColumnReferenceListGrammar"),
            optional=True,
        ),
        Ref("WhereClauseSegment", optional=True),
        Ref("RelationalIndexOptionsSegment", optional=True),
        Ref("OnPartitionOrFilegroupOptionSegment", optional=True),
        Ref("FilestreamOnOptionSegment", optional=True),
    )


class BracketedIndexColumnListGrammar(BaseSegment):
    """list of columns used for CREATE INDEX, constraints."""

    type = "bracketed_index_column_list_grammar"
    match_grammar = Sequence(
        Bracketed(
            Delimited(
                Ref("IndexColumnDefinitionSegment"),
            )
        )
    )


class FilegroupNameSegment(BaseSegment):
    """Filegroup Name Segment."""

    type = "filegroup_name"
    match_grammar = Ref("SingleIdentifierGrammar")


class FilegroupClause(BaseSegment):
    """Filegroup Clause segment.

    https://docs.microsoft.com/en-us/sql/relational-databases/databases/database-files-and-filegroups
    """

    type = "filegroup_clause"
    match_grammar = Sequence(
        "ON",
        Ref("FilegroupNameSegment"),
    )


class CreateFullTextCatalogStatementSegment(BaseSegment):
    """CREATE FULLTEXT CATALOG statement segment.

    https://learn.microsoft.com/en-us/sql/t-sql/statements/create-fulltext-catalog-transact-sql
    """

    type = "create_fulltext_catalog_statement"
    match_grammar = Sequence(
        "CREATE",
        "FULLTEXT",
        "CATALOG",
        Ref("ObjectReferenceSegment"),
        Sequence(
            Sequence(
                "ON",
                "FILEGROUP",
                Ref("FilegroupNameSegment"),
                optional=True,
            ),
            Sequence(
                "IN",
                "PATH",
                Ref("QuotedLiteralSegment"),
                optional=True,
            ),
            Sequence(
                "WITH",
                "ACCENT_SENSITIVITY",
                Ref("EqualsSegment"),
                OneOf("ON", "OFF"),
                optional=True,
            ),
            Sequence(
                "AS",
                "DEFAULT",
                optional=True,
            ),
            Sequence(
                "AUTHORIZATION",
                Ref("RoleReferenceSegment"),
                optional=True,
            ),
            optional=True,
        ),
    )


class CreateFullTextStoplistStatementSegment(BaseSegment):
    """CREATE FULLTEXT STOPLIST statement segment.

    https://learn.microsoft.com/en-us/sql/t-sql/statements/create-fulltext-stoplist-transact-sql
    """

    type = "create_fulltext_stoplist_statement"
    match_grammar = Sequence(
        "CREATE",
        "FULLTEXT",
        "STOPLIST",
        Ref("ObjectReferenceSegment"),
        Sequence(
            "FROM",
            OneOf(
                Ref("ObjectReferenceSegment"),
                Sequence("SYSTEM", "STOPLIST"),
            ),
            optional=True,
        ),
        Sequence(
            "AUTHORIZATION",
            Ref("RoleReferenceSegment"),
            optional=True,
        ),
    )


class OpenXmlSegment(BaseSegment):
    """`OPENXML` segment.

    https://learn.microsoft.com/en-us/sql/t-sql/functions/openxml-transact-sql
    """

    type = "openxml_segment"

    _xml_schema_declaration = Sequence(
        Ref("SingleIdentifierGrammar"),
        Ref("DatatypeSegment"),
        Ref("QuotedLiteralSegment", optional=True),
    )

    _with_clause = Sequence(
        "WITH",
        OneOf(
            Bracketed(Delimited(_xml_schema_declaration)),
            Ref("TableReferenceSegment"),
        ),
        optional=True,
    )

    match_grammar = Sequence(
        "OPENXML",
        Ref("OpenXmlFunctionContentsSegment"),
        _with_clause,
    )


class OpenXmlFunctionContentsSegment(BaseSegment):
    """`OPENXML` function contents.

    Typed as function contents so that layout rules treat these brackets like
    the brackets of any other function, i.e. `OPENXML(` rather than `OPENXML (`.
    """

    type = "function_contents"

    match_grammar = Bracketed(
        Sequence(
            Delimited(
                Ref("ParameterNameSegment"),
                Ref("QuotedLiteralSegmentOptWithN"),
                Ref("NumericLiteralSegment", optional=True),
            )
        )
    )


class IdentityGrammar(BaseSegment):
    """`IDENTITY (1,1)` in table schemas.

    https://docs.microsoft.com/en-us/sql/t-sql/statements/create-table-transact-sql-identity-property
    """

    type = "identity_grammar"
    match_grammar = Sequence(
        "IDENTITY",
        # optional (seed, increment) e.g. (1, 1)
        Bracketed(
            Sequence(
                Ref("SignedSegmentGrammar", optional=True),
                Ref("NumericLiteralSegment"),
                Ref("CommaSegment"),
                Ref("SignedSegmentGrammar", optional=True),
                Ref("NumericLiteralSegment"),
            ),
            optional=True,
        ),
    )


class EncryptedWithGrammar(BaseSegment):
    """ENCRYPTED WITH in table schemas.

    https://docs.microsoft.com/en-us/sql/t-sql/statements/create-table-transact-sql-identity-property
    """

    type = "encrypted_with_grammar"
    match_grammar = Sequence(
        "ENCRYPTED",
        "WITH",
        Bracketed(
            Delimited(
                Sequence(
                    "COLUMN_ENCRYPTION_KEY",
                    Ref("EqualsSegment"),
                    Ref("SingleIdentifierGrammar"),
                ),
                Sequence(
                    "ENCRYPTION_TYPE",
                    Ref("EqualsSegment"),
                    OneOf("DETERMINISTIC", "RANDOMIZED"),
                ),
                Sequence(
                    "ALGORITHM",
                    Ref("EqualsSegment"),
                    Ref("QuotedLiteralSegment"),
                ),
            )
        ),
    )


class TableDistributionIndexClause(BaseSegment):
    """`CREATE TABLE` distribution / index clause.

    This is specific to Azure Synapse Analytics.
    """

    type = "table_distribution_index_clause"

    match_grammar = Sequence(
        "WITH",
        Bracketed(
            Delimited(
                Ref("TableDistributionClause"),
                Ref("TableIndexClause"),
                Ref("TableLocationClause"),
            ),
        ),
    )


class TableDistributionClause(BaseSegment):
    """`CREATE TABLE` distribution clause.

    This is specific to Azure Synapse Analytics.
    """

    type = "table_distribution_clause"

    match_grammar = Sequence(
        "DISTRIBUTION",
        Ref("EqualsSegment"),
        OneOf(
            "REPLICATE",
            "ROUND_ROBIN",
            Sequence(
                "HASH",
                Bracketed(Ref("ColumnReferenceSegment")),
            ),
        ),
    )


class TableIndexClause(BaseSegment):
    """`CREATE TABLE` table index clause.

    This is specific to Azure Synapse Analytics.
    https://docs.microsoft.com/en-us/sql/t-sql/statements/create-table-azure-sql-data-warehouse?view=aps-pdw-2016-au7#TableOptions
    """

    type = "table_index_clause"

    match_grammar = Sequence(
        OneOf(
            "HEAP",
            Sequence(
                "CLUSTERED",
                "COLUMNSTORE",
                "INDEX",
                Sequence(
                    "ORDER",
                    Bracketed(
                        Delimited(
                            Ref("ColumnReferenceSegment"),
                        ),
                    ),
                    optional=True,
                ),
            ),
            Sequence(
                "CLUSTERED",
                "INDEX",
                Bracketed(
                    Delimited(
                        Sequence(
                            Ref("ColumnReferenceSegment"),
                            OneOf(
                                "ASC",
                                "DESC",
                                optional=True,
                            ),
                        ),
                    ),
                ),
            ),
        ),
    )


class TableLocationClause(BaseSegment):
    """`CREATE TABLE` location clause.

    This is specific to Azure Synapse Analytics (deprecated) or to an external table.
    """

    type = "table_location_clause"

    match_grammar = Sequence(
        "LOCATION",
        Ref("EqualsSegment"),
        OneOf(
            "USER_DB",  # Azure Synapse Analytics specific
            Ref("QuotedLiteralSegmentOptWithN"),  # External Table
        ),
    )


class AlterTableSwitchStatementSegment(BaseSegment):
    """An `ALTER TABLE SWITCH` statement."""

    type = "alter_table_switch_statement"
    # https://docs.microsoft.com/en-us/sql/t-sql/statements/alter-table-transact-sql
    # T-SQL's ALTER TABLE SWITCH grammar is different enough to core ALTER TABLE grammar
    # to merit its own definition
    match_grammar = Sequence(
        "ALTER",
        "TABLE",
        Ref("ObjectReferenceSegment"),
        "SWITCH",
        Sequence("PARTITION", Ref("NumericLiteralSegment"), optional=True),
        "TO",
        Ref("ObjectReferenceSegment"),
        Sequence("PARTITION", Ref("NumericLiteralSegment"), optional=True),
        Sequence(
            "WITH",
            OneOf(
                Bracketed(
                    "WAIT_AT_LOW_PRIORITY",
                    Bracketed(
                        Delimited(
                            Sequence(
                                "MAX_DURATION",
                                Ref("EqualsSegment"),
                                Ref("NumericLiteralSegment"),
                                Ref.keyword("MINUTES", optional=True),
                            ),
                            Sequence(
                                "ABORT_AFTER_WAIT",
                                Ref("EqualsSegment"),
                                OneOf("NONE", "SELF", "BLOCKERS"),
                            ),
                        ),
                    ),
                ),
                # Azure Synapse Analytics specific:
                Bracketed(
                    "TRUNCATE_TARGET",
                    Ref("EqualsSegment"),
                    OneOf("ON", "OFF"),
                ),
            ),
            optional=True,
        ),
    )


class CreateTableAsSelectStatementSegment(BaseSegment):
    """A `CREATE TABLE AS SELECT` statement.

    This is specific to Azure Synapse Analytics.
    """

    type = "create_table_as_select_statement"
    # https://docs.microsoft.com/en-us/sql/t-sql/statements/create-table-as-select-azure-sql-data-warehouse?toc=/azure/synapse-analytics/sql-data-warehouse/toc.json&bc=/azure/synapse-analytics/sql-data-warehouse/breadcrumb/toc.json&view=azure-sqldw-latest&preserve-view=true
    match_grammar = Sequence(
        "CREATE",
        "TABLE",
        Ref("TableReferenceSegment"),
        Ref("TableDistributionIndexClause"),
        "AS",
        OptionallyBracketed(Ref("SelectableGrammar")),
        Ref("OptionClauseSegment", optional=True),
    )


class TransactionStatementSegment(BaseSegment):
    """A `COMMIT`, `ROLLBACK` or `TRANSACTION` statement."""

    type = "transaction_statement"
    match_grammar = OneOf(
        # [ BEGIN | SAVE ] [ TRANSACTION | TRAN ] [ <Name> | <Variable> ]
        # COMMIT [ TRANSACTION | TRAN | WORK ]
        # ROLLBACK [ TRANSACTION | TRAN | WORK ] [ <Name> | <Variable> ]
        # https://docs.microsoft.com/en-us/sql/t-sql/language-elements/begin-transaction-transact-sql
        Sequence(
            "BEGIN",
            Sequence("DISTRIBUTED", optional=True),
            Ref("TransactionGrammar"),
            Ref("SingleIdentifierGrammar", optional=True),
            Sequence(
                "WITH",
                "MARK",
                Ref("QuotedLiteralSegmentOptWithN", optional=True),
                optional=True,
            ),
        ),
        Sequence(
            OneOf("COMMIT", "ROLLBACK"),
            Ref("TransactionGrammar", optional=True),
            Ref("SingleIdentifierGrammar", optional=True),
        ),
        Sequence(
            OneOf("COMMIT", "ROLLBACK"),
            Sequence("WORK", optional=True),
        ),
        Sequence(
            "SAVE",
            Ref("TransactionGrammar"),
            Ref("SingleIdentifierGrammar", optional=True),
        ),
    )


class BeginEndSegment(BaseSegment):
    """A `BEGIN/END` block.

    Encloses multiple statements into a single statement object.
    https://docs.microsoft.com/en-us/sql/t-sql/language-elements/begin-end-transact-sql
    """

    type = "begin_end_block"
    match_grammar = Sequence(
        "BEGIN",
        Indent,
        Ref("OneOrMoreStatementsGrammar"),
        Dedent,
        "END",
    )


class AtomicBeginEndSegment(BaseSegment):
    """A special `BEGIN/END` block with atomic options.

    This is only dedicated to natively compiled stored procedures.

    Encloses multiple statements into a single statement object.
    https://docs.microsoft.com/en-us/sql/t-sql/language-elements/begin-end-transact-sql
    https://learn.microsoft.com/en-us/sql/t-sql/statements/create-procedure-transact-sql#syntax
    """

    type = "atomic_begin_end_block"
    match_grammar = Sequence(
        "BEGIN",
        Sequence(
            "ATOMIC",
            "WITH",
            Bracketed(
                Delimited(
                    Sequence(
                        "LANGUAGE",
                        Ref("EqualsSegment"),
                        Ref("QuotedLiteralSegmentOptWithN"),
                    ),
                    Sequence(
                        "TRANSACTION",
                        "ISOLATION",
                        "LEVEL",
                        Ref("EqualsSegment"),
                        OneOf(
                            "SNAPSHOT",
                            Sequence("REPEATABLE", "READ"),
                            "SERIALIZABLE",
                        ),
                    ),
                    Sequence(
                        "DATEFIRST",
                        Ref("EqualsSegment"),
                        Ref("NumericLiteralSegment"),
                        optional=True,
                    ),
                    Sequence(
                        "DATEFORMAT",
                        Ref("EqualsSegment"),
                        Ref("DateFormatSegment"),
                        optional=True,
                    ),
                    Sequence(
                        "DELAYED_DURABILITY",
                        Ref("EqualsSegment"),
                        OneOf("ON", "OFF"),
                        optional=True,
                    ),
                ),
            ),
        ),
        Indent,
        Ref("OneOrMoreStatementsGrammar"),
        Dedent,
        Sequence("END", optional=True),
    )


class TryCatchSegment(BaseSegment):
    """A `TRY/CATCH` block pair.

    https://docs.microsoft.com/en-us/sql/t-sql/language-elements/try-catch-transact-sql
    """

    type = "try_catch"
    match_grammar = Sequence(
        "BEGIN",
        "TRY",
        Indent,
        Ref("OneOrMoreStatementsGrammar"),
        Dedent,
        "END",
        "TRY",
        "BEGIN",
        "CATCH",
        Indent,
        # A catch block may be empty
        AnyNumberOf(Ref("StatementAndDelimiterGrammar")),
        Dedent,
        "END",
        "CATCH",
    )


class OpenRowSetSegment(BaseSegment):
    """A `OPENROWSET` segment.

    https://docs.microsoft.com/en-us/sql/t-sql/functions/openrowset-transact-sql
    https://learn.microsoft.com/en-us/azure/synapse-analytics/sql/develop-openrowset
    """

    type = "openrowset_segment"
    match_grammar = Sequence(
        "OPENROWSET",
        Ref("OpenRowSetFunctionContentsSegment"),
        Ref("OpenRowSetWithClauseSegment", optional=True),
    )


class OpenRowSetFunctionContentsSegment(BaseSegment):
    """`OPENROWSET` function contents.

    Typed as function contents so that layout rules treat these brackets like
    the brackets of any other function, i.e. `OPENROWSET(` rather than
    `OPENROWSET (`.
    """

    type = "function_contents"

    match_grammar = Bracketed(
        OneOf(
            Sequence(
                Ref("QuotedLiteralSegment"),
                Ref("CommaSegment"),
                OneOf(
                    Sequence(
                        Ref("QuotedLiteralSegment"),
                        Ref("DelimiterGrammar"),
                        Ref("QuotedLiteralSegment"),
                        Ref("DelimiterGrammar"),
                        Ref("QuotedLiteralSegment"),
                    ),
                    Ref("QuotedLiteralSegment"),
                ),
                Ref("CommaSegment"),
                OneOf(
                    Ref("TableReferenceSegment"),
                    Ref("QuotedLiteralSegment"),
                ),
            ),
            Sequence(
                "BULK",
                # Data filepath(s)
                OptionallyBracketed(
                    Delimited(Ref("QuotedLiteralSegmentOptWithN")),
                ),
                Ref("CommaSegment"),
                Delimited(
                    # Bulk options taking normal or unicode strings
                    Sequence(
                        OneOf(
                            "DATA_SOURCE",
                            "CODEPAGE",
                            "DATAFILETYPE",
                            "FORMAT",
                            "FORMATFILE",
                            "FORMATFILE_DATA_SOURCE",
                            "FIELDTERMINATOR",
                            "ROWTERMINATOR",
                            "FIELDQUOTE",
                            "ESCAPE_CHAR",
                            "DATA_COMPRESSION",
                            "PARSER_VERSION",
                            "ERRORFILE",
                            "ERRORFILE_LOCATION",
                            "ERRORFILE_DATA_SOURCE",
                            "ROWSET_OPTIONS",
                        ),
                        Ref("EqualsSegment"),
                        Ref("QuotedLiteralSegmentOptWithN"),
                    ),
                    # Bulk options that take numeric or boolean types
                    Sequence(
                        OneOf(
                            "FIRSTROW",
                            "LASTROW",
                            "MAXERRORS",
                            "ROWS_PER_BATCH",
                            "HEADER_ROW",
                        ),
                        Ref("EqualsSegment"),
                        Ref("LiteralGrammar"),
                    ),
                    Sequence(
                        "ORDER",
                        OptionallyBracketed(
                            Delimited(
                                Sequence(
                                    Ref("ColumnReferenceSegment"),
                                    OneOf("ASC", "DESC", optional=True),
                                ),
                            ),
                        ),
                        Ref("UniqueKeyGrammar", optional=True),
                    ),
                    OneOf(
                        "SINGLE_BLOB",
                        "SINGLE_CLOB",
                        "SINGLE_NCLOB",
                    ),
                ),
            ),
        ),
    )


class OpenRowSetWithClauseSegment(BaseSegment):
    """A `WITH` clause of an `OPENROWSET()` segment.

    https://learn.microsoft.com/en-us/azure/synapse-analytics/sql/develop-openrowset#syntax
    """

    type = "openrowset_with_clause"

    match_grammar = Sequence(
        "WITH",
        Bracketed(
            Delimited(
                Sequence(
                    Ref("SingleIdentifierGrammar"),  # Column name
                    Ref("DatatypeSegment"),  # Column type
                    Bracketed(Ref("NumericLiteralSegment"), optional=True),
                    Ref("CollateGrammar", optional=True),
                    OneOf(
                        Ref("NumericLiteralSegment"),  # Column ordinal
                        Ref("QuotedLiteralSegment"),  # JSON path
                        optional=True,
                    ),
                )
            )
        ),
    )


class WhereCurrentOfCursorSegment(BaseSegment):
    """Used by UPDATE and DELETE statements."""

    type = "where_current_of_cursor_segment"
    match_grammar = Sequence(
        "WHERE",
        "CURRENT",
        "OF",
        Ref("CursorNameGrammar"),
    )


class DeleteStatementSegment(BaseSegment):
    """A `DELETE` statement.

    https://docs.microsoft.com/en-us/sql/t-sql/statements/delete-transact-sql
    Overriding ANSI to remove greedy logic which assumes statements have been
    delimited and to allow for Azure Synapse Analytics-specific DELETE statements
    """

    type = "delete_statement"
    # match grammar. This one makes sense in the context of knowing that it's
    # definitely a statement, we just don't know what type yet.
    match_grammar = Sequence(
        "DELETE",
        OneOf(
            Sequence(
                Ref("TopPercentGrammar", optional=True),
                Ref.keyword("FROM", optional=True),
                Indent,
                OneOf(
                    Sequence(
                        Sequence(
                            "OPENDATASOURCE",
                            Bracketed(
                                Ref("QuotedLiteralSegment"),
                                Ref("CommaSegment"),
                                Ref("QuotedLiteralSegment"),
                            ),
                            Ref("DotSegment"),
                            optional=True,
                        ),
                        Ref("TableReferenceSegment"),
                        Ref("PostTableExpressionGrammar", optional=True),
                    ),
                    Ref("OpenQuerySegment"),
                    Ref("OpenRowSetSegment"),
                ),
                Dedent,
                Ref("OutputClauseSegment", optional=True),
                Ref("FromClauseSegment", optional=True),
                OneOf(
                    Ref("WhereClauseSegment"),
                    Ref("WhereCurrentOfCursorSegment"),
                    optional=True,
                ),
            ),
            # Azure Synapse Analytics-specific
            Sequence(
                "FROM",
                Indent,
                Ref("TableReferenceSegment"),
                Dedent,
                "JOIN",
                Indent,
                Ref("TableReferenceSegment"),
                Dedent,
                Ref("JoinOnConditionSegment"),
                Ref("WhereClauseSegment", optional=True),
            ),
            Ref("OpenQuerySegment"),
        ),
        Ref("OptionClauseSegment", optional=True),
    )


class FromClauseSegment(ansi.FromClauseSegment):
    """A `FROM` clause like in `SELECT`.

    NOTE: this is a delimited set of table expressions, with a variable
    number of optional join clauses with those table expressions. The
    delmited aspect is the higher of the two such that the following is
    valid (albeit unusual):

    ```
    SELECT *
    FROM a JOIN b, c JOIN d
    ```

    Overriding ANSI to remove Delimited logic which assumes statements have been
    delimited
    """

    type = "from_clause"
    match_grammar = Sequence(
        "FROM",
        Delimited(Ref("FromExpressionSegment")),
    )


class TableExpressionSegment(BaseSegment):
    """The main table expression e.g. within a FROM clause.

    In SQL standard, as well as T-SQL, table expressions (`table reference` in SQL
    standard) can also be join tables, optionally bracketed, allowing for nested joins.

    T-SQL also allows DML statements (DELETE, INSERT, UPDATE) with OUTPUT clauses
    to be used as derived tables when bracketed.
    """

    type = "table_expression"
    match_grammar: Matchable = OneOf(
        Ref("MLTableExpressionSegment"),
        Ref("ValuesClauseSegment"),
        Sequence(Ref("TableReferenceSegment"), Ref("PostTableExpressionGrammar")),
        Ref("BareFunctionSegment"),
        Ref("FunctionSegment"),
        Ref("ContainstableSegment"),
        Ref("FreetexttableSegment"),
        Ref("OpenRowSetSegment"),
        Ref("OpenJsonSegment"),
        Ref("OpenXmlSegment"),
        Ref("OpenQuerySegment"),
        # OPENDATASOURCE() takes the place of the linked server name in a
        # four-part object name.
        Sequence(
            Ref("OpenDataSourceSegment"),
            Ref("DotSegment"),
            Ref("TableReferenceSegment"),
        ),
        Ref("TableReferenceSegment"),
        Ref("StorageLocationSegment"),
        # Nested Selects
        Bracketed(Ref("SelectableGrammar")),
        # DML statements with OUTPUT clauses can be used as derived tables
        Bracketed(Ref("MergeStatementSegment")),
        Bracketed(Ref("DeleteStatementSegment")),
        Bracketed(Ref("InsertStatementSegment")),
        Bracketed(Ref("UpdateStatementSegment")),
        Bracketed(
            Sequence(
                Ref("TableExpressionSegment"),
                # TODO: Revisit this to make sure it's sensible.
                Conditional(Dedent, indented_joins=False),
                Conditional(Indent, indented_joins=True),
                OneOf(Ref("JoinClauseSegment"), Ref("JoinLikeClauseGrammar")),
                Conditional(Dedent, indented_joins=True),
                Conditional(Indent, indented_joins=True),
            )
        ),
    )


class GroupByClauseSegment(BaseSegment):
    """A `GROUP BY` clause like in `SELECT`.

    Overriding ANSI to add T-SQL specific terminators that prevent
    GROUP BY from consuming subsequent statements when semicolons are omitted.
    """

    type = "groupby_clause"
    match_grammar = Sequence(
        "GROUP",
        "BY",
        Ref.keyword("ALL", optional=True),
        Indent,
        Delimited(
            OneOf(
                Ref("ColumnReferenceSegment"),
                # Can `GROUP BY 1`
                Ref("NumericLiteralSegment"),
                Ref("CubeRollupClauseSegment"),
                Ref("GroupingSetsClauseSegment"),
                # Can `GROUP BY coalesce(col, 1)`
                Ref("ExpressionSegment"),
                Bracketed(),
            ),
            terminators=[
                # Clauses that can follow GROUP BY
                "HAVING",
                "QUALIFY",
                "WINDOW",
                Sequence("ORDER", "BY"),
                "OPTION",
                "FOR",
                # Set operators
                "UNION",
                "INTERSECT",
                "EXCEPT",
                # Statement-level keywords that start new statements
                "SELECT",
                "INSERT",
                "UPDATE",
                "DELETE",
                "MERGE",
                "WITH",
                # T-SQL specific: semicolons and statement terminators
                Ref("DelimiterGrammar"),
            ],
        ),
        Ref("WithRollupClauseSegment", optional=True),
        Dedent,
    )


class WithRollupClauseSegment(BaseSegment):
    """A `WITH ROLLUP` or `WITH CUBE` clause after the `GROUP BY` clause.

    Legacy T-SQL syntax allowing either `WITH ROLLUP` or `WITH CUBE`
    following a `GROUP BY` clause.
    """

    type = "with_rollup_clause"

    match_grammar = Sequence(
        "WITH",
        OneOf("ROLLUP", "CUBE"),
    )


class HavingClauseSegment(BaseSegment):
    """A `HAVING` clause like in `SELECT`.

    Overriding ANSI to remove greedy terminator
    """

    type = "having_clause"
    match_grammar = Sequence(
        "HAVING",
        Indent,
        OptionallyBracketed(Ref("ExpressionSegment")),
        Dedent,
    )


class QualifyClauseSegment(BaseSegment):
    """A `QUALIFY` clause like in `SELECT`.

    Microsoft Fabric Data Warehouse supports this clause between `HAVING`
    and `ORDER BY`.

    https://learn.microsoft.com/en-us/sql/t-sql/queries/select-qualify-clause-transact-sql
    """

    type = "qualify_clause"
    match_grammar = Sequence(
        "QUALIFY",
        Indent,
        OptionallyBracketed(Ref("ExpressionSegment")),
        Dedent,
    )


class OrderByClauseSegment(BaseSegment):
    """A `ORDER BY` clause like in `SELECT`.

    Overriding ANSI to remove Greedy logic which assumes statements have been
    delimited
    """

    type = "orderby_clause"
    match_grammar = Sequence(
        "ORDER",
        "BY",
        Indent,
        Delimited(
            Sequence(
                OneOf(
                    Ref("ColumnReferenceSegment"),
                    # Can `ORDER BY 1`
                    Ref("NumericLiteralSegment"),
                    # Can order by an expression
                    Ref("ExpressionSegment"),
                ),
                OneOf("ASC", "DESC", optional=True),
            ),
            terminators=[Ref("OffsetClauseSegment")],
        ),
        Sequence(
            Ref("OffsetClauseSegment"),
            Ref("FetchClauseSegment", optional=True),
            optional=True,
        ),
        Dedent,
    )


class OffsetClauseSegment(BaseSegment):
    """OFFSET clause as in a SELECT statement."""

    type = "offset_clause"

    match_grammar = Sequence(
        "OFFSET",
        OneOf(
            Ref("NumericLiteralSegment"),
            Ref("ExpressionSegment"),
        ),
        OneOf("ROW", "ROWS"),
    )


class RenameStatementSegment(BaseSegment):
    """`RENAME` statement.

    https://docs.microsoft.com/en-us/sql/t-sql/statements/rename-transact-sql
    Azure Synapse Analytics-specific.
    """

    type = "rename_statement"
    match_grammar = Sequence(
        "RENAME",
        "OBJECT",
        Ref("ObjectReferenceSegment"),
        "TO",
        Ref("SingleIdentifierGrammar"),
    )


class UpdateStatementSegment(BaseSegment):
    """An `Update` statement.

    UPDATE <table name> SET <set clause list> [ WHERE <search condition> ]
    Overriding ANSI in order to allow for PostTableExpressionGrammar (table hints)

    https://learn.microsoft.com/en-us/sql/t-sql/queries/update-transact-sql
    """

    type = "update_statement"
    match_grammar = Sequence(
        "UPDATE",
        Ref("TopPercentGrammar", optional=True),
        Indent,
        OneOf(
            Ref("TableReferenceSegment"),
            Ref("AliasedTableReferenceGrammar"),
            Ref("OpenQuerySegment"),
        ),
        Ref("PostTableExpressionGrammar", optional=True),
        Dedent,
        Ref("SetClauseListSegment"),
        Ref("OutputClauseSegment", optional=True),
        Ref("FromClauseSegment", optional=True),
        OneOf(
            Ref("WhereClauseSegment"),
            Ref("WhereCurrentOfCursorSegment"),
            optional=True,
        ),
        Ref("OptionClauseSegment", optional=True),
    )


class SetClauseListSegment(BaseSegment):
    """set clause list.

    Overriding ANSI to remove Delimited
    """

    type = "set_clause_list"
    match_grammar = Sequence(
        "SET",
        Indent,
        Ref("SetClauseSegment"),
        AnyNumberOf(
            Ref("CommaSegment"),
            Ref("SetClauseSegment"),
        ),
        Dedent,
    )


class SetClauseSegment(BaseSegment):
    """Set clause.

    Overriding ANSI to allow for ExpressionSegment on the right
    """

    type = "set_clause"

    match_grammar = Sequence(
        Ref("ColumnReferenceSegment"),
        Ref("AssignmentOperatorSegment"),
        Ref("ExpressionSegment"),
    )


class SetContextInfoSegment(BaseSegment):
    """SET CONTEXT_INFO Statement.

    https://learn.microsoft.com/en-us/sql/t-sql/statements/set-context-info-transact-sql
    """

    type = "set_context_info_statement"
    match_grammar = Sequence(
        "SET",
        "CONTEXT_INFO",
        OneOf(
            Ref("HexadecimalLiteralSegment"),
            Ref("ParameterNameSegment"),
        ),
    )


class SetLanguageStatementSegment(BaseSegment):
    """A `SET LANGUAGE` statement.

    https://learn.microsoft.com/en-us/sql/t-sql/statements/set-language-transact-sql
    """

    type = "set_language_statement"
    match_grammar = Sequence(
        "SET",
        "LANGUAGE",
        # A language is given as a string, N'...' included, a variable, or a
        # name in any spelling, as in Microsoft's parser (a general SET
        # command whose value is a literal or an identifier).
        OneOf(
            Ref("QuotedLiteralSegmentOptWithN"),
            Ref("ParameterNameSegment"),
            Ref("BracketedIdentifierSegment"),
            Ref("QuotedIdentifierSegment"),
            Ref("NakedIdentifierSegment"),
        ),
    )


class PrintStatementSegment(BaseSegment):
    """PRINT statement segment."""

    type = "print_statement"
    match_grammar = Sequence(
        "PRINT",
        Ref("ExpressionSegment"),
    )


class LinenoStatementSegment(BaseSegment):
    """LINENO statement segment.

    https://learn.microsoft.com/en-us/sql/t-sql/language-elements/lineno-transact-sql
    """

    type = "lineno_statement"
    match_grammar = Sequence(
        "LINENO",
        Ref("NumericLiteralSegment"),
    )


class OptionClauseSegment(BaseSegment):
    """Query Hint clause.

    https://docs.microsoft.com/en-us/sql/t-sql/queries/hints-transact-sql-query
    """

    type = "option_clause"
    match_grammar = Sequence(
        "OPTION",
        Bracketed(
            Delimited(Ref("QueryHintSegment")),
        ),
    )


class QueryHintSegment(BaseSegment):
    """Query Hint segment.

    https://docs.microsoft.com/en-us/sql/t-sql/queries/hints-transact-sql-query
    """

    type = "query_hint_segment"
    match_grammar = OneOf(
        Sequence(  # Azure Synapse Analytics specific
            "LABEL",
            Ref("EqualsSegment"),
            Ref("QuotedLiteralSegmentOptWithN"),
        ),
        Sequence(
            OneOf("HASH", "ORDER"),
            "GROUP",
        ),
        Sequence(OneOf("MERGE", "HASH", "CONCAT"), "UNION"),
        Sequence(OneOf("LOOP", "MERGE", "HASH"), "JOIN"),
        Sequence("EXPAND", "VIEWS"),
        Sequence(
            OneOf(
                "FAST",
                "MAXDOP",
                "MAXRECURSION",
                "QUERYTRACEON",
                Sequence(
                    OneOf(
                        "MAX_GRANT_PERCENT",
                        "MIN_GRANT_PERCENT",
                    ),
                    Ref("EqualsSegment"),
                ),
            ),
            Ref("NumericLiteralSegment"),
        ),
        Sequence("FORCE", "ORDER"),
        Sequence(
            OneOf("FORCE", "DISABLE"),
            OneOf("EXTERNALPUSHDOWN", "SCALEOUTEXECUTION"),
        ),
        Sequence(
            OneOf(
                "KEEP",
                "KEEPFIXED",
                "ROBUST",
            ),
            "PLAN",
        ),
        "IGNORE_NONCLUSTERED_COLUMNSTORE_INDEX",
        "NO_PERFORMANCE_SPOOL",
        Sequence(
            "OPTIMIZE",
            "FOR",
            OneOf(
                "UNKNOWN",
                Bracketed(
                    Ref("ParameterNameSegment"),
                    OneOf(
                        "UNKNOWN", Sequence(Ref("EqualsSegment"), Ref("LiteralGrammar"))
                    ),
                    AnyNumberOf(
                        Ref("CommaSegment"),
                        Ref("ParameterNameSegment"),
                        OneOf(
                            "UNKNOWN",
                            Sequence(Ref("EqualsSegment"), Ref("LiteralGrammar")),
                        ),
                    ),
                ),
            ),
        ),
        Sequence("PARAMETERIZATION", OneOf("SIMPLE", "FORCED")),
        "RECOMPILE",
        Sequence(
            "USE",
            "HINT",
            Bracketed(
                Ref("QuotedLiteralSegment"),
                AnyNumberOf(Ref("CommaSegment"), Ref("QuotedLiteralSegment")),
            ),
        ),
        Sequence(
            "USE",
            "PLAN",
            Ref("QuotedLiteralSegmentOptWithN"),
        ),
        Sequence(
            "TABLE",
            "HINT",
            Ref("ObjectReferenceSegment"),
            Delimited(Ref("TableHintSegment")),
        ),
    )


class PostTableExpressionGrammar(BaseSegment):
    """Table Hint clause.  Overloading the PostTableExpressionGrammar to implement.

    https://docs.microsoft.com/en-us/sql/t-sql/queries/hints-transact-sql-table
    """

    type = "post_table_expression"
    match_grammar = Sequence(
        Sequence("WITH", optional=True),
        Bracketed(
            Ref("TableHintSegment"),
            AnyNumberOf(
                Ref("CommaSegment"),
                Ref("TableHintSegment"),
            ),
        ),
    )


class TableHintSegment(BaseSegment):
    """Table Hint segment.

    https://docs.microsoft.com/en-us/sql/t-sql/queries/hints-transact-sql-table
    """

    type = "query_hint_segment"
    match_grammar = OneOf(
        "NOEXPAND",
        Sequence(
            "INDEX",
            Bracketed(
                Delimited(
                    OneOf(Ref("IndexReferenceSegment"), Ref("NumericLiteralSegment")),
                ),
            ),
        ),
        Sequence(
            "INDEX",
            Ref("EqualsSegment"),
            OptionallyBracketed(
                OneOf(Ref("IndexReferenceSegment"), Ref("NumericLiteralSegment"))
            ),
        ),
        "KEEPIDENTITY",
        "KEEPDEFAULTS",
        Sequence(
            "FORCESEEK",
            Bracketed(
                Ref("IndexReferenceSegment"),
                Bracketed(
                    Ref("SingleIdentifierGrammar"),
                    AnyNumberOf(Ref("CommaSegment"), Ref("SingleIdentifierGrammar")),
                ),
                optional=True,
            ),
        ),
        "FORCESCAN",
        "HOLDLOCK",
        "IGNORE_CONSTRAINTS",
        "IGNORE_TRIGGERS",
        "NOLOCK",
        "NOWAIT",
        "PAGLOCK",
        "READCOMMITTED",
        "READCOMMITTEDLOCK",
        "READPAST",
        "READUNCOMMITTED",
        "REPEATABLEREAD",
        "ROWLOCK",
        "SERIALIZABLE",
        "SNAPSHOT",
        Sequence(
            "SPATIAL_WINDOW_MAX_CELLS",
            Ref("EqualsSegment"),
            Ref("NumericLiteralSegment"),
        ),
        "TABLOCK",
        "TABLOCKX",
        "UPDLOCK",
        "XLOCK",
    )


class SetOperatorSegment(BaseSegment):
    """A set operator such as Union, Except or Intersect.

    Override ANSI to remove TSQL non-keyword MINUS.
    """

    type = "set_operator"
    match_grammar = OneOf(
        Sequence("UNION", OneOf("DISTINCT", "ALL", optional=True)),
        "INTERSECT",
        "EXCEPT",
    )


class SetExpressionSegment(BaseSegment):
    """A set expression with either Union, Minus, Except or Intersect.

    Overriding ANSI to include FOR and OPTION clauses.
    """

    type = "set_expression"
    # match grammar
    match_grammar = Sequence(
        Ref("NonSetSelectableGrammar"),
        AnyNumberOf(
            Sequence(
                Ref("SetOperatorSegment"),
                Ref("NonSetSelectableGrammar"),
            ),
            min_times=1,
        ),
        Ref("OrderByClauseSegment", optional=True),
        Ref("SelectTrailingClausesGrammar", optional=True),
    )


class CursorSetExpressionSegment(BaseSegment):
    """A cursor set expression with UNION, INTERSECT, or EXCEPT."""

    type = "set_expression"
    match_grammar = Sequence(
        Ref("CursorNonSetSelectableGrammar"),
        AnyNumberOf(
            Sequence(
                Ref("SetOperatorSegment"),
                Ref("CursorNonSetSelectableGrammar"),
            ),
            min_times=1,
        ),
        Ref("OrderByClauseSegment", optional=True),
        Ref("CursorSelectTrailingClausesGrammar", optional=True),
    )


class ForClauseSegment(BaseSegment):
    """A For Clause segment for TSQL.

    This is used to format results into XML or JSON
    """

    type = "for_clause"

    _common_directives_for_xml = AnyNumberOf(
        Sequence(
            "BINARY",
            "BASE64",
        ),
        "TYPE",
        Sequence(
            "ROOT",
            Bracketed(
                Ref("LiteralGrammar"),
                optional=True,
            ),
        ),
        optional=True,
    )

    _elements = Sequence("ELEMENTS", OneOf("XSINIL", "ABSENT", optional=True))

    match_grammar = Sequence(
        "FOR",
        OneOf(
            "BROWSE",
            Sequence(
                "JSON",
                Indent,
                Delimited(
                    OneOf(
                        "AUTO",
                        "PATH",
                    ),
                    Sequence(
                        "ROOT",
                        Bracketed(
                            Ref("LiteralGrammar"),
                            optional=True,
                        ),
                        optional=True,
                    ),
                    Ref.keyword("INCLUDE_NULL_VALUES", optional=True),
                    Ref.keyword("WITHOUT_ARRAY_WRAPPER", optional=True),
                ),
                Dedent,
            ),
            Sequence(
                "XML",
                Indent,
                OneOf(
                    Delimited(
                        Sequence(
                            "PATH",
                            Bracketed(
                                Ref("LiteralGrammar"),
                                optional=True,
                            ),
                        ),
                        _common_directives_for_xml,
                        _elements,
                    ),
                    Delimited(
                        "EXPLICIT",
                        _common_directives_for_xml,
                        Ref.keyword("XMLDATA", optional=True),
                    ),
                    Delimited(
                        OneOf(
                            "AUTO",
                            Sequence(
                                "RAW",
                                Bracketed(
                                    Ref("LiteralGrammar"),
                                    optional=True,
                                ),
                            ),
                        ),
                        _common_directives_for_xml,
                        _elements,
                        Sequence(
                            OneOf(
                                "XMLDATA",
                                Sequence(
                                    "XMLSCHEMA",
                                    Bracketed(
                                        Ref("LiteralGrammar"),
                                        optional=True,
                                    ),
                                ),
                            ),
                            optional=True,
                        ),
                    ),
                ),
                Dedent,
            ),
        ),
    )


class CursorForClauseSegment(BaseSegment):
    """A FOR clause allowed in cursor SELECT statements.

    Cursor declarations disallow FOR BROWSE but still allow FOR XML and FOR JSON.
    """

    type = "for_clause"
    match_grammar = Sequence(
        "FOR",
        OneOf(
            Sequence(
                "JSON",
                Indent,
                Delimited(
                    OneOf(
                        "AUTO",
                        "PATH",
                    ),
                    Sequence(
                        "ROOT",
                        Bracketed(
                            Ref("LiteralGrammar"),
                            optional=True,
                        ),
                        optional=True,
                    ),
                    Ref.keyword("INCLUDE_NULL_VALUES", optional=True),
                    Ref.keyword("WITHOUT_ARRAY_WRAPPER", optional=True),
                ),
                Dedent,
            ),
            Sequence(
                "XML",
                Indent,
                OneOf(
                    Delimited(
                        Sequence(
                            "PATH",
                            Bracketed(
                                Ref("LiteralGrammar"),
                                optional=True,
                            ),
                        ),
                        ForClauseSegment._common_directives_for_xml,
                        ForClauseSegment._elements,
                    ),
                    Delimited(
                        "EXPLICIT",
                        ForClauseSegment._common_directives_for_xml,
                        Ref.keyword("XMLDATA", optional=True),
                    ),
                    Delimited(
                        OneOf(
                            "AUTO",
                            Sequence(
                                "RAW",
                                Bracketed(
                                    Ref("LiteralGrammar"),
                                    optional=True,
                                ),
                            ),
                        ),
                        ForClauseSegment._common_directives_for_xml,
                        ForClauseSegment._elements,
                        Sequence(
                            OneOf(
                                "XMLDATA",
                                Sequence(
                                    "XMLSCHEMA",
                                    Bracketed(
                                        Ref("LiteralGrammar"),
                                        optional=True,
                                    ),
                                ),
                            ),
                            optional=True,
                        ),
                    ),
                ),
                Dedent,
            ),
        ),
    )


class ExecuteOptionSegment(BaseSegment):
    """An option for EXEC/EXECUTE WITH clause."""

    type = "execute_option"

    _result_sets_definition = OneOf(
        # ( { column_name data_type [ COLLATE collation_name ]
        # [ NULL | NOT NULL ] } [,...n ] )
        Bracketed(
            Delimited(
                Sequence(
                    Ref("ColumnReferenceSegment"),
                    Ref("DatatypeSegment"),
                    Sequence(
                        "COLLATE",
                        Ref("ObjectReferenceSegment"),
                        optional=True,
                    ),
                    OneOf("NULL", Sequence("NOT", "NULL"), optional=True),
                ),
            )
        ),
        # AS OBJECT [ db_name . [ schema_name ] . | schema_name . ]
        # {table_name | view_name | table_valued_function_name }
        Sequence(
            "AS",
            "OBJECT",
            Sequence(
                Ref("SingleIdentifierGrammar", optional=True),
                Ref("SingleIdentifierGrammar"),
                optional=True,
            ),
            Ref("ObjectReferenceSegment"),
        ),
        # AS TYPE [ schema_name.]table_type_name
        Sequence(
            "AS",
            "TYPE",
            Sequence(
                Ref("ObjectReferenceSegment"),
                Ref("DotSegment"),
                optional=True,
            ),
            Ref("ObjectReferenceSegment"),
        ),
        # AS FOR XML
        Sequence("AS", "FOR", "XML"),
    )

    match_grammar = OneOf(
        "RECOMPILE",
        Sequence("RESULT", "SETS", "UNDEFINED"),
        Sequence("RESULT", "SETS", "NONE"),
        Sequence(
            "RESULT",
            "SETS",
            Bracketed(
                Delimited(_result_sets_definition),
            ),
        ),
    )


class LoginUserSegment(BaseSegment):
    """A `LOGIN` or `USER` segment.

    This is used in the EXECUTE statement to specify the login or user context.
    """

    type = "login_user_segment"
    match_grammar = Sequence(
        "AS",
        OneOf("LOGIN", "USER"),
        Ref("RawEqualsSegment"),
        Ref("QuotedLiteralSegment"),
    )


class ExecuteScriptSegment(BaseSegment):
    """`EXECUTE` statement.

    Matching segment name and type from exasol.
    https://docs.microsoft.com/en-us/sql/t-sql/language-elements/execute-transact-sql
    """

    # Execute a stored procedure or function
    _execute_stored_procedure_or_function = Sequence(
        # [ @return_status = ]
        Sequence(
            Ref("ParameterNameSegment"),
            Ref("RawEqualsSegment"),
            optional=True,
        ),
        OneOf(
            # module_name [;number] or @module_name_var
            Sequence(
                Ref("ObjectReferenceSegment"),
                Sequence(
                    Ref("SemicolonSegment"),
                    Ref("NumericLiteralSegment"),
                    optional=True,
                ),
            ),
            Ref("ParameterNameSegment"),
        ),
        # Parameter list (optional, comma-separated)
        Indent,
        AnyNumberOf(
            Delimited(
                Sequence(
                    Sequence(
                        Ref("ParameterNameSegment"),
                        Ref("EqualsSegment"),
                        optional=True,
                    ),
                    OneOf(
                        Ref("ExpressionSegment"),
                        Sequence(
                            Ref("ParameterNameSegment"),
                            Sequence("OUTPUT", optional=True),
                        ),
                        "DEFAULT",
                    ),
                )
            )
        ),
        Dedent,
        Sequence(
            "WITH",
            Ref("ExecuteOptionSegment"),
            optional=True,
        ),
    )

    # Execute a character string
    _execute_a_characters_string = Sequence(
        Bracketed(
            Delimited(
                OneOf(
                    Ref("ParameterNameSegment"),
                    Ref("QuotedLiteralSegmentOptWithN"),
                ),
                delimiter=Ref("PlusSegment"),
            )
        ),
        Ref("LoginUserSegment", optional=True),
        Sequence(
            "WITH",
            Ref("ExecuteOptionSegment"),
            optional=True,
        ),
    )

    #  Execute a pass-through command against a linked server
    _execute_pass_through_command = Sequence(
        Bracketed(
            Delimited(
                OneOf(
                    Ref("ParameterNameSegment"),
                    Ref("QuotedLiteralSegmentOptWithN"),
                ),
                delimiter=Ref("PlusSegment"),
            ),
            # Optional: , { value | @variable [ OUTPUT ] } [,...n]
            Sequence(
                Ref("CommaSegment"),
                Delimited(
                    Sequence(
                        OneOf(
                            Ref("ExpressionSegment"),
                            Ref("ParameterNameSegment"),
                        ),
                        Sequence("OUTPUT", optional=True),
                    ),
                ),
                optional=True,
            ),
        ),
        # Optional: [ AS { LOGIN | USER } = ' name ' ]
        Ref("LoginUserSegment", optional=True),
        # Optional: [ AT linked_server_name ]
        # Optional: [ AT DATA_SOURCE data_source_name ]
        Sequence(
            "AT",
            Sequence("DATA_SOURCE", optional=True),
            Ref("ObjectReferenceSegment"),
            optional=True,
        ),
    )

    type = "execute_script_statement"
    match_grammar = Sequence(
        OneOf("EXEC", "EXECUTE", optional=True),
        OneOf(
            _execute_stored_procedure_or_function,
            _execute_a_characters_string,
            _execute_pass_through_command,
        ),
    )


class CreateSchemaStatementSegment(BaseSegment):
    """A `CREATE SCHEMA` statement.

    Overriding ANSI to allow for AUTHORIZATION clause
    https://docs.microsoft.com/en-us/sql/t-sql/statements/create-schema-transact-sql

    Not yet implemented: proper schema_element parsing.
    Once we have an AccessStatementSegment that works for TSQL, this definition should
    be tweaked to include schema elements.
    """

    type = "create_schema_statement"
    match_grammar = Sequence(
        "CREATE",
        "SCHEMA",
        Ref("SchemaReferenceSegment"),
        Sequence(
            "AUTHORIZATION",
            Ref("RoleReferenceSegment"),
            optional=True,
        ),
    )


class AlterSchemaStatementSegment(BaseSegment):
    """An `ALTER SCHEMA` statement.

    https://learn.microsoft.com/en-us/sql/t-sql/statements/alter-schema-transact-sql
    """

    type = "alter_schema_statement"
    match_grammar = Sequence(
        "ALTER",
        "SCHEMA",
        Ref("SchemaReferenceSegment"),
        "TRANSFER",
        Sequence(
            OneOf(
                "OBJECT",
                "TYPE",
                Sequence("XML", "SCHEMA", "COLLECTION"),
            ),
            Ref("CastOperatorSegment"),
            optional=True,
        ),
        Ref("ObjectReferenceSegment"),
    )


class MergeStatementSegment(ansi.MergeStatementSegment):
    """Contains dialect specific `MERGE` statement."""

    type = "merge_statement"

    match_grammar = Sequence(
        Ref("MergeIntoLiteralGrammar"),
        Indent,
        Ref("TableReferenceSegment"),
        Sequence(
            "WITH",
            Bracketed(
                Delimited(
                    Ref("TableHintSegment", optional=True),
                )
            ),
            optional=True,
        ),
        Ref("AliasExpressionSegment", optional=True, exclude=Ref.keyword("USING")),
        Dedent,
        "USING",
        Indent,
        OneOf(
            Ref("TableReferenceSegment"),
            Ref("AliasedTableReferenceGrammar"),
            Sequence(
                Bracketed(
                    Ref("SelectableGrammar"),
                ),
                Ref("AliasExpressionSegment", optional=True),
            ),
            Sequence(
                Ref("TableExpressionSegment"),
                Ref("AliasExpressionSegment", optional=True),
            ),
        ),
        Dedent,
        Conditional(Indent, indented_using_on=True),
        Ref("JoinOnConditionSegment"),
        Conditional(Dedent, indented_using_on=True),
        Ref("MergeMatchSegment"),
    )


class MergeMatchSegment(BaseSegment):
    """Contains dialect specific merge operations."""

    type = "merge_match"
    match_grammar = Sequence(
        AnyNumberOf(
            Ref("MergeMatchedClauseSegment"),
            Ref("MergeNotMatchedClauseSegment"),
            min_times=1,
        ),
        Ref("OutputClauseSegment", optional=True),
        Ref("OptionClauseSegment", optional=True),
    )


class MergeMatchedClauseSegment(BaseSegment):
    """The `WHEN MATCHED` clause within a `MERGE` statement."""

    type = "merge_when_matched_clause"

    match_grammar = Sequence(
        "WHEN",
        "MATCHED",
        Sequence(
            "AND",
            Ref("ExpressionSegment"),
            optional=True,
        ),
        Indent,
        "THEN",
        OneOf(
            Ref("MergeUpdateClauseSegment"),
            Ref("MergeDeleteClauseSegment"),
        ),
        Dedent,
    )


class MergeNotMatchedClauseSegment(BaseSegment):
    """The `WHEN NOT MATCHED` clause within a `MERGE` statement."""

    type = "merge_when_not_matched_clause"

    match_grammar = OneOf(
        Sequence(
            "WHEN",
            "NOT",
            "MATCHED",
            Sequence("BY", "TARGET", optional=True),
            Sequence("AND", Ref("ExpressionSegment"), optional=True),
            Indent,
            "THEN",
            Ref("MergeInsertClauseSegment"),
            Dedent,
        ),
        Sequence(
            "WHEN",
            "NOT",
            "MATCHED",
            "BY",
            "SOURCE",
            Sequence("AND", Ref("ExpressionSegment"), optional=True),
            Indent,
            "THEN",
            OneOf(
                Ref("MergeUpdateClauseSegment"),
                Ref("MergeDeleteClauseSegment"),
            ),
            Dedent,
        ),
    )


class MergeInsertClauseSegment(BaseSegment):
    """`INSERT` clause within the `MERGE` statement."""

    type = "merge_insert_clause"
    match_grammar = Sequence(
        "INSERT",
        Indent,
        Ref("BracketedColumnReferenceListGrammar", optional=True),
        Dedent,
        "VALUES",
        Indent,
        OneOf(
            Bracketed(
                Delimited(
                    AnyNumberOf(
                        Ref("ExpressionSegment"),
                    ),
                ),
            ),
            Sequence(
                "DEFAULT",
                "VALUES",
            ),
        ),
        Dedent,
    )


class OutputClauseSegment(BaseSegment):
    """OUTPUT Clause used within DELETE, INSERT, UPDATE, MERGE.

    https://learn.microsoft.com/en-us/sql/t-sql/queries/output-clause-transact-sql
    """

    type = "output_clause"
    match_grammar = Sequence(
        "OUTPUT",
        Indent,
        Delimited(
            Sequence(
                OneOf(
                    # { DELETED | INSERTED | from_table_name } . { * | column_name }
                    Sequence(
                        OneOf(
                            "DELETED",
                            "INSERTED",
                            Ref("SingleIdentifierGrammar"),
                        ),
                        Ref("DotSegment"),
                        OneOf(
                            Ref("WildcardIdentifierSegment"),
                            Ref("SingleIdentifierGrammar"),
                        ),
                    ),
                    # $action (for MERGE statements) - special literal
                    Ref("ActionParameterSegment"),
                    # scalar_expression (fallback for everything else)
                    Ref("ExpressionSegment"),
                ),
                # [ [ AS ] column_alias_identifier ]
                Ref("LabelSafeAliasExpressionGrammar", optional=True),
            ),
            terminators=[Ref.keyword("INTO"), Ref.keyword("FROM")],
        ),
        Dedent,
        Sequence(
            "INTO",
            Indent,
            # @table_variable | output_table
            OneOf(
                Ref("ParameterNameSegment"),
                Ref("TableReferenceSegment"),
            ),
            # [ ( column_list ) ]
            Ref("BracketedColumnReferenceListGrammar", optional=True),
            Dedent,
            optional=True,
        ),
    )


class ThrowStatementSegment(BaseSegment):
    """A THROW statement.

    https://docs.microsoft.com/en-us/sql/t-sql/language-elements/throw-transact-sql
    """

    type = "throw_statement"
    match_grammar = Sequence(
        "THROW",
        Sequence(
            OneOf(
                # error_number
                Ref("NumericLiteralSegment"),
                Ref("ParameterNameSegment"),
            ),
            Ref("CommaSegment"),
            OneOf(
                # message
                Ref("QuotedLiteralSegment"),
                Ref("QuotedLiteralSegmentWithN"),
                Ref("ParameterNameSegment"),
            ),
            Ref("CommaSegment"),
            OneOf(
                # state
                Ref("NumericLiteralSegment"),
                Ref("ParameterNameSegment"),
            ),
            optional=True,
        ),
    )


class RaiserrorStatementSegment(BaseSegment):
    """RAISERROR statement.

    https://docs.microsoft.com/en-us/sql/t-sql/language-elements/raiserror-transact-sql
    """

    type = "raiserror_statement"
    match_grammar = Sequence(
        "RAISERROR",
        Bracketed(
            Delimited(
                OneOf(
                    Ref("NumericLiteralSegment"),  # msg_id
                    Ref("QuotedLiteralSegment"),  # msg_str
                    Ref("QuotedLiteralSegmentWithN"),  # msg_str
                    Ref("ParameterNameSegment"),  # @local_variable
                ),
                Sequence(
                    Ref("CommaSegment"),
                    Ref("NumericLiteralSegment"),  # severity
                    Ref("CommaSegment"),
                    Ref("NumericLiteralSegment"),  # state
                ),
                # [ , argument [ , ...n ] ]
                AnyNumberOf(
                    Ref("CommaSegment"),
                    Ref("ExpressionSegment"),
                ),
            ),
        ),
        Sequence(
            "WITH",
            Delimited(
                "LOG",
                "NOWAIT",
                "SETERROR",
            ),
            optional=True,
        ),
    )


class GotoStatement(BaseSegment):
    """GOTO statement.

    https://docs.microsoft.com/en-us/sql/t-sql/language-elements/goto-transact-sql
    """

    type = "goto_statement"
    match_grammar = Sequence("GOTO", Ref("SingleIdentifierGrammar"))


class ExecuteAsClause(BaseSegment):
    """EXECUTE AS Clause.

    https://learn.microsoft.com/en-us/sql/t-sql/statements/execute-as-clause-transact-sql
    """

    type = "execute_as_clause"
    match_grammar = Sequence(
        "EXECUTE",
        "AS",
        Ref("SingleQuotedIdentifierSegment"),
    )


class CreateTriggerStatementSegment(BaseSegment):
    """Create Trigger Statement.

    https://docs.microsoft.com/en-us/sql/t-sql/statements/create-trigger-transact-sql
    """

    type = "create_trigger"

    match_grammar: Matchable = Sequence(
        "CREATE",
        Sequence("OR", "ALTER", optional=True),
        "TRIGGER",
        Ref("TriggerReferenceSegment"),
        "ON",
        OneOf(
            Ref("TableReferenceSegment"),
            Sequence("ALL", "SERVER"),
            "DATABASE",
        ),
        Sequence(
            "WITH",
            AnySetOf(
                # NOTE: Technically, ENCRYPTION can't be combined with the other two,
                # but this slightly more generous parsing is ok for SQLFluff.
                Ref.keyword("ENCRYPTION"),
                Ref.keyword("NATIVE_COMPILATION"),
                Ref.keyword("SCHEMABINDING"),
            ),
            Ref("ExecuteAsClause", optional=True),
            optional=True,
        ),
        OneOf(
            Sequence("FOR", Delimited(Ref("SingleIdentifierGrammar"), optional=True)),
            "AFTER",
            Sequence("INSTEAD", "OF"),
            optional=True,
        ),
        Delimited(
            "INSERT",
            "UPDATE",
            "DELETE",
            optional=True,
        ),
        Sequence("WITH", "APPEND", optional=True),
        Sequence("NOT", "FOR", "REPLICATION", optional=True),
        "AS",
        Ref("OneOrMoreStatementsGrammar"),
        # TODO: EXTERNAL NAME
    )


class DropTriggerStatementSegment(BaseSegment):
    """Drop Trigger Statement.

    https://docs.microsoft.com/en-us/sql/t-sql/statements/drop-trigger-transact-sql
    """

    type = "drop_trigger"

    match_grammar: Matchable = Sequence(
        "DROP",
        "TRIGGER",
        Ref("IfExistsGrammar", optional=True),
        Delimited(Ref("TriggerReferenceSegment")),
        Sequence("ON", OneOf("DATABASE", Sequence("ALL", "SERVER")), optional=True),
    )


class DisableTriggerStatementSegment(BaseSegment):
    """Disable Trigger Statement.

    https://docs.microsoft.com/en-us/sql/t-sql/statements/disable-trigger-transact-sql
    """

    type = "disable_trigger"

    match_grammar: Matchable = Sequence(
        "DISABLE",
        "TRIGGER",
        OneOf(
            Delimited(Ref("TriggerReferenceSegment")),
            "ALL",
        ),
        Sequence(
            "ON",
            OneOf(Ref("ObjectReferenceSegment"), "DATABASE", Sequence("ALL", "SERVER")),
            optional=True,
        ),
    )


class EnableTriggerStatementSegment(BaseSegment):
    """Enable Trigger Statement.

    https://learn.microsoft.com/en-us/sql/t-sql/statements/enable-trigger-transact-sql
    """

    type = "enable_trigger"

    match_grammar: Matchable = Sequence(
        "ENABLE",
        "TRIGGER",
        OneOf(
            Delimited(Ref("TriggerReferenceSegment")),
            "ALL",
        ),
        Sequence(
            "ON",
            OneOf(Ref("ObjectReferenceSegment"), "DATABASE", Sequence("ALL", "SERVER")),
            optional=True,
        ),
    )


class LabelStatementSegment(BaseSegment):
    """Label Statement, for a GOTO statement.

    https://docs.microsoft.com/en-us/sql/t-sql/language-elements/goto-transact-sql
    """

    type = "label_segment"

    match_grammar: Matchable = Sequence(
        Ref("NakedIdentifierSegment"), Ref("ColonSegment"), allow_gaps=False
    )


class AlterAuthorizationStatementSegment(BaseSegment):
    """alter authorization statement.

    https://docs.microsoft.com/en-us/sql/t-sql/statements/alter-authorization-transact-sql
    """

    type = "alter_authorization_statement"

    match_grammar: Matchable = Sequence(
        "ALTER",
        "AUTHORIZATION",
        "ON",
        Ref("SecurableSegment"),
        "TO",
        OneOf(Ref("RoleReferenceSegment"), Sequence("SCHEMA", "OWNER")),
    )


class SecurableSegment(BaseSegment):
    """Used by GRANT, DENY, REVOKE and ALTER AUTHORIZATION statements."""

    type = "securable_segment"
    match_grammar = Sequence(
        Sequence(
            OneOf(
                "ASSEMBLY",
                Sequence("ASYMMETRIC", "KEY"),
                "CERTIFICATE",
                "DATABASE",
                Sequence("FULLTEXT", "CATALOG"),
                Sequence("FULLTEXT", "STOPLIST"),
                "LOGIN",
                "OBJECT",
                "ROLE",
                "SCHEMA",
                Sequence("SEARCH", "PROPERTY", "LIST"),
                Sequence("SYMMETRIC", "KEY"),
                "TYPE",
                "USER",
                Sequence("XML", "SCHEMA", "COLLECTION"),
            ),
            Ref("CastOperatorSegment"),
            optional=True,
        ),
        Ref("ObjectReferenceSegment"),
    )


class PermissionsSegment(BaseSegment):
    """Permissions segment used by GRANT, DENY and REVOKE statements."""

    type = "permissions_segment"
    match_grammar = Delimited(
        Sequence(
            OneOf(
                Sequence("ADMINISTER", "BULK", "OPERATIONS"),
                Sequence("ADMINISTER", "DATABASE", "BULK", "OPERATIONS"),
                "ALTER",
                Sequence(
                    "ALTER",
                    "ANY",
                    OneOf(
                        Sequence("APPLICATION", "ROLE"),
                        "ASSEMBLY",
                        Sequence("ASYMMETRIC", "KEY"),
                        Sequence("AVAILABILITY", "GROUP"),
                        "CONNECTION",
                        "CREDENTIAL",
                        "CERTIFICATE",
                        Sequence("COLUMN", "ENCRYPTION", "KEY"),
                        Sequence("COLUMN", "MASTER", "KEY", "DEFINITION"),
                        "CONTRACT",
                        "DATABASE",
                        Sequence("DATABASE", "AUDIT"),
                        Sequence("DATABASE", "DDL", "TRIGGER"),
                        Sequence("DATABASE", "EVENT", "NOTIFICATION"),
                        Sequence("DATABASE", "EVENT", "SESSION"),
                        Sequence("DATABASE", "SCOPED", "CONFIGURATION"),
                        "DATASPACE",
                        "ENDPOINT",
                        Sequence("EVENT", "NOTIFICATION"),
                        Sequence("EVENT", "SESSION"),
                        Sequence("EXTERNAL", "DATA", "SOURCE"),
                        Sequence("EXTERNAL", "FILE", "FORMAT"),
                        Sequence("EXTERNAL", "LIBRARY"),
                        Sequence("FULLTEXT", "CATALOG"),
                        Sequence("LINKED", "SERVER"),
                        "LOGIN",
                        "MASK",
                        Sequence("MESSAGE", "TYPE"),
                        Sequence("REMOTE", "SERVICE", "BINDING"),
                        "ROLE",
                        "ROUTE",
                        "SCHEMA",
                        Sequence("SECURITY", "POLICY"),
                        Sequence("SENSITIVITY", "CLASSIFICATION"),
                        Sequence("SERVER", "AUDIT"),
                        Sequence("SERVER", "ROLE"),
                        "SERVICE",
                        Sequence("SYMMETRIC", "KEY"),
                        "USER",
                    ),
                ),
                Sequence("ALTER", "RESOURCES"),
                Sequence("ALTER", "SERVER", "STATE"),
                Sequence("ALTER", "SETTINGS"),
                Sequence("ALTER", "TRACE"),
                "AUTHENTICATE",
                Sequence("AUTHENTICATE", "SERVER"),
                Sequence("BACKUP", "DATABASE"),
                Sequence("BACKUP", "LOG"),
                "CHECKPOINT",
                "CONNECT",
                Sequence("CONNECT", "ANY", "DATABASE"),
                Sequence("CONNECT", "REPLICATION"),
                Sequence("CONNECT", "SQL"),
                "CONTROL",
                Sequence("CONTROL", "SERVER"),
                Sequence(
                    "CREATE",
                    OneOf(
                        "AGGREGATE",
                        Sequence("ANY", "DATABASE"),
                        Sequence("ANY", "EXTERNAL", "LIBRARY"),
                        "ASSEMBLY",
                        Sequence("ASYMMETRIC", "KEY"),
                        Sequence("AVAILABILITY", "GROUP"),
                        "CERTIFICATE",
                        "CONTRACT",
                        "DATABASE",
                        Sequence("DATABASE", "DDL", "EVENT", "NOTIFICATION"),
                        Sequence("DDL", "EVENT", "NOTIFICATION"),
                        "DEFAULT",
                        "ENDPOINT",
                        Sequence("FULLTEXT", "CATALOG"),
                        "FUNCTION",
                        "INTEGRATION",
                        "LOGIN",
                        Sequence("MESSAGE", "TYPE"),
                        "PROCEDURE",
                        "QUEUE",
                        Sequence("REMOTE", "SERVICE", "BINDING"),
                        "ROLE",
                        "ROUTE",
                        "RULE",
                        "SCHEMA",
                        "SEQUENCE",
                        Sequence("SERVER", "ROLE"),
                        "SERVICE",
                        Sequence("SYMMETRIC", "KEY"),
                        "SYNONYM",
                        "TABLE",
                        Sequence("TRACE", "EVENT", "NOTIFICATION"),
                        "TYPE",
                        "USER",
                        "VIEW",
                        "WAREHOUSE",
                        Sequence("XML", "SCHEMA", "COLLECTION"),
                    ),
                ),
                "DELETE",
                "EXECUTE",
                Sequence("EXECUTE", "ANY", "EXTERNAL", "ENDPOINT"),
                Sequence("EXECUTE", "ANY", "EXTERNAL", "SCRIPT"),
                Sequence("EXECUTE", "EXTERNAL", "SCRIPT"),
                Sequence("EXTERNAL", "ACCESS", "ASSEMBLY"),
                "IMPERSONATE",
                Sequence("IMPERSONATE", "ANY", "LOGIN"),
                "INSERT",
                Sequence("KILL", "DATABASE", "CONNECTION"),
                "RECEIVE",
                "REFERENCES",
                "SELECT",
                Sequence("SELECT", "ALL", "USER", "SECURABLES"),
                "SHOWPLAN",
                "SHUTDOWN",
                "SEND",
                Sequence("SUBSCRIBE", "QUERY", "NOTIFICATIONS"),
                Sequence("TAKE", "OWNERSHIP"),
                "UNMASK",
                Sequence("UNSAFE", "ASSEMBLY"),
                "UPDATE",
                Sequence("VIEW", "ANY", "COLUMN", "ENCRYPTION", "KEY", "DEFINITION"),
                Sequence("VIEW", "ANY", "COLUMN", "MASTER", "KEY", "DEFINITION"),
                Sequence("VIEW", "ANY", "DATABASE"),
                Sequence("VIEW", "ANY", "DEFINITION"),
                Sequence("VIEW", "CHANGE", "TRACKING"),
                Sequence("VIEW", "DATABASE", "STATE"),
                Sequence("VIEW", "DEFINITION"),
                Sequence("VIEW", "SERVER", "STATE"),
            ),
            Ref("BracketedColumnReferenceListGrammar", optional=True),
        )
    )


class GrantStatementSegment(BaseSegment):
    """A `GRANT` statement.

    https://docs.microsoft.com/en-us/sql/t-sql/statements/grant-transact-sql
    """

    type = "grant_statement"

    match_grammar: Matchable = Sequence(
        "GRANT",
        OneOf(
            Ref("PermissionsSegment"),
            Sequence("ALL", Ref.keyword("PRIVILEGES", optional=True)),
        ),
        Sequence("ON", Ref("SecurableSegment"), optional=True),
        "TO",
        Delimited(Ref("RoleReferenceSegment"), "PUBLIC"),
        Sequence(
            "WITH",
            "GRANT",
            "OPTION",
            optional=True,
        ),
        Sequence(
            "AS",
            Ref("RoleReferenceSegment"),
            optional=True,
        ),
    )


class DenyStatementSegment(BaseSegment):
    """A `DENY` statement.

    https://docs.microsoft.com/en-us/sql/t-sql/statements/deny-transact-sql
    """

    type = "deny_statement"

    match_grammar: Matchable = Sequence(
        "DENY",
        OneOf(
            Ref("PermissionsSegment"),
            Sequence("ALL", Ref.keyword("PRIVILEGES", optional=True)),
        ),
        Sequence("ON", Ref("SecurableSegment"), optional=True),
        "TO",
        Delimited(Ref("RoleReferenceSegment"), "PUBLIC"),
        Sequence(
            Ref.keyword("CASCADE", optional=True),
            Ref("ObjectReferenceSegment", optional=True),
            optional=True,
        ),
        Sequence(
            "AS",
            Ref("RoleReferenceSegment"),
            optional=True,
        ),
    )


class RevokeStatementSegment(BaseSegment):
    """`REVOKE` statement.

    https://docs.microsoft.com/en-us/sql/t-sql/statements/revoke-transact-sql
    """

    type = "revoke_statement"

    match_grammar: Matchable = Sequence(
        "REVOKE",
        Sequence("GRANT", "OPTION", "FOR", optional=True),
        OneOf(
            Ref("PermissionsSegment"),
            Sequence("ALL", Ref.keyword("PRIVILEGES", optional=True)),
        ),
        Sequence("ON", Ref("SecurableSegment"), optional=True),
        OneOf("TO", "FROM"),
        Delimited(Ref("RoleReferenceSegment"), "PUBLIC"),
        Sequence(
            Ref.keyword("CASCADE", optional=True),
            Ref("ObjectReferenceSegment", optional=True),
            optional=True,
        ),
        Sequence(
            "AS",
            Ref("RoleReferenceSegment"),
            optional=True,
        ),
    )


class CreateTypeStatementSegment(BaseSegment):
    """A `CREATE TYPE` statement.

    https://docs.microsoft.com/en-us/sql/t-sql/statements/create-type-transact-sql
    """

    type = "create_type_statement"
    match_grammar: Matchable = Sequence(
        "CREATE",
        "TYPE",
        Ref("ObjectReferenceSegment"),
        OneOf(
            Sequence(
                "FROM",
                Ref("DatatypeSegment"),
                OneOf("NULL", Sequence("NOT", "NULL"), optional=True),
            ),
            Sequence(
                "AS",
                "TABLE",
                Sequence(
                    Bracketed(
                        Delimited(
                            OneOf(
                                Ref("TableConstraintSegment"),
                                Ref("ColumnDefinitionSegment"),
                                Ref("TableIndexSegment"),
                            ),
                            allow_trailing=True,
                        )
                    ),
                ),
            ),
        ),
    )


class OpenCursorStatementSegment(BaseSegment):
    """An `OPEN` cursor statement.

    https://docs.microsoft.com/en-us/sql/t-sql/language-elements/open-transact-sql
    """

    type = "open_cursor_statement"
    match_grammar: Matchable = Sequence(
        "OPEN",
        Ref("CursorNameGrammar"),
    )


class CloseCursorStatementSegment(BaseSegment):
    """A `CLOSE` cursor statement.

    https://docs.microsoft.com/en-us/sql/t-sql/language-elements/close-transact-sql
    """

    type = "close_cursor_statement"
    match_grammar: Matchable = Sequence(
        "CLOSE",
        Ref("CursorNameGrammar"),
    )


class DeallocateCursorStatementSegment(BaseSegment):
    """A `DEALLOCATE` cursor statement.

    https://docs.microsoft.com/en-us/sql/t-sql/language-elements/deallocate-transact-sql
    """

    type = "deallocate_cursor_statement"
    match_grammar: Matchable = Sequence(
        "DEALLOCATE",
        Ref("CursorNameGrammar"),
    )


class FetchCursorStatementSegment(BaseSegment):
    """A `FETCH` cursor statement.

    https://docs.microsoft.com/en-us/sql/t-sql/language-elements/fetch-transact-sql
    """

    type = "fetch_cursor_statement"
    match_grammar: Matchable = Sequence(
        "FETCH",
        OneOf(
            "NEXT",
            "PRIOR",
            "FIRST",
            "LAST",
            Sequence(
                OneOf("ABSOLUTE", "RELATIVE"),
                OneOf(
                    Sequence(
                        Ref("SignedSegmentGrammar", optional=True),
                        Ref("NumericLiteralSegment"),
                    ),
                    Ref("ParameterNameSegment"),
                ),
            ),
            optional=True,
        ),
        Ref.keyword("FROM", optional=True),
        Indent,
        Ref("CursorNameGrammar"),
        Dedent,
        Sequence(
            "INTO",
            Indent,
            Delimited(Ref("ParameterNameSegment")),
            Dedent,
            optional=True,
        ),
    )


class ConcatSegment(CompositeBinaryOperatorSegment):
    """Concat operator."""

    match_grammar: Matchable = Ref("PlusSegment")


class CreateSynonymStatementSegment(BaseSegment):
    """A `CREATE SYNONYM` statement."""

    type = "create_synonym_statement"
    # https://learn.microsoft.com/en-us/sql/t-sql/statements/create-synonym-transact-sql
    match_grammar: Matchable = Sequence(
        "CREATE",
        "SYNONYM",
        Ref("SynonymReferenceSegment"),
        "FOR",
        Ref("ObjectReferenceSegment"),
    )


class DropSynonymStatementSegment(BaseSegment):
    """A `DROP SYNONYM` statement."""

    type = "drop_synonym_statement"
    # https://learn.microsoft.com/en-us/sql/t-sql/statements/drop-synonym-transact-sql
    match_grammar: Matchable = Sequence(
        "DROP",
        "SYNONYM",
        Ref("IfExistsGrammar", optional=True),
        Ref("SynonymReferenceSegment"),
    )


class SynonymReferenceSegment(ansi.ObjectReferenceSegment):
    """A reference to a synonym.

    A synonym may only (optionally) specify a schema. It may not specify a server
    or database name.
    """

    type = "synonym_reference"
    # match grammar (allow whitespace)
    match_grammar: Matchable = Sequence(
        Ref("SingleIdentifierGrammar"),
        AnyNumberOf(
            Sequence(
                Ref("DotSegment"),
                Ref("SingleIdentifierGrammar", optional=True),
            ),
            min_times=0,
            max_times=1,
        ),
    )


class SamplingExpressionSegment(ansi.SamplingExpressionSegment):
    """Override ANSI to use TSQL TABLESAMPLE expression."""

    type = "sample_expression"
    match_grammar: Matchable = Sequence(
        "TABLESAMPLE",
        Sequence("SYSTEM", optional=True),
        Bracketed(
            Sequence(
                Ref("NumericLiteralSegment"), OneOf("PERCENT", "ROWS", optional=True)
            )
        ),
        Sequence(
            OneOf("REPEATABLE"),
            Bracketed(Ref("NumericLiteralSegment")),
            optional=True,
        ),
    )


class TemporalQuerySegment(ansi.TemporalQuerySegment):
    """A segment that allows Temporal Queries to be run.

    https://learn.microsoft.com/en-us/sql/relational-databases/tables/temporal-tables
    """

    type = "temporal_query"

    match_grammar: Matchable = Sequence(
        "FOR",
        "SYSTEM_TIME",
        OneOf(
            "ALL",
            Sequence(
                "AS",
                "OF",
                OneOf(Ref("QuotedLiteralSegment"), Ref("ParameterNameSegment")),
            ),
            Sequence(
                "FROM",
                OneOf(Ref("QuotedLiteralSegment"), Ref("ParameterNameSegment")),
                "TO",
                OneOf(Ref("QuotedLiteralSegment"), Ref("ParameterNameSegment")),
            ),
            Sequence(
                "BETWEEN",
                OneOf(Ref("QuotedLiteralSegment"), Ref("ParameterNameSegment")),
                "AND",
                OneOf(Ref("QuotedLiteralSegment"), Ref("ParameterNameSegment")),
            ),
            Sequence(
                "CONTAINED",
                "IN",
                Bracketed(
                    Delimited(
                        Ref("QuotedLiteralSegment"),
                    )
                ),
            ),
        ),
    )


class CreateDatabaseScopedCredentialStatementSegment(BaseSegment):
    """A statement to create a database scoped credential.

    https://learn.microsoft.com/en-us/sql/t-sql/statements/create-database-scoped-credential-transact-sql
    """

    type = "create_database_scoped_credential_statement"

    match_grammar: Matchable = Sequence(
        "CREATE",
        "DATABASE",
        "SCOPED",
        "CREDENTIAL",
        Ref("ObjectReferenceSegment"),
        "WITH",
        Ref("CredentialGrammar"),
    )


class CreateCredentialStatementSegment(BaseSegment):
    """A `CREATE CREDENTIAL` statement.

    https://learn.microsoft.com/en-us/sql/t-sql/statements/create-credential-transact-sql
    """

    type = "create_credential_statement"
    match_grammar: Matchable = Sequence(
        "CREATE",
        "CREDENTIAL",
        Ref("ObjectReferenceSegment"),
        "WITH",
        Ref("CredentialGrammar"),
        Sequence(
            "FOR",
            "CRYPTOGRAPHIC",
            "PROVIDER",
            Ref("ObjectReferenceSegment"),
            optional=True,
        ),
    )


class AlterCredentialStatementSegment(BaseSegment):
    """An `ALTER CREDENTIAL` or `ALTER DATABASE SCOPED CREDENTIAL` statement.

    https://learn.microsoft.com/en-us/sql/t-sql/statements/alter-credential-transact-sql
    https://learn.microsoft.com/en-us/sql/t-sql/statements/alter-database-scoped-credential-transact-sql
    """

    type = "alter_credential_statement"
    match_grammar: Matchable = Sequence(
        "ALTER",
        Sequence("DATABASE", "SCOPED", optional=True),
        "CREDENTIAL",
        Ref("ObjectReferenceSegment"),
        "WITH",
        Ref("CredentialGrammar"),
    )


class DropCredentialStatementSegment(BaseSegment):
    """A `DROP CREDENTIAL` or `DROP DATABASE SCOPED CREDENTIAL` statement.

    https://learn.microsoft.com/en-us/sql/t-sql/statements/drop-credential-transact-sql
    https://learn.microsoft.com/en-us/sql/t-sql/statements/drop-database-scoped-credential-transact-sql
    """

    type = "drop_credential_statement"
    match_grammar: Matchable = Sequence(
        "DROP",
        Sequence("DATABASE", "SCOPED", optional=True),
        "CREDENTIAL",
        Ref("ObjectReferenceSegment"),
    )


class CreateExternalDataSourceStatementSegment(BaseSegment):
    """A statement to create an external data source.

    https://learn.microsoft.com/en-us/sql/t-sql/statements/create-external-data-source-transact-sql&tabs=dedicated#syntax
    """

    type = "create_external_data_source_statement"

    match_grammar: Matchable = Sequence(
        "CREATE",
        "EXTERNAL",
        "DATA",
        "SOURCE",
        Ref("ObjectReferenceSegment"),
        "WITH",
        Bracketed(
            Delimited(
                Ref("TableLocationClause"),
                Sequence(
                    "CONNECTION_OPTIONS",
                    Ref("EqualsSegment"),
                    AnyNumberOf(Ref("QuotedLiteralSegmentOptWithN")),
                ),
                Sequence(
                    "CREDENTIAL",
                    Ref("EqualsSegment"),
                    Ref("ObjectReferenceSegment"),
                ),
                Sequence(
                    "PUSHDOWN",
                    Ref("EqualsSegment"),
                    OneOf("ON", "OFF"),
                ),
            ),
        ),
    )


class PeriodSegment(BaseSegment):
    """A `PERIOD FOR SYSTEM_TIME` for `CREATE TABLE` of temporal tables.

    https://docs.microsoft.com/en-us/sql/t-sql/statements/create-table-transact-sql
    https://learn.microsoft.com/en-us/sql/t-sql/statements/create-table-transact-sql#generated-always-as--row--transaction_id--sequence_number----start--end---hidden---not-null-
    """

    type = "period_segment"
    match_grammar = Sequence(
        "PERIOD",
        "FOR",
        "SYSTEM_TIME",
        Bracketed(
            Delimited(
                Ref("ColumnReferenceSegment"),
                Ref("ColumnReferenceSegment"),
            ),
            optional=True,
        ),
    )


class SqlcmdCommandSegment(BaseSegment):
    """A `sqlcmd` command.

    Microsoft allows professional CI/CD deployment through so called 'SQL Database
    Projects'.
    There are proprietary `sqlcmd Commands` that can be part of an SQL file.
    https://learn.microsoft.com/en-us/sql/tools/sqlcmd/sqlcmd-utility#sqlcmd-commands
    """

    type = "sqlcmd_command_segment"

    match_grammar: Matchable = OneOf(
        Sequence(
            Sequence(
                Ref("ColonSegment"),
                Ref("SqlcmdOperatorSegment"),  # `:r`
                allow_gaps=False,
            ),
            Ref("SqlcmdFilePathSegment"),
        ),
        Sequence(
            Sequence(
                Ref("ColonSegment"),
                Ref("SqlcmdOperatorSegment"),  # `:setvar`
                allow_gaps=False,
            ),
            Ref("ObjectReferenceSegment"),
            Ref("CodeSegment"),
        ),
    )


class ExternalFileFormatDelimitedTextFormatOptionClause(BaseSegment):
    """`CREATE EXTERNAL FILE FORMAT` Delimited text `FORMAT_OPTIONS` clause."""

    type = "external_file_delimited_text_format_options_clause"

    match_grammar = OneOf(
        Sequence(
            OneOf(
                "FIELD_TERMINATOR", "STRING_DELIMITER", "DATE_FORMAT", "PARSER_VERSION"
            ),
            Ref("EqualsSegment"),
            Ref("QuotedLiteralSegment"),
        ),
        Sequence(
            "FIRST_ROW",
            Ref("EqualsSegment"),
            Ref("NumericLiteralSegment"),
        ),
        Sequence(
            "USE_TYPE_DEFAULT",
            Ref("EqualsSegment"),
            Ref("BooleanLiteralGrammar"),
        ),
        Sequence(
            "ENCODING",
            Ref("EqualsSegment"),
            Ref("FileEncodingSegment"),
        ),
    )


class ExternalFileFormatDelimitedTextClause(BaseSegment):
    """`CREATE EXTERNAL FILE FORMAT` *Delimited text* clause.

    https://learn.microsoft.com/en-us/sql/t-sql/statements/create-external-file-format-transact-sql&tabs=delimited#syntax
    """

    type = "external_file_delimited_text_clause"

    match_grammar = Delimited(
        Sequence(
            "FORMAT_TYPE",
            Ref("EqualsSegment"),
            "DELIMITEDTEXT",
        ),
        Sequence(
            "FORMAT_OPTIONS",
            Bracketed(
                Delimited(
                    Ref("ExternalFileFormatDelimitedTextFormatOptionClause"),
                ),
            ),
            optional=True,
        ),
        Sequence(
            "DATA_COMPRESSION",
            Ref("EqualsSegment"),
            Ref("FileCompressionSegment"),
            optional=True,
        ),
    )


class ExternalFileFormatRcClause(BaseSegment):
    """`CREATE EXTERNAL FILE FORMAT` *Record Columnar file format (RcFile)* clause.

    https://learn.microsoft.com/en-us/sql/t-sql/statements/create-external-file-format-transact-sql&tabs=rc#syntax
    """

    type = "external_file_rc_clause"

    match_grammar = Delimited(
        Sequence(
            "FORMAT_TYPE",
            Ref("EqualsSegment"),
            "RCFILE",
        ),
        Sequence(
            "SERDE_METHOD",
            Ref("EqualsSegment"),
            Ref("SerdeMethodSegment"),
        ),
        Sequence(
            "DATA_COMPRESSION",
            Ref("EqualsSegment"),
            Ref("FileCompressionSegment"),
            optional=True,
        ),
    )


class ExternalFileFormatOrcClause(BaseSegment):
    """`CREATE EXTERNAL FILE FORMAT` *Optimized Row Columnar (ORC)* format clause.

    https://learn.microsoft.com/en-us/sql/t-sql/statements/create-external-file-format-transact-sql&tabs=orc#syntax
    """

    type = "external_file_orc_clause"

    match_grammar = Delimited(
        Sequence(
            "FORMAT_TYPE",
            Ref("EqualsSegment"),
            "ORC",
        ),
        Sequence(
            "DATA_COMPRESSION",
            Ref("EqualsSegment"),
            Ref("FileCompressionSegment"),
            optional=True,
        ),
    )


class ExternalFileFormatParquetClause(BaseSegment):
    """`CREATE EXTERNAL FILE FORMAT` *PARQUET* format clause.

    https://learn.microsoft.com/en-us/sql/t-sql/statements/create-external-file-format-transact-sql&tabs=parquet#syntax
    """

    type = "external_file_parquet_clause"

    match_grammar = Delimited(
        Sequence(
            "FORMAT_TYPE",
            Ref("EqualsSegment"),
            "PARQUET",
        ),
        Sequence(
            "DATA_COMPRESSION",
            Ref("EqualsSegment"),
            Ref("FileCompressionSegment"),
            optional=True,
        ),
    )


class ExternalFileFormatJsonClause(BaseSegment):
    """`CREATE EXTERNAL FILE FORMAT` *JSON* format clause.

    https://learn.microsoft.com/en-us/sql/t-sql/statements/create-external-file-format-transact-sql&tabs=json#syntax
    """

    type = "external_file_json_clause"

    match_grammar = Delimited(
        Sequence(
            "FORMAT_TYPE",
            Ref("EqualsSegment"),
            "JSON",
        ),
        Sequence(
            "DATA_COMPRESSION",
            Ref("EqualsSegment"),
            Ref("FileCompressionSegment"),
            optional=True,
        ),
    )


class ExternalFileFormatDeltaClause(BaseSegment):
    """`CREATE EXTERNAL FILE FORMAT` *Delta Lake* format clause.

    https://learn.microsoft.com/en-us/sql/t-sql/statements/create-external-file-format-transact-sql&tabs=delta#syntax
    """

    type = "external_file_delta_clause"

    match_grammar = Sequence(
        "FORMAT_TYPE",
        Ref("EqualsSegment"),
        "DELTA",
    )


class CreateExternalFileFormat(BaseSegment):
    """A statement to create an `EXTERNAL FILE FORMAT` object.

    https://learn.microsoft.com/en-us/sql/t-sql/statements/create-external-file-format-transact-sql&tabs=delta#syntax
    """

    type = "create_external_file_format"

    match_grammar: Matchable = Sequence(
        "CREATE",
        "EXTERNAL",
        "FILE",
        "FORMAT",
        Ref("ObjectReferenceSegment"),
        "WITH",
        Bracketed(
            OneOf(
                Ref("ExternalFileFormatDelimitedTextClause"),
                Ref("ExternalFileFormatRcClause"),
                Ref("ExternalFileFormatOrcClause"),
                Ref("ExternalFileFormatParquetClause"),
                Ref("ExternalFileFormatJsonClause"),
                Ref("ExternalFileFormatDeltaClause"),
            ),
        ),
    )


class OpenJsonWithClauseSegment(BaseSegment):
    """A `WITH` clause of an `OPENJSON()` table-valued function.

    https://learn.microsoft.com/en-us/sql/t-sql/functions/openjson-transact-sql#with_clause
    """

    type = "openjson_with_clause"

    match_grammar = Sequence(
        "WITH",
        Bracketed(
            Delimited(
                Sequence(
                    Ref("SingleIdentifierGrammar"),
                    Ref("DatatypeSegment"),
                    Ref("QuotedLiteralSegment", optional=True),  # column_path
                    Sequence(
                        "AS",
                        "JSON",
                        optional=True,
                    ),
                ),
            ),
        ),
    )


class OpenJsonSegment(BaseSegment):
    """An `OPENJSON()` table-valued function.

    https://learn.microsoft.com/en-us/sql/t-sql/functions/openjson-transact-sql#syntax
    """

    type = "openjson_segment"

    match_grammar = Sequence(
        "OPENJSON",
        Ref("OpenJsonFunctionContentsSegment"),
        Ref("OpenJsonWithClauseSegment", optional=True),
    )


class OpenJsonFunctionContentsSegment(BaseSegment):
    """`OPENJSON()` function contents.

    Typed as function contents so that layout rules treat these brackets like
    the brackets of any other function, i.e. `OPENJSON(` rather than
    `OPENJSON (`.
    """

    type = "function_contents"

    match_grammar = Bracketed(
        Ref("ExpressionSegment"),
        Sequence(
            Ref("CommaSegment"),
            Ref("ExpressionSegment"),
            optional=True,
        ),
    )


class ContainstableSegment(BaseSegment):
    """A `CONTAINSTABLE()` table-valued function.

    https://learn.microsoft.com/en-us/sql/relational-databases/system-functions/containstable-transact-sql
    """

    type = "containstable_segment"

    _language_term = OneOf(
        Ref("NumericLiteralSegment"),
        Ref("HexadecimalLiteralSegment"),
        Ref("QuotedLiteralSegmentOptWithN"),
    )

    _column_specification = OneOf(
        Ref("ColumnReferenceSegment"),
        Bracketed(Delimited(Ref("ColumnReferenceSegment"))),
        Ref("StarSegment"),
    )

    _search_condition = OneOf(
        Ref("QuotedLiteralSegmentOptWithN"),
        Ref("ParameterNameSegment"),
    )

    _top_n_by_rank_term = OneOf(
        Ref("NumericLiteralSegment"),
        Ref("ParameterNameSegment"),
    )

    match_grammar = Sequence(
        "CONTAINSTABLE",
        Ref("FullTextTableFunctionContentsSegment"),
    )


class FullTextTableFunctionContentsSegment(BaseSegment):
    """`CONTAINSTABLE()` and `FREETEXTTABLE()` function contents.

    Both functions take the same arguments. Typed as function contents so that
    layout rules treat these brackets like the brackets of any other function,
    i.e. `CONTAINSTABLE(` rather than `CONTAINSTABLE (`.
    """

    type = "function_contents"

    match_grammar = Bracketed(
        Ref("TableReferenceSegment"),
        Ref("CommaSegment"),
        ContainstableSegment._column_specification,
        Ref("CommaSegment"),
        ContainstableSegment._search_condition,
        Sequence(
            Ref("CommaSegment"),
            "LANGUAGE",
            ContainstableSegment._language_term,
            optional=True,
        ),
        Sequence(
            Ref("CommaSegment"),
            ContainstableSegment._top_n_by_rank_term,
            optional=True,
        ),
    )


class FreetexttableSegment(BaseSegment):
    """A `FREETEXTTABLE()` table-valued function.

    https://learn.microsoft.com/en-us/sql/relational-databases/system-functions/freetexttable-transact-sql
    """

    type = "freetexttable_segment"

    match_grammar = Sequence(
        "FREETEXTTABLE",
        Ref("FullTextTableFunctionContentsSegment"),
    )


class FullTextPredicateSegment(BaseSegment):
    """A `CONTAINS()` or `FREETEXT()` full-text predicate.

    https://learn.microsoft.com/en-us/sql/t-sql/queries/contains-transact-sql
    https://learn.microsoft.com/en-us/sql/t-sql/queries/freetext-transact-sql
    """

    type = "fulltext_predicate"

    _language = Sequence(
        Ref("CommaSegment"),
        "LANGUAGE",
        ContainstableSegment._language_term,
        optional=True,
    )

    match_grammar = OneOf(
        Sequence(
            "CONTAINS",
            Ref("ContainsFunctionContentsSegment"),
        ),
        Sequence(
            "FREETEXT",
            Ref("FreetextFunctionContentsSegment"),
        ),
    )


class ContainsFunctionContentsSegment(BaseSegment):
    """`CONTAINS()` predicate contents.

    Typed as function contents so that layout rules treat these brackets like
    the brackets of any other function, i.e. `CONTAINS(` rather than
    `CONTAINS (`.
    """

    type = "function_contents"

    match_grammar = Bracketed(
        OneOf(
            ContainstableSegment._column_specification,
            Sequence(
                "PROPERTY",
                Ref("ContainsPropertyFunctionContentsSegment"),
            ),
        ),
        Ref("CommaSegment"),
        ContainstableSegment._search_condition,
        FullTextPredicateSegment._language,
    )


class ContainsPropertyFunctionContentsSegment(BaseSegment):
    """`PROPERTY()` contents inside a `CONTAINS()` predicate.

    Typed as function contents for the same reason as `CONTAINS()` itself,
    i.e. `PROPERTY(` rather than `PROPERTY (`.
    """

    type = "function_contents"

    match_grammar = Bracketed(
        Ref("ColumnReferenceSegment"),
        Ref("CommaSegment"),
        Ref("QuotedLiteralSegmentOptWithN"),
    )


class FreetextFunctionContentsSegment(BaseSegment):
    """`FREETEXT()` predicate contents.

    Typed as function contents so that layout rules treat these brackets like
    the brackets of any other function, i.e. `FREETEXT(` rather than
    `FREETEXT (`.
    """

    type = "function_contents"

    match_grammar = Bracketed(
        ContainstableSegment._column_specification,
        Ref("CommaSegment"),
        ContainstableSegment._search_condition,
        FullTextPredicateSegment._language,
    )


class OpenQuerySegment(BaseSegment):
    """An `OPENQUERY()` table-valued function.

    https://learn.microsoft.com/en-us/sql/t-sql/functions/openquery-transact-sql#syntax
    """

    type = "openquery_segment"

    match_grammar = Sequence(
        "OPENQUERY",
        Ref("OpenQueryFunctionContentsSegment"),
    )


class OpenQueryFunctionContentsSegment(BaseSegment):
    """`OPENQUERY()` function contents.

    Typed as function contents so that layout rules treat these brackets like
    the brackets of any other function, i.e. `OPENQUERY(` rather than
    `OPENQUERY (`.
    """

    type = "function_contents"

    match_grammar = Bracketed(
        Delimited(
            Ref("ObjectReferenceSegment"),
            Ref("QuotedLiteralSegment"),
        )
    )


class OpenDataSourceSegment(BaseSegment):
    """An `OPENDATASOURCE()` function.

    It takes the place of a linked server name, as the first part of a
    four-part object name.

    https://learn.microsoft.com/en-us/sql/t-sql/functions/opendatasource-transact-sql
    """

    type = "opendatasource_segment"

    match_grammar = Sequence(
        "OPENDATASOURCE",
        Ref("OpenDataSourceFunctionContentsSegment"),
    )


class OpenDataSourceFunctionContentsSegment(BaseSegment):
    """`OPENDATASOURCE()` function contents.

    Typed as function contents so that layout rules treat these brackets like
    the brackets of any other function, i.e. `OPENDATASOURCE(` rather than
    `OPENDATASOURCE (`.
    """

    type = "function_contents"

    match_grammar = Bracketed(
        Ref("QuotedLiteralSegment"),
        Ref("CommaSegment"),
        Ref("QuotedLiteralSegment"),
    )


class CreateExternalTableStatementSegment(BaseSegment):
    """A `CREATE EXTERNAL TABLE` statement.

    https://learn.microsoft.com/en-us/sql/t-sql/statements/create-external-table-transact-sql&tabs=dedicated
    """

    type = "create_external_table_statement"

    match_grammar = Sequence(
        "CREATE",
        "EXTERNAL",
        "TABLE",
        Ref("ObjectReferenceSegment"),
        Bracketed(
            Delimited(
                Ref("ColumnDefinitionSegment"),
            ),
        ),
        "WITH",
        Bracketed(
            Delimited(
                Ref("TableLocationClause"),
                Sequence(
                    "DATA_SOURCE",
                    Ref("EqualsSegment"),
                    Ref("ObjectReferenceSegment"),
                ),
                Sequence(
                    "FILE_FORMAT",
                    Ref("EqualsSegment"),
                    Ref("ObjectReferenceSegment"),
                ),
                Sequence(
                    "REJECT_TYPE",
                    Ref("EqualsSegment"),
                    OneOf("value", "percentage"),
                ),
                Sequence(
                    "REJECT_VALUE",
                    Ref("EqualsSegment"),
                    Ref("NumericLiteralSegment"),
                ),
                Sequence(
                    "REJECT_SAMPLE_VALUE",
                    Ref("EqualsSegment"),
                    Ref("NumericLiteralSegment"),
                ),
                Sequence(
                    "REJECTED_ROW_LOCATION",
                    Ref("EqualsSegment"),
                    Ref("QuotedLiteralSegment"),
                ),
            ),
        ),
    )


class CreateExternalTableAsSelectStatementSegment(BaseSegment):
    """A `CREATE EXTERNAL TABLE AS SELECT` (CETAS) statement.

    https://learn.microsoft.com/en-us/sql/t-sql/statements/create-external-table-as-select-transact-sql
    """

    type = "create_external_table_as_select_statement"

    match_grammar = Sequence(
        "CREATE",
        "EXTERNAL",
        "TABLE",
        Ref("ObjectReferenceSegment"),
        Bracketed(
            Delimited(
                Ref("ColumnReferenceSegment"),
            ),
            optional=True,
        ),
        "WITH",
        Bracketed(
            Delimited(
                Ref("TableLocationClause"),
                Sequence(
                    "DATA_SOURCE",
                    Ref("EqualsSegment"),
                    Ref("ObjectReferenceSegment"),
                ),
                Sequence(
                    "FILE_FORMAT",
                    Ref("EqualsSegment"),
                    Ref("ObjectReferenceSegment"),
                ),
                Sequence(
                    "REJECT_TYPE",
                    Ref("EqualsSegment"),
                    OneOf("value", "percentage"),
                ),
                Sequence(
                    "REJECT_VALUE",
                    Ref("EqualsSegment"),
                    Ref("NumericLiteralSegment"),
                ),
                Sequence(
                    "REJECT_SAMPLE_VALUE",
                    Ref("EqualsSegment"),
                    Ref("NumericLiteralSegment"),
                ),
            ),
        ),
        "AS",
        OptionallyBracketed(Ref("SelectableGrammar")),
    )


class CreateRoleStatementSegment(ansi.CreateRoleStatementSegment):
    """A `CREATE ROLE` statement.

    https://learn.microsoft.com/en-us/sql/t-sql/statements/create-role-transact-sql
    """

    type = "create_role_statement"

    match_grammar = Sequence(
        "CREATE",
        "ROLE",
        Ref("RoleReferenceSegment"),
        Sequence(
            "AUTHORIZATION",
            Ref("RoleReferenceSegment"),
            optional=True,
        ),
    )


class AlterRoleStatementSegment(BaseSegment):
    """A `ALTER ROLE` statement.

    https://learn.microsoft.com/en-us/sql/t-sql/statements/alter-role-transact-sql
    """

    type = "alter_role_statement"

    match_grammar = Sequence(
        "ALTER",
        "ROLE",
        Ref("RoleReferenceSegment"),
        OneOf(
            Sequence("ADD", "MEMBER", Ref("RoleReferenceSegment")),
            Sequence("DROP", "MEMBER", Ref("RoleReferenceSegment")),
            Sequence(
                "WITH",
                "NAME",
                Ref("EqualsSegment"),
                Ref("RoleReferenceSegment"),
            ),
        ),
    )


class CreateServerRoleStatementSegment(ansi.CreateRoleStatementSegment):
    """A `CREATE SERVER ROLE` statement.

    https://learn.microsoft.com/en-us/sql/t-sql/statements/create-server-role-transact-sql?view=sql-server-ver17
    """

    type = "create_server_role_statement"

    match_grammar = Sequence(
        "CREATE",
        "SERVER",
        "ROLE",
        Ref("RoleReferenceSegment"),
        Sequence(
            "AUTHORIZATION",
            Ref("RoleReferenceSegment"),
            optional=True,
        ),
    )


class CreateXmlSchemaCollectionStatementSegment(BaseSegment):
    """A `CREATE XML SCHEMA COLLECTION` statement.

    https://learn.microsoft.com/en-us/sql/t-sql/statements/create-xml-schema-collection-transact-sql?view=sql-server-ver17
    """

    type = "create_xml_schema_collection_statement"
    match_grammar = Sequence(
        "CREATE",
        "XML",
        "SCHEMA",
        "COLLECTION",
        Ref("ObjectReferenceSegment"),
        "AS",
        Ref("ExpressionSegment"),
    )


class AlterXmlSchemaCollectionStatementSegment(BaseSegment):
    """A `ALTER XML SCHEMA COLLECTION` statement.

    https://learn.microsoft.com/en-us/sql/t-sql/statements/alter-xml-schema-collection-transact-sql
    """

    type = "alter_xml_schema_collection_statement"
    match_grammar = Sequence(
        "ALTER",
        "XML",
        "SCHEMA",
        "COLLECTION",
        Ref("ObjectReferenceSegment"),
        "ADD",
        Ref("ExpressionSegment"),
    )


class DropXmlSchemaCollectionStatementSegment(BaseSegment):
    """A `DROP XML SCHEMA COLLECTION` statement.

    https://learn.microsoft.com/en-us/sql/t-sql/statements/drop-xml-schema-collection-transact-sql?view=sql-server-ver17
    """

    type = "drop_xml_schema_collection_statement"
    match_grammar = Sequence(
        "DROP",
        "XML",
        "SCHEMA",
        "COLLECTION",
        Ref("ObjectReferenceSegment"),
    )


class CreateLoginStatementSegment(BaseSegment):
    """A `CREATE LOGIN` statement.

    https://learn.microsoft.com/en-us/sql/t-sql/statements/create-login-transact-sql
    """

    type = "create_login_statement"

    _default_database = Sequence(
        "DEFAULT_DATABASE",
        Ref("EqualsSegment"),
        OneOf(
            Ref("QuotedLiteralSegment"),
            Ref("NakedIdentifierSegment"),
        ),
    )

    _default_language = Sequence(
        "DEFAULT_LANGUAGE",
        Ref("EqualsSegment"),
        OneOf(
            Ref("NumericLiteralSegment"),
            Ref("QuotedLiteralSegment"),
            Ref("NakedIdentifierSegment"),
        ),
    )

    _option_list_2 = AnyNumberOf(
        Sequence(
            "SID",
            Ref("EqualsSegment"),
            Ref("HexadecimalLiteralSegment"),
        ),
        _default_database,
        _default_language,
        Sequence(
            "CHECK_EXPIRATION",
            Ref("EqualsSegment"),
            OneOf(
                "ON",
                "OFF",
            ),
        ),
        Sequence(
            "CHECK_POLICY",
            Ref("EqualsSegment"),
            OneOf(
                "ON",
                "OFF",
            ),
        ),
        Sequence(
            "CREDENTIAL",
            Ref("EqualsSegment"),
            Ref("ObjectReferenceSegment"),
        ),
    )
    _option_list_1 = Sequence(
        "PASSWORD",
        Ref("EqualsSegment"),
        Ref("QuotedLiteralSegmentOptWithN"),
        Ref.keyword("MUST_CHANGE", optional=True),
        Ref("CommaSegment", optional=True),
        Delimited(_option_list_2, optional=True),
    )

    _windows_options = AnyNumberOf(
        _default_database,
        _default_language,
    )
    _sources = OneOf(
        "WINDOWS",
        Sequence("EXTERNAL", "PROVIDER"),
        Sequence("CERTIFICATE", Ref("ObjectReferenceSegment")),
        Sequence(
            Sequence("ASYMMETRIC", "KEY"),
            Ref("ObjectReferenceSegment"),
        ),
    )

    match_grammar: Matchable = Sequence(
        "CREATE",
        "LOGIN",
        Ref("ObjectReferenceSegment"),
        AnyNumberOf(
            Sequence("FROM", _sources),
            Sequence("WITH", _option_list_1),
        ),
    )


class AlterLoginStatementSegment(BaseSegment):
    """An `ALTER LOGIN` statement.

    https://learn.microsoft.com/en-us/sql/t-sql/statements/alter-login-transact-sql
    """

    type = "alter_login_statement"

    _set_option = OneOf(
        Sequence(
            "PASSWORD",
            Ref("EqualsSegment"),
            OneOf(
                Ref("QuotedLiteralSegmentOptWithN"),
                Sequence(Ref("HexadecimalLiteralSegment"), "HASHED"),
            ),
            OneOf(
                Sequence(
                    "OLD_PASSWORD",
                    Ref("EqualsSegment"),
                    Ref("QuotedLiteralSegmentOptWithN"),
                ),
                AnySetOf("MUST_CHANGE", "UNLOCK", min_times=1),
                optional=True,
            ),
        ),
        CreateLoginStatementSegment._default_database,
        CreateLoginStatementSegment._default_language,
        Sequence("NAME", Ref("EqualsSegment"), Ref("ObjectReferenceSegment")),
        Sequence("CHECK_POLICY", Ref("EqualsSegment"), OneOf("ON", "OFF")),
        Sequence("CHECK_EXPIRATION", Ref("EqualsSegment"), OneOf("ON", "OFF")),
        Sequence("CREDENTIAL", Ref("EqualsSegment"), Ref("ObjectReferenceSegment")),
        Sequence("NO", "CREDENTIAL"),
    )

    match_grammar: Matchable = Sequence(
        "ALTER",
        "LOGIN",
        Ref("ObjectReferenceSegment"),
        OneOf(
            "ENABLE",
            "DISABLE",
            Sequence("WITH", Delimited(_set_option)),
            Sequence(
                OneOf("ADD", "DROP"),
                "CREDENTIAL",
                Ref("ObjectReferenceSegment"),
            ),
        ),
    )


class DropLoginStatementSegment(BaseSegment):
    """A `DROP LOGIN` statement.

    https://learn.microsoft.com/en-us/sql/t-sql/statements/drop-login-transact-sql
    """

    type = "drop_login_statement"

    match_grammar: Matchable = Sequence(
        "DROP",
        "LOGIN",
        Ref("ObjectReferenceSegment"),
    )


class DropExternalTableStatementSegment(BaseSegment):
    """A `DROP EXTERNAL TABLE ...` statement.

    https://learn.microsoft.com/en-us/sql/t-sql/statements/drop-external-table-transact-sql
    """

    type = "drop_external_table_statement"
    match_grammar = Sequence(
        "DROP",
        "EXTERNAL",
        "TABLE",
        Ref("TableReferenceSegment"),
    )


class CreateExternalModelStatementSegment(BaseSegment):
    """A `CREATE EXTERNAL MODEL` statement.

    https://learn.microsoft.com/en-us/sql/t-sql/statements/create-external-model-transact-sql
    """

    type = "create_external_model_statement"
    match_grammar = Sequence(
        "CREATE",
        "EXTERNAL",
        "MODEL",
        Ref("ObjectReferenceSegment"),
        Sequence(
            "AUTHORIZATION",
            Ref("RoleReferenceSegment"),
            optional=True,
        ),
        "WITH",
        Ref("ExternalModelOptionsGrammar"),
    )


class AlterExternalModelStatementSegment(BaseSegment):
    """An `ALTER EXTERNAL MODEL` statement.

    https://learn.microsoft.com/en-us/sql/t-sql/statements/alter-external-model-transact-sql
    """

    type = "alter_external_model_statement"
    match_grammar = Sequence(
        "ALTER",
        "EXTERNAL",
        "MODEL",
        Ref("ObjectReferenceSegment"),
        "SET",
        Ref("ExternalModelOptionsGrammar"),
    )


class DropExternalModelStatementSegment(BaseSegment):
    """A `DROP EXTERNAL MODEL` statement.

    https://learn.microsoft.com/en-us/sql/t-sql/statements/drop-external-model-transact-sql
    """

    type = "drop_external_model_statement"
    match_grammar = Sequence(
        "DROP",
        "EXTERNAL",
        "MODEL",
        Ref("ObjectReferenceSegment"),
    )


class StorageLocationSegment(BaseSegment):
    """A tsql external storage location.

    https://learn.microsoft.com/en-us/sql/t-sql/statements/copy-into-transact-sql#external-locations
    """

    type = "storage_location"

    match_grammar = OneOf(
        Ref("AzureBlobStoragePath"),
        Ref("AzureDataLakeStorageGen2Path"),
    )


class CopyIntoTableStatementSegment(BaseSegment):
    """A tsql `COPY INTO <table>` statement.

    https://learn.microsoft.com/en-us/sql/t-sql/statements/copy-into-transact-sql
    """

    type = "copy_into_table_statement"

    match_grammar = Sequence(
        "COPY",
        "INTO",
        Ref("TableReferenceSegment"),
        Bracketed(Delimited(Ref("ColumnDefinitionSegment")), optional=True),
        Ref("FromClauseSegment"),
        Sequence(
            "WITH",
            Bracketed(
                Delimited(
                    AnySetOf(
                        Sequence(
                            "FILE_TYPE",
                            Ref("EqualsSegment"),
                            Ref("QuotedLiteralSegment"),
                        ),
                        Sequence(
                            "FILE_FORMAT",
                            Ref("EqualsSegment"),
                            Ref("ObjectReferenceSegment"),
                        ),
                        Sequence(
                            "CREDENTIAL",
                            Ref("EqualsSegment"),
                            Bracketed(Ref("CredentialGrammar")),
                        ),
                        Sequence(
                            "ERRORFILE",
                            Ref("EqualsSegment"),
                            Ref("QuotedLiteralSegment"),
                        ),
                        Sequence(
                            "ERRORFILE_CREDENTIAL",
                            Ref("EqualsSegment"),
                            Bracketed(Ref("CredentialGrammar")),
                        ),
                        Sequence(
                            "MAXERRORS",
                            Ref("EqualsSegment"),
                            Ref("NumericLiteralSegment"),
                        ),
                        Sequence(
                            "COMPRESSION",
                            Ref("EqualsSegment"),
                            Ref("QuotedLiteralSegment"),
                        ),
                        Sequence(
                            "FIELDQUOTE",
                            Ref("EqualsSegment"),
                            Ref("QuotedLiteralSegment"),
                        ),
                        Sequence(
                            "FIELDTERMINATOR",
                            Ref("EqualsSegment"),
                            Ref("QuotedLiteralSegment"),
                        ),
                        Sequence(
                            "ROWTERMINATOR",
                            Ref("EqualsSegment"),
                            Ref("QuotedLiteralSegment"),
                        ),
                        Sequence(
                            "FIRSTROW",
                            Ref("EqualsSegment"),
                            Ref("NumericLiteralSegment"),
                        ),
                        Sequence(
                            "DATEFORMAT",
                            Ref("EqualsSegment"),
                            Ref("QuotedLiteralSegment"),
                        ),
                        Sequence(
                            "ENCODING",
                            Ref("EqualsSegment"),
                            Ref("FileEncodingSegment"),
                        ),
                        Sequence(
                            "IDENTITY_INSERT",
                            Ref("EqualsSegment"),
                            Ref("QuotedLiteralSegment"),
                        ),
                        Sequence(
                            "AUTO_CREATE_TABLE",
                            Ref("EqualsSegment"),
                            Ref("QuotedLiteralSegment"),
                        ),
                    )
                )
            ),
            optional=True,
        ),
    )


class AlterUserStatementSegment(BaseSegment):
    """ALTER USER statement.

    https://learn.microsoft.com/en-us/sql/t-sql/statements/alter-user-transact-sql
    """

    type = "alter_user_statement"
    _set_item = OneOf(
        Sequence("NAME", Ref("EqualsSegment"), Ref("RoleReferenceSegment")),
        Sequence(
            "DEFAULT_SCHEMA",
            Ref("EqualsSegment"),
            OneOf(Ref("ObjectReferenceSegment"), "NULL"),
        ),
        Sequence("LOGIN", Ref("EqualsSegment"), Ref("RoleReferenceSegment")),
        Sequence(
            "PASSWORD",
            Ref("EqualsSegment"),
            Ref("QuotedLiteralSegment"),
            Sequence(
                "OLD_PASSWORD",
                Ref("EqualsSegment"),
                Ref("QuotedLiteralSegment"),
                optional=True,
            ),
        ),
        Sequence(
            "DEFAULT_LANGUAGE",
            Ref("EqualsSegment"),
            OneOf(
                "NONE",
                Ref("NumericLiteralSegment"),
                Ref("QuotedLiteralSegment"),
                Ref("NakedIdentifierSegment"),
            ),
        ),
        Sequence(
            "ALLOW_ENCRYPTED_VALUE_MODIFICATIONS",
            Ref("EqualsSegment"),
            OneOf("ON", "OFF"),
        ),
    )

    match_grammar = Sequence(
        "ALTER", "USER", Ref("RoleReferenceSegment"), "WITH", Delimited(_set_item)
    )


class CreateUserStatementSegment(ansi.CreateUserStatementSegment):
    """`CREATE USER` statement.

    https://learn.microsoft.com/en-us/sql/t-sql/statements/create-user-transact-sql#syntax
    """

    _allow_encrypted_value = Sequence(
        "ALLOW_ENCRYPTED_VALUE_MODIFICATIONS",
        Ref("EqualsSegment"),
        OneOf("ON", "OFF"),
    )

    _default_schema = Sequence(
        "DEFAULT_SCHEMA",
        Ref("EqualsSegment"),
        Ref("ObjectReferenceSegment"),
    )

    _default_language = Sequence(
        "DEFAULT_LANGUAGE",
        Ref("EqualsSegment"),
        Ref("ObjectReferenceSegment"),
    )

    _external_provider = Sequence(
        "FROM",
        "EXTERNAL",
        "PROVIDER",
        Sequence(
            "WITH",
            "OBJECT_ID",
            Ref("EqualsSegment"),
            Ref("QuotedLiteralSegment"),
            optional=True,
        ),
        optional=True,
    )

    _limited_option_list = Sequence(
        "WITH",
        Delimited(
            _default_schema,
            _default_language,
            _allow_encrypted_value,
        ),
        optional=True,
    )

    _options_list = Delimited(
        _default_schema,
        _default_language,
        Sequence(
            "SID",
            Ref("EqualsSegment"),
            Ref("HexadecimalLiteralSegment"),
        ),
        _allow_encrypted_value,
        Sequence(
            "PASSWORD",
            Ref("EqualsSegment"),
            Ref("QuotedLiteralSegment"),
        ),
    )

    match_grammar = Sequence(
        "CREATE",
        "USER",
        Ref("RoleReferenceSegment"),
        AnyNumberOf(
            Sequence("WITH", _options_list),
            Sequence(
                OneOf("FROM", "FOR"),
                "LOGIN",
                Ref("ObjectReferenceSegment"),
                _limited_option_list,
            ),
            Sequence(
                OneOf("FROM", "FOR"),
                OneOf(
                    "CERTIFICATE",
                    Sequence("ASYMMETRIC", "KEY"),
                ),
                Ref("ObjectReferenceSegment"),
            ),
            Sequence(
                "WITHOUT",
                "LOGIN",
                _limited_option_list,
            ),
            _external_provider,
        ),
    )


class ComputedColumnDefinitionSegment(BaseSegment):
    """A computed column definition, e.g. for CREATE TABLE or ALTER TABLE.

    https://learn.microsoft.com/en-us/sql/relational-databases/tables/specify-computed-columns-in-a-table
    """

    type = "computed_column_definition"

    match_grammar: Matchable = Sequence(
        Ref("SingleIdentifierGrammar"),  # Column name
        "AS",
        OptionallyBracketed(
            OneOf(
                Ref("FunctionSegment"),
                Ref("BareFunctionSegment"),
                Ref("ExpressionSegment"),
            ),
        ),
        Sequence(
            "PERSISTED",
            Sequence("NOT", "NULL", optional=True),
            optional=True,
        ),
        AnyNumberOf(
            Ref("ColumnConstraintSegment", optional=True),
        ),
    )


class CreatePartitionFunctionSegment(BaseSegment):
    """A `CREATE PARTITION FUNCTION` statement."""

    # https://learn.microsoft.com/en-us/sql/t-sql/statements/create-partition-function-transact-sql

    type = "create_partition_function_statement"

    match_grammar: Matchable = Sequence(
        "CREATE",
        "PARTITION",
        "FUNCTION",
        Ref("ObjectReferenceSegment"),
        Bracketed(
            Ref("DatatypeSegment"),
        ),
        "AS",
        "RANGE",
        OneOf(
            "LEFT",
            "RIGHT",
        ),
        "FOR",
        "VALUES",
        Bracketed(
            Delimited(
                OneOf(
                    Ref("LiteralGrammar"),
                    Ref("HexadecimalLiteralSegment"),
                )
            )
        ),
    )


class AlterPartitionFunctionSegment(BaseSegment):
    """A `ALTER PARTITION FUNCTION` statement."""

    # https://learn.microsoft.com/en-us/sql/t-sql/statements/alter-partition-function-transact-sql
    # https://learn.microsoft.com/en-us/sql/relational-databases/partitions/modify-a-partition-function

    type = "alter_partition_function_statement"

    match_grammar: Matchable = Sequence(
        "ALTER",
        "PARTITION",
        "FUNCTION",
        Ref("ObjectReferenceSegment"),
        Bracketed(),
        OneOf(
            Sequence("SPLIT", "RANGE", Bracketed(Ref("LiteralGrammar"))),
            Sequence("MERGE", "RANGE", Bracketed(Ref("LiteralGrammar"))),
        ),
    )


class CreatePartitionSchemeSegment(BaseSegment):
    """A `CREATE PARTITION SCHEME` statement."""

    # https://learn.microsoft.com/en-us/sql/t-sql/statements/create-partition-scheme-transact-sql

    type = "create_partition_scheme_statement"

    match_grammar: Matchable = Sequence(
        "CREATE",
        "PARTITION",
        "SCHEME",
        Ref("ObjectReferenceSegment"),
        "AS",
        "PARTITION",
        Ref("ObjectReferenceSegment"),
        Ref.keyword("ALL", optional=True),
        "TO",
        Bracketed(
            Delimited(
                OneOf(Ref("ObjectReferenceSegment"), "PRIMARY"),
            ),
        ),
    )


class AlterPartitionSchemeSegment(BaseSegment):
    """A `ALTER PARTITION SCHEME` statement."""

    # https://learn.microsoft.com/en-us/sql/t-sql/statements/alter-partition-scheme-transact-sql
    # https://learn.microsoft.com/en-us/sql/relational-databases/partitions/modify-a-partition-scheme

    type = "alter_partition_scheme_statement"

    match_grammar: Matchable = Sequence(
        "ALTER",
        "PARTITION",
        "SCHEME",
        Ref("ObjectReferenceSegment"),
        "NEXT",
        "USED",
        Ref("ObjectReferenceSegment", optional=True),
    )


class CreateMasterKeySegment(BaseSegment):
    """A `CREATE MASTER KEY` statement."""

    # https://learn.microsoft.com/en-us/sql/t-sql/statements/create-master-key-transact-sql

    type = "create_master_key_statement"

    match_grammar: Matchable = Sequence(
        "CREATE",
        "MASTER",
        "KEY",
        Sequence(
            "ENCRYPTION",
            "BY",
            "PASSWORD",
            Ref("EqualsSegment"),
            Ref("QuotedLiteralSegment"),
            optional=True,
        ),
    )


class MasterKeyEncryptionSegment(BaseSegment):
    """Master key encryptopn option."""

    type = "master_key_encryption_option"

    match_grammar: Matchable = OneOf(
        Sequence("SERVICE", "MASTER", "KEY"),
        Sequence(
            "PASSWORD",
            Ref("EqualsSegment"),
            Ref("QuotedLiteralSegment"),
        ),
    )


class AlterMasterKeySegment(BaseSegment):
    """A `ALTER MASTER KEY` statement."""

    # https://learn.microsoft.com/en-us/sql/t-sql/statements/alter-master-key-transact-sql

    type = "alter_master_key_statement"

    match_grammar: Matchable = Sequence(
        "ALTER",
        "MASTER",
        "KEY",
        OneOf(
            Sequence(
                Ref.keyword("FORCE", optional=True),
                "REGENERATE",
                "WITH",
                "ENCRYPTION",
                "BY",
                Ref("MasterKeyEncryptionSegment"),
            ),
            Sequence(
                OneOf("ADD", "DROP"),
                "ENCRYPTION",
                "BY",
                Ref("MasterKeyEncryptionSegment"),
            ),
        ),
    )


class DropMasterKeySegment(BaseSegment):
    """A `DROP MASTER KEY` statement."""

    # https://learn.microsoft.com/en-us/sql/t-sql/statements/drop-master-key-transact-sql

    type = "drop_master_key_statement"

    match_grammar: Matchable = Sequence(
        "DROP",
        "MASTER",
        "KEY",
    )


class CreateSecurityPolicySegment(BaseSegment):
    """A `CREATE SECURITY POLICY` statement."""

    # https://learn.microsoft.com/en-us/sql/t-sql/statements/create-security-policy-transact-sql

    type = "create_security_policy_statement"

    match_grammar: Matchable = Sequence(
        "CREATE",
        "SECURITY",
        "POLICY",
        Ref("ObjectReferenceSegment"),
        Delimited(
            Sequence(
                "ADD",
                OneOf("FILTER", "BLOCK", optional=True),
                "PREDICATE",
                Ref("ObjectReferenceSegment"),
                Bracketed(
                    Delimited(
                        Ref("ColumnReferenceSegment"),
                        Ref("ExpressionSegment"),
                    ),
                ),
                "ON",
                Ref("ObjectReferenceSegment"),
                OneOf(
                    Sequence(
                        "AFTER",
                        OneOf("INSERT", "UPDATE"),
                    ),
                    Sequence(
                        "BEFORE",
                        OneOf("UPDATE", "DELETE"),
                    ),
                    optional=True,
                ),
            ),
        ),
        Sequence(
            "WITH",
            Bracketed(
                Delimited(
                    Sequence("STATE", Ref("EqualsSegment"), OneOf("ON", "OFF")),
                    Sequence("SCHEMABINDING", Ref("EqualsSegment"), OneOf("ON", "OFF")),
                    optional=True,
                ),
            ),
            optional=True,
        ),
        Sequence(
            "NOT",
            "FOR",
            "REPLICATION",
            optional=True,
        ),
    )


class AlterSecurityPolicySegment(BaseSegment):
    """A `ALTER SECURITY POLICY` statement."""

    # https://learn.microsoft.com/en-us/sql/t-sql/statements/alter-security-policy-transact-sql

    type = "alter_security_policy_statement"

    match_grammar: Matchable = Sequence(
        "ALTER",
        "SECURITY",
        "POLICY",
        Ref("ObjectReferenceSegment"),
        Delimited(
            Sequence(
                OneOf("ADD", "ALTER"),
                OneOf("FILTER", "BLOCK", optional=True),
                "PREDICATE",
                Ref("ObjectReferenceSegment"),
                Bracketed(
                    Delimited(
                        Ref("ColumnReferenceSegment"),
                        Ref("ExpressionSegment"),
                    ),
                ),
                "ON",
                Ref("ObjectReferenceSegment"),
                OneOf(
                    Sequence(
                        "AFTER",
                        OneOf("INSERT", "UPDATE"),
                    ),
                    Sequence(
                        "BEFORE",
                        OneOf("UPDATE", "DELETE"),
                    ),
                    optional=True,
                ),
            ),
            Sequence(
                "DROP",
                OneOf("FILTER", "BLOCK", optional=True),
                "PREDICATE",
                "ON",
                Ref("ObjectReferenceSegment"),
            ),
            optional=True,
        ),
        Sequence(
            "WITH",
            Bracketed(
                Delimited(
                    Sequence("STATE", Ref("EqualsSegment"), OneOf("ON", "OFF")),
                    Sequence("SCHEMABINDING", Ref("EqualsSegment"), OneOf("ON", "OFF")),
                    optional=True,
                ),
            ),
            optional=True,
        ),
        Sequence(
            "NOT",
            "FOR",
            "REPLICATION",
            optional=True,
        ),
    )


class DropSecurityPolicySegment(BaseSegment):
    """A `DROP SECURITY POLICY` statement."""

    # https://learn.microsoft.com/en-us/sql/t-sql/statements/drop-security-policy-transact-sql

    type = "drop_security_policy"

    match_grammar: Matchable = Sequence(
        "DROP",
        "SECURITY",
        "POLICY",
        Sequence("IF", "EXISTS", optional=True),
        Ref("ObjectReferenceSegment"),
    )


class AddSensitivityClassificationStatementSegment(BaseSegment):
    """An `ADD SENSITIVITY CLASSIFICATION` statement."""

    # https://learn.microsoft.com/en-us/sql/t-sql/statements/add-sensitivity-classification-transact-sql

    type = "add_sensitivity_classification_statement"

    match_grammar: Matchable = Sequence(
        "ADD",
        "SENSITIVITY",
        "CLASSIFICATION",
        "TO",
        Delimited(Ref("ColumnReferenceSegment")),
        "WITH",
        Bracketed(
            Delimited(
                Sequence(
                    OneOf(
                        "LABEL",
                        "LABEL_ID",
                        "INFORMATION_TYPE",
                        "INFORMATION_TYPE_ID",
                    ),
                    Ref("EqualsSegment"),
                    Ref("QuotedLiteralSegmentOptWithN"),
                ),
                Sequence(
                    "RANK",
                    Ref("EqualsSegment"),
                    OneOf("NONE", "LOW", "MEDIUM", "HIGH", "CRITICAL"),
                ),
            ),
        ),
    )


class DropSensitivityClassificationStatementSegment(BaseSegment):
    """A `DROP SENSITIVITY CLASSIFICATION` statement."""

    # https://learn.microsoft.com/en-us/sql/t-sql/statements/drop-sensitivity-classification-transact-sql

    type = "drop_sensitivity_classification_statement"

    match_grammar: Matchable = Sequence(
        "DROP",
        "SENSITIVITY",
        "CLASSIFICATION",
        "FROM",
        Delimited(Ref("ColumnReferenceSegment")),
    )


class CreateEventSessionStatementSegment(BaseSegment):
    """A `CREATE EVENT SESSION` statement."""

    # https://learn.microsoft.com/en-us/sql/t-sql/statements/create-event-session-transact-sql

    type = "create_event_session_statement"

    match_grammar: Matchable = Sequence(
        "CREATE",
        "EVENT",
        "SESSION",
        Ref("ObjectReferenceSegment"),
        "ON",
        OneOf("SERVER", "DATABASE"),
        Delimited(Ref("EventSessionEventSegment")),
        Delimited(Ref("EventSessionTargetSegment"), optional=True),
        Ref("EventSessionOptionsSegment", optional=True),
    )


class AlterEventSessionStatementSegment(BaseSegment):
    """An `ALTER EVENT SESSION` statement."""

    # https://learn.microsoft.com/en-us/sql/t-sql/statements/alter-event-session-transact-sql

    type = "alter_event_session_statement"

    match_grammar: Matchable = Sequence(
        "ALTER",
        "EVENT",
        "SESSION",
        Ref("ObjectReferenceSegment"),
        "ON",
        OneOf("SERVER", "DATABASE"),
        OneOf(
            Sequence(
                Delimited(
                    OneOf(
                        Ref("EventSessionEventSegment"),
                        Sequence("DROP", "EVENT", Ref("ObjectReferenceSegment")),
                    ),
                    optional=True,
                ),
                Delimited(
                    OneOf(
                        Ref("EventSessionTargetSegment"),
                        Sequence("DROP", "TARGET", Ref("ObjectReferenceSegment")),
                    ),
                    optional=True,
                ),
                Ref("EventSessionOptionsSegment", optional=True),
            ),
            Sequence("STATE", Ref("EqualsSegment"), OneOf("START", "STOP")),
        ),
    )


class DropEventSessionStatementSegment(BaseSegment):
    """A `DROP EVENT SESSION` statement."""

    # https://learn.microsoft.com/en-us/sql/t-sql/statements/drop-event-session-transact-sql

    type = "drop_event_session_statement"

    match_grammar: Matchable = Sequence(
        "DROP",
        "EVENT",
        "SESSION",
        Ref("ObjectReferenceSegment"),
        "ON",
        OneOf("SERVER", "DATABASE"),
    )


class EventSessionEventSegment(BaseSegment):
    """An `ADD EVENT` clause of a `CREATE` or `ALTER EVENT SESSION` statement.

    Event and action names take the form `[module_guid.]package.name`.
    """

    type = "event_session_event"

    match_grammar: Matchable = Sequence(
        "ADD",
        "EVENT",
        Ref("ObjectReferenceSegment"),
        Bracketed(
            Ref("EventSessionSetClauseSegment", optional=True),
            Sequence(
                "ACTION",
                Bracketed(Delimited(Ref("ObjectReferenceSegment"))),
                optional=True,
            ),
            # The predicate compares event fields or package-qualified sources,
            # or calls comparators such as package0.greater_than_uint64(...).
            Ref("WhereClauseSegment", optional=True),
            optional=True,
        ),
    )


class EventSessionTargetSegment(BaseSegment):
    """An `ADD TARGET` clause of a `CREATE` or `ALTER EVENT SESSION` statement."""

    type = "event_session_target"

    match_grammar: Matchable = Sequence(
        "ADD",
        "TARGET",
        Ref("ObjectReferenceSegment"),
        Bracketed(Ref("EventSessionSetClauseSegment"), optional=True),
    )


class EventSessionSetClauseSegment(BaseSegment):
    """The `SET name = value, ...` list of an event session event or target."""

    type = "event_session_set_clause"

    match_grammar: Matchable = Sequence(
        "SET",
        Indent,
        Delimited(
            Sequence(
                Ref("SingleIdentifierGrammar"),
                Ref("EqualsSegment"),
                Ref("ExpressionSegment"),
            ),
        ),
        Dedent,
    )


class EventSessionOptionsSegment(BaseSegment):
    """The `WITH` options of a `CREATE` or `ALTER EVENT SESSION` statement."""

    type = "event_session_options"

    match_grammar: Matchable = Sequence(
        "WITH",
        Bracketed(
            Delimited(
                Sequence(
                    OneOf("MAX_MEMORY", "MAX_EVENT_SIZE"),
                    Ref("EqualsSegment"),
                    OneOf(
                        # e.g. 4096KB, which is lexed as a single word
                        Ref("SizeLiteralSegment"),
                        Sequence(
                            Ref("NumericLiteralSegment"),
                            OneOf("KB", "MB", optional=True),
                        ),
                    ),
                ),
                Sequence(
                    "EVENT_RETENTION_MODE",
                    Ref("EqualsSegment"),
                    OneOf(
                        "ALLOW_SINGLE_EVENT_LOSS",
                        "ALLOW_MULTIPLE_EVENT_LOSS",
                        "NO_EVENT_LOSS",
                    ),
                ),
                Sequence(
                    "MAX_DISPATCH_LATENCY",
                    Ref("EqualsSegment"),
                    OneOf(
                        Sequence(Ref("NumericLiteralSegment"), "SECONDS"),
                        # e.g. 5SECONDS, which is lexed as a single word
                        RegexParser(
                            r"\d+SECONDS", LiteralSegment, type="numeric_literal"
                        ),
                        "INFINITE",
                    ),
                ),
                Sequence(
                    "MEMORY_PARTITION_MODE",
                    Ref("EqualsSegment"),
                    OneOf("NONE", "PER_NODE", "PER_CPU"),
                ),
                Sequence(
                    OneOf("TRACK_CAUSALITY", "STARTUP_STATE"),
                    Ref("EqualsSegment"),
                    OneOf("ON", "OFF"),
                ),
                Sequence(
                    "MAX_DURATION",
                    Ref("EqualsSegment"),
                    OneOf(
                        Sequence(
                            Ref("NumericLiteralSegment"),
                            OneOf("SECONDS", "MINUTES", "HOURS", "DAYS"),
                        ),
                        "UNLIMITED",
                    ),
                ),
            ),
        ),
    )


class OpenSymmetricKeySegment(BaseSegment):
    """A `OPEN SYMMETRIC KEY` statement."""

    # https://learn.microsoft.com/en-us/sql/t-sql/statements/open-symmetric-key-transact-sql

    type = "open_symmetric_key_statement"

    # WITH PASSWORD = 'password'
    _with_password = Sequence(
        "WITH",
        "PASSWORD",
        Ref("EqualsSegment"),
        Ref("QuotedLiteralSegment"),
        optional=True,
    )
    _decryption_mechanism = OneOf(
        Sequence("CERTIFICATE", Ref("ObjectReferenceSegment"), _with_password),
        Sequence("ASYMMETRIC", "KEY", Ref("ObjectReferenceSegment"), _with_password),
        Sequence("SYMMETRIC", "KEY", Ref("ObjectReferenceSegment")),
        Sequence("PASSWORD", Ref("EqualsSegment"), Ref("QuotedLiteralSegment")),
    )

    match_grammar: Matchable = Sequence(
        "OPEN",
        "SYMMETRIC",
        "KEY",
        Ref("ObjectReferenceSegment"),
        "DECRYPTION",
        "BY",
        _decryption_mechanism,
    )


class DbccStatementSegment(BaseSegment):
    """A `DBCC` statement."""

    # https://learn.microsoft.com/en-us/sql/t-sql/database-console-commands/dbcc-transact-sql

    type = "dbcc_statement"

    _statements = OneOf(
        # informational
        "INPUTBUFFER",
        "SHOWCONTIG",
        "OPENTRAN",
        "OUTPUTBUFFER",
        "PROCCACHE",
        "SHOW_STATISTICS",
        "SQLPERF",
        "TRACESTATUS",
        "USEROPTIONS",
        # validation
        "CHECKALLOC",
        "CHECKCATALOG",
        "CHECKCONSTRAINTS",
        "CHECKDB",
        "CHECKFILEGROUP",
        "CHECKIDENT",
        "CHECKTABLE",
        # maintenance
        "CLEANTABLE",
        "DBREINDEX",
        "DROPCLEANBUFFERS",
        "FREEPROCCACHE",
        "INDEXDEFRAG",
        "SHRINKDATABASE",
        "SHRINKFILE",
        "UPDATEUSAGE",
        # miscellaneous
        "HELP",
        "FLUSHAUTHCACHE",
        "TRACEOFF",
        "FREESESSIONCACHE",
        "TRACEON",
        "FREESYSTEMCACHE",
        "CLONEDATABASE",
    )

    _with_options = Delimited(
        "FAST",
        "NO_INFOMSGS",
        "ALL_INDEXES",
        "TABLERESULTS",
        "ALL_LEVELS",
        "STAT_HEADER",
        "DENSITY_VECTOR",
        "HISTOGRAM",
        "ALL_ERRORMSGS",
        "TABLOCK",
        "ESTIMATEONLY",
        "ALL_CONSTRAINTS",
        "EXTENDED_LOGICAL_CHECKS",
        "PHYSICAL_ONLY",
        "DATA_PURITY",
        "COUNT_ROWS",
        "MARK_IN_USE_FOR_REMOVAL",
        "NO_STATISTICS",
        "NO_QUERYSTORE",
        "VERIFY_CLONEDB",
        "BACKUP_CLONEDB",
        "SERVICEBROKER",
        Sequence("MAXDOP", Ref("RawEqualsSegment"), Ref("IntegerLiteralSegment")),
        optional=True,
    )

    match_grammar: Matchable = Sequence(
        "DBCC",
        _statements,
        # Using Anything as a catch-all for now, more specifics might be needed later
        Sequence(Bracketed(Anything()), optional=True),
        Sequence("WITH", _with_options, optional=True),
    )


class ExpressionSegment(BaseSegment):
    """An expression, either arithmetic or boolean.

    Extended for TSQL to include the `NEXT VALUE FOR` segment.
    """

    type = "expression"

    match_grammar: Matchable = OneOf(
        Sequence(
            Ref("Expression_A_Grammar"),
            AnyNumberOf(
                Ref("DatatypeMethodSegment"),
            ),
        ),
        Ref("NextValueSequenceSegment"),
    )


class AdditionAssignmentSegment(CompositeBinaryOperatorSegment):
    """An addition assignment (`+=`) segment.

    https://learn.microsoft.com/en-us/sql/t-sql/language-elements/add-equals-transact-sql?view=sql-server-ver16
    """

    match_grammar = Sequence(Ref("PlusComparisonSegment"), Ref("RawEqualsSegment"))


class SubtractionAssignmentSegment(CompositeBinaryOperatorSegment):
    """A subtraction assignment (`-=`) segment.

    https://learn.microsoft.com/en-us/sql/t-sql/language-elements/subtract-equals-transact-sql?view=sql-server-ver16
    """

    match_grammar = Sequence(Ref("MinusComparisonSegment"), Ref("RawEqualsSegment"))


class MultiplicationAssignmentSegment(CompositeBinaryOperatorSegment):
    """A multiplication assignment (`*=`) segment.

    https://learn.microsoft.com/en-us/sql/t-sql/language-elements/multiply-equals-transact-sql?view=sql-server-ver16
    """

    match_grammar = Sequence(Ref("MultiplyComparisonSegment"), Ref("RawEqualsSegment"))


class DivisionAssignmentSegment(CompositeBinaryOperatorSegment):
    """A division assignment (`/=`) segment.

    https://learn.microsoft.com/en-us/sql/t-sql/language-elements/divide-equals-transact-sql?view=sql-server-ver16
    """

    match_grammar = Sequence(Ref("DivideComparisonSegment"), Ref("RawEqualsSegment"))


class ModulusAssignmentSegment(CompositeBinaryOperatorSegment):
    """A modulus assignment (`%=`) segment.

    https://learn.microsoft.com/en-us/sql/t-sql/language-elements/multiply-equals-transact-sql?view=sql-server-ver16
    """

    match_grammar = Sequence(Ref("ModuloComparisonSegment"), Ref("RawEqualsSegment"))
