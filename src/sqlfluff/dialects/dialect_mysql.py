"""The MySQL dialect.

For now the only change is the parsing of comments.
https://dev.mysql.com/doc/refman/8.0/en/differences-from-ansi.html
"""

from sqlfluff.core.dialects import load_raw_dialect
from sqlfluff.core.parser import (
    AnyNumberOf,
    AnySetOf,
    Anything,
    BaseSegment,
    BinaryOperatorSegment,
    Bracketed,
    ClientTextSegment,
    CodeSegment,
    CommentSegment,
    CompositeComparisonOperatorSegment,
    Dedent,
    Delimited,
    IdentifierSegment,
    ImplicitIndent,
    Indent,
    KeywordSegment,
    LiteralSegment,
    Matchable,
    Nothing,
    OneOf,
    OptionallyBracketed,
    OptionallyDelimited,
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
    UnlexableSegment,
    WordSegment,
)
from sqlfluff.core.parser.client_commands import (
    ArgumentKind,
    BufferAction,
    ClientCommandRules,
    LongClientCommand,
    ShortClientCommand,
)
from sqlfluff.dialects import dialect_ansi as ansi
from sqlfluff.dialects.dialect_mysql_keywords import (
    mysql_excluded_keywords,
    mysql_reserved_keywords,
    mysql_unreserved_keywords,
)

ansi_dialect = load_raw_dialect("ansi")
mysql_dialect = ansi_dialect.copy_as(
    "mysql",
    formatted_name="MySQL",
    docstring="""**Default Casing**: ``lowercase``

**Quotes**: String Literals: ``''``, ``""`` or ``@``,
Identifiers: |back_quotes|.

The dialect for `MySQL <https://www.mysql.com/>`_.""",
)

mysql_dialect.patch_lexer_matchers(
    [
        # `$` is an identifier character anywhere in a name, as in `a$b`, `$a`
        # or `1$`. Only a `$tag$` at the start of a token is something else: it
        # opens a dollar-quoted string (see `dollar_quote_opener`).
        RegexLexer("word", r"[0-9a-zA-Z_$]+", WordSegment),
        # As ANSI's, except that digits followed by `$` are an identifier, as
        # digits followed by a letter already are: `1$` is a name. A decimal or
        # an exponent still ends there, so `1.5$x` is `1.5` and the name `$x`.
        RegexLexer(
            "numeric_literal",
            r"(?>\d+\.\d+|\d+\.(?![\.\w])|\.\d+|\d+(?=[eE][+-]?\d|(?![\w$])))"
            r"(\.?[eE][+-]?\d+)?((?<=\.)|(?=\b))",
            LiteralSegment,
        ),
        # `--` starts a comment only with whitespace, or the end of the line,
        # after it; `--x` is two minus signs. At the start of a statement the
        # MariaDB client is looser, which its client command rules cover.
        RegexLexer(
            "inline_comment",
            r"(--(?=\s|$)|#)[^\n]*",
            CommentSegment,
            segment_kwargs={"trim_start": ("--", "#")},
        ),
        # Pattern breakdown:
        # (?s)                     DOTALL (dot matches newline)
        #     (                    group1 start
        #         '                single quote (start)
        #         (?:              non-capturing group: begin
        #             \\'          MySQL escaped single-quote
        #             |''          or ANSI escaped single-quotes
        #             |\\\\        or consecutive [escaped] backslashes
        #             |[^']        or anything besides a single-quote
        #         )*               non-capturing group: end (zero or more times)
        #         '                single quote (end of the single-quoted string)
        #         (?!')            negative lookahead: not single quote
        #     )                    group1 end
        RegexLexer(
            "single_quote",
            r"(?s)('(?:\\'|''|\\\\|[^'])*'(?!'))",
            CodeSegment,
            segment_kwargs={
                "quoted_value": (r"(?s)('((?:\\'|''|\\\\|[^'])*)'(?!'))", 2),
                "escape_replacements": [(r"\\'|''", "'")],
            },
        ),
        RegexLexer(
            "double_quote",
            r'(?s)("(?:\\"|""|\\\\|[^"])*"(?!"))',
            CodeSegment,
            segment_kwargs={
                "quoted_value": (r'(?s)("((?:\\"|""|\\\\|[^"])*)"(?!"))', 2),
                "escape_replacements": [(r'\\"|""', '"')],
            },
        ),
    ]
)

# The mysql command-line client reads a script line by line and splits it into
# statements itself, so its own commands are lexed with its state: see
# `ClientCommandRules`. Only the commands that matter in scripts are here.
# https://dev.mysql.com/doc/refman/8.4/en/mysql-commands.html
# A `$tag$` at the start of a token with no closing `$tag$`. MySQL still reads
# it as the start of a dollar-quoted string, which then never ends, so `$a$` is
# never a name, oddly, even though `$` is allowed in names.
mysql_dialect.insert_lexer_matchers(
    [RegexLexer("dollar_quote_opener", r"\$\w*\$", UnlexableSegment)],
    before="numeric_literal",
)

mysql_client_commands = ClientCommandRules(
    long_commands=(
        LongClientCommand("delimiter", ArgumentKind.DELIMITER),
        LongClientCommand("source", ArgumentKind.FILE_NAME),
    ),
    # `\d` and `\.` are the short forms of `delimiter` and `source`. `go` and
    # `ego`, the long forms of `\g` and `\G`, are left out: like any long form
    # they only count where nothing has been collected yet, so they never send
    # anything (unless the client runs with `--named-commands`).
    short_commands=(
        ShortClientCommand("\\d", BufferAction.KEEP, ArgumentKind.DELIMITER),
        ShortClientCommand("\\.", BufferAction.DISCARD, ArgumentKind.FILE_NAME),
        ShortClientCommand("\\g", BufferAction.END),
        ShortClientCommand("\\G", BufferAction.END),
    ),
    opaque_token_names=frozenset(
        {
            "single_quote",
            "double_quote",
            "back_quote",
            "inline_comment",
            "block_comment",
            "dollar_quote",
            "dollar_quote_opener",
        }
    ),
    line_command_after_block_comment=True,
    dash_dash_comment_at_statement_start=False,
    collected_line_marker="\\g",
    # The client keeps the delimiter in `char delimiter[16]`.
    max_delimiter_bytes=15,
)
mysql_dialect.client_commands = mysql_client_commands

mysql_dialect.insert_lexer_matchers(
    [
        # `0x1F` and `0b101` end only where no identifier character follows:
        # `0x1Fg` and `0b1$` are names, as digits followed by a letter are.
        RegexLexer(
            "hexadecimal_literal",
            r"([xX]'([\da-fA-F][\da-fA-F])+'|0x[\da-fA-F]+(?![\w$]))",
            LiteralSegment,
            segment_kwargs={"type": "numeric_literal"},
        ),
        RegexLexer(
            "bit_value_literal",
            r"([bB]'[01]+'|0b[01]+(?![\w$]))",
            LiteralSegment,
            segment_kwargs={"type": "numeric_literal"},
        ),
    ],
    before="numeric_literal",
)

mysql_dialect.insert_lexer_matchers(
    [
        # The national string `N'text'`. The `N` must touch the quote.
        # https://dev.mysql.com/doc/refman/8.4/en/charset-national.html
        RegexLexer(
            "single_quote_with_n",
            r"(?s)([nN]'(?:\\'|''|\\\\|[^'])*'(?!'))",
            CodeSegment,
            segment_kwargs={
                "quoted_value": (r"(?s)([nN]'((?:\\'|''|\\\\|[^'])*)'(?!'))", 2),
                "escape_replacements": [(r"\\'|''", "'")],
            },
        ),
    ],
    before="word",
)

# Set Keywords
# Inherited ANSI keywords keep their status unless listed here. Do not clear
# the inherited unreserved ansi keywords: too many are needed to parse well.
# Reserved is the complete list (MySQL 8.4.11 and 9.7.2,
# INFORMATION_SCHEMA.KEYWORDS: the words with RESERVED = 1 on both), so
# replace_reserved=True.
mysql_dialect.extend_keywords(
    reserved=mysql_dialect.keywords_set_from_multiline_string(mysql_reserved_keywords),
    replace_reserved=True,
    unreserved=mysql_dialect.keywords_set_from_multiline_string(
        mysql_unreserved_keywords
    ),
    exclude=mysql_dialect.keywords_set_from_multiline_string(mysql_excluded_keywords),
)

# Set the datetime units
mysql_dialect.sets("datetime_units").clear()
mysql_dialect.sets("datetime_units").update(
    [
        # https://github.com/mysql/mysql-server/blob/1bfe02bdad6604d54913c62614bde57a055c8332/sql/sql_yacc.yy#L12321-L12345
        # interval:
        "DAY_HOUR",
        "DAY_MICROSECOND",
        "DAY_MINUTE",
        "DAY_SECOND",
        "HOUR_MICROSECOND",
        "HOUR_MINUTE",
        "HOUR_SECOND",
        "MINUTE_MICROSECOND",
        "MINUTE_SECOND",
        "SECOND_MICROSECOND",
        "YEAR_MONTH",
        # interval_time_stamp
        "DAY",
        "WEEK",
        "HOUR",
        "MINUTE",
        "MONTH",
        "QUARTER",
        "SECOND",
        "MICROSECOND",
        "YEAR",
    ]
)

mysql_dialect.sets("date_part_function_name").clear()
mysql_dialect.sets("date_part_function_name").update(
    [
        "EXTRACT",
        "TIMESTAMPADD",
        "TIMESTAMPDIFF",
    ]
)

# Character set names. `_name` before a string is an introducer only when
# `name` is one of these: `_latin1'x'` is a latin1 string, but `_foo 'x'` is
# the column `_foo` with the alias 'x'.
# https://dev.mysql.com/doc/refman/8.4/en/charset-charsets.html
mysql_dialect.sets("character_set_names").update(
    [
        "ARMSCII8",
        "ASCII",
        "BIG5",
        "BINARY",
        "CP1250",
        "CP1251",
        "CP1256",
        "CP1257",
        "CP850",
        "CP852",
        "CP866",
        "CP932",
        "DEC8",
        "EUCJPMS",
        "EUCKR",
        "GB18030",
        "GB2312",
        "GBK",
        "GEOSTD8",
        "GREEK",
        "HEBREW",
        "HP8",
        "KEYBCS2",
        "KOI8R",
        "KOI8U",
        "LATIN1",
        "LATIN2",
        "LATIN5",
        "LATIN7",
        "MACCE",
        "MACROMAN",
        "SJIS",
        "SWE7",
        "TIS620",
        "UCS2",
        "UJIS",
        "UTF16",
        "UTF16LE",
        "UTF32",
        "UTF8MB3",
        "UTF8MB4",
        # An alias of UTF8MB3.
        "UTF8",
    ]
)

mysql_dialect.sets("bare_functions").update(
    [
        "NOW",
        "LOCALTIME",
        "LOCALTIMESTAMP",
    ]
)

mysql_dialect.replace(
    # The TABLE statement can be used wherever a SELECT can.
    NonWithSelectableGrammar=ansi_dialect.get_grammar("NonWithSelectableGrammar").copy(
        insert=[Ref("ExplicitTableSegment")],
        before=Ref("NonSetSelectableGrammar"),
    ),
    NonSetSelectableGrammar=ansi_dialect.get_grammar("NonSetSelectableGrammar").copy(
        insert=[
            Ref("UnorderedExplicitTableSegment"),
            Bracketed(Ref("ExplicitTableSegment")),
        ],
    ),
    JoinKeywordsGrammar=OneOf("JOIN", "STRAIGHT_JOIN"),
    # A function parameter: name type, with no direction (`sp_fdparam`).
    FunctionParameterGrammar=Sequence(
        Ref("ParameterNameSegment"),
        Ref("RoutineDatatypeGrammar"),
    ),
    QuotedIdentifierSegment=TypedParser(
        "back_quote",
        IdentifierSegment,
        type="quoted_identifier",
        trim_chars=("`",),
    ),
    LiteralGrammar=ansi_dialect.get_grammar("LiteralGrammar").copy(
        insert=[
            Ref("DoubleQuotedLiteralSegment"),
            Ref("SystemVariableSegment"),
            Ref("IntroducedLiteralSegment"),
            Ref("QuotedLiteralSegmentWithN"),
        ]
    ),
    # `BINARY expr` casts to a binary string. It binds tighter than any
    # comparison: `BINARY 'a' = 'A'` is `(BINARY 'a') = 'A'`.
    # https://dev.mysql.com/doc/refman/8.4/en/cast-functions.html#operator_binary
    Expression_A_Unary_Operator_Grammar=ansi_dialect.get_grammar(
        "Expression_A_Unary_Operator_Grammar"
    ).copy(
        insert=[Ref.keyword("BINARY")],
    ),
    # GROUP_CONCAT has its own grammar, so the generic function path must not
    # also match it.
    FunctionNameExclusionGrammar=ansi_dialect.get_grammar(
        "FunctionNameExclusionGrammar"
    ).copy(
        insert=[Ref("GroupConcatFunctionNameSegment")],
    ),
    # MySQL has no general `type 'literal'` form. `DATE '...'`, `TIME '...'`
    # and `TIMESTAMP '...'` are DateTimeLiteralGrammar, and `_utf8mb4'...'`
    # is IntroducedLiteralSegment. Anything else, such as `foo 'x'`, is a
    # column with an alias, and `foo 5` is a syntax error.
    TypedLiteralGrammar=Nothing(),
    PostTableExpressionGrammar=OneOf(
        Ref("IndexHintClauseSegment"),
        Ref("SelectPartitionClauseSegment"),
    ),
    FromClauseTerminatorGrammar=ansi_dialect.get_grammar(
        "FromClauseTerminatorGrammar"
    ).copy(
        insert=[
            Ref("ForClauseSegment"),
            Ref("SetOperatorSegment"),
            Ref("WithNoSchemaBindingClauseSegment"),
            Ref("WithCheckOptionSegment"),
            Ref("IntoClauseSegment"),
        ]
    ),
    WhereClauseTerminatorGrammar=ansi_dialect.get_grammar(
        "WhereClauseTerminatorGrammar"
    ).copy(
        insert=[
            Ref("IntoClauseSegment"),
        ],
    ),
    BaseExpressionElementGrammar=ansi_dialect.get_grammar(
        "BaseExpressionElementGrammar"
    ).copy(
        insert=[
            Ref("SessionVariableNameSegment"),
            Ref("LocalVariableNameSegment"),
            Ref("VariableAssignmentSegment"),
        ],
        # A typed literal; see TypedLiteralGrammar.
        remove=[
            Sequence(
                Ref("DatatypeSegment"),
                Ref("LiteralGrammar"),
            ),
        ],
    ),
    Expression_D_Potential_Select_Statement_Without_Brackets=ansi_dialect.get_grammar(
        "Expression_D_Potential_Select_Statement_Without_Brackets"
    ).copy(
        insert=[
            Ref("SessionVariableNameSegment"),
            Ref("MatchAgainstExpressionSegment"),
            # Allow VALUES() function in expressions, e.g. in ON DUPLICATE KEY UPDATE.
            # https://dev.mysql.com/doc/refman/8.0/en/miscellaneous-functions.html#function_values
            Ref("ValuesClauseSegment"),
        ],
        at=0,
    ),
    BinaryOperatorGrammar=ansi_dialect.get_grammar("BinaryOperatorGrammar").copy(
        insert=[
            Ref("ColumnPathOperatorSegment"),
            Ref("InlinePathOperatorSegment"),
        ]
    ),
    ArithmeticBinaryOperatorGrammar=ansi_dialect.get_grammar(
        "ArithmeticBinaryOperatorGrammar"
    ).copy(
        insert=[
            Ref("DivOperatorSegment"),
            Ref("ModOperatorSegment"),
        ],
    ),
    DateTimeLiteralGrammar=Sequence(
        # MySQL does not require the keyword to be specified:
        # https://dev.mysql.com/doc/refman/8.0/en/date-and-time-literals.html
        OneOf(
            "DATE",
            "TIME",
            "TIMESTAMP",
            optional=True,
        ),
        OneOf(
            TypedParser(
                "single_quote",
                LiteralSegment,
                type="date_constructor_literal",
            ),
            Ref("NumericLiteralSegment"),
        ),
    ),
    QuotedLiteralSegment=AnyNumberOf(
        # MySQL allows whitespace-concatenated string literals (#1488).
        # Since these string literals can have comments between them,
        # we use grammar to handle this.
        TypedParser(
            "single_quote",
            LiteralSegment,
            type="quoted_literal",
        ),
        Ref("DoubleQuotedLiteralSegment"),
        min_times=1,
    ),
    UniqueKeyGrammar=Sequence(
        "UNIQUE",
        Ref.keyword("KEY", optional=True),
    ),
    # Odd syntax, but pr
    CharCharacterSetGrammar=Ref.keyword("BINARY"),
    # A statement ends at `;`, at another delimiter set with `DELIMITER`, or at
    # `\g` or `\G`.
    DelimiterGrammar=OneOf(
        Ref("SemicolonSegment"),
        Ref("ClientDelimiterSegment"),
        Ref("ClientGoSegment"),
    ),
    ParameterNameSegment=RegexParser(
        r"`?[A-Za-z0-9_$]*`?", CodeSegment, type="parameter"
    ),
    AndOperatorGrammar=OneOf(
        StringParser("AND", BinaryOperatorSegment),
        StringParser("&&", BinaryOperatorSegment),
    ),
    OrOperatorGrammar=OneOf(
        StringParser("OR", BinaryOperatorSegment),
        StringParser("||", BinaryOperatorSegment),
        StringParser("XOR", BinaryOperatorSegment),
    ),
    NotOperatorGrammar=OneOf(
        StringParser("NOT", KeywordSegment, type="keyword"),
        StringParser("!", CodeSegment, type="not_operator"),
    ),
    Expression_C_Grammar=Sequence(
        Sequence(
            Ref("SessionVariableNameSegment"),
            Ref("WalrusOperatorSegment"),
            optional=True,
        ),
        ansi_dialect.get_grammar("Expression_C_Grammar"),
    ),
    ColumnConstraintDefaultGrammar=OneOf(
        Bracketed(ansi_dialect.get_grammar("ColumnConstraintDefaultGrammar")),
        ansi_dialect.get_grammar("ColumnConstraintDefaultGrammar"),
    ),
    NakedIdentifierSegment=SegmentGenerator(
        lambda dialect: RegexParser(
            r"([A-Z0-9_$]*[A-Z$][A-Z0-9_$]*)|_",
            IdentifierSegment,
            type="naked_identifier",
            anti_template=r"^(" + r"|".join(sorted(dialect.keywords.reserved)) + r")$",
        )
    ),
    LikeGrammar=OneOf("LIKE", "RLIKE", "REGEXP"),
    # https://dev.mysql.com/doc/refman/8.4/en/json-search-functions.html#operator_member-of
    PatternMatchingGrammar=Sequence("MEMBER", "OF"),
    CollateGrammar=Sequence("COLLATE", Ref("CollationReferenceSegment")),
    ComparisonOperatorGrammar=ansi_dialect.get_grammar(
        "ComparisonOperatorGrammar"
    ).copy(insert=[Ref("NullSafeEqualsSegment")]),
)


class ClientDelimiterSymbolSegment(ClientTextSegment, SymbolSegment):
    """The client's delimiter, as a statement terminator.

    A symbol like `;`, and still client text, so that a reparse never reads
    `$$` as a name.
    """

    type = "client_delimiter_symbol"


mysql_dialect.add(
    ClientDelimiterSegment=TypedParser(
        "client_delimiter", ClientDelimiterSymbolSegment, type="statement_terminator"
    ),
    # `\g` and `\G` (raw_upper of both).
    ClientGoSegment=StringParser("\\G", SymbolSegment, type="statement_terminator"),
    # A client command ends with its line, so needs no delimiter after it.
    ClientCommandIgnoredSegment=TypedParser(
        "client_command_ignored", ClientTextSegment, type="client_command_ignored"
    ),
    ClientCommandGrammar=OneOf(
        Ref("DelimiterStatement"),
        Ref("SourceStatementSegment"),
    ),
    DoubleQuotedLiteralSegment=TypedParser(
        "double_quote",
        LiteralSegment,
        type="quoted_literal",
        trim_chars=('"',),
    ),
    # MySQL allows the usage of a double quoted identifier for an alias.
    DoubleQuotedIdentifierSegment=TypedParser(
        "double_quote", IdentifierSegment, type="quoted_identifier"
    ),
    AtSignLiteralSegment=TypedParser(
        "at_sign_literal",
        LiteralSegment,
        type="at_sign_literal",
    ),
    SystemVariableSegment=RegexParser(
        r"@@((session|global|local|persist|persist_only)\.)?[A-Za-z0-9_]+",
        CodeSegment,
        type="system_variable",
    ),
    DivOperatorSegment=StringParser("DIV", KeywordSegment, type="binary_operator"),
    ModOperatorSegment=StringParser("MOD", KeywordSegment, type="binary_operator"),
    DoubleQuotedJSONPath=TypedParser(
        "double_quote",
        CodeSegment,
        type="json_path",
        trim_chars=('"',),
    ),
    SingleQuotedJSONPath=TypedParser(
        "single_quote",
        CodeSegment,
        type="json_path",
        trim_chars=("'",),
    ),
    DualIdentifierSegment=StringParser(
        "DUAL", IdentifierSegment, type="naked_identifier"
    ),
    CharsetGrammar=OneOf(Sequence("CHARACTER", "SET"), "CHARSET"),
    # A character set *name* (e.g. ``ascii``, ``utf8mb4``, ``latin1``).
    # Matched as its own ``character_set`` type rather than a ``naked_identifier``
    # so that rule RF04 (keywords used as identifiers) does not flag charset names
    # that happen to be unreserved keywords -- ``ascii`` being the common case.
    # Reserved keywords are excluded here (so ``CHARACTER SET DEFAULT`` still
    # parses ``DEFAULT`` as a keyword); the one reserved keyword that is a valid
    # charset name, ``BINARY``, is offered explicitly at each usage site.
    CharacterSetSegment=SegmentGenerator(
        lambda dialect: RegexParser(
            r"[A-Z0-9_]*[A-Z][A-Z0-9_]*",
            CodeSegment,
            type="character_set",
            anti_template=r"^(" + r"|".join(sorted(dialect.keywords.reserved)) + r")$",
        )
    ),
    # A character set introducer: `_` and a character set name. A `_word` that
    # is not a character set is an ordinary identifier.
    CharacterSetIntroducerSegment=SegmentGenerator(
        lambda dialect: RegexParser(
            r"_(?:" + r"|".join(sorted(dialect.sets("character_set_names"))) + r")\Z",
            CodeSegment,
            type="character_set_introducer",
        )
    ),
    # The national string `N'text'`, lexed as one token like `X'41'`: `N 'x'`
    # and `N"x"` are the column `N` with an alias.
    QuotedLiteralSegmentWithN=TypedParser(
        "single_quote_with_n", LiteralSegment, type="quoted_literal"
    ),
)


class CollationReferenceSegment(ansi.CollationReferenceSegment):
    """A reference to a collation.

    MySQL and MariaDB accept the reserved keyword ``BINARY`` as a collation name
    (the ``binary`` collation), which the ANSI identifier-only grammar rejects.
    Offering it as a keyword (rather than a naked identifier) also keeps rule RF04
    from flagging it. Other collation names are never keywords, so they keep the
    inherited identifier grammar.
    """

    type = "collation_reference"
    match_grammar: Matchable = OneOf(
        Ref.keyword("BINARY"),
        ansi.CollationReferenceSegment.match_grammar,
    )


class GroupByClauseSegment(ansi.GroupByClauseSegment):
    """A MySQL `GROUP BY` clause, adding the `WITH ROLLUP` modifier.

    https://dev.mysql.com/doc/refman/8.0/en/group-by-modifiers.html
    """

    match_grammar = ansi.GroupByClauseSegment.match_grammar.copy(
        insert=[Sequence("WITH", "ROLLUP", optional=True)],
        # Insert before ANSI's trailing ``Dedent`` so ``WITH ROLLUP`` stays
        # inside the ``GROUP BY`` indentation block rather than escaping it and
        # dedenting onto its own line (review feedback on #8066).
        before=Dedent,
    )


class TableReferenceSegment(ansi.TableReferenceSegment):
    """A reference to a table.

    MySQL-family dialects allow the special `DUAL` pseudo-table in `FROM`
    clauses.
    """

    match_grammar: Matchable = OneOf(
        Ref("DualIdentifierSegment"),
        Delimited(
            Ref("SingleIdentifierGrammar"),
            delimiter=Ref("ObjectReferenceDelimiterGrammar"),
            terminators=[Ref("ObjectReferenceTerminatorGrammar")],
            allow_gaps=False,
        ),
    )


class AliasExpressionSegment(ansi.AliasExpressionSegment):
    """A reference to an object with an `AS` clause.

    The optional AS keyword allows both implicit and explicit aliasing.
    """

    type = "alias_expression"
    match_grammar = Sequence(
        Indent,
        Ref("AsAliasOperatorSegment", optional=True),
        OneOf(
            Sequence(
                Ref("SingleIdentifierGrammar"),
                Bracketed(Ref("SingleIdentifierListSegment"), optional=True),
            ),
            Ref("SingleQuotedIdentifierSegment"),
            Ref("DoubleQuotedIdentifierSegment"),
        ),
        Dedent,
    )


class CurrentTimestampLikeFunctionNameSegment(BaseSegment):
    """MySQL timestamp function names used in column defaults."""

    type = "function_name"
    match_grammar = OneOf(
        Ref.keyword("CURRENT_TIMESTAMP"),
        Ref.keyword("NOW"),
        Ref.keyword("LOCALTIME"),
        Ref.keyword("LOCALTIMESTAMP"),
    )


class CurrentTimestampLikeFunctionContentsSegment(BaseSegment):
    """MySQL timestamp function contents used in column defaults."""

    type = "function_contents"
    match_grammar = Bracketed(Ref("NumericLiteralSegment", optional=True))


class CurrentTimestampLikeFunctionSegment(BaseSegment):
    """MySQL parenthesized timestamp function forms."""

    type = "function"
    match_grammar = Sequence(
        Ref("CurrentTimestampLikeFunctionNameSegment"),
        Ref("CurrentTimestampLikeFunctionContentsSegment"),
    )


class JsonTableColumnsClauseSegment(BaseSegment):
    """The COLUMNS clause in a JSON_TABLE function.

    The column names defined here describe the shape of the table produced by
    JSON_TABLE; they are not references to columns of an outer table, so they
    are modelled as identifiers rather than column references.

    https://dev.mysql.com/doc/refman/8.0/en/json-table-functions.html
    """

    type = "json_table_columns_clause"

    # A single column definition. Defined locally because it is only used
    # inside this clause; the NESTED branch recurses through the clause itself.
    _column_definition: Matchable = OneOf(
        # name FOR ORDINALITY
        Sequence(
            Ref("SingleIdentifierGrammar"),
            "FOR",
            "ORDINALITY",
        ),
        # NESTED [PATH] path COLUMNS (...)
        Sequence(
            "NESTED",
            Ref.keyword("PATH", optional=True),
            Ref("QuotedLiteralSegment"),
            Ref("JsonTableColumnsClauseSegment"),
        ),
        # name type [EXISTS] PATH path [on_empty] [on_error]
        Sequence(
            Ref("SingleIdentifierGrammar"),
            Ref("DatatypeSegment"),
            OneOf(
                Sequence("EXISTS", "PATH", Ref("QuotedLiteralSegment")),
                Sequence(
                    "PATH",
                    Ref("QuotedLiteralSegment"),
                    # on_empty / on_error handlers, in either order
                    AnyNumberOf(
                        Sequence(
                            OneOf(
                                "NULL",
                                "ERROR",
                                Sequence("DEFAULT", Ref("QuotedLiteralSegment")),
                            ),
                            "ON",
                            OneOf("EMPTY", "ERROR"),
                        ),
                    ),
                ),
            ),
        ),
    )

    match_grammar: Matchable = Sequence(
        "COLUMNS",
        Bracketed(
            Delimited(
                _column_definition,
            ),
        ),
    )


class JsonTableFunctionContentsSegment(BaseSegment):
    """JSON_TABLE function contents.

    https://dev.mysql.com/doc/refman/8.0/en/json-table-functions.html
    """

    type = "function_contents"
    match_grammar: Matchable = Bracketed(
        Ref("ExpressionSegment"),
        Ref("CommaSegment"),
        Ref("QuotedLiteralSegment"),
        Ref("JsonTableColumnsClauseSegment"),
    )


class JsonTableFunctionNameSegment(BaseSegment):
    """JSON_TABLE function name segment.

    Specified as type function_name so that linting rules identify it properly.
    """

    type = "function_name"
    match_grammar: Matchable = StringParser(
        "JSON_TABLE", WordSegment, type="function_name_identifier"
    )


class FunctionSegment(ansi.FunctionSegment):
    """A scalar or aggregate function, with JSON_TABLE and JSON_VALUE support."""

    match_grammar = ansi.FunctionSegment.match_grammar.copy(
        insert=[
            Sequence(
                Ref("JsonTableFunctionNameSegment"),
                Ref("JsonTableFunctionContentsSegment"),
            ),
            Sequence(
                Ref("JsonValueFunctionNameSegment"),
                Ref("JsonValueFunctionContentsSegment"),
            ),
            Sequence(
                Ref("ConvertFunctionNameSegment"),
                Ref("ConvertFunctionContentsSegment"),
            ),
            Sequence(
                Ref("GroupConcatFunctionNameSegment"),
                Ref("GroupConcatFunctionContentsSegment"),
                # The parser accepts OVER here, although neither server can
                # execute GROUP_CONCAT as a window function yet.
                Ref("OverClauseSegment", optional=True),
            ),
        ],
        at=0,
    )


class MatchAgainstExpressionSegment(BaseSegment):
    """A full-text search, `MATCH (col, ...) AGAINST (expr [search_modifier])`.

    https://dev.mysql.com/doc/refman/8.0/en/fulltext-search.html
    """

    type = "match_against_expression"
    match_grammar: Matchable = Sequence(
        "MATCH",
        Bracketed(Delimited(Ref("ColumnReferenceSegment"))),
        "AGAINST",
        Bracketed(
            Ref("ExpressionSegment"),
            OneOf(
                Sequence(
                    "IN",
                    "NATURAL",
                    "LANGUAGE",
                    "MODE",
                    Sequence("WITH", "QUERY", "EXPANSION", optional=True),
                ),
                Sequence("IN", "BOOLEAN", "MODE"),
                Sequence("WITH", "QUERY", "EXPANSION"),
                optional=True,
            ),
        ),
    )


class ColumnDefinitionSegment(BaseSegment):
    """A column definition, e.g. for CREATE TABLE or ALTER TABLE."""

    type = "column_definition"
    match_grammar = Sequence(
        Ref("SingleIdentifierGrammar"),  # Column name
        OneOf(  # Column type
            # DATETIME and TIMESTAMP take special logic
            Ref(
                "DatatypeSegment",
                exclude=OneOf("DATETIME", "TIMESTAMP"),
            ),
            Sequence(
                OneOf("DATETIME", "TIMESTAMP"),
                Ref("BracketedArguments", optional=True),  # Precision
                AnyNumberOf(
                    # Allow NULL/NOT NULL, DEFAULT, and ON UPDATE in any order
                    Sequence(Sequence("NOT", optional=True), "NULL", optional=True),
                    Sequence(
                        "DEFAULT",
                        OneOf(
                            Ref("CurrentTimestampLikeFunctionSegment"),
                            Ref("BareFunctionSegment"),
                            Ref("NumericLiteralSegment"),
                            Ref("QuotedLiteralSegment"),
                            "NULL",
                        ),
                        optional=True,
                    ),
                    Sequence(
                        "ON",
                        "UPDATE",
                        OneOf(
                            Ref("CurrentTimestampLikeFunctionSegment"),
                            Ref("BareFunctionSegment"),
                        ),
                        optional=True,
                    ),
                    optional=True,
                ),
            ),
        ),
        Bracketed(Anything(), optional=True),  # For types like VARCHAR(100)
        AnyNumberOf(
            Ref("ColumnConstraintSegment", optional=True),
        ),
    )


class CreateTableStatementSegment(ansi.CreateTableStatementSegment):
    """Create table segment.

    https://dev.mysql.com/doc/refman/8.0/en/create-table.html
    """

    match_grammar = Sequence(
        "CREATE",
        Ref("OrReplaceGrammar", optional=True),
        Ref("TemporaryTransientGrammar", optional=True),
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
                Sequence(
                    Ref.keyword("AS", optional=True),
                    OptionallyBracketed(Ref("SelectableGrammar")),
                    optional=True,
                ),
            ),
            # Create AS syntax:
            Sequence(
                Ref.keyword("AS", optional=True),
                OptionallyBracketed(Ref("SelectableGrammar")),
            ),
            # Create like syntax
            Sequence("LIKE", Ref("TableReferenceSegment")),
        ),
        Ref("TableEndClauseSegment", optional=True),
        AnyNumberOf(
            Sequence(
                Ref.keyword("DEFAULT", optional=True),
                OneOf(
                    Ref("ParameterNameSegment"),
                    Ref("CharsetGrammar"),
                    Sequence(OneOf("DATA", "INDEX"), "DIRECTORY"),
                    Sequence("WITH", "SYSTEM"),
                ),
                Ref("EqualsSegment", optional=True),
                OneOf(
                    Ref("LiteralGrammar"),
                    Ref("ParameterNameSegment"),
                    Ref("QuotedLiteralSegment"),
                    Ref("SingleQuotedIdentifierSegment"),
                    Ref("NumericLiteralSegment"),
                    "DEFAULT",
                    # Union option
                    Bracketed(
                        Delimited(Ref("TableReferenceSegment")),
                    ),
                ),
            ),
            # Partition Options
            # https://dev.mysql.com/doc/refman/8.0/en/create-table.html#create-table-partitioning
            Sequence(
                "PARTITION",
                "BY",
                OneOf(
                    Sequence(
                        Ref.keyword("LINEAR", optional=True),
                        OneOf(
                            Sequence("HASH", Ref("ExpressionSegment")),
                            Sequence(
                                "KEY",
                                Sequence(
                                    "ALGORITHM",
                                    Ref("EqualsSegment"),
                                    Ref("NumericLiteralSegment"),
                                    optional=True,
                                ),
                                Delimited(Ref("ColumnReferenceSegment")),
                            ),
                        ),
                    ),
                    Sequence(
                        OneOf("RANGE", "LIST"),
                        OneOf(
                            Ref("ExpressionSegment"),
                            Bracketed(Delimited(Ref("ColumnReferenceSegment"))),
                        ),
                    ),
                ),
                Sequence("PARTITIONS", Ref("NumericLiteralSegment"), optional=True),
                Sequence(
                    "SUBPARTITION",
                    "BY",
                    Sequence(
                        Ref.keyword("LINEAR", optional=True),
                        OneOf(
                            Sequence("HASH", Ref("ExpressionSegment")),
                            Sequence(
                                "KEY",
                                Sequence(
                                    "ALGORITHM",
                                    Ref("EqualsSegment"),
                                    Ref("NumericLiteralSegment"),
                                    optional=True,
                                ),
                                Bracketed(Ref("ColumnReferenceSegment")),
                            ),
                        ),
                    ),
                    Sequence(
                        "SUBPARTITIONS",
                        Ref("NumericLiteralSegment"),
                        optional=True,
                    ),
                    optional=True,
                ),
                # optional partition_definition(s)
                AnyNumberOf(
                    Bracketed(
                        Delimited(
                            Ref("PartitionDefinitionGrammar"),
                        ),
                    ),
                ),
            ),
        ),
    )


class CreateUserStatementSegment(ansi.CreateUserStatementSegment):
    """`CREATE USER` statement.

    https://dev.mysql.com/doc/refman/8.0/en/create-user.html
    """

    match_grammar = Sequence(
        "CREATE",
        "USER",
        Ref("IfNotExistsGrammar", optional=True),
        Delimited(
            Sequence(
                Ref("RoleReferenceSegment"),
                Sequence(
                    Delimited(
                        Sequence(
                            "IDENTIFIED",
                            OneOf(
                                Sequence(
                                    "BY",
                                    OneOf(
                                        Sequence("RANDOM", "PASSWORD"),
                                        Ref("QuotedLiteralSegment"),
                                    ),
                                ),
                                Sequence(
                                    "WITH",
                                    Ref("ObjectReferenceSegment"),
                                    Sequence(
                                        OneOf(
                                            Sequence(
                                                "BY",
                                                OneOf(
                                                    Sequence("RANDOM", "PASSWORD"),
                                                    Ref("QuotedLiteralSegment"),
                                                ),
                                            ),
                                            Sequence("AS", Ref("QuotedLiteralSegment")),
                                            Sequence(
                                                "INITIAL",
                                                "AUTHENTICATION",
                                                "IDENTIFIED",
                                                OneOf(
                                                    Sequence(
                                                        "BY",
                                                        OneOf(
                                                            Sequence(
                                                                "RANDOM", "PASSWORD"
                                                            ),
                                                            Ref("QuotedLiteralSegment"),
                                                        ),
                                                    ),
                                                    Sequence(
                                                        "WITH",
                                                        Ref("ObjectReferenceSegment"),
                                                        "AS",
                                                        Ref("QuotedLiteralSegment"),
                                                    ),
                                                ),
                                            ),
                                        ),
                                        optional=True,
                                    ),
                                ),
                            ),
                        ),
                        delimiter="AND",
                    ),
                    optional=True,
                ),
            ),
        ),
        Sequence(
            "DEFAULT",
            "ROLE",
            Delimited(Ref("RoleReferenceSegment")),
            optional=True,
        ),
        Sequence(
            "REQUIRE",
            OneOf(
                "NONE",
                Delimited(
                    OneOf(
                        "SSL",
                        "X509",
                        Sequence("CIPHER", Ref("QuotedLiteralSegment")),
                        Sequence("ISSUER", Ref("QuotedLiteralSegment")),
                        Sequence("SUBJECT", Ref("QuotedLiteralSegment")),
                    ),
                    delimiter="AND",
                ),
            ),
            optional=True,
        ),
        Sequence(
            "WITH",
            AnyNumberOf(
                Sequence(
                    OneOf(
                        "MAX_QUERIES_PER_HOUR",
                        "MAX_UPDATES_PER_HOUR",
                        "MAX_CONNECTIONS_PER_HOUR",
                        "MAX_USER_CONNECTIONS",
                    ),
                    Ref("NumericLiteralSegment"),
                )
            ),
            optional=True,
        ),
        Sequence(
            AnyNumberOf(
                Sequence(
                    "PASSWORD",
                    "EXPIRE",
                    Sequence(
                        OneOf(
                            "DEFAULT",
                            "NEVER",
                            Sequence("INTERVAL", Ref("NumericLiteralSegment"), "DAY"),
                        ),
                        optional=True,
                    ),
                ),
                Sequence(
                    "PASSWORD",
                    "HISTORY",
                    OneOf("DEFAULT", Ref("NumericLiteralSegment")),
                ),
                Sequence(
                    "PASSWORD",
                    "REUSE",
                    "INTERVAL",
                    OneOf("DEFAULT", Sequence(Ref("NumericLiteralSegment"), "DAY")),
                ),
                Sequence(
                    "PASSWORD",
                    "REQUIRE",
                    "CURRENT",
                    Sequence(OneOf("DEFAULT", "OPTIONAL"), optional=True),
                ),
                Sequence("FAILED_LOGIN_ATTEMPTS", Ref("NumericLiteralSegment")),
                Sequence(
                    "PASSWORD_LOCK_TIME",
                    OneOf(Ref("NumericLiteralSegment"), "UNBOUNDED"),
                ),
            ),
            optional=True,
        ),
        Sequence("ACCOUNT", OneOf("UNLOCK", "LOCK"), optional=True),
        Sequence(
            OneOf("COMMENT", "ATTRIBUTE"),
            Ref("QuotedLiteralSegment"),
            optional=True,
        ),
    )


class UpsertClauseListSegment(BaseSegment):
    """An `ON DUPLICATE KEY UPDATE` statement.

    https://dev.mysql.com/doc/refman/8.0/en/insert-on-duplicate.html
    """

    type = "upsert_clause_list"
    match_grammar = Sequence(
        "ON",
        "DUPLICATE",
        "KEY",
        "UPDATE",
        Indent,
        Delimited(Ref("SetClauseSegment")),
        Dedent,
    )


class InsertRowAliasSegment(BaseSegment):
    """A row alias segment (used in `INSERT` statements).

    https://dev.mysql.com/doc/refman/8.0/en/insert.html
    """

    type = "insert_row_alias"
    match_grammar = Sequence(
        "AS",
        Ref("SingleIdentifierGrammar"),
        Bracketed(
            Ref("SingleIdentifierListSegment"),
            optional=True,
        ),
    )


class ExplainStatementSegment(ansi.ExplainStatementSegment):
    """An `EXPLAIN` statement, or its synonyms `DESCRIBE` and `DESC`.

    https://dev.mysql.com/doc/refman/8.4/en/explain.html
    """

    match_grammar: Matchable = Sequence(
        OneOf("EXPLAIN", "DESCRIBE", "DESC"),
        OneOf(
            # Table structure: EXPLAIN tbl_name [col_name | wild]
            Sequence(
                Ref("TableReferenceSegment"),
                OneOf(
                    Ref("ColumnReferenceSegment"),
                    Ref("QuotedLiteralSegment"),
                    optional=True,
                ),
            ),
            # Execution plan
            Sequence(
                Ref.keyword("ANALYZE", optional=True),
                Sequence(
                    "FORMAT",
                    Ref("EqualsSegment"),
                    OneOf("TRADITIONAL", "JSON", "TREE"),
                    optional=True,
                ),
                Sequence("INTO", Ref("SessionVariableNameSegment"), optional=True),
                OneOf(
                    Sequence("FOR", "CONNECTION", Ref("NumericLiteralSegment")),
                    Sequence(
                        Sequence(
                            "FOR",
                            OneOf("SCHEMA", "DATABASE"),
                            Ref("DatabaseReferenceSegment"),
                            optional=True,
                        ),
                        OneOf(
                            Ref("SelectableGrammar"),
                            Ref("InsertStatementSegment"),
                            Ref("ReplaceSegment"),
                            Ref("UpdateStatementSegment"),
                            Ref("DeleteStatementSegment"),
                        ),
                    ),
                ),
            ),
        ),
    )


class DescribeStatementSegment(ansi.DescribeStatementSegment):
    """In MySQL `DESCRIBE` is a synonym of `EXPLAIN`.

    It is handled by `ExplainStatementSegment`.
    """

    match_grammar: Matchable = Nothing()


class InsertStatementSegment(BaseSegment):
    """An `INSERT` statement.

    https://dev.mysql.com/doc/refman/8.0/en/insert.html
    """

    type = "insert_statement"
    match_grammar = Sequence(
        "INSERT",
        OneOf(
            "LOW_PRIORITY",
            "DELAYED",
            "HIGH_PRIORITY",
            optional=True,
        ),
        Ref.keyword("IGNORE", optional=True),
        Ref.keyword("INTO", optional=True),
        Indent,
        Ref("TableReferenceSegment"),
        Sequence(
            "PARTITION",
            Bracketed(
                Ref("SingleIdentifierListSegment"),
            ),
            optional=True,
        ),
        Ref("BracketedColumnReferenceListGrammar", optional=True),
        Dedent,
        AnySetOf(
            OneOf(
                Ref("ValuesClauseSegment"),
                Ref("SetClauseListSegment"),
                Ref("SelectableGrammar"),
                optional=False,
            ),
            Ref("InsertRowAliasSegment", optional=True),
            Ref("UpsertClauseListSegment", optional=True),
        ),
    )


class DeleteTargetTableSegment(BaseSegment):
    """A target table used in `DELETE` statement.

    https://dev.mysql.com/doc/refman/8.0/en/delete.html
    """

    type = "delete_target_table"
    match_grammar = Sequence(
        Ref("TableReferenceSegment"),
        Sequence(Ref("DotSegment"), Ref("StarSegment"), optional=True),
    )


class DeleteUsingClauseSegment(BaseSegment):
    """A `USING` clause froma `DELETE` Statement`."""

    type = "using_clause"
    match_grammar = Sequence(
        "USING",
        Delimited(
            Ref("FromExpressionSegment"),
        ),
    )


class DeleteStatementSegment(BaseSegment):
    """A `DELETE` statement.

    https://dev.mysql.com/doc/refman/8.0/en/delete.html
    """

    type = "delete_statement"
    match_grammar = Sequence(
        "DELETE",
        Ref.keyword("LOW_PRIORITY", optional=True),
        Ref.keyword("QUICK", optional=True),
        Ref.keyword("IGNORE", optional=True),
        OneOf(
            Sequence(
                "FROM",
                Indent,
                Delimited(
                    Ref("DeleteTargetTableSegment"),
                    terminators=["USING"],
                ),
                Dedent,
                Ref("DeleteUsingClauseSegment"),
                Ref("WhereClauseSegment", optional=True),
            ),
            Sequence(
                Indent,
                Delimited(
                    Ref("DeleteTargetTableSegment"),
                    terminators=["FROM"],
                ),
                Dedent,
                Ref("FromClauseSegment"),
                Ref("WhereClauseSegment", optional=True),
            ),
            Sequence(
                Ref("FromClauseSegment"),
                Ref("SelectPartitionClauseSegment", optional=True),
                Ref("WhereClauseSegment", optional=True),
                Ref("OrderByClauseSegment", optional=True),
                Ref("LimitClauseSegment", optional=True),
            ),
        ),
    )


class ColumnConstraintSegment(ansi.ColumnConstraintSegment):
    """A column option; each CREATE TABLE column can have 0 or more."""

    match_grammar: Matchable = OneOf(
        ansi.ColumnConstraintSegment.match_grammar,
        # [CONSTRAINT [symbol]] CHECK (expr) [[NOT] ENFORCED]
        # https://dev.mysql.com/doc/refman/8.4/en/create-table-check-constraints.html
        Sequence(
            Sequence(
                "CONSTRAINT",
                Ref("ObjectReferenceSegment", optional=True),
                optional=True,
            ),
            "CHECK",
            Bracketed(Ref("ExpressionSegment")),
            OneOf(
                "ENFORCED",
                Sequence("NOT", "ENFORCED"),
                optional=True,
            ),
        ),
        Sequence(
            Ref("CharsetGrammar"),
            OneOf(
                # Bare charset name -> ``character_set`` (kept ahead of the
                # identifier grammar so unquoted names win this type); the
                # identifier grammar still covers back-tick-quoted names.
                Ref("CharacterSetSegment"),
                "BINARY",
                Ref("SingleIdentifierGrammar"),
                Ref("SingleQuotedIdentifierSegment"),
                Ref("DoubleQuotedIdentifierSegment"),
                "DEFAULT",
            ),
        ),
        Ref("CollateGrammar"),
        Sequence(
            Sequence("GENERATED", "ALWAYS", optional=True),
            "AS",
            Bracketed(Ref("ExpressionSegment")),
            OneOf("STORED", "VIRTUAL", optional=True),
        ),
        Sequence("SRID", Ref("NumericLiteralSegment")),
        OneOf("INVISIBLE", "VISIBLE"),
    )


class IndexTypeGrammar(BaseSegment):
    """index_type in table_constraint."""

    type = "index_type"
    match_grammar = Sequence(
        "USING",
        OneOf("BTREE", "HASH"),
    )


class IndexOptionsSegment(BaseSegment):
    """index_option in `CREATE TABLE` and `ALTER TABLE` statement.

    https://dev.mysql.com/doc/refman/8.0/en/create-table.html
    https://dev.mysql.com/doc/refman/8.0/en/alter-table.html
    """

    type = "index_option"
    match_grammar = AnySetOf(
        Sequence(
            "KEY_BLOCK_SIZE",
            Ref("EqualsSegment", optional=True),
            Ref("NumericLiteralSegment"),
        ),
        Ref("IndexTypeGrammar"),
        Sequence("WITH", "PARSER", Ref("ObjectReferenceSegment")),
        Ref("CommentClauseSegment"),
        OneOf("VISIBLE", "INVISIBLE"),
        # (SECONDARY_)ENGINE_ATTRIBUTE supported in `CREATE TABLE`
        Sequence(
            "ENGINE_ATTRIBUTE",
            Ref("EqualsSegment", optional=True),
            Ref("QuotedLiteralSegment"),
        ),
        Sequence(
            "SECONDARY_ENGINE_ATTRIBUTE",
            Ref("EqualsSegment", optional=True),
            Ref("QuotedLiteralSegment"),
        ),
    )


class TableConstraintSegment(BaseSegment):
    """A table constraint, e.g. for CREATE TABLE, ALTER TABLE.

    https://dev.mysql.com/doc/refman/8.0/en/create-table.html
    https://dev.mysql.com/doc/refman/8.0/en/alter-table.html
    """

    type = "table_constraint"
    # e.g. CONSTRAINT constraint_1 PRIMARY KEY(column_1)
    match_grammar = OneOf(
        Sequence(
            Sequence(  # [ CONSTRAINT <Constraint name> ]
                "CONSTRAINT",
                Ref("ObjectReferenceSegment", optional=True),
                optional=True,
            ),
            OneOf(
                # UNIQUE [INDEX | KEY] [index_name] [index_type] (key_part,...)
                # [index_option] ...
                Sequence(
                    "UNIQUE",
                    OneOf("INDEX", "KEY", optional=True),
                    Ref("IndexReferenceSegment", optional=True),
                    Ref("IndexTypeGrammar", optional=True),
                    Ref("BracketedKeyPartListGrammar"),
                    Ref("IndexOptionsSegment", optional=True),
                ),
                # PRIMARY KEY [index_type] (key_part,...) [index_option] ...
                Sequence(
                    Ref("PrimaryKeyGrammar"),
                    Ref("IndexTypeGrammar", optional=True),
                    # Columns making up PRIMARY KEY constraint
                    Ref("BracketedKeyPartListGrammar"),
                    Ref("IndexOptionsSegment", optional=True),
                ),
                # FOREIGN KEY [index_name] (col_name,...) reference_definition
                Sequence(
                    # REFERENCES reftable [ ( refcolumn [, ... ] ) ]
                    Ref("ForeignKeyGrammar"),
                    Ref("IndexReferenceSegment", optional=True),
                    # Local columns making up FOREIGN KEY constraint
                    Ref("BracketedColumnReferenceListGrammar"),
                    "REFERENCES",
                    Ref("ColumnReferenceSegment"),
                    # Foreign columns making up FOREIGN KEY constraint
                    Ref("BracketedColumnReferenceListGrammar"),
                    # Later add support for [MATCH FULL/PARTIAL/SIMPLE] ?
                    # Later add support for [ ON DELETE/UPDATE action ] ?
                    AnyNumberOf(
                        Sequence(
                            "ON",
                            OneOf("DELETE", "UPDATE"),
                            OneOf(
                                "RESTRICT",
                                "CASCADE",
                                Sequence("SET", "NULL"),
                                Sequence("NO", "ACTION"),
                                Sequence("SET", "DEFAULT"),
                            ),
                            optional=True,
                        ),
                    ),
                ),
                # CHECK (expr) [[NOT] ENFORCED]
                Sequence(
                    "CHECK",
                    Bracketed(Ref("ExpressionSegment")),
                    OneOf(
                        "ENFORCED",
                        Sequence("NOT", "ENFORCED"),
                        optional=True,
                    ),
                ),
            ),
        ),
        # {INDEX | KEY} [index_name] [index_type] (key_part,...) [index_option] ...
        Sequence(
            OneOf("INDEX", "KEY"),
            Ref("IndexReferenceSegment", optional=True),
            Ref("IndexTypeGrammar", optional=True),
            Ref("BracketedKeyPartListGrammar"),
            Ref("IndexOptionsSegment", optional=True),
        ),
        # {FULLTEXT | SPATIAL} [INDEX | KEY] [index_name] (key_part,...)
        # [index_option] ...
        Sequence(
            OneOf("FULLTEXT", "SPATIAL"),
            OneOf("INDEX", "KEY", optional=True),
            Ref("IndexReferenceSegment", optional=True),
            Ref("BracketedKeyPartListGrammar"),
            Ref("IndexOptionsSegment", optional=True),
        ),
    )


class CreateIndexStatementSegment(ansi.CreateIndexStatementSegment):
    """A `CREATE INDEX` statement.

    https://dev.mysql.com/doc/refman/8.0/en/create-index.html
    https://mariadb.com/kb/en/create-index/
    """

    match_grammar = Sequence(
        "CREATE",
        OneOf("UNIQUE", "FULLTEXT", "SPATIAL", optional=True),
        "INDEX",
        Ref("IndexReferenceSegment"),
        Ref("IndexTypeGrammar", optional=True),
        "ON",
        Ref("TableReferenceSegment"),
        Ref("BracketedKeyPartListGrammar"),
        Ref("IndexOptionsSegment", optional=True),
        AnySetOf(
            Sequence(
                "ALGORITHM",
                Ref("EqualsSegment", optional=True),
                OneOf("DEFAULT", "INPLACE", "COPY", "NOCOPY", "INSTANT"),
            ),
            Sequence(
                "LOCK",
                Ref("EqualsSegment", optional=True),
                OneOf("DEFAULT", "NONE", "SHARED", "EXCLUSIVE"),
            ),
        ),
    )


class IntervalExpressionSegment(BaseSegment):
    """An interval expression segment.

    https://dev.mysql.com/doc/refman/8.0/en/date-and-time-functions.html#function_adddate
    """

    type = "interval_expression"
    match_grammar = Sequence(
        "INTERVAL",
        OneOf(
            Ref("DatetimeUnitSegment"),
            Sequence(Ref("ExpressionSegment"), Ref("DatetimeUnitSegment")),
        ),
    )


mysql_dialect.add(
    AddDropSystemVersioningGrammar=Nothing(),
    # partition_definition, shared by CREATE TABLE and ALTER TABLE.
    # https://dev.mysql.com/doc/refman/8.4/en/create-table.html
    PartitionDefinitionGrammar=Sequence(
        "PARTITION",
        Ref("ColumnReferenceSegment"),
        AnyNumberOf(
            Sequence(
                "VALUES",
                OneOf(
                    Sequence(
                        "LESS",
                        "THAN",
                        OneOf(
                            "MAXVALUE",
                            Bracketed(
                                # RANGE COLUMNS takes a list, one value per column.
                                Delimited(
                                    "MAXVALUE",
                                    Ref("ExpressionSegment"),
                                    Ref("ColumnReferenceSegment"),
                                    Ref("NumericLiteralSegment"),
                                    Ref("LiteralGrammar"),
                                ),
                            ),
                        ),
                    ),
                    Sequence(
                        "IN",
                        Bracketed(
                            Delimited(
                                OneOf(
                                    Ref("LiteralGrammar"),
                                    Ref("ObjectReferenceSegment"),
                                ),
                            ),
                        ),
                    ),
                ),
            ),
            Sequence(
                OneOf(
                    Ref("ParameterNameSegment"),
                    Ref("CharsetGrammar"),
                    Sequence(
                        OneOf("DATA", "INDEX"),
                        "DIRECTORY",
                    ),
                    Sequence("WITH", "SYSTEM"),
                ),
                Ref("EqualsSegment", optional=True),
                OneOf(
                    Ref("LiteralGrammar"),
                    Ref("ParameterNameSegment"),
                    Ref("QuotedLiteralSegment"),
                    Ref("SingleQuotedIdentifierSegment"),
                    Ref("NumericLiteralSegment"),
                    "DEFAULT",
                    # Union option
                    Bracketed(
                        Delimited(Ref("TableReferenceSegment")),
                    ),
                ),
            ),
            # optional subpartition_definition(s)
            Sequence(
                Ref.keyword("SUBPARTITION", optional=True),
                Ref("LiteralGrammar"),
                AnyNumberOf(
                    Sequence(
                        "VALUES",
                        OneOf(
                            Sequence(
                                "LESS",
                                "THAN",
                                OneOf(
                                    "MAXVALUE",
                                    Bracketed(Ref("ExpressionSegment")),
                                    Bracketed(Ref("ColumnReferenceSegment")),
                                ),
                            ),
                            Sequence(
                                "IN",
                                Bracketed(Ref("ObjectReferenceSegment")),
                            ),
                        ),
                    ),
                    Sequence(
                        OneOf(
                            Ref("ParameterNameSegment"),
                            Ref("CharsetGrammar"),
                            Sequence(
                                OneOf("DATA", "INDEX"),
                                "DIRECTORY",
                            ),
                            Sequence("WITH", "SYSTEM"),
                        ),
                        Ref(
                            "EqualsSegment",
                            optional=True,
                        ),
                        OneOf(
                            Ref("LiteralGrammar"),
                            Ref("ParameterNameSegment"),
                            Ref("QuotedLiteralSegment"),
                            Ref("SingleQuotedIdentifierSegment"),
                            Ref("NumericLiteralSegment"),
                            "DEFAULT",
                            # Union option
                            Bracketed(
                                Delimited(Ref("TableReferenceSegment")),
                            ),
                        ),
                    ),
                ),
            ),
        ),
    ),
    # The ALTER TABLE partition options which don't just name existing partitions.
    # https://dev.mysql.com/doc/refman/8.4/en/alter-table-partition-operations.html
    AlterTablePartitionDefinitionGrammar=OneOf(
        Sequence(
            "ADD",
            "PARTITION",
            Ref("AddPartitionIfNotExistsGrammar", optional=True),
            OneOf(
                Bracketed(Delimited(Ref("PartitionDefinitionGrammar"))),
                Sequence("PARTITIONS", Ref("NumericLiteralSegment")),
            ),
        ),
        Sequence(
            "REORGANIZE",
            "PARTITION",
            Delimited(Ref("SingleIdentifierGrammar")),
            "INTO",
            Bracketed(Delimited(Ref("PartitionDefinitionGrammar"))),
        ),
        Sequence("REMOVE", "PARTITIONING"),
    ),
    # ADD PARTITION IF NOT EXISTS; MariaDB only.
    AddPartitionIfNotExistsGrammar=Nothing(),
    ReplicaChannelOptionGrammar=Sequence(
        "FOR",
        "CHANNEL",
        OneOf(Ref("QuotedLiteralSegment"), Ref("ObjectReferenceSegment")),
    ),
    ServerOptionsGrammar=Sequence(
        "OPTIONS",
        Bracketed(
            Delimited(
                Sequence(
                    OneOf(
                        "HOST",
                        "DATABASE",
                        "USER",
                        "PASSWORD",
                        "SOCKET",
                        "OWNER",
                        "PORT",
                    ),
                    OneOf(Ref("QuotedLiteralSegment"), Ref("NumericLiteralSegment")),
                )
            )
        ),
    ),
    TriggerOrReplaceGrammar=Nothing(),
    # A trailing LIMIT on GROUP_CONCAT; MariaDB only.
    AggregateLimitClauseGrammar=Nothing(),
    # Transaction characteristics, shared by `START TRANSACTION` and
    # `SET TRANSACTION` so the accepted forms cannot drift apart. MySQL only
    # allows the access mode (and WITH CONSISTENT SNAPSHOT) on START; the
    # isolation level belongs to SET TRANSACTION (15.3.1 / 15.3.7).
    TransactionAccessModeGrammar=Sequence("READ", OneOf("WRITE", "ONLY")),
    TransactionIsolationLevelGrammar=Sequence(
        "ISOLATION",
        "LEVEL",
        OneOf(
            Sequence("READ", OneOf("COMMITTED", "UNCOMMITTED")),
            Sequence("REPEATABLE", "READ"),
            "SERIALIZABLE",
        ),
    ),
    # A trailing `WAIT n` / `NOWAIT` on LOCK TABLES; MariaDB only. Declared
    # here as a no-op so the shared grammar can reference it, and replaced by
    # WaitOptionSegment in dialect_mariadb.py.
    WaitOptionSegment=Nothing(),
    OutputParameterSegment=StringParser(
        "OUT", SymbolSegment, type="parameter_direction"
    ),
    InputParameterSegment=StringParser("IN", SymbolSegment, type="parameter_direction"),
    InputOutputParameterSegment=StringParser(
        "INOUT", SymbolSegment, type="parameter_direction"
    ),
    # A routine parameter: [IN | OUT | INOUT] name type. The name is required,
    # as on the server (`sp_pdparam`); MySQL allows a direction only on
    # procedure parameters.
    ProcedureParameterGrammar=Sequence(
        OneOf(
            Ref("OutputParameterSegment"),
            Ref("InputParameterSegment"),
            Ref("InputOutputParameterSegment"),
            optional=True,
        ),
        Ref("ParameterNameSegment"),
        Ref("RoutineDatatypeGrammar"),
    ),
    # The type of a routine parameter, return value or local variable: a data
    # type, which may carry a character set, then an optional collation
    # (`type opt_collate` in the server's grammar).
    RoutineDatatypeGrammar=Sequence(
        Ref("DatatypeSegment"),
        Sequence(
            Ref("CharsetGrammar"),
            OneOf(
                Ref("CharacterSetSegment"),
                "BINARY",
                Ref("SingleIdentifierGrammar"),
                Ref("QuotedLiteralSegment"),
            ),
            optional=True,
        ),
        Ref("CollateGrammar", optional=True),
    ),
    LocalVariableNameSegment=RegexParser(
        r"`?[a-zA-Z0-9_$]*`?",
        CodeSegment,
        type="variable",
    ),
    SessionVariableNameSegment=RegexParser(
        r"[@][a-zA-Z0-9_$]*",
        CodeSegment,
        type="variable",
    ),
    # The branches of a CASE statement, shared by its simple and searched forms.
    CaseStatementBranchesGrammar=Sequence(
        Indent,
        AnyNumberOf(
            Ref("CaseStatementWhenClauseSegment"),
            min_times=1,
        ),
        Ref("CaseStatementElseClauseSegment", optional=True),
        Dedent,
        "END",
        "CASE",
    ),
    # The body of a routine, trigger, event or handler: a BEGIN ... END block,
    # which keeps BEGIN at the header's level and indents its own contents, or
    # a single statement, indented under the header.
    ProceduralBodyGrammar=OneOf(
        Ref("CompoundStatementSegment"),
        Sequence(Indent, Ref("StatementSegment"), Dedent),
    ),
    WalrusOperatorSegment=StringParser(":=", SymbolSegment, type="assignment_operator"),
    VariableAssignmentSegment=Sequence(
        Ref("SessionVariableNameSegment"),
        Ref("WalrusOperatorSegment"),
        Ref("BaseExpressionElementGrammar"),
    ),
    ColumnPathOperatorSegment=StringParser(
        "->", SymbolSegment, type="column_path_operator"
    ),
    InlinePathOperatorSegment=StringParser(
        "->>", SymbolSegment, type="column_path_operator"
    ),
    BooleanDynamicSystemVariablesGrammar=OneOf(
        # Boolean dynamic system variables can be set to ON/OFF, TRUE/FALSE, or 0/1:
        # https://dev.mysql.com/doc/refman/8.0/en/dynamic-system-variables.html
        # This allows us to match ON/OFF & TRUE/FALSE as keywords and therefore apply
        # the correct capitalisation policy.
        OneOf("ON", "OFF"),
        OneOf("TRUE", "FALSE"),
    ),
    # (key_part, ...)
    # key_part: {col_name [(length)] | (expr)} [ASC | DESC]
    # https://dev.mysql.com/doc/refman/8.0/en/create-table.html
    # https://dev.mysql.com/doc/refman/8.0/en/alter-table.html
    # https://dev.mysql.com/doc/refman/8.0/en/create-index.html
    BracketedKeyPartListGrammar=Bracketed(
        Delimited(
            Sequence(
                OneOf(
                    Ref("ColumnReferenceSegment"),
                    Sequence(
                        Ref("ColumnReferenceSegment"),
                        Ref("IndexColumnPrefixLengthSegment"),
                    ),
                    Bracketed(Ref("ExpressionSegment")),
                ),
                OneOf("ASC", "DESC", optional=True),
            ),
        ),
    ),
)


mysql_dialect.insert_lexer_matchers(
    [
        RegexLexer(
            "at_sign",
            r"@@?[a-zA-Z0-9_$]*(\.[a-zA-Z0-9_$]+)*",
            CodeSegment,
            segment_kwargs={"type": "at_sign_literal", "trim_chars": ("@",)},
        ),
    ],
    before="word",
)


mysql_dialect.insert_lexer_matchers(
    [
        StringLexer("double_ampersand", "&&", CodeSegment),
    ],
    before="ampersand",
)


mysql_dialect.insert_lexer_matchers(
    [
        StringLexer("double_vertical_bar", "||", CodeSegment),
    ],
    before="vertical_bar",
)


mysql_dialect.insert_lexer_matchers(
    [
        StringLexer("walrus_operator", ":=", CodeSegment),
    ],
    before="equals",
)


mysql_dialect.insert_lexer_matchers(
    [
        StringLexer("inline_path_operator", "->>", SymbolSegment),
        StringLexer("column_path_operator", "->", SymbolSegment),
    ],
    before="greater_than",
)


class IndexColumnPrefixLengthSegment(BaseSegment):
    """A column prefix length in an index key part, e.g. `col(10)`.

    Only a single numeric literal is valid here. Typed as `bracketed_arguments`
    so LT01 lets it touch the column name like a data type length such as
    `VARCHAR(255)`, rather than a plain bracket.

    https://dev.mysql.com/doc/refman/8.0/en/create-index.html#create-index-column-prefixes
    """

    type = "bracketed_arguments"
    match_grammar = Bracketed(Ref("NumericLiteralSegment"))


class IntroducedLiteralSegment(BaseSegment):
    """A literal with a character set introducer.

    `_utf8mb4'text'`, `_latin1 X'41'` or `_binary b'0101'`.
    https://dev.mysql.com/doc/refman/8.4/en/charset-introducer.html
    """

    type = "introduced_literal"

    match_grammar: Matchable = Sequence(
        Ref("CharacterSetIntroducerSegment"),
        OneOf(
            Ref("QuotedLiteralSegment"),
            Ref("NumericLiteralSegment"),
        ),
    )


class RoleReferenceSegment(ansi.RoleReferenceSegment):
    """A reference to an account, role, or user.

    https://dev.mysql.com/doc/refman/8.0/en/account-names.html
    https://dev.mysql.com/doc/refman/8.0/en/role-names.html
    """

    match_grammar: Matchable = OneOf(
        Sequence(
            OneOf(
                Ref("NakedIdentifierSegment"),
                Ref("QuotedIdentifierSegment"),
                Ref("SingleQuotedIdentifierSegment"),
                Ref("DoubleQuotedLiteralSegment"),
            ),
            Sequence(
                # An unquoted host is part of this token, e.g. `@localhost`.
                Ref("AtSignLiteralSegment"),
                OneOf(
                    Ref("NakedIdentifierSegment"),
                    Ref("QuotedIdentifierSegment"),
                    Ref("SingleQuotedIdentifierSegment"),
                    Ref("DoubleQuotedLiteralSegment"),
                    optional=True,
                ),
                optional=True,
                allow_gaps=False,
            ),
            allow_gaps=True,
        ),
        # CURRENT_USER and CURRENT_USER() both name the current account.
        Sequence("CURRENT_USER", Bracketed(optional=True)),
    )


class AccessPermissionSegment(ansi.AccessPermissionSegment):
    """An access permission, with the MySQL static privileges.

    https://dev.mysql.com/doc/refman/8.4/en/privileges-provided.html
    """

    match_grammar = ansi.AccessPermissionSegment.match_grammar.copy(
        insert=[
            Sequence("ALTER", Ref.keyword("ROUTINE", optional=True)),
            Sequence("CREATE", "TABLESPACE"),
            Sequence("CREATE", "TEMPORARY", "TABLES"),
            Sequence("DROP", Ref.keyword("ROLE", optional=True)),
            Ref.keyword("EVENT"),
            Ref.keyword("FILE"),
            Sequence("GRANT", "OPTION"),
            Ref.keyword("INDEX"),
            Sequence("LOCK", "TABLES"),
            Ref.keyword("PROCESS"),
            Ref.keyword("RELOAD"),
            Sequence("REPLICATION", OneOf("CLIENT", "SLAVE")),
            Sequence("SHOW", OneOf("DATABASES", "VIEW")),
            Ref.keyword("SHUTDOWN"),
            Ref.keyword("SUPER"),
        ],
    )


class GrantStatementSegment(ansi.GrantStatementSegment):
    """A `GRANT` statement, MySQL specific.

    https://dev.mysql.com/doc/refman/8.0/en/grant.html
    """

    match_grammar: Matchable = Sequence(
        "GRANT",
        OneOf(
            # Privilege grant: GRANT priv ON object TO user
            Sequence(
                Ref("AccessPermissionsSegment"),
                "ON",
                Ref("AccessObjectSegment"),
            ),
            # Proxy grant: GRANT PROXY ON 'user'@'host' TO 'user'@'host'
            Sequence(
                "PROXY",
                "ON",
                Ref("RoleReferenceSegment"),
            ),
            # Role grant: GRANT 'role'@'host' TO 'user'@'host'
            Delimited(Ref("RoleReferenceSegment")),
        ),
        "TO",
        Delimited(Ref("RoleReferenceSegment")),
        OneOf(
            Sequence("WITH", "GRANT", "OPTION"),
            Sequence("WITH", "ADMIN", "OPTION"),
            optional=True,
        ),
    )


class RevokeStatementSegment(ansi.RevokeStatementSegment):
    """A `REVOKE` statement, MySQL specific.

    https://dev.mysql.com/doc/refman/8.4/en/revoke.html
    """

    match_grammar: Matchable = Sequence(
        "REVOKE",
        Ref("IfExistsGrammar", optional=True),
        OneOf(
            # Role names come first so that a lone role named after a
            # permission keyword, e.g. `monitor`, stays a role.
            Delimited(Ref("RoleReferenceSegment")),
            Sequence(
                Ref("AccessPermissionsSegment"),
                # REVOKE ALL PRIVILEGES, GRANT OPTION FROM ... names no object.
                Sequence("ON", Ref("AccessObjectSegment"), optional=True),
            ),
            Sequence("PROXY", "ON", Ref("RoleReferenceSegment")),
        ),
        "FROM",
        Ref("AccessTargetSegment"),
        Sequence("IGNORE", "UNKNOWN", "USER", optional=True),
    )


class SetDefaultRoleStatementSegment(BaseSegment):
    """A `SET DEFAULT ROLE` statement.

    https://dev.mysql.com/doc/refman/8.0/en/set-default-role.html
    """

    type = "set_default_role_statement"

    match_grammar: Matchable = Sequence(
        "SET",
        "DEFAULT",
        "ROLE",
        OneOf(
            "ALL",
            "NONE",
            Delimited(Ref("RoleReferenceSegment")),
        ),
        "TO",
        Delimited(Ref("RoleReferenceSegment")),
    )


class SetRoleStatementSegment(BaseSegment):
    """A `SET ROLE` statement.

    https://dev.mysql.com/doc/refman/8.4/en/set-role.html
    """

    type = "set_role_statement"

    match_grammar: Matchable = Sequence(
        "SET",
        "ROLE",
        OneOf(
            "DEFAULT",
            "NONE",
            Sequence(
                "ALL",
                Sequence(
                    "EXCEPT",
                    Delimited(Ref("RoleReferenceSegment")),
                    optional=True,
                ),
            ),
            Delimited(Ref("RoleReferenceSegment")),
        ),
    )


class CreateRoleStatementSegment(ansi.CreateRoleStatementSegment):
    """A `CREATE ROLE` statement.

    https://dev.mysql.com/doc/refman/8.4/en/create-role.html
    """

    match_grammar = Sequence(
        "CREATE",
        "ROLE",
        Ref("IfNotExistsGrammar", optional=True),
        Delimited(Ref("RoleReferenceSegment")),
    )


class DropRoleStatementSegment(ansi.DropRoleStatementSegment):
    """A `DROP ROLE` statement.

    https://dev.mysql.com/doc/refman/8.4/en/drop-role.html
    """

    match_grammar = Sequence(
        "DROP",
        "ROLE",
        Ref("IfExistsGrammar", optional=True),
        Delimited(Ref("RoleReferenceSegment")),
    )


class DropUserStatementSegment(ansi.DropUserStatementSegment):
    """A `DROP USER` statement.

    https://dev.mysql.com/doc/refman/8.4/en/drop-user.html
    """

    match_grammar = Sequence(
        "DROP",
        "USER",
        Ref("IfExistsGrammar", optional=True),
        Delimited(Ref("RoleReferenceSegment")),
    )


class DeclareStatement(BaseSegment):
    """DECLARE statement.

    https://dev.mysql.com/doc/refman/8.0/en/declare-local-variable.html
    https://dev.mysql.com/doc/refman/8.0/en/declare-handler.html
    https://dev.mysql.com/doc/refman/8.0/en/declare-condition.html
    https://dev.mysql.com/doc/refman/8.0/en/declare-cursor.html
    """

    type = "declare_statement"

    match_grammar = OneOf(
        Sequence(
            "DECLARE",
            Ref("NakedIdentifierSegment"),
            "CURSOR",
            "FOR",
            # The query is indented under the declaration, as a handler's
            # statement is. Only a query is allowed here: `select_stmt` in
            # MySQL, `select` in MariaDB. Both include VALUES.
            Indent,
            OneOf(
                OptionallyBracketed(Ref("WithCompoundStatementSegment")),
                Ref("NonWithSelectableGrammar"),
            ),
            Dedent,
        ),
        Sequence(
            "DECLARE",
            OneOf("CONTINUE", "EXIT", "UNDO"),
            "HANDLER",
            "FOR",
            OneOf(
                "SQLEXCEPTION",
                "SQLWARNING",
                Sequence("NOT", "FOUND"),
                Sequence(
                    "SQLSTATE",
                    Ref.keyword("VALUE", optional=True),
                    Ref("QuotedLiteralSegment"),
                ),
                OneOf(
                    Ref("QuotedLiteralSegment"),
                    Ref("NumericLiteralSegment"),
                    Ref("NakedIdentifierSegment"),
                ),
            ),
            Ref("ProceduralBodyGrammar"),
        ),
        Sequence(
            "DECLARE",
            Ref("NakedIdentifierSegment"),
            "CONDITION",
            "FOR",
            OneOf(Ref("QuotedLiteralSegment"), Ref("NumericLiteralSegment")),
        ),
        Sequence(
            "DECLARE",
            Delimited(Ref("LocalVariableNameSegment")),
            Ref("RoutineDatatypeGrammar"),
            Sequence(
                Ref.keyword("DEFAULT"),
                Ref("ExpressionSegment"),
                optional=True,
            ),
        ),
    )


class StatementSegment(ansi.StatementSegment):
    """Overriding StatementSegment to allow for additional segment parsing."""

    match_grammar = ansi.StatementSegment.match_grammar.copy(
        insert=[
            Ref("CompoundStatementSegment"),
            Ref("CreateProcedureStatementSegment"),
            Ref("DeclareStatement"),
            Ref("SetTransactionStatementSegment"),
            Ref("SetPasswordStatementSegment"),
            Ref("SetAssignmentStatementSegment"),
            Ref("IfExpressionStatement"),
            Ref("CaseStatementSegment"),
            Ref("WhileStatementSegment"),
            Ref("LeaveStatementSegment"),
            Ref("IterateStatementSegment"),
            Ref("RepeatStatementSegment"),
            Ref("LoopStatementSegment"),
            Ref("CallStoredProcedureSegment"),
            Ref("XATransactionStatementSegment"),
            Ref("DoStatementSegment"),
            Ref("CacheIndexStatementSegment"),
            Ref("LoadIndexIntoCacheStatementSegment"),
            Ref("HandlerStatementSegment"),
            Ref("BinlogStatementSegment"),
            Ref("ImportTableStatementSegment"),
            Ref("PrepareSegment"),
            Ref("ExecuteSegment"),
            Ref("DeallocateSegment"),
            Ref("GetDiagnosticsSegment"),
            Ref("ResignalSegment"),
            Ref("CursorOpenCloseSegment"),
            Ref("CursorFetchSegment"),
            Ref("DropProcedureStatementSegment"),
            Ref("AlterTableStatementSegment"),
            Ref("AlterViewStatementSegment"),
            Ref("CreateViewStatementSegment"),
            Ref("RenameTableStatementSegment"),
            Ref("RenameUserStatementSegment"),
            Ref("ResetBinaryLogsAndGtidsStatementSegment"),
            Ref("ResetMasterStatementSegment"),
            Ref("ResetPersistStatementSegment"),
            Ref("ChangeReplicationSourceStatementSegment"),
            Ref("ResetReplicaStatementSegment"),
            Ref("StartGroupReplicationStatementSegment"),
            Ref("StartReplicaStatementSegment"),
            Ref("StopGroupReplicationStatementSegment"),
            Ref("StopReplicaStatementSegment"),
            Ref("PurgeBinaryLogsStatementSegment"),
            Ref("HelpStatementSegment"),
            Ref("CheckTableStatementSegment"),
            Ref("ChecksumTableStatementSegment"),
            Ref("AnalyzeTableStatementSegment"),
            Ref("RepairTableStatementSegment"),
            Ref("OptimizeTableStatementSegment"),
            Ref("UpsertClauseListSegment"),
            Ref("InsertRowAliasSegment"),
            Ref("FlushStatementSegment"),
            Ref("LockTablesStatementSegment"),
            Ref("UnlockTablesStatementSegment"),
            Ref("LockInstanceStatementSegment"),
            Ref("UnlockInstanceStatementSegment"),
            Ref("AlterInstanceStatementSegment"),
            Ref("RestartStatementSegment"),
            Ref("ShutdownStatementSegment"),
            Ref("CreateServerStatementSegment"),
            Ref("AlterServerStatementSegment"),
            Ref("DropServerStatementSegment"),
            Ref("CreateResourceGroupStatementSegment"),
            Ref("AlterResourceGroupStatementSegment"),
            Ref("DropResourceGroupStatementSegment"),
            Ref("SetResourceGroupStatementSegment"),
            Ref("CloneStatementSegment"),
            Ref("InstallPluginStatementSegment"),
            Ref("UninstallPluginStatementSegment"),
            Ref("InstallComponentStatementSegment"),
            Ref("UninstallComponentStatementSegment"),
            Ref("KillStatementSegment"),
            Ref("LoadDataSegment"),
            Ref("ReplaceSegment"),
            Ref("AlterDatabaseStatementSegment"),
            Ref("ReturnStatementSegment"),
            Ref("SetNamesStatementSegment"),
            Ref("CreateEventStatementSegment"),
            Ref("AlterEventStatementSegment"),
            Ref("DropEventStatementSegment"),
            Ref("SetDefaultRoleStatementSegment"),
            Ref("SetRoleStatementSegment"),
            Ref("ShowStatementSegment"),
        ],
        remove=[
            # handle CREATE SCHEMA in CreateDatabaseStatementSegment
            Ref("CreateSchemaStatementSegment"),
        ],
    )


class DelimiterStatement(BaseSegment):
    r"""A `DELIMITER` (or `\d`) client command, which sets the delimiter.

    The lexer reads the argument and keeps track of the delimiter it sets (see
    `ClientCommandRules`). Anything after the argument on its line is ignored by
    the client.

    https://dev.mysql.com/doc/refman/8.4/en/mysql-commands.html
    """

    type = "delimiter_statement"

    match_grammar = Sequence(
        OneOf(
            "DELIMITER",
            StringParser("\\D", SymbolSegment, type="client_short_command"),
        ),
        TypedParser("delimiter_argument", ClientTextSegment, type="delimiter_argument"),
        Ref("ClientCommandIgnoredSegment", optional=True),
    )


class SourceStatementSegment(BaseSegment):
    r"""A `SOURCE` (or `\.`) client command, which runs another script.

    The lexer reads the file name the way the client does (see
    `ClientCommandRules`).

    https://dev.mysql.com/doc/refman/8.4/en/mysql-batch-commands.html
    """

    type = "source_statement"

    match_grammar = Sequence(
        OneOf(
            "SOURCE",
            StringParser("\\.", SymbolSegment, type="client_short_command"),
        ),
        TypedParser("source_file_name", ClientTextSegment, type="source_file_name"),
        Ref("ClientCommandIgnoredSegment", optional=True),
    )


class FileSegment(ansi.FileSegment):
    """A segment representing a whole file or script.

    This is also the default "root" segment of the dialect,
    and so is usually instantiated directly. It therefore
    has no match_grammar.

    Overrides ANSI so that client commands, which end with their line, need no
    delimiter after them.
    """

    match_grammar = Sequence(
        AnyNumberOf(Ref("DelimiterGrammar")),
        AnyNumberOf(
            Sequence(
                Ref("ClientCommandGrammar"),
                AnyNumberOf(Ref("DelimiterGrammar")),
            ),
            Sequence(
                Delimited(
                    Ref("StatementSegment"),
                    delimiter=AnyNumberOf(Ref("DelimiterGrammar"), min_times=1),
                    allow_gaps=True,
                ),
                AnyNumberOf(Ref("DelimiterGrammar"), min_times=1),
            ),
        ),
        # The last statement in the file may have no delimiter.
        Delimited(
            Ref("StatementSegment"),
            delimiter=AnyNumberOf(Ref("DelimiterGrammar"), min_times=1),
            allow_gaps=True,
            optional=True,
        ),
    )


class CreateProcedureStatementSegment(BaseSegment):
    """A `CREATE PROCEDURE` statement.

    https://dev.mysql.com/doc/refman/8.0/en/create-procedure.html
    """

    type = "create_procedure_statement"

    match_grammar = Sequence(
        "CREATE",
        Ref("DefinerSegment", optional=True),
        "PROCEDURE",
        Ref("IfNotExistsGrammar", optional=True),
        Ref("FunctionNameSegment"),
        Ref("ProcedureParameterListGrammar"),
        Ref("CharacteristicStatement", optional=True),
        Ref("FunctionDefinitionGrammar"),
    )


class FunctionDefinitionGrammar(BaseSegment):
    """This is the body of a `CREATE FUNCTION` statement."""

    type = "function_definition"
    match_grammar = Ref("ProceduralBodyGrammar")


class CompoundStatementSegment(BaseSegment):
    """A `BEGIN ... END` compound statement.

    Distinct from the `BEGIN` which starts a transaction, which is handled by
    `TransactionStatementSegment`. Within a stored program `BEGIN` always
    opens a block.

    https://dev.mysql.com/doc/refman/8.0/en/begin-end.html
    """

    type = "compound_statement"

    match_grammar = Sequence(
        Sequence(Ref("SingleIdentifierGrammar"), Ref("ColonSegment"), optional=True),
        "BEGIN",
        Indent,
        Ref("StatementListSegment", optional=True),
        Dedent,
        "END",
        Ref("SingleIdentifierGrammar", optional=True),
    )


class CharacteristicStatement(BaseSegment):
    """The characteristics of a function or procedure.

    Any number of them, in any order, including `COMMENT`, as in the server's
    grammar (`sp_c_chistics`, a list of `sp_c_chistic`). Repeats are allowed;
    the server keeps the last.

    https://dev.mysql.com/doc/refman/8.4/en/create-procedure.html
    """

    type = "characteristic_statement"

    match_grammar = AnyNumberOf(
        Ref("CommentClauseSegment"),
        Sequence("LANGUAGE", "SQL"),
        Sequence(Ref.keyword("NOT", optional=True), "DETERMINISTIC"),
        Sequence("CONTAINS", "SQL"),
        Sequence("NO", "SQL"),
        Sequence("READS", "SQL", "DATA"),
        Sequence("MODIFIES", "SQL", "DATA"),
        Sequence("SQL", "SECURITY", OneOf("DEFINER", "INVOKER")),
        min_times=1,
    )


class CreateFunctionStatementSegment(BaseSegment):
    """A `CREATE FUNCTION` statement.

    https://dev.mysql.com/doc/refman/8.0/en/create-procedure.html
    """

    type = "create_function_statement"

    match_grammar = Sequence(
        "CREATE",
        Ref("DefinerSegment", optional=True),
        "FUNCTION",
        Ref("IfNotExistsGrammar", optional=True),
        Ref("FunctionNameSegment"),
        Ref("FunctionParameterListGrammar"),
        Sequence(
            "RETURNS",
            Ref("RoutineDatatypeGrammar"),
        ),
        Ref("CharacteristicStatement", optional=True),
        Ref("FunctionDefinitionGrammar"),
    )


class TableOptionsSegment(BaseSegment):
    """MySQL table options for CREATE/ALTER TABLE statements.

    https://dev.mysql.com/doc/refman/8.4/en/alter-table.html
    """

    type = "table_options"

    match_grammar = OptionallyDelimited(
        OneOf(
            # AUTOEXTEND_SIZE [=] value
            Sequence(
                "AUTOEXTEND_SIZE",
                Ref("EqualsSegment", optional=True),
                Ref("NumericLiteralSegment"),
            ),
            # AUTO_INCREMENT [=] value
            Sequence(
                "AUTO_INCREMENT",
                Ref("EqualsSegment", optional=True),
                Ref("NumericLiteralSegment"),
            ),
            # AVG_ROW_LENGTH [=] value
            Sequence(
                "AVG_ROW_LENGTH",
                Ref("EqualsSegment", optional=True),
                Ref("NumericLiteralSegment"),
            ),
            # [DEFAULT] CHARACTER SET [=] charset_name
            Sequence(
                Ref.keyword("DEFAULT", optional=True),
                Ref("CharsetGrammar"),
                Ref("EqualsSegment", optional=True),
                OneOf(
                    Ref("QuotedLiteralSegment"),
                    Ref("CharacterSetSegment"),
                    "BINARY",
                    "DEFAULT",
                ),
            ),
            # CHECKSUM [=] {0 | 1}
            Sequence(
                "CHECKSUM",
                Ref("EqualsSegment", optional=True),
                Ref("NumericLiteralSegment"),
            ),
            # [DEFAULT] COLLATE [=] collation_name
            Sequence(
                Ref.keyword("DEFAULT", optional=True),
                "COLLATE",
                Ref("EqualsSegment", optional=True),
                OneOf(
                    Ref("QuotedLiteralSegment"),
                    Ref("NakedIdentifierSegment"),
                    "DEFAULT",
                ),
            ),
            # COMMENT [=] 'string'
            Sequence(
                "COMMENT",
                Ref("EqualsSegment", optional=True),
                Ref("QuotedLiteralSegment"),
            ),
            # COMPRESSION [=] {'ZLIB' | 'LZ4' | 'NONE'}
            Sequence(
                "COMPRESSION",
                Ref("EqualsSegment", optional=True),
                Ref("QuotedLiteralSegment"),
            ),
            # CONNECTION [=] 'connect_string'
            Sequence(
                "CONNECTION",
                Ref("EqualsSegment", optional=True),
                Ref("QuotedLiteralSegment"),
            ),
            # {DATA | INDEX} DIRECTORY [=] 'absolute path to directory'
            Sequence(
                OneOf("DATA", "INDEX"),
                "DIRECTORY",
                Ref("EqualsSegment", optional=True),
                Ref("QuotedLiteralSegment"),
            ),
            # DELAY_KEY_WRITE [=] {0 | 1}
            Sequence(
                "DELAY_KEY_WRITE",
                Ref("EqualsSegment", optional=True),
                Ref("NumericLiteralSegment"),
            ),
            # ENCRYPTION [=] {'Y' | 'N'}
            Sequence(
                "ENCRYPTION",
                Ref("EqualsSegment", optional=True),
                Ref("QuotedLiteralSegment"),
            ),
            # ENGINE [=] engine_name
            Sequence(
                "ENGINE",
                Ref("EqualsSegment", optional=True),
                OneOf(Ref("QuotedLiteralSegment"), Ref("NakedIdentifierSegment")),
            ),
            # ENGINE_ATTRIBUTE [=] 'string'
            Sequence(
                "ENGINE_ATTRIBUTE",
                Ref("EqualsSegment", optional=True),
                Ref("QuotedLiteralSegment"),
            ),
            # INSERT_METHOD [=] { NO | FIRST | LAST }
            Sequence(
                "INSERT_METHOD",
                Ref("EqualsSegment", optional=True),
                OneOf("NO", "FIRST", "LAST"),
            ),
            # KEY_BLOCK_SIZE [=] value
            Sequence(
                "KEY_BLOCK_SIZE",
                Ref("EqualsSegment", optional=True),
                Ref("NumericLiteralSegment"),
            ),
            # MAX_ROWS [=] value
            Sequence(
                "MAX_ROWS",
                Ref("EqualsSegment", optional=True),
                Ref("NumericLiteralSegment"),
            ),
            # MIN_ROWS [=] value
            Sequence(
                "MIN_ROWS",
                Ref("EqualsSegment", optional=True),
                Ref("NumericLiteralSegment"),
            ),
            # PACK_KEYS [=] {0 | 1 | DEFAULT}
            Sequence(
                "PACK_KEYS",
                Ref("EqualsSegment", optional=True),
                OneOf(Ref("NumericLiteralSegment"), "DEFAULT"),
            ),
            # PASSWORD [=] 'string'
            Sequence(
                "PASSWORD",
                Ref("EqualsSegment", optional=True),
                Ref("QuotedLiteralSegment"),
            ),
            # ROW_FORMAT [=] {DEFAULT | DYNAMIC | FIXED
            # | COMPRESSED | REDUNDANT | COMPACT}
            Sequence(
                "ROW_FORMAT",
                Ref("EqualsSegment", optional=True),
                OneOf(
                    "DEFAULT", "DYNAMIC", "FIXED", "COMPRESSED", "REDUNDANT", "COMPACT"
                ),
            ),
            # SECONDARY_ENGINE_ATTRIBUTE [=] 'string'
            Sequence(
                "SECONDARY_ENGINE_ATTRIBUTE",
                Ref("EqualsSegment", optional=True),
                Ref("QuotedLiteralSegment"),
            ),
            # STATS_AUTO_RECALC [=] {DEFAULT | 0 | 1}
            Sequence(
                "STATS_AUTO_RECALC",
                Ref("EqualsSegment", optional=True),
                OneOf(
                    "DEFAULT",
                    Ref("NumericLiteralSegment"),
                ),
            ),
            # STATS_PERSISTENT [=] {DEFAULT | 0 | 1}
            Sequence(
                "STATS_PERSISTENT",
                Ref("EqualsSegment", optional=True),
                OneOf(
                    "DEFAULT",
                    Ref("NumericLiteralSegment"),
                ),
            ),
            # STATS_SAMPLE_PAGES [=] value
            Sequence(
                "STATS_SAMPLE_PAGES",
                Ref("EqualsSegment", optional=True),
                Ref("NumericLiteralSegment"),
            ),
            # TABLESPACE tablespace_name [STORAGE {DISK | MEMORY}]
            Sequence(
                "TABLESPACE",
                Ref("NakedIdentifierSegment"),
                Sequence(
                    "STORAGE",
                    OneOf("DISK", "MEMORY"),
                    optional=True,
                ),
            ),
            # UNION [=] (tbl_name[,tbl_name]...)
            Sequence(
                "UNION",
                Ref("EqualsSegment", optional=True),
                Bracketed(Delimited(Ref("TableReferenceSegment"))),
            ),
        ),
    )


class AlterTableOnlineDDLOptionSegment(BaseSegment):
    """MySQL online DDL options for ALTER TABLE statements."""

    type = "alter_table_online_ddl_option"

    match_grammar = OneOf(
        Sequence(
            "ALGORITHM",
            Ref("EqualsSegment", optional=True),
            OneOf("DEFAULT", "INPLACE", "COPY", "INSTANT"),
        ),
        Sequence(
            "LOCK",
            Ref("EqualsSegment", optional=True),
            OneOf("DEFAULT", "NONE", "SHARED", "EXCLUSIVE"),
        ),
    )


class AlterTableStatementSegment(BaseSegment):
    """An `ALTER TABLE .. ALTER COLUMN` statement.

    Overriding ANSI to add `CHANGE COLUMN` and `DROP COLUMN` support.

    https://dev.mysql.com/doc/refman/8.4/en/alter-table.html
    https://mariadb.com/kb/en/alter-table/

    """

    type = "alter_table_statement"
    match_grammar = Sequence(
        "ALTER",
        "TABLE",
        Ref("TableReferenceSegment"),
        Indent,
        Delimited(
            OneOf(
                # Table options
                Ref("TableOptionsSegment"),
                # Online DDL options
                Ref("AlterTableOnlineDDLOptionSegment"),
                # Dialect-specific ALTER TABLE actions.
                Ref("AddDropSystemVersioningGrammar"),
                # Add column
                Sequence(
                    "ADD",
                    Ref.keyword("COLUMN", optional=True),
                    Ref("IfNotExistsGrammar", optional=True),
                    Ref("ColumnDefinitionSegment"),
                    OneOf(
                        "FIRST",
                        Sequence("AFTER", Ref("ColumnReferenceSegment")),
                        # Bracketed Version of the same
                        Ref("BracketedColumnReferenceListGrammar"),
                        optional=True,
                    ),
                ),
                # Alter Column
                Sequence(
                    "ALTER",
                    Ref.keyword("COLUMN", optional=True),
                    Ref("SingleIdentifierGrammar"),  # Column name
                    AnySetOf(
                        OneOf(
                            Sequence(
                                "SET",
                                "DEFAULT",
                                OneOf(Ref("LiteralGrammar"), Ref("ExpressionSegment")),
                            ),
                            Sequence("DROP", "DEFAULT"),
                        ),
                        Sequence("SET", OneOf("INVISIBLE", "VISIBLE")),
                        min_times=1,
                    ),
                ),
                # Modify Column
                Sequence(
                    "MODIFY",
                    Ref.keyword("COLUMN", optional=True),
                    Ref("ColumnDefinitionSegment"),
                    OneOf(
                        "FIRST",
                        Sequence("AFTER", Ref("ColumnReferenceSegment")),
                        # Bracketed Version of the same
                        Ref("BracketedColumnReferenceListGrammar"),
                        optional=True,
                    ),
                ),
                # Add constraint
                Sequence(
                    "ADD",
                    Ref("TableConstraintSegment"),
                ),
                # Change column
                Sequence(
                    "CHANGE",
                    Ref.keyword("COLUMN", optional=True),
                    Ref("ColumnReferenceSegment"),
                    Ref("ColumnDefinitionSegment"),
                    OneOf(
                        Sequence(
                            OneOf(
                                "FIRST",
                                Sequence("AFTER", Ref("ColumnReferenceSegment")),
                            ),
                        ),
                        optional=True,
                    ),
                ),
                # Drop column
                Sequence(
                    "DROP",
                    OneOf(
                        Sequence(
                            Ref.keyword("COLUMN", optional=True),
                            Ref("ColumnReferenceSegment"),
                        ),
                        Sequence(
                            OneOf("INDEX", "KEY", optional=True),
                            Ref("IndexReferenceSegment"),
                        ),
                        Ref("PrimaryKeyGrammar"),
                        Sequence(
                            Ref("ForeignKeyGrammar"),
                            Ref("ObjectReferenceSegment"),
                        ),
                        Sequence(
                            OneOf("CHECK", "CONSTRAINT"),
                            Ref("ObjectReferenceSegment"),
                        ),
                    ),
                ),
                # Alter constraint
                Sequence(
                    "ALTER",
                    OneOf("CHECK", "CONSTRAINT"),
                    Ref("ObjectReferenceSegment"),
                    OneOf(
                        "ENFORCED",
                        Sequence("NOT", "ENFORCED"),
                    ),
                ),
                # Alter index
                Sequence(
                    "ALTER",
                    "INDEX",
                    Ref("IndexReferenceSegment"),
                    OneOf("VISIBLE", "INVISIBLE"),
                ),
                # Rename
                Sequence(
                    "RENAME",
                    OneOf(
                        # Rename table
                        Sequence(
                            OneOf("AS", "TO", optional=True),
                            Ref("TableReferenceSegment"),
                        ),
                        # Rename index
                        Sequence(
                            OneOf("INDEX", "KEY"),
                            Ref("IndexReferenceSegment"),
                            "TO",
                            Ref("IndexReferenceSegment"),
                        ),
                        # Rename column
                        Sequence(
                            "COLUMN",
                            Ref("ColumnReferenceSegment"),
                            "TO",
                            Ref("ColumnReferenceSegment"),
                        ),
                    ),
                ),
                # Enable/Disable updating nonunique indexes
                Sequence(
                    OneOf("DISABLE", "ENABLE"),
                    "KEYS",
                ),
                # CONVERT TO CHARACTER SET charset_name [COLLATE collation_name]
                Sequence("CONVERT", "TO", AnyNumberOf(Ref("AlterOptionSegment"))),
            ),
            optional=True,
        ),
        Sequence(
            OneOf(
                Ref("AlterTablePartitionDefinitionGrammar"),
                Sequence(
                    OneOf(
                        "DROP",
                        "DISCARD",
                        "IMPORT",
                        "TRUNCATE",
                        "COALESCE",
                        "EXCHANGE",
                        "ANALYZE",
                        "CHECK",
                        "OPTIMIZE",
                        "REBUILD",
                        "REPAIR",
                    ),
                    "PARTITION",
                    OneOf(
                        Delimited(Ref("SingleIdentifierGrammar")),
                        Ref("NumericLiteralSegment"),
                        "ALL",
                        Bracketed(Delimited(Ref("ObjectReferenceSegment"))),
                    ),
                ),
            ),
            Ref.keyword("TABLESPACE", optional=True),
            Sequence(
                "WITH",
                "TABLE",
                Ref("TableReferenceSegment"),
                Sequence(
                    OneOf("WITH", "WITHOUT"),
                    "VALIDATION",
                    optional=True,
                ),
                optional=True,
            ),
            optional=True,
        ),
        Dedent,
    )


class WithCheckOptionSegment(BaseSegment):
    """WITH [CASCADED | LOCAL] CHECK OPTION for CREATE/ALTER View Syntax.

    As specified in https://dev.mysql.com/doc/refman/8.0/en/alter-view.html
    """

    type = "with_check_options"

    match_grammar: Matchable = Sequence(
        "WITH",
        OneOf("CASCADED", "LOCAL", optional=True),
        "CHECK",
        "OPTION",
    )


class AlterViewStatementSegment(BaseSegment):
    """An `ALTER VIEW .. AS ..` statement.

    As specified in https://dev.mysql.com/doc/refman/8.0/en/alter-view.html
    """

    type = "alter_view_statement"

    match_grammar = Sequence(
        "ALTER",
        Sequence(
            "ALGORITHM",
            Ref("EqualsSegment"),
            OneOf("UNDEFINED", "MERGE", "TEMPTABLE"),
            optional=True,
        ),
        Ref("DefinerSegment", optional=True),
        Sequence("SQL", "SECURITY", OneOf("DEFINER", "INVOKER"), optional=True),
        "VIEW",
        Ref("TableReferenceSegment"),
        Ref("BracketedColumnReferenceListGrammar", optional=True),
        "AS",
        OptionallyBracketed(Ref("SelectableGrammar")),
        Ref("WithCheckOptionSegment", optional=True),
    )


class CreateViewStatementSegment(BaseSegment):
    """An `CREATE VIEW .. AS ..` statement.

    As specified in https://dev.mysql.com/doc/refman/8.0/en/create-view.html
    """

    type = "create_view_statement"

    match_grammar = Sequence(
        "CREATE",
        Ref("OrReplaceGrammar", optional=True),
        Sequence(
            "ALGORITHM",
            Ref("EqualsSegment"),
            OneOf("UNDEFINED", "MERGE", "TEMPTABLE"),
            optional=True,
        ),
        Ref("DefinerSegment", optional=True),
        Sequence("SQL", "SECURITY", OneOf("DEFINER", "INVOKER"), optional=True),
        "VIEW",
        Ref("TableReferenceSegment"),
        Ref("BracketedColumnReferenceListGrammar", optional=True),
        "AS",
        OptionallyBracketed(Ref("SelectableGrammar")),
        Ref("WithCheckOptionSegment", optional=True),
    )


class ProcedureParameterListGrammar(BaseSegment):
    """The parameters for a procedure ie. `(in/out/inout name datatype)`."""

    type = "procedure_parameter_list"
    match_grammar = Bracketed(
        Delimited(
            Ref("ProcedureParameterGrammar"),
            optional=True,
        ),
    )


class SetAssignmentStatementSegment(BaseSegment):
    """A `SET` statement.

    https://dev.mysql.com/doc/refman/9.3/en/set-variable.html
    """

    type = "set_statement"

    match_grammar = Sequence(
        "SET",
        Delimited(
            Sequence(
                Sequence(OneOf("NEW", "OLD"), Ref("DotSegment"), optional=True),
                OneOf(
                    "GLOBAL",
                    "PERSIST",
                    "PERSIST_ONLY",
                    "SESSION",
                    "LOCAL",
                    optional=True,
                ),
                # A component system variable, as in `validate_password.length`.
                Sequence(
                    Ref("SingleIdentifierGrammar"),
                    Ref("DotSegment"),
                    optional=True,
                ),
                OneOf(
                    Ref("SessionVariableNameSegment"),
                    Ref("LocalVariableNameSegment"),
                    Ref("SystemVariableSegment"),
                ),
                OneOf(
                    Ref("EqualsSegment"),
                    Ref("WalrusOperatorSegment"),
                ),
                AnyNumberOf(
                    Ref("NumericLiteralSegment"),
                    Ref("QuotedLiteralSegment"),
                    Ref("DoubleQuotedLiteralSegment"),
                    Ref("SessionVariableNameSegment"),
                    Ref("SystemVariableSegment"),
                    # Match boolean keywords before local variables.
                    Ref("BooleanDynamicSystemVariablesGrammar"),
                    Ref("LocalVariableNameSegment"),
                    Ref("FunctionSegment"),
                    Ref("ArithmeticBinaryOperatorGrammar"),
                    Ref("ExpressionSegment"),
                ),
            ),
        ),
    )


class SetPasswordStatementSegment(BaseSegment):
    """A `SET PASSWORD` statement.

    https://dev.mysql.com/doc/refman/8.4/en/set-password.html
    """

    type = "set_password_statement"

    match_grammar = Sequence(
        "SET",
        "PASSWORD",
        Sequence("FOR", Ref("RoleReferenceSegment"), optional=True),
        OneOf(
            Sequence(
                Ref("EqualsSegment"),
                OneOf(Ref("QuotedLiteralSegment"), Ref("FunctionSegment")),
            ),
            Sequence("TO", "RANDOM"),
        ),
        Sequence("REPLACE", Ref("QuotedLiteralSegment"), optional=True),
        Sequence("RETAIN", "CURRENT", "PASSWORD", optional=True),
    )


class XATransactionStatementSegment(BaseSegment):
    """An XA transaction statement.

    https://dev.mysql.com/doc/refman/8.4/en/xa-statements.html
    """

    type = "xa_transaction_statement"
    _xid = Sequence(
        Ref("LiteralGrammar"),
        Sequence(
            Ref("CommaSegment"),
            Ref("LiteralGrammar"),
            Sequence(Ref("CommaSegment"), Ref("NumericLiteralSegment"), optional=True),
            optional=True,
        ),
    )
    match_grammar = Sequence(
        "XA",
        OneOf(
            Sequence(
                OneOf("START", "BEGIN"),
                _xid,
                OneOf("JOIN", "RESUME", optional=True),
            ),
            Sequence(
                "END",
                _xid,
                Sequence(
                    "SUSPEND", Sequence("FOR", "MIGRATE", optional=True), optional=True
                ),
            ),
            Sequence(OneOf("PREPARE", "ROLLBACK"), _xid),
            Sequence("COMMIT", _xid, Sequence("ONE", "PHASE", optional=True)),
            Sequence("RECOVER", Sequence("CONVERT", "XID", optional=True)),
        ),
    )


class TransactionStatementSegment(BaseSegment):
    """A `COMMIT`, `ROLLBACK`, `SAVEPOINT` or `TRANSACTION` statement.

    Transaction control only. `BEGIN ... END` blocks are handled by
    `CompoundStatementSegment`, and `LEAVE` by `LeaveStatementSegment`.

    `START TRANSACTION` accepts only the characteristics documented for it
    (`WITH CONSISTENT SNAPSHOT`, `READ WRITE`, `READ ONLY`). `ISOLATION LEVEL`
    is a `SET TRANSACTION` characteristic and must not be accepted here.

    https://dev.mysql.com/doc/refman/8.0/en/commit.html
    https://dev.mysql.com/doc/refman/8.0/en/savepoint.html
    """

    type = "transaction_statement"

    match_grammar = OneOf(
        Sequence(
            "START",
            "TRANSACTION",
            Delimited(
                Sequence("WITH", "CONSISTENT", "SNAPSHOT"),
                Ref("TransactionAccessModeGrammar"),
                optional=True,
            ),
        ),
        Sequence(
            "BEGIN",
            Ref.keyword("WORK", optional=True),
        ),
        Sequence(
            OneOf("COMMIT", "ROLLBACK"),
            Ref.keyword("WORK", optional=True),
            Sequence("AND", Ref.keyword("NO", optional=True), "CHAIN", optional=True),
            Sequence(Ref.keyword("NO", optional=True), "RELEASE", optional=True),
        ),
        Sequence(
            "ROLLBACK",
            Ref.keyword("WORK", optional=True),
            "TO",
            Ref.keyword("SAVEPOINT", optional=True),
            Ref("SingleIdentifierGrammar"),
        ),
        Sequence(
            Ref.keyword("RELEASE", optional=True),
            "SAVEPOINT",
            Ref("SingleIdentifierGrammar"),
        ),
    )


class StatementListSegment(BaseSegment):
    """The statements in a block, loop or IF branch.

    One or more statements, each followed by its delimiter (`sp_proc_stmts1`
    in the server's grammar). A `BEGIN ... END` block may be empty, so it makes
    the list optional (`sp_proc_stmts`).

    The list needs no exclusions. It ends where the next word cannot start a
    statement (`END`, `UNTIL`, `ELSEIF`, `ELSE`, all reserved), and what may
    follow it is up to the enclosing construct: for example, the order of
    `ELSEIF` and `ELSE` branches is enforced by `IfExpressionStatement`.
    """

    type = "statement_list"

    match_grammar = AnyNumberOf(
        Sequence(
            Ref("StatementSegment"),
            Ref("DelimiterGrammar"),
        ),
        min_times=1,
    )


class IfExpressionStatement(BaseSegment):
    """IF-THEN-ELSE-ELSEIF-END IF statement.

    https://dev.mysql.com/doc/refman/8.0/en/if.html
    """

    type = "if_then_statement"

    match_grammar = Sequence(
        "IF",
        # Each condition takes an implicit indent, as a WHERE clause does.
        ImplicitIndent,
        Ref("ExpressionSegment"),
        Dedent,
        "THEN",
        Indent,
        Ref("StatementListSegment"),
        Dedent,
        AnyNumberOf(
            Sequence(
                "ELSEIF",
                ImplicitIndent,
                Ref("ExpressionSegment"),
                Dedent,
                "THEN",
                Indent,
                Ref("StatementListSegment"),
                Dedent,
            ),
        ),
        Sequence(
            "ELSE",
            Indent,
            Ref("StatementListSegment"),
            Dedent,
            optional=True,
        ),
        "END",
        "IF",
    )


class CaseStatementSegment(BaseSegment):
    """A `CASE ... END CASE` statement, the procedural form of `CASE`.

    Unlike the `CASE` expression, which ends with a plain `END` and evaluates to
    a value, each branch here holds statements. The two forms are written out
    as in the server's grammar (`simple_case_stmt` and `searched_case_stmt`)
    and in the `CASE` expression: the simple form compares a case value with
    each `WHEN` value, the searched form tests each `WHEN` condition.

    https://dev.mysql.com/doc/refman/8.4/en/case.html
    """

    type = "case_statement"

    match_grammar = OneOf(
        # Searched form: CASE WHEN search_condition THEN ...
        Sequence(
            "CASE",
            Ref("CaseStatementBranchesGrammar"),
        ),
        # Simple form: CASE case_value WHEN when_value THEN ...
        Sequence(
            "CASE",
            Ref("ExpressionSegment"),
            Ref("CaseStatementBranchesGrammar"),
        ),
    )


class CaseStatementWhenClauseSegment(BaseSegment):
    """A `WHEN ... THEN` branch of a `CASE` statement.

    Shares its type with the `CASE` expression's branch, so that a rule can
    treat both alike. Rules written for `CASE` expressions only look inside
    `case_expression`, so they do not reach these.
    """

    type = "when_clause"

    match_grammar = Sequence(
        "WHEN",
        ImplicitIndent,
        Ref("ExpressionSegment"),
        Dedent,
        "THEN",
        Indent,
        Ref("StatementListSegment"),
        Dedent,
    )


class CaseStatementElseClauseSegment(BaseSegment):
    """The `ELSE` branch of a `CASE` statement.

    Shares its type with the `CASE` expression's `ELSE`, as
    `CaseStatementWhenClauseSegment` does.
    """

    type = "else_clause"

    match_grammar = Sequence(
        "ELSE",
        Indent,
        Ref("StatementListSegment"),
        Dedent,
    )


class DefinerSegment(BaseSegment):
    """This is the body of a `CREATE FUNCTION` and `CREATE TRIGGER` statements."""

    type = "definer_segment"

    match_grammar = Sequence(
        "DEFINER",
        Ref("EqualsSegment"),
        Ref("RoleReferenceSegment"),
    )


class SelectClauseModifierSegment(BaseSegment):
    """Things that come after SELECT but before the columns."""

    type = "select_clause_modifier"
    match_grammar = Sequence(
        OneOf("DISTINCT", "ALL", "DISTINCTROW", optional=True),
        Ref.keyword("HIGH_PRIORITY", optional=True),
        Ref.keyword("STRAIGHT_JOIN", optional=True),
        Ref.keyword("SQL_SMALL_RESULT", optional=True),
        Ref.keyword("SQL_BIG_RESULT", optional=True),
        Ref.keyword("SQL_BUFFER_RESULT", optional=True),
        Ref.keyword("SQL_CACHE", optional=True),
        Ref.keyword("SQL_NO_CACHE", optional=True),
        Ref.keyword("SQL_CALC_FOUND_ROWS", optional=True),
        optional=True,
    )


class IntoClauseSegment(BaseSegment):
    """This is an `INTO` clause for assigning variables in a select statement.

    https://dev.mysql.com/doc/refman/5.7/en/load-data.html
    https://dev.mysql.com/doc/refman/5.7/en/select-into.html
    """

    type = "into_clause"

    match_grammar = Sequence(
        "INTO",
        Indent,
        OneOf(
            Delimited(
                AnyNumberOf(
                    Ref("SessionVariableNameSegment"),
                    Ref("LocalVariableNameSegment"),
                ),
                Sequence("DUMPFILE", Ref("QuotedLiteralSegment")),
                Sequence(
                    "OUTFILE",
                    Ref("QuotedLiteralSegment"),
                    Sequence(
                        "CHARACTER", "SET", Ref("NakedIdentifierSegment"), optional=True
                    ),
                    Sequence(
                        OneOf("FIELDS", "COLUMNS"),
                        Sequence(
                            "TERMINATED",
                            "BY",
                            Ref("QuotedLiteralSegment"),
                            optional=True,
                        ),
                        Sequence(
                            Ref.keyword("OPTIONALLY", optional=True),
                            "ENCLOSED",
                            "BY",
                            Ref("QuotedLiteralSegment"),
                            optional=True,
                        ),
                        Sequence(
                            "ESCAPED", "BY", Ref("QuotedLiteralSegment"), optional=True
                        ),
                        optional=True,
                    ),
                    Sequence(
                        "LINES",
                        Sequence(
                            "STARTING", "BY", Ref("QuotedLiteralSegment"), optional=True
                        ),
                        Sequence(
                            "TERMINATED",
                            "BY",
                            Ref("QuotedLiteralSegment"),
                            optional=True,
                        ),
                        optional=True,
                    ),
                ),
            ),
        ),
        Dedent,
        parse_mode=ParseMode.GREEDY_ONCE_STARTED,
        terminators=[Ref("SelectClauseTerminatorGrammar")],
    )


class UnorderedSelectStatementSegment(ansi.UnorderedSelectStatementSegment):
    """A `SELECT` statement without any ORDER clauses or later.

    This is designed for use in the context of set operations,
    for other use cases, we should use the main
    SelectStatementSegment.
    """

    type = "select_statement"

    match_grammar = (
        ansi.UnorderedSelectStatementSegment.match_grammar.copy(
            insert=[Ref("IntoClauseSegment", optional=True)],
            before=Ref("FromClauseSegment", optional=True),
        )
        .copy(insert=[Ref("ForClauseSegment", optional=True)])
        .copy(
            insert=[Ref("IndexHintClauseSegment", optional=True)],
            before=Ref("WhereClauseSegment", optional=True),
        )
        .copy(
            insert=[Ref("SelectPartitionClauseSegment", optional=True)],
            before=Ref("WhereClauseSegment", optional=True),
            terminators=[
                Ref("IntoClauseSegment"),
                Ref("ForClauseSegment"),
                Ref("IndexHintClauseSegment"),
                Ref("WithCheckOptionSegment"),
                Ref("SelectPartitionClauseSegment"),
                Ref("UpsertClauseListSegment"),
            ],
        )
    )


class SelectClauseSegment(ansi.SelectClauseSegment):
    """A group of elements in a select target statement."""

    match_grammar = ansi.SelectClauseSegment.match_grammar.copy(
        terminators=[Ref("IntoKeywordSegment")],
    )


class SelectStatementSegment(ansi.SelectStatementSegment):
    """A `SELECT` statement.

    https://dev.mysql.com/doc/refman/5.7/en/select.html
    """

    # Inherit most of the parse grammar from the original.
    match_grammar = UnorderedSelectStatementSegment.match_grammar.copy(
        insert=[
            Ref("OrderByClauseSegment", optional=True),
            Ref("LimitClauseSegment", optional=True),
            Ref("NamedWindowSegment", optional=True),
            Ref("IntoClauseSegment", optional=True),
            # The locking clause follows ORDER BY and LIMIT, e.g.
            # `SELECT ... LIMIT 1 FOR UPDATE`, and INTO may follow it.
            Ref("ForClauseSegment", optional=True),
            Ref("IntoClauseSegment", optional=True),
        ],
        terminators=[
            Ref("SetOperatorSegment"),
            Ref("UpsertClauseListSegment"),
            Ref("WithCheckOptionSegment"),
        ],
        # Overwrite the terminators, because we want to remove some from the
        # expression above.
        replace_terminators=True,
    )


class UnorderedExplicitTableSegment(BaseSegment):
    """A `TABLE` statement, short for `SELECT * FROM table_name`.

    This version has no ORDER BY, LIMIT etc., so that in a set expression
    those clauses belong to the set expression.

    https://dev.mysql.com/doc/refman/8.4/en/table.html
    """

    type = "explicit_table"
    match_grammar: Matchable = Sequence(
        "TABLE",
        Ref("TableReferenceSegment"),
    )


class ExplicitTableSegment(UnorderedExplicitTableSegment):
    """A `TABLE` statement, which can be followed by ORDER BY, LIMIT and INTO.

    https://dev.mysql.com/doc/refman/8.4/en/table.html
    """

    match_grammar: Matchable = UnorderedExplicitTableSegment.match_grammar.copy(
        insert=[
            Ref("OrderByClauseSegment", optional=True),
            Ref("LimitClauseSegment", optional=True),
            Ref("IntoClauseSegment", optional=True),
        ],
    )


class ForClauseSegment(BaseSegment):
    """This is the body of a `FOR` clause."""

    type = "for_clause"

    match_grammar = OneOf(
        Sequence(
            Sequence(
                "FOR",
                OneOf("UPDATE", "SHARE"),
            ),
            Sequence(
                "OF",
                Indent,
                Delimited(Ref("NakedIdentifierSegment")),
                Dedent,
                optional=True,
            ),
            OneOf("NOWAIT", Sequence("SKIP", "LOCKED"), optional=True),
        ),
        Sequence("LOCK", "IN", "SHARE", "MODE"),
        optional=True,
    )


class IndexHintClauseSegment(BaseSegment):
    """This is the body of an index hint clause."""

    type = "index_hint_clause"

    match_grammar = Sequence(
        OneOf("USE", "IGNORE", "FORCE"),
        OneOf("INDEX", "KEY"),
        Sequence(
            "FOR",
            OneOf(
                "JOIN", Sequence("ORDER", "BY"), Sequence("GROUP", "BY"), optional=True
            ),
            optional=True,
        ),
        Bracketed(Ref("ObjectReferenceSegment")),
        Ref("JoinOnConditionSegment", optional=True),
    )


class CallStoredProcedureSegment(BaseSegment):
    """This is a CALL statement used to execute a stored procedure.

    https://dev.mysql.com/doc/refman/8.0/en/call.html
    """

    type = "call_statement"

    match_grammar = Sequence(
        "CALL",
        OneOf(
            Ref("FunctionSegment"),
            Ref("FunctionNameSegment"),
        ),
    )


class DoStatementSegment(BaseSegment):
    """A DO statement, which evaluates expressions and discards the results.

    https://dev.mysql.com/doc/refman/8.0/en/do.html
    """

    type = "do_statement"

    match_grammar = Sequence(
        "DO",
        Delimited(Ref("ExpressionSegment")),
    )


class SelectPartitionClauseSegment(BaseSegment):
    """This is the body of a partition clause."""

    type = "partition_clause"

    match_grammar = Sequence(
        "PARTITION",
        Bracketed(Delimited(Ref("ObjectReferenceSegment"))),
    )


class WhileStatementSegment(BaseSegment):
    """A `WHILE-DO-END WHILE` statement.

    https://dev.mysql.com/doc/refman/8.0/en/while.html
    """

    type = "while_statement"

    match_grammar = Sequence(
        Sequence(Ref("SingleIdentifierGrammar"), Ref("ColonSegment"), optional=True),
        "WHILE",
        ImplicitIndent,
        Ref("ExpressionSegment"),
        Dedent,
        "DO",
        Indent,
        Ref("StatementListSegment"),
        Dedent,
        "END",
        "WHILE",
        Ref("SingleIdentifierGrammar", optional=True),
    )


class PrepareSegment(BaseSegment):
    """This is the body of a `PREPARE` statement.

    https://dev.mysql.com/doc/refman/8.0/en/prepare.html
    """

    type = "prepare_segment"

    match_grammar = Sequence(
        "PREPARE",
        Ref("NakedIdentifierSegment"),
        "FROM",
        OneOf(
            Ref("QuotedLiteralSegment"),
            Ref("SessionVariableNameSegment"),
            Ref("LocalVariableNameSegment"),
        ),
    )


class GetDiagnosticsSegment(BaseSegment):
    """This is the body of a `GET DIAGNOSTICS` statement.

    https://dev.mysql.com/doc/refman/8.0/en/get-diagnostics.html
    """

    type = "get_diagnostics_segment"

    match_grammar = Sequence(
        "GET",
        OneOf("CURRENT", "STACKED", optional=True),
        "DIAGNOSTICS",
        Delimited(
            Sequence(
                OneOf(
                    Ref("SessionVariableNameSegment"), Ref("LocalVariableNameSegment")
                ),
                Ref("EqualsSegment"),
                OneOf("NUMBER", "ROW_COUNT"),
            ),
            optional=True,
        ),
        Sequence(
            "CONDITION",
            OneOf(
                Ref("NumericLiteralSegment"),
                Ref("SessionVariableNameSegment"),
                Ref("LocalVariableNameSegment"),
            ),
            Delimited(
                Sequence(
                    OneOf(
                        Ref("SessionVariableNameSegment"),
                        Ref("LocalVariableNameSegment"),
                    ),
                    Ref("EqualsSegment"),
                    OneOf(
                        "CLASS_ORIGIN",
                        "SUBCLASS_ORIGIN",
                        "RETURNED_SQLSTATE",
                        "MESSAGE_TEXT",
                        "MYSQL_ERRNO",
                        "CONSTRAINT_CATALOG",
                        "CONSTRAINT_SCHEMA",
                        "CONSTRAINT_NAME",
                        "CATALOG_NAME",
                        "SCHEMA_NAME",
                        "TABLE_NAME",
                        "COLUMN_NAME",
                        "CURSOR_NAME",
                    ),
                ),
                optional=True,
            ),
            optional=True,
        ),
    )


class LoopStatementSegment(BaseSegment):
    """A `LOOP` statement.

    https://dev.mysql.com/doc/refman/8.0/en/loop.html
    """

    type = "loop_statement"

    match_grammar = Sequence(
        Sequence(Ref("SingleIdentifierGrammar"), Ref("ColonSegment"), optional=True),
        "LOOP",
        Indent,
        Ref("StatementListSegment"),
        Dedent,
        "END",
        "LOOP",
        Ref("SingleIdentifierGrammar", optional=True),
    )


class CursorOpenCloseSegment(BaseSegment):
    """This is a CLOSE or Open statement.

    https://dev.mysql.com/doc/refman/8.0/en/close.html
    https://dev.mysql.com/doc/refman/8.0/en/open.html
    """

    type = "cursor_open_close_segment"

    match_grammar = Sequence(
        OneOf("CLOSE", "OPEN"),
        OneOf(
            Ref("SingleIdentifierGrammar"),
            Ref("QuotedIdentifierSegment"),
        ),
    )


class LeaveStatementSegment(BaseSegment):
    """A `LEAVE` statement.

    https://dev.mysql.com/doc/refman/8.0/en/leave.html
    """

    type = "leave_statement"

    match_grammar = Sequence(
        "LEAVE",
        Ref("SingleIdentifierGrammar"),
    )


class IterateStatementSegment(BaseSegment):
    """A `ITERATE` statement.

    https://dev.mysql.com/doc/refman/8.0/en/iterate.html
    """

    type = "iterate_statement"

    match_grammar = Sequence(
        "ITERATE",
        Ref("SingleIdentifierGrammar"),
    )


class ExecuteSegment(BaseSegment):
    """This is the body of a `EXECUTE` statement.

    https://dev.mysql.com/doc/refman/8.0/en/execute.html
    """

    type = "execute_segment"

    match_grammar = Sequence(
        "EXECUTE",
        Ref("NakedIdentifierSegment"),
        Sequence("USING", Delimited(Ref("SessionVariableNameSegment")), optional=True),
    )


class RepeatStatementSegment(BaseSegment):
    """A `REPEAT-UNTIL` statement.

    https://dev.mysql.com/doc/refman/8.0/en/repeat.html
    """

    type = "repeat_statement"

    match_grammar = Sequence(
        Sequence(Ref("SingleIdentifierGrammar"), Ref("ColonSegment"), optional=True),
        "REPEAT",
        Indent,
        Ref("StatementListSegment"),
        Dedent,
        "UNTIL",
        ImplicitIndent,
        Ref("ExpressionSegment"),
        Dedent,
        "END",
        "REPEAT",
        Ref("SingleIdentifierGrammar", optional=True),
    )


class DeallocateSegment(BaseSegment):
    """This is the body of a `DEALLOCATE/DROP` statement.

    https://dev.mysql.com/doc/refman/8.0/en/deallocate-prepare.html
    """

    type = "deallocate_segment"

    match_grammar = Sequence(
        Sequence(OneOf("DEALLOCATE", "DROP"), "PREPARE"),
        Ref("NakedIdentifierSegment"),
    )


class ResignalSegment(BaseSegment):
    """This is the body of a `RESIGNAL` statement.

    https://dev.mysql.com/doc/refman/8.0/en/resignal.html
    """

    type = "resignal_segment"

    match_grammar = Sequence(
        OneOf("SIGNAL", "RESIGNAL"),
        OneOf(
            Sequence(
                "SQLSTATE",
                Ref.keyword("VALUE", optional=True),
                Ref("QuotedLiteralSegment"),
            ),
            Ref("NakedIdentifierSegment"),
            optional=True,
        ),
        # The SET clause takes an implicit indent: on its own line it is
        # indented under SIGNAL.
        ImplicitIndent,
        Sequence(
            "SET",
            Delimited(
                Sequence(
                    OneOf(
                        "CLASS_ORIGIN",
                        "SUBCLASS_ORIGIN",
                        "RETURNED_SQLSTATE",
                        "MESSAGE_TEXT",
                        "MYSQL_ERRNO",
                        "CONSTRAINT_CATALOG",
                        "CONSTRAINT_SCHEMA",
                        "CONSTRAINT_NAME",
                        "CATALOG_NAME",
                        "SCHEMA_NAME",
                        "TABLE_NAME",
                        "COLUMN_NAME",
                        "CURSOR_NAME",
                    ),
                    Ref("EqualsSegment"),
                    OneOf(
                        Ref("SessionVariableNameSegment"),
                        Ref("LocalVariableNameSegment"),
                        Ref("QuotedLiteralSegment"),
                    ),
                ),
            ),
            optional=True,
        ),
        Dedent,
    )


class CursorFetchSegment(BaseSegment):
    """This is a FETCH statement.

    https://dev.mysql.com/doc/refman/8.0/en/fetch.html
    """

    type = "cursor_fetch_segment"

    match_grammar: Matchable = Sequence(
        "FETCH",
        Sequence(Ref.keyword("NEXT", optional=True), "FROM", optional=True),
        Ref("NakedIdentifierSegment"),
        "INTO",
        Delimited(
            Ref("SessionVariableNameSegment"),
            Ref("LocalVariableNameSegment"),
        ),
    )


class DropIndexStatementSegment(ansi.DropIndexStatementSegment):
    """A `DROP INDEX` statement.

    https://dev.mysql.com/doc/refman/8.0/en/drop-index.html
    """

    # DROP INDEX <Index name> ON <table_name>
    # [ALGORITHM [=] {DEFAULT | INPLACE | COPY} | LOCK [=] {DEFAULT | NONE | SHARED |
    # EXCLUSIVE}]
    match_grammar = Sequence(
        "DROP",
        "INDEX",
        Ref("IndexReferenceSegment"),
        "ON",
        Ref("TableReferenceSegment"),
        OneOf(
            Sequence(
                "ALGORITHM",
                Ref("EqualsSegment", optional=True),
                OneOf("DEFAULT", "INPLACE", "COPY"),
            ),
            Sequence(
                "LOCK",
                Ref("EqualsSegment", optional=True),
                OneOf("DEFAULT", "NONE", "SHARED", "EXCLUSIVE"),
            ),
            optional=True,
        ),
    )


class JsonValueFunctionNameSegment(BaseSegment):
    """JSON_VALUE function name segment.

    Need to specify as type function_name so that linting rules identify it properly.
    """

    type = "function_name"
    match_grammar: Matchable = StringParser(
        "JSON_VALUE", KeywordSegment, type="function_name_identifier"
    )


class JsonValueFunctionContentsSegment(BaseSegment):
    """JSON_VALUE function contents.

    JSON_VALUE(json_doc, path [RETURNING type] [on_empty] [on_error])

    https://dev.mysql.com/doc/refman/8.4/en/json-search-functions.html#function_json-value
    """

    type = "function_contents"
    match_grammar: Matchable = Bracketed(
        Ref("ExpressionSegment"),
        Ref("CommaSegment"),
        Ref("ExpressionSegment"),
        Sequence(
            "RETURNING",
            Ref("DatatypeSegment"),
            Sequence("CHARACTER", "SET", Ref("NakedIdentifierSegment"), optional=True),
            optional=True,
        ),
        # [on_empty] [on_error]: {NULL | ERROR | DEFAULT value} ON {EMPTY | ERROR}
        AnyNumberOf(
            Sequence(
                OneOf("NULL", "ERROR", Sequence("DEFAULT", Ref("ExpressionSegment"))),
                "ON",
                OneOf("EMPTY", "ERROR"),
            ),
            max_times=2,
        ),
    )


class ConvertFunctionNameSegment(BaseSegment):
    """CONVERT function name segment.

    Need to specify as type function_name so that linting rules identify it properly.
    """

    type = "function_name"
    match_grammar: Matchable = StringParser(
        "CONVERT", KeywordSegment, type="function_name_identifier"
    )


class ConvertFunctionContentsSegment(BaseSegment):
    """CONVERT function contents.

    CONVERT(expr, type)
    CONVERT(expr USING transcoding_name)

    https://dev.mysql.com/doc/refman/8.0/en/cast-functions.html#function_convert
    """

    type = "function_contents"
    match_grammar: Matchable = Bracketed(
        Ref("ExpressionSegment"),
        OneOf(
            Sequence(Ref("CommaSegment"), Ref("DatatypeSegment")),
            Sequence("USING", OneOf("BINARY", Ref("NakedIdentifierSegment"))),
        ),
    )


class GroupConcatFunctionNameSegment(BaseSegment):
    """GROUP_CONCAT function name segment.

    Need to specify as type function_name so that linting rules identify it properly.
    """

    type = "function_name"
    match_grammar: Matchable = StringParser(
        "GROUP_CONCAT", KeywordSegment, type="function_name_identifier"
    )


class GroupConcatFunctionContentsSegment(BaseSegment):
    """GROUP_CONCAT function contents.

    GROUP_CONCAT([DISTINCT] expr [, expr ...] [ORDER BY ...] [SEPARATOR str])

    The separator is a single string token, or a hexadecimal or bit-value
    literal; not a number, and not an expression.
    https://dev.mysql.com/doc/refman/8.4/en/aggregate-functions.html#function_group-concat
    """

    type = "function_contents"
    match_grammar: Matchable = Bracketed(
        Ref.keyword("DISTINCT", optional=True),
        Delimited(Ref("ExpressionSegment")),
        Ref("AggregateOrderByClause", optional=True),
        Sequence(
            "SEPARATOR",
            OneOf(
                TypedParser("single_quote", LiteralSegment, type="quoted_literal"),
                Ref("DoubleQuotedLiteralSegment"),
                RegexParser(
                    r"[xX]'[0-9a-fA-F]*'|0x[0-9a-fA-F]+|[bB]'[01]*'|0b[01]+",
                    LiteralSegment,
                    type="numeric_literal",
                ),
            ),
            optional=True,
        ),
        Ref("AggregateLimitClauseGrammar", optional=True),
    )


class DropProcedureStatementSegment(BaseSegment):
    """A `DROP` statement that addresses stored procedures and functions.

    https://dev.mysql.com/doc/refman/8.0/en/drop-procedure.html
    """

    type = "drop_procedure_statement"

    # DROP {PROCEDURE | FUNCTION} [IF EXISTS] sp_name
    match_grammar = Sequence(
        "DROP",
        OneOf("PROCEDURE", "FUNCTION"),
        Ref("IfExistsGrammar", optional=True),
        Ref("ObjectReferenceSegment"),
    )


class DropFunctionStatementSegment(BaseSegment):
    """A `DROP` statement that addresses loadable functions.

    https://dev.mysql.com/doc/refman/8.0/en/drop-function-loadable.html
    """

    type = "drop_function_statement"

    # DROP FUNCTION [IF EXISTS] function_name
    match_grammar = Sequence(
        "DROP",
        "FUNCTION",
        Ref("IfExistsGrammar", optional=True),
        Ref("FunctionNameSegment"),
    )


class RenameTableStatementSegment(BaseSegment):
    """A `RENAME TABLE` statement.

    https://dev.mysql.com/doc/refman/8.0/en/rename-table.html
    """

    type = "rename_table_statement"
    match_grammar = Sequence(
        "RENAME",
        "TABLE",
        Delimited(
            Sequence(
                Ref("TableReferenceSegment"),
                "TO",
                Ref("TableReferenceSegment"),
            ),
        ),
    )


class RenameUserStatementSegment(BaseSegment):
    """A `RENAME USER` statement.

    https://dev.mysql.com/doc/refman/8.0/en/rename-user.html
    """

    type = "rename_user_statement"
    match_grammar = Sequence(
        "RENAME",
        "USER",
        Delimited(
            Sequence(
                Ref("RoleReferenceSegment"),
                "TO",
                Ref("RoleReferenceSegment"),
            ),
        ),
    )


class ResetBinaryLogsAndGtidsStatementSegment(BaseSegment):
    """A `RESET BINARY LOGS AND GTIDS` statement.

    https://dev.mysql.com/doc/refman/8.4/en/reset-binary-logs-and-gtids.html
    """

    type = "reset_binary_logs_and_gtids_statement"
    match_grammar = Sequence(
        "RESET",
        "BINARY",
        "LOGS",
        "AND",
        "GTIDS",
        Sequence("TO", Ref("NumericLiteralSegment"), optional=True),
    )


class ResetMasterStatementSegment(BaseSegment):
    """A `RESET MASTER` statement.

    https://dev.mysql.com/doc/refman/8.0/en/reset-master.html
    """

    type = "reset_master_statement"
    match_grammar = Sequence(
        "RESET",
        "MASTER",
        Sequence("TO", Ref("NumericLiteralSegment"), optional=True),
    )


class ResetPersistStatementSegment(BaseSegment):
    """A `RESET PERSIST` statement.

    https://dev.mysql.com/doc/refman/8.4/en/reset-persist.html

    MySQL's `persisted_variable_ident` rule allows an unquoted `DEFAULT` prefix.
    https://github.com/mysql/mysql-server/blob/mysql-8.4.0/sql/sql_yacc.yy#L14232-L14255
    """

    type = "reset_persist_statement"
    match_grammar = Sequence(
        "RESET",
        "PERSIST",
        Sequence(
            Ref("IfExistsGrammar", optional=True),
            Sequence(
                OneOf("DEFAULT", Ref("SingleIdentifierGrammar")),
                Ref("DotSegment"),
                optional=True,
            ),
            Ref("SingleIdentifierGrammar"),
            optional=True,
        ),
    )


class ChangeReplicationSourceStatementSegment(BaseSegment):
    """A `CHANGE REPLICATION SOURCE TO` statement.

    https://dev.mysql.com/doc/refman/8.4/en/change-replication-source-to.html
    """

    type = "change_replication_source_statement"
    match_grammar = Sequence(
        "CHANGE",
        "REPLICATION",
        "SOURCE",
        "TO",
        Delimited(
            Sequence(
                "PRIVILEGE_CHECKS_USER",
                Ref("EqualsSegment"),
                OneOf("NULL", Ref("RoleReferenceSegment")),
            ),
            Sequence(
                OneOf(
                    "SOURCE_BIND",
                    "SOURCE_HOST",
                    "SOURCE_USER",
                    "SOURCE_PASSWORD",
                    "SOURCE_PORT",
                    "REQUIRE_ROW_FORMAT",
                    "REQUIRE_TABLE_PRIMARY_KEY_CHECK",
                    "ASSIGN_GTIDS_TO_ANONYMOUS_TRANSACTIONS",
                    "SOURCE_LOG_FILE",
                    "SOURCE_LOG_POS",
                    "SOURCE_AUTO_POSITION",
                    "RELAY_LOG_FILE",
                    "RELAY_LOG_POS",
                    "SOURCE_HEARTBEAT_PERIOD",
                    "SOURCE_CONNECT_RETRY",
                    "SOURCE_RETRY_COUNT",
                    "SOURCE_CONNECTION_AUTO_FAILOVER",
                    "SOURCE_DELAY",
                    "SOURCE_COMPRESSION_ALGORITHMS",
                    "SOURCE_ZSTD_COMPRESSION_LEVEL",
                    "SOURCE_SSL",
                    "SOURCE_SSL_CA",
                    "SOURCE_SSL_CAPATH",
                    "SOURCE_SSL_CERT",
                    "SOURCE_SSL_CRL",
                    "SOURCE_SSL_CRLPATH",
                    "SOURCE_SSL_KEY",
                    "SOURCE_SSL_CIPHER",
                    "SOURCE_SSL_VERIFY_SERVER_CERT",
                    "SOURCE_TLS_VERSION",
                    "SOURCE_TLS_CIPHERSUITES",
                    "SOURCE_PUBLIC_KEY_PATH",
                    "GET_SOURCE_PUBLIC_KEY",
                    "NETWORK_NAMESPACE",
                    "IGNORE_SERVER_IDS",
                    "GTID_ONLY",
                ),
                Ref("EqualsSegment"),
                OneOf(
                    Ref("QuotedLiteralSegment"),
                    Ref("NumericLiteralSegment"),
                    "NULL",
                    "ON",
                    "OFF",
                    "STREAM",
                    "GENERATE",
                    "LOCAL",
                    Bracketed(Delimited(Ref("NumericLiteralSegment"), optional=True)),
                ),
            ),
        ),
        Ref("ReplicaChannelOptionGrammar", optional=True),
    )


class ResetReplicaStatementSegment(BaseSegment):
    """A `RESET REPLICA` statement.

    https://dev.mysql.com/doc/refman/8.4/en/reset-replica.html
    """

    type = "reset_replica_statement"
    match_grammar = Sequence(
        "RESET",
        "REPLICA",
        Ref.keyword("ALL", optional=True),
        Ref("ReplicaChannelOptionGrammar", optional=True),
    )


class StartReplicaStatementSegment(BaseSegment):
    """A `START REPLICA` statement.

    https://dev.mysql.com/doc/refman/8.4/en/start-replica.html
    """

    type = "start_replica_statement"
    match_grammar = Sequence(
        "START",
        "REPLICA",
        Delimited(OneOf("IO_THREAD", "SQL_THREAD"), optional=True),
        Sequence(
            "UNTIL",
            OneOf(
                "SQL_AFTER_MTS_GAPS",
                Delimited(
                    Sequence(
                        OneOf(
                            "SQL_BEFORE_GTIDS",
                            "SQL_AFTER_GTIDS",
                            "SOURCE_LOG_FILE",
                            "SOURCE_LOG_POS",
                            "RELAY_LOG_FILE",
                            "RELAY_LOG_POS",
                        ),
                        Ref("EqualsSegment"),
                        OneOf(
                            Ref("QuotedLiteralSegment"),
                            Ref("NumericLiteralSegment"),
                        ),
                    ),
                ),
            ),
            optional=True,
        ),
        AnyNumberOf(
            Sequence(
                OneOf("USER", "PASSWORD", "DEFAULT_AUTH", "PLUGIN_DIR"),
                Ref("EqualsSegment"),
                Ref("QuotedLiteralSegment"),
            ),
        ),
        Ref("ReplicaChannelOptionGrammar", optional=True),
    )


class StopReplicaStatementSegment(BaseSegment):
    """A `STOP REPLICA` statement.

    https://dev.mysql.com/doc/refman/8.4/en/stop-replica.html
    """

    type = "stop_replica_statement"
    match_grammar = Sequence(
        "STOP",
        "REPLICA",
        Delimited(OneOf("IO_THREAD", "SQL_THREAD"), optional=True),
        Ref("ReplicaChannelOptionGrammar", optional=True),
    )


class StartGroupReplicationStatementSegment(BaseSegment):
    """A `START GROUP_REPLICATION` statement.

    https://dev.mysql.com/doc/refman/8.4/en/start-group-replication.html
    """

    type = "start_group_replication_statement"
    match_grammar = Sequence(
        "START",
        "GROUP_REPLICATION",
        Delimited(
            Sequence(
                OneOf("USER", "PASSWORD", "DEFAULT_AUTH"),
                Ref("EqualsSegment"),
                Ref("QuotedLiteralSegment"),
            ),
            optional=True,
        ),
    )


class StopGroupReplicationStatementSegment(BaseSegment):
    """A `STOP GROUP_REPLICATION` statement.

    https://dev.mysql.com/doc/refman/8.4/en/stop-group-replication.html
    """

    type = "stop_group_replication_statement"
    match_grammar = Sequence("STOP", "GROUP_REPLICATION")


class PurgeBinaryLogsStatementSegment(BaseSegment):
    """A `PURGE BINARY LOGS` statement.

    https://dev.mysql.com/doc/refman/8.0/en/purge-binary-logs.html
    """

    type = "purge_binary_logs_statement"
    match_grammar = Sequence(
        "PURGE",
        OneOf(
            "BINARY",
            "MASTER",
        ),
        "LOGS",
        OneOf(
            Sequence(
                "TO",
                Ref("QuotedLiteralSegment"),
            ),
            Sequence(
                "BEFORE",
                OneOf(
                    Ref("ExpressionSegment"),
                ),
            ),
        ),
    )


class HelpStatementSegment(BaseSegment):
    """A `HELP` statement.

    https://dev.mysql.com/doc/refman/8.0/en/help.html
    """

    type = "help_statement"
    match_grammar = Sequence(
        "HELP",
        Ref("QuotedLiteralSegment"),
    )


class CheckTableStatementSegment(BaseSegment):
    """A `CHECK TABLE` statement.

    https://dev.mysql.com/doc/refman/8.0/en/check-table.html
    """

    type = "check_table_statement"
    match_grammar = Sequence(
        "CHECK",
        "TABLE",
        Delimited(
            Ref("TableReferenceSegment"),
        ),
        AnyNumberOf(
            Sequence("FOR", "UPGRADE"),
            "QUICK",
            "FAST",
            "MEDIUM",
            "EXTENDED",
            "CHANGED",
        ),
    )


class ChecksumTableStatementSegment(BaseSegment):
    """A `CHECKSUM TABLE` statement.

    https://dev.mysql.com/doc/refman/8.0/en/checksum-table.html
    """

    type = "checksum_table_statement"
    match_grammar = Sequence(
        "CHECKSUM",
        "TABLE",
        Delimited(
            Ref("TableReferenceSegment"),
        ),
        OneOf(
            "QUICK",
            "EXTENDED",
            optional=True,
        ),
    )


class AnalyzeTableStatementSegment(BaseSegment):
    """An `ANALYZE TABLE` statement.

    https://dev.mysql.com/doc/refman/8.0/en/analyze-table.html
    """

    type = "analyze_table_statement"
    match_grammar = Sequence(
        "ANALYZE",
        OneOf(
            "NO_WRITE_TO_BINLOG",
            "LOCAL",
            optional=True,
        ),
        "TABLE",
        OneOf(
            Sequence(
                Delimited(
                    Ref("TableReferenceSegment"),
                ),
            ),
            Sequence(
                Ref("TableReferenceSegment"),
                "UPDATE",
                "HISTOGRAM",
                "ON",
                Delimited(
                    Ref("ColumnReferenceSegment"),
                ),
                Sequence(
                    "WITH",
                    Ref("NumericLiteralSegment"),
                    "BUCKETS",
                    optional=True,
                ),
            ),
            Sequence(
                Ref("TableReferenceSegment"),
                "DROP",
                "HISTOGRAM",
                "ON",
                Delimited(
                    Ref("ColumnReferenceSegment"),
                ),
            ),
        ),
    )


class RepairTableStatementSegment(BaseSegment):
    """A `REPAIR TABLE` statement.

    https://dev.mysql.com/doc/refman/8.0/en/repair-table.html
    """

    type = "repair_table_statement"
    match_grammar = Sequence(
        "REPAIR",
        OneOf(
            "NO_WRITE_TO_BINLOG",
            "LOCAL",
            optional=True,
        ),
        "TABLE",
        Delimited(
            Ref("TableReferenceSegment"),
        ),
        AnyNumberOf(
            "QUICK",
            "EXTENDED",
            "USE_FRM",
        ),
    )


class OptimizeTableStatementSegment(BaseSegment):
    """An `OPTIMIZE TABLE` statement.

    https://dev.mysql.com/doc/refman/8.0/en/optimize-table.html
    """

    type = "optimize_table_statement"
    match_grammar = Sequence(
        "OPTIMIZE",
        OneOf(
            "NO_WRITE_TO_BINLOG",
            "LOCAL",
            optional=True,
        ),
        "TABLE",
        Delimited(
            Ref("TableReferenceSegment"),
        ),
    )


class UpdateStatementSegment(BaseSegment):
    """An `Update` statement.

    As per https://dev.mysql.com/doc/refman/8.0/en/update.html
    """

    type = "update_statement"
    match_grammar: Matchable = Sequence(
        "UPDATE",
        Ref.keyword("LOW_PRIORITY", optional=True),
        Ref.keyword("IGNORE", optional=True),
        Indent,
        Delimited(Ref("TableReferenceSegment"), Ref("FromExpressionSegment")),
        Dedent,
        Ref("SetClauseListSegment"),
        Ref("WhereClauseSegment", optional=True),
        Ref("OrderByClauseSegment", optional=True),
        Ref("LimitClauseSegment", optional=True),
    )


class InstallPluginStatementSegment(BaseSegment):
    """An `INSTALL PLUGIN` statement."""

    type = "install_plugin_statement"
    match_grammar: Matchable = Sequence(
        "INSTALL",
        "PLUGIN",
        Ref("SingleIdentifierGrammar"),
        "SONAME",
        Ref("QuotedLiteralSegment"),
    )


class UninstallPluginStatementSegment(BaseSegment):
    """An `UNINSTALL PLUGIN` statement."""

    type = "uninstall_plugin_statement"
    match_grammar: Matchable = Sequence(
        "UNINSTALL", "PLUGIN", Ref("SingleIdentifierGrammar")
    )


class InstallComponentStatementSegment(BaseSegment):
    """An `INSTALL COMPONENT` statement.

    https://dev.mysql.com/doc/refman/8.4/en/install-component.html
    """

    type = "install_component_statement"
    match_grammar: Matchable = Sequence(
        "INSTALL",
        "COMPONENT",
        Delimited(Ref("QuotedLiteralSegment")),
        Ref("SetAssignmentStatementSegment", optional=True),
    )


class UninstallComponentStatementSegment(BaseSegment):
    """An `UNINSTALL COMPONENT` statement.

    https://dev.mysql.com/doc/refman/8.4/en/uninstall-component.html
    """

    type = "uninstall_component_statement"
    match_grammar: Matchable = Sequence(
        "UNINSTALL", "COMPONENT", Delimited(Ref("QuotedLiteralSegment"))
    )


class LockTablesStatementSegment(BaseSegment):
    """A `LOCK TABLES` statement.

    As per https://dev.mysql.com/doc/refman/8.0/en/lock-tables.html
    MariaDB also supports a trailing `WAIT n` / `NOWAIT` clause, provided by
    the `WaitOptionSegment` hook (a no-op in MySQL):
    https://mariadb.com/kb/en/lock-tables/
    """

    type = "lock_tables_statement"
    match_grammar: Matchable = Sequence(
        "LOCK",
        OneOf("TABLE", "TABLES"),
        Delimited(
            Sequence(
                Ref("TableReferenceSegment"),
                Ref("AliasExpressionSegment", optional=True),
                OneOf(
                    Sequence("READ", Ref.keyword("LOCAL", optional=True)),
                    Sequence(Ref.keyword("LOW_PRIORITY", optional=True), "WRITE"),
                ),
            ),
        ),
        # MariaDB only: a no-op here, replaced by dialect_mariadb.py.
        Ref("WaitOptionSegment", optional=True),
    )


class UnlockTablesStatementSegment(BaseSegment):
    """An `UNLOCK TABLES` statement.

    As per https://dev.mysql.com/doc/refman/8.0/en/lock-tables.html
    """

    type = "unlock_tables_statement"
    match_grammar: Matchable = Sequence("UNLOCK", OneOf("TABLE", "TABLES"))


class LockInstanceStatementSegment(BaseSegment):
    """A `LOCK INSTANCE FOR BACKUP` statement.

    https://dev.mysql.com/doc/refman/8.4/en/lock-instance-for-backup.html
    """

    type = "lock_instance_statement"
    match_grammar: Matchable = Sequence("LOCK", "INSTANCE", "FOR", "BACKUP")


class UnlockInstanceStatementSegment(BaseSegment):
    """An `UNLOCK INSTANCE` statement.

    https://dev.mysql.com/doc/refman/8.4/en/lock-instance-for-backup.html
    """

    type = "unlock_instance_statement"
    match_grammar: Matchable = Sequence("UNLOCK", "INSTANCE")


class AlterInstanceStatementSegment(BaseSegment):
    """An `ALTER INSTANCE` statement.

    https://dev.mysql.com/doc/refman/8.4/en/alter-instance.html
    """

    type = "alter_instance_statement"
    match_grammar: Matchable = Sequence(
        "ALTER",
        "INSTANCE",
        OneOf(
            Sequence(OneOf("ENABLE", "DISABLE"), "INNODB", "REDO_LOG"),
            Sequence("ROTATE", OneOf("INNODB", "BINLOG"), "MASTER", "KEY"),
            Sequence(
                "RELOAD",
                "TLS",
                Ref("ReplicaChannelOptionGrammar", optional=True),
                Sequence("NO", "ROLLBACK", "ON", "ERROR", optional=True),
            ),
            Sequence("RELOAD", "KEYRING"),
        ),
    )


class RestartStatementSegment(BaseSegment):
    """A `RESTART` statement.

    https://dev.mysql.com/doc/refman/8.4/en/restart.html
    """

    type = "restart_statement"
    match_grammar: Matchable = Sequence("RESTART")


class ShutdownStatementSegment(BaseSegment):
    """A `SHUTDOWN` statement.

    https://dev.mysql.com/doc/refman/8.4/en/shutdown.html
    """

    type = "shutdown_statement"
    match_grammar: Matchable = Sequence("SHUTDOWN")


class ServerReferenceSegment(ansi.ObjectReferenceSegment):
    """A reference to a server."""

    type = "server_reference"


class CreateServerStatementSegment(BaseSegment):
    """A `CREATE SERVER` statement.

    https://dev.mysql.com/doc/refman/8.4/en/create-server.html
    """

    type = "create_server_statement"
    match_grammar: Matchable = Sequence(
        "CREATE",
        "SERVER",
        OneOf(Ref("ServerReferenceSegment"), Ref("QuotedLiteralSegment")),
        "FOREIGN",
        "DATA",
        "WRAPPER",
        OneOf(Ref("ObjectReferenceSegment"), Ref("QuotedLiteralSegment")),
        Ref("ServerOptionsGrammar"),
    )


class AlterServerStatementSegment(BaseSegment):
    """An `ALTER SERVER` statement.

    https://dev.mysql.com/doc/refman/8.4/en/alter-server.html
    """

    type = "alter_server_statement"
    match_grammar: Matchable = Sequence(
        "ALTER",
        "SERVER",
        OneOf(Ref("ServerReferenceSegment"), Ref("QuotedLiteralSegment")),
        Ref("ServerOptionsGrammar"),
    )


class DropServerStatementSegment(BaseSegment):
    """A `DROP SERVER` statement.

    https://dev.mysql.com/doc/refman/8.4/en/drop-server.html
    """

    type = "drop_server_statement"
    match_grammar: Matchable = Sequence(
        "DROP",
        "SERVER",
        Ref("IfExistsGrammar", optional=True),
        OneOf(Ref("ServerReferenceSegment"), Ref("QuotedLiteralSegment")),
    )


class ResourceGroupReferenceSegment(ansi.ObjectReferenceSegment):
    """A reference to a resource group."""

    type = "resource_group_reference"


class ResourceGroupOptionsSegment(BaseSegment):
    """The VCPU and THREAD_PRIORITY options of a resource group."""

    type = "resource_group_options"
    match_grammar: Matchable = AnyNumberOf(
        Sequence(
            "VCPU",
            Ref("EqualsSegment", optional=True),
            Delimited(
                Sequence(
                    Ref("NumericLiteralSegment"),
                    Sequence(
                        Ref("MinusSegment"), Ref("NumericLiteralSegment"), optional=True
                    ),
                )
            ),
        ),
        Sequence(
            "THREAD_PRIORITY",
            Ref("EqualsSegment", optional=True),
            Ref("SignedSegmentGrammar", optional=True),
            Ref("NumericLiteralSegment"),
        ),
    )


class CreateResourceGroupStatementSegment(BaseSegment):
    """A `CREATE RESOURCE GROUP` statement.

    https://dev.mysql.com/doc/refman/8.4/en/create-resource-group.html
    """

    type = "create_resource_group_statement"
    match_grammar: Matchable = Sequence(
        "CREATE",
        "RESOURCE",
        "GROUP",
        Ref("ResourceGroupReferenceSegment"),
        "TYPE",
        Ref("EqualsSegment"),
        OneOf("SYSTEM", "USER"),
        Ref("ResourceGroupOptionsSegment", optional=True),
        OneOf("ENABLE", "DISABLE", optional=True),
    )


class AlterResourceGroupStatementSegment(BaseSegment):
    """An `ALTER RESOURCE GROUP` statement.

    https://dev.mysql.com/doc/refman/8.4/en/alter-resource-group.html
    """

    type = "alter_resource_group_statement"
    match_grammar: Matchable = Sequence(
        "ALTER",
        "RESOURCE",
        "GROUP",
        Ref("ResourceGroupReferenceSegment"),
        Ref("ResourceGroupOptionsSegment", optional=True),
        Sequence(
            OneOf("ENABLE", "DISABLE"),
            Ref.keyword("FORCE", optional=True),
            optional=True,
        ),
    )


class DropResourceGroupStatementSegment(BaseSegment):
    """A `DROP RESOURCE GROUP` statement.

    https://dev.mysql.com/doc/refman/8.4/en/drop-resource-group.html
    """

    type = "drop_resource_group_statement"
    match_grammar: Matchable = Sequence(
        "DROP",
        "RESOURCE",
        "GROUP",
        Ref("ResourceGroupReferenceSegment"),
        Ref.keyword("FORCE", optional=True),
    )


class SetResourceGroupStatementSegment(BaseSegment):
    """A `SET RESOURCE GROUP` statement.

    https://dev.mysql.com/doc/refman/8.4/en/set-resource-group.html
    """

    type = "set_resource_group_statement"
    match_grammar: Matchable = Sequence(
        "SET",
        "RESOURCE",
        "GROUP",
        Ref("ResourceGroupReferenceSegment"),
        Sequence("FOR", Delimited(Ref("NumericLiteralSegment")), optional=True),
    )


class CloneStatementSegment(BaseSegment):
    """A `CLONE` statement.

    https://dev.mysql.com/doc/refman/8.4/en/clone.html
    """

    type = "clone_statement"
    match_grammar: Matchable = Sequence(
        "CLONE",
        OneOf(
            Sequence(
                "LOCAL",
                "DATA",
                "DIRECTORY",
                Ref("EqualsSegment", optional=True),
                Ref("QuotedLiteralSegment"),
            ),
            Sequence(
                "INSTANCE",
                "FROM",
                Ref("RoleReferenceSegment"),
                Ref("ColonSegment"),
                Ref("NumericLiteralSegment"),
                "IDENTIFIED",
                "BY",
                Ref("QuotedLiteralSegment"),
                Sequence(
                    "DATA",
                    "DIRECTORY",
                    Ref("EqualsSegment", optional=True),
                    Ref("QuotedLiteralSegment"),
                    optional=True,
                ),
                Sequence(
                    "REQUIRE", Ref.keyword("NO", optional=True), "SSL", optional=True
                ),
            ),
        ),
    )


class FlushStatementSegment(BaseSegment):
    """A `Flush` statement.

    As per https://dev.mysql.com/doc/refman/8.0/en/flush.html
    """

    type = "flush_statement"
    match_grammar: Matchable = Sequence(
        "FLUSH",
        OneOf(
            "NO_WRITE_TO_BINLOG",
            "LOCAL",
            optional=True,
        ),
        OneOf(
            Delimited(
                Sequence("BINARY", "LOGS"),
                Sequence("ENGINE", "LOGS"),
                Sequence("ERROR", "LOGS"),
                Sequence("GENERAL", "LOGS"),
                "HOSTS",
                "LOGS",
                "PRIVILEGES",
                "OPTIMIZER_COSTS",
                Sequence(
                    "RELAY",
                    "LOGS",
                    Sequence(
                        "FOR", "CHANNEL", Ref("ObjectReferenceSegment"), optional=True
                    ),
                ),
                Sequence("SLOW", "LOGS"),
                "STATUS",
                "USER_RESOURCES",
            ),
            Sequence(
                "TABLES",
                Sequence(
                    Delimited(Ref("TableReferenceSegment"), terminators=["WITH"]),
                    optional=True,
                ),
                Sequence("WITH", "READ", "LOCK", optional=True),
            ),
            Sequence(
                "TABLES",
                Sequence(
                    Delimited(Ref("TableReferenceSegment"), terminators=["FOR"]),
                    optional=False,
                ),
                Sequence("FOR", "EXPORT", optional=True),
            ),
        ),
    )


class KillStatementSegment(BaseSegment):
    """A `KILL` statement, ending a connection or the statement it is running.

    The id is any expression, as in the server's grammar
    (`KILL kill_option expr`).

    As per https://dev.mysql.com/doc/refman/8.0/en/kill.html
    """

    type = "kill_statement"
    match_grammar: Matchable = Sequence(
        "KILL",
        OneOf("CONNECTION", "QUERY", optional=True),
        Ref("ExpressionSegment"),
    )


class LoadDataSegment(BaseSegment):
    """A `LOAD DATA` statement.

    As per https://dev.mysql.com/doc/refman/8.0/en/load-data.html
    """

    type = "load_data_statement"

    match_grammar = Sequence(
        "LOAD",
        "DATA",
        OneOf("LOW_PRIORITY", "CONCURRENT", optional=True),
        Sequence("LOCAL", optional=True),
        "INFILE",
        Ref("QuotedLiteralSegment"),
        OneOf("REPLACE", "IGNORE", optional=True),
        "INTO",
        "TABLE",
        Ref("TableReferenceSegment"),
        Ref("SelectPartitionClauseSegment", optional=True),
        Sequence("CHARACTER", "SET", Ref("NakedIdentifierSegment"), optional=True),
        Sequence(
            OneOf("FIELDS", "COLUMNS"),
            Sequence("TERMINATED", "BY", Ref("QuotedLiteralSegment"), optional=True),
            Sequence(
                Sequence("OPTIONALLY", optional=True),
                "ENCLOSED",
                "BY",
                Ref("QuotedLiteralSegment"),
                optional=True,
            ),
            Sequence("ESCAPED", "BY", Ref("QuotedLiteralSegment"), optional=True),
            optional=True,
        ),
        Sequence(
            "LINES",
            Sequence("STARTING", "BY", Ref("QuotedLiteralSegment"), optional=True),
            Sequence("TERMINATED", "BY", Ref("QuotedLiteralSegment"), optional=True),
            optional=True,
        ),
        Sequence(
            "IGNORE",
            Ref("NumericLiteralSegment"),
            OneOf("LINES", "ROWS"),
            optional=True,
        ),
        Sequence(
            # Each target is a column or a user variable (`col_name_or_user_var`).
            Bracketed(
                Delimited(
                    OneOf(
                        Ref("ColumnReferenceSegment"),
                        Ref("SessionVariableNameSegment"),
                    )
                )
            ),
            optional=True,
        ),
        Sequence(
            "SET",
            Ref("Expression_B_Grammar"),
            optional=True,
        ),
    )


class ReplaceSegment(BaseSegment):
    """A `REPLACE` statement.

    As per https://dev.mysql.com/doc/refman/8.0/en/replace.html
    """

    type = "replace_statement"

    match_grammar = Sequence(
        "REPLACE",
        OneOf("LOW_PRIORITY", "DELAYED", optional=True),
        Sequence("INTO", optional=True),
        Indent,
        Ref("TableReferenceSegment"),
        Ref("SelectPartitionClauseSegment", optional=True),
        Dedent,
        OneOf(
            Sequence(
                Indent,
                Ref("BracketedColumnReferenceListGrammar", optional=True),
                Dedent,
                Ref("ValuesClauseSegment"),
            ),
            Ref("SetClauseListSegment"),
            Sequence(
                Indent,
                Ref("BracketedColumnReferenceListGrammar", optional=True),
                Dedent,
                Ref("SelectableGrammar"),
            ),
        ),
    )


class CreateTriggerStatementSegment(ansi.CreateTriggerStatementSegment):
    """Create Trigger Statement.

    As Specified in https://dev.mysql.com/doc/refman/8.0/en/create-trigger.html
    """

    # "DEFINED = user", optional
    match_grammar = Sequence(
        "CREATE",
        Ref("TriggerOrReplaceGrammar", optional=True),
        Ref("DefinerSegment", optional=True),
        "TRIGGER",
        Ref("IfNotExistsGrammar", optional=True),
        Ref("TriggerReferenceSegment"),
        OneOf("BEFORE", "AFTER"),
        OneOf("INSERT", "UPDATE", "DELETE"),
        "ON",
        Ref("TableReferenceSegment"),
        Sequence("FOR", "EACH", "ROW"),
        Sequence(
            OneOf("FOLLOWS", "PRECEDES"), Ref("SingleIdentifierGrammar"), optional=True
        ),
        Ref("ProceduralBodyGrammar"),
    )


class DropTriggerStatementSegment(ansi.DropTriggerStatementSegment):
    """A `DROP TRIGGER` Statement.

    As per https://dev.mysql.com/doc/refman/8.0/en/drop-trigger.html
    """

    match_grammar = Sequence(
        "DROP",
        "TRIGGER",
        Ref("IfExistsGrammar", optional=True),
        Ref("TriggerReferenceSegment"),
    )


class CreateDatabaseStatementSegment(ansi.CreateDatabaseStatementSegment):
    """A `CREATE DATABASE` statement.

    As specified in https://dev.mysql.com/doc/refman/8.0/en/create-database.html
    """

    match_grammar: Matchable = Sequence(
        "CREATE",
        OneOf("DATABASE", "SCHEMA"),
        Ref("IfNotExistsGrammar", optional=True),
        Ref("DatabaseReferenceSegment"),
        AnyNumberOf(Ref("CreateOptionSegment")),
    )


class CreateOptionSegment(BaseSegment):
    """A database characteristic.

    As specified in https://dev.mysql.com/doc/refman/8.0/en/create-database.html
    """

    type = "create_option_segment"
    match_grammar = Sequence(
        Ref.keyword("DEFAULT", optional=True),
        OneOf(
            Sequence(
                "CHARACTER",
                "SET",
                Ref("EqualsSegment", optional=True),
                OneOf(
                    Ref("CharacterSetSegment"),
                    "BINARY",
                    Ref("NakedIdentifierSegment"),
                    Ref("QuotedLiteralSegment"),
                ),
            ),
            Sequence(
                "COLLATE",
                Ref("EqualsSegment", optional=True),
                Ref("CollationReferenceSegment"),
            ),
            Sequence(
                "ENCRYPTION",
                Ref("EqualsSegment", optional=True),
                Ref("QuotedLiteralSegment"),
            ),
        ),
    )


class AlterDatabaseStatementSegment(BaseSegment):
    """A `ALTER DATABASE` statement.

    As specified in https://dev.mysql.com/doc/refman/8.0/en/alter-database.html
    """

    type = "alter_database_statement"
    match_grammar: Matchable = Sequence(
        "ALTER",
        OneOf("DATABASE", "SCHEMA"),
        Ref("DatabaseReferenceSegment", optional=True),
        AnyNumberOf(Ref("AlterOptionSegment")),
    )


class AlterOptionSegment(BaseSegment):
    """A database characteristic.

    As specified in https://dev.mysql.com/doc/refman/8.0/en/alter-database.html
    """

    type = "alter_option_segment"
    match_grammar = Sequence(
        OneOf(
            Sequence(
                Ref.keyword("DEFAULT", optional=True),
                Ref("CharsetGrammar"),
                Ref("EqualsSegment", optional=True),
                OneOf(
                    Ref("CharacterSetSegment"),
                    "BINARY",
                    Ref("SingleIdentifierGrammar"),
                    Ref("SingleQuotedIdentifierSegment"),
                    Ref("DoubleQuotedIdentifierSegment"),
                    "DEFAULT",
                ),
            ),
            Sequence(
                Ref.keyword("DEFAULT", optional=True),
                "COLLATE",
                Ref("EqualsSegment", optional=True),
                Ref("CollationReferenceSegment"),
            ),
            Sequence(
                Ref.keyword("DEFAULT", optional=True),
                "ENCRYPTION",
                Ref("EqualsSegment", optional=True),
                Ref("QuotedLiteralSegment"),
            ),
            Sequence(
                "READ",
                "ONLY",
                Ref("EqualsSegment", optional=True),
                OneOf("DEFAULT", Ref("NumericLiteralSegment")),
            ),
        ),
    )


class ReturnStatementSegment(BaseSegment):
    """A RETURN statement.

    As specified in https://dev.mysql.com/doc/refman/8.0/en/return.html
    """

    type = "return_statement"
    match_grammar = Sequence(
        "RETURN",
        # The value takes an implicit indent, as a WHERE condition does.
        ImplicitIndent,
        Ref("ExpressionSegment"),
        Dedent,
    )


class SetTransactionStatementSegment(BaseSegment):
    """A `SET TRANSACTION` statement.

    As specified in https://dev.mysql.com/doc/refman/8.0/en/set-transaction.html
    """

    type = "set_transaction_statement"
    match_grammar: Matchable = Sequence(
        "SET",
        OneOf("GLOBAL", "SESSION", optional=True),
        "TRANSACTION",
        Delimited(
            Ref("TransactionIsolationLevelGrammar"),
            Ref("TransactionAccessModeGrammar"),
        ),
    )


class SetNamesStatementSegment(BaseSegment):
    """A `SET NAMES` statement.

    As specified in https://dev.mysql.com/doc/refman/8.0/en/set-names.html
    """

    type = "set_names_statement"
    match_grammar: Matchable = Sequence(
        "SET",
        "NAMES",
        OneOf("DEFAULT", Ref("QuotedLiteralSegment"), Ref("NakedIdentifierSegment")),
        Sequence("COLLATE", Ref("CollationReferenceSegment"), optional=True),
    )


class CreateEventStatementSegment(BaseSegment):
    """A `CREATE EVENT` statement.

    As specified in https://dev.mysql.com/doc/refman/9.2/en/create-event.html
    """

    type = "create_event_statement"

    match_grammar: Matchable = Sequence(
        "CREATE",
        Ref("DefinerSegment", optional=True),
        "EVENT",
        Ref("IfNotExistsGrammar", optional=True),
        Ref("ObjectReferenceSegment"),
        "ON",
        "SCHEDULE",
        OneOf("AT", "EVERY"),
        Ref("ExpressionSegment"),
        OneOf(Ref("DatetimeUnitSegment"), optional=True),
        AnyNumberOf(
            Sequence(
                OneOf("STARTS", "ENDS"),
                Ref("ExpressionSegment"),
            ),
            optional=True,
        ),
        Sequence(
            "ON",
            "COMPLETION",
            Ref.keyword("NOT", optional=True),
            "PRESERVE",
            optional=True,
        ),
        OneOf(
            "ENABLE",
            "DISABLE",
            Sequence("DISABLE", "ON", OneOf("REPLICA", "SLAVE")),
            optional=True,
        ),
        Ref("CommentClauseSegment", optional=True),
        "DO",
        Ref("ProceduralBodyGrammar"),
    )


class AlterEventStatementSegment(BaseSegment):
    """An `ALTER EVENT` statement.

    As specified in https://dev.mysql.com/doc/refman/9.2/en/alter-event.html
    """

    type = "alter_event_statement"

    match_grammar: Matchable = Sequence(
        "ALTER",
        Ref("DefinerSegment", optional=True),
        "EVENT",
        Ref("ObjectReferenceSegment"),
        Sequence(
            "ON",
            "SCHEDULE",
            OneOf("AT", "EVERY"),
            Ref("ExpressionSegment"),
            OneOf(Ref("DatetimeUnitSegment"), optional=True),
            AnyNumberOf(
                Sequence(
                    OneOf("STARTS", "ENDS"),
                    Ref("ExpressionSegment"),
                ),
                optional=True,
            ),
            optional=True,
        ),
        Sequence(
            "ON",
            "COMPLETION",
            Ref.keyword("NOT", optional=True),
            "PRESERVE",
            optional=True,
        ),
        Sequence("RENAME", "TO", Ref("ObjectReferenceSegment"), optional=True),
        OneOf(
            "ENABLE",
            "DISABLE",
            Sequence("DISABLE", "ON", OneOf("REPLICA", "SLAVE")),
            optional=True,
        ),
        Ref("CommentClauseSegment", optional=True),
        Sequence("DO", Ref("ProceduralBodyGrammar"), optional=True),
    )


class DropEventStatementSegment(BaseSegment):
    """A `DROP EVENT` statement.

    As specified in https://dev.mysql.com/doc/refman/9.2/en/drop-event.html
    """

    type = "drop_event_statement"

    match_grammar: Matchable = Sequence(
        "DROP",
        "EVENT",
        Ref("IfExistsGrammar", optional=True),
        Ref("ObjectReferenceSegment"),
    )


class DatatypeSegment(BaseSegment):
    """A data type segment.

    Supports timestamp with(out) time zone. Doesn't currently support intervals.
    """

    type = "data_type"
    match_grammar: Matchable = OneOf(
        Ref("TimeWithTZGrammar"),
        Sequence(
            "DOUBLE",
            "PRECISION",
        ),
        # SIGNED [INTEGER] and UNSIGNED [INTEGER] are valid MySQL CAST types.
        # https://dev.mysql.com/doc/refman/8.4/en/cast-functions.html
        Sequence(
            OneOf("SIGNED", "UNSIGNED"),
            Ref.keyword("INTEGER", optional=True),
        ),
        Sequence(
            OneOf(
                Sequence(
                    OneOf("CHARACTER", "BINARY"),
                    OneOf("VARYING", Sequence("LARGE", "OBJECT")),
                ),
                Sequence(
                    # Some dialects allow optional qualification of data types with
                    # schemas
                    Sequence(
                        Ref("SingleIdentifierGrammar"),
                        Ref("DotSegment"),
                        allow_gaps=False,
                        optional=True,
                    ),
                    Ref("DatatypeIdentifierSegment"),
                    allow_gaps=False,
                ),
            ),
            # There may be no brackets for some data types
            Ref("BracketedArguments", optional=True),
            OneOf(
                Ref("CharCharacterSetGrammar"),
                "SIGNED",
                "UNSIGNED",
                "ZEROFILL",
                Sequence("ZEROFILL", "UNSIGNED"),
                Sequence("UNSIGNED", "ZEROFILL"),
                optional=True,
            ),
        ),
        Ref("ArrayTypeSegment"),
    )


class NullSafeEqualsSegment(CompositeComparisonOperatorSegment):
    """NULL-safe equals operator.

    https://dev.mysql.com/doc/refman/9.3/en/comparison-operators.html#operator_equal-to
    """

    match_grammar: Matchable = Sequence(
        Ref("RawLessThanSegment"),
        Ref("RawEqualsSegment"),
        Ref("RawGreaterThanSegment"),
        allow_gaps=False,
    )


class ShowStatementSegment(BaseSegment):
    """A `SHOW` statement.

    As specified in https://dev.mysql.com/doc/refman/9.7/en/show.html
    """

    type = "show_statement"

    # ``LIKE 'pattern' | WHERE expr``, shared by many SHOW variants.
    _like_or_where = OneOf(
        Sequence("LIKE", Ref("QuotedLiteralSegment")),
        Ref("WhereClauseSegment"),
        optional=True,
    )

    match_grammar = Sequence(
        "SHOW",
        OneOf(
            # SHOW BINARY LOG STATUS
            Sequence("BINARY", "LOG", "STATUS"),
            # SHOW BINARY LOGS
            Sequence("BINARY", "LOGS"),
            # SHOW BINLOG EVENTS [IN 'log_name'] [FROM pos] [LIMIT ...]
            Sequence(
                "BINLOG",
                "EVENTS",
                Sequence("IN", Ref("QuotedLiteralSegment"), optional=True),
                Sequence("FROM", Ref("NumericLiteralSegment"), optional=True),
                Ref("LimitClauseSegment", optional=True),
            ),
            # SHOW {CHARACTER SET | CHARSET} [LIKE ... | WHERE ...]
            Sequence(
                OneOf(Sequence("CHARACTER", "SET"), "CHARSET"),
                _like_or_where,
            ),
            # SHOW COLLATION [LIKE ... | WHERE ...]
            Sequence("COLLATION", _like_or_where),
            # SHOW [EXTENDED] [FULL] {COLUMNS | FIELDS} ...
            Sequence(
                OneOf("EXTENDED", optional=True),
                OneOf("FULL", optional=True),
                OneOf("COLUMNS", "FIELDS"),
                OneOf("FROM", "IN"),
                Ref("TableReferenceSegment"),
                Sequence(
                    OneOf("FROM", "IN"),
                    Ref("DatabaseReferenceSegment"),
                    optional=True,
                ),
                _like_or_where,
            ),
            # SHOW CREATE ...
            Sequence(
                "CREATE",
                OneOf(
                    Sequence(
                        OneOf("DATABASE", "SCHEMA"),
                        Ref("IfNotExistsGrammar", optional=True),
                        Ref("DatabaseReferenceSegment"),
                    ),
                    Sequence("EVENT", Ref("ObjectReferenceSegment")),
                    Sequence("FUNCTION", Ref("FunctionNameSegment")),
                    Sequence("LIBRARY", Ref("ObjectReferenceSegment")),
                    Sequence("MASKING", "POLICY", Ref("ObjectReferenceSegment")),
                    Sequence("PROCEDURE", Ref("FunctionNameSegment")),
                    Sequence("TABLE", Ref("TableReferenceSegment")),
                    Sequence("TRIGGER", Ref("TriggerReferenceSegment")),
                    Sequence("USER", Ref("RoleReferenceSegment")),
                    Sequence("VIEW", Ref("TableReferenceSegment")),
                ),
            ),
            # SHOW {DATABASES | SCHEMAS} [LIKE ... | WHERE ...]
            Sequence(OneOf("DATABASES", "SCHEMAS"), _like_or_where),
            # SHOW ENGINE engine_name {STATUS | MUTEX}
            Sequence(
                "ENGINE",
                Ref("NakedIdentifierSegment"),
                OneOf("STATUS", "MUTEX"),
            ),
            # SHOW [STORAGE] ENGINES
            Sequence(OneOf("STORAGE", optional=True), "ENGINES", _like_or_where),
            # SHOW ERRORS [LIMIT ...]
            Sequence("ERRORS", Ref("LimitClauseSegment", optional=True)),
            # SHOW COUNT(*) ERRORS
            Sequence(
                Ref("NakedIdentifierSegment"),
                Bracketed(Ref("StarSegment")),
                "ERRORS",
            ),
            # SHOW EVENTS [{FROM | IN} schema_name] [LIKE ... | WHERE ...]
            Sequence(
                "EVENTS",
                Sequence(
                    OneOf("FROM", "IN"),
                    Ref("DatabaseReferenceSegment"),
                    optional=True,
                ),
                _like_or_where,
            ),
            # SHOW FUNCTION CODE func_name
            Sequence("FUNCTION", "CODE", Ref("FunctionNameSegment")),
            # SHOW FUNCTION STATUS [LIKE ... | WHERE ...]
            Sequence("FUNCTION", "STATUS", _like_or_where),
            # SHOW GRANTS [FOR user_or_role [USING role [, role] ...]]
            Sequence(
                "GRANTS",
                Sequence(
                    "FOR",
                    Ref("RoleReferenceSegment"),
                    Sequence(
                        "USING",
                        Delimited(Ref("RoleReferenceSegment")),
                        optional=True,
                    ),
                    optional=True,
                ),
            ),
            # SHOW [EXTENDED] {INDEX | INDEXES | KEYS} ...
            Sequence(
                OneOf("EXTENDED", optional=True),
                OneOf("INDEX", "INDEXES", "KEYS"),
                OneOf("FROM", "IN"),
                Ref("TableReferenceSegment"),
                Sequence(
                    OneOf("FROM", "IN"),
                    Ref("DatabaseReferenceSegment"),
                    optional=True,
                ),
                Ref("WhereClauseSegment", optional=True),
            ),
            # SHOW LIBRARY STATUS [LIKE ... | WHERE ...]
            Sequence("LIBRARY", "STATUS", _like_or_where),
            # SHOW OPEN TABLES [{FROM | IN} db_name] [LIKE ... | WHERE ...]
            Sequence(
                "OPEN",
                "TABLES",
                Sequence(
                    OneOf("FROM", "IN"),
                    Ref("DatabaseReferenceSegment"),
                    optional=True,
                ),
                _like_or_where,
            ),
            # SHOW PARSE_TREE select_statement
            Sequence("PARSE_TREE", Ref("SelectableGrammar")),
            # SHOW PLUGINS
            "PLUGINS",
            # SHOW PRIVILEGES
            "PRIVILEGES",
            # SHOW PROCEDURE CODE proc_name
            Sequence("PROCEDURE", "CODE", Ref("FunctionNameSegment")),
            # SHOW PROCEDURE STATUS [LIKE ... | WHERE ...]
            Sequence("PROCEDURE", "STATUS", _like_or_where),
            # SHOW [FULL] PROCESSLIST
            Sequence(OneOf("FULL", optional=True), "PROCESSLIST"),
            # SHOW PROFILE [type [, type] ...] [FOR QUERY n] [LIMIT ...]
            Sequence(
                "PROFILE",
                Delimited(
                    OneOf(
                        "ALL",
                        Sequence("BLOCK", "IO"),
                        Sequence("CONTEXT", "SWITCHES"),
                        "CPU",
                        "IPC",
                        "MEMORY",
                        Sequence("PAGE", "FAULTS"),
                        "SOURCE",
                        "SWAPS",
                    ),
                    optional=True,
                ),
                Sequence("FOR", "QUERY", Ref("NumericLiteralSegment"), optional=True),
                Ref("LimitClauseSegment", optional=True),
            ),
            # SHOW PROFILES
            "PROFILES",
            # SHOW RELAYLOG EVENTS [IN 'log_name'] [FROM pos] [LIMIT ...]
            Sequence(
                "RELAYLOG",
                "EVENTS",
                Sequence("IN", Ref("QuotedLiteralSegment"), optional=True),
                Sequence("FROM", Ref("NumericLiteralSegment"), optional=True),
                Ref("LimitClauseSegment", optional=True),
            ),
            # SHOW REPLICA STATUS [FOR CHANNEL channel]
            Sequence(
                "REPLICA",
                "STATUS",
                Sequence(
                    "FOR",
                    "CHANNEL",
                    OneOf(
                        Ref("QuotedLiteralSegment"),
                        Ref("ObjectReferenceSegment"),
                    ),
                    optional=True,
                ),
            ),
            # SHOW REPLICAS
            "REPLICAS",
            # SHOW [GLOBAL | SESSION] STATUS [LIKE ... | WHERE ...]
            Sequence(
                OneOf("GLOBAL", "SESSION", optional=True),
                "STATUS",
                _like_or_where,
            ),
            # SHOW TABLE STATUS [{FROM | IN} db_name] [LIKE ... | WHERE ...]
            Sequence(
                "TABLE",
                "STATUS",
                Sequence(
                    OneOf("FROM", "IN"),
                    Ref("DatabaseReferenceSegment"),
                    optional=True,
                ),
                _like_or_where,
            ),
            # SHOW [EXTENDED] [FULL] TABLES [{FROM | IN} db_name] [LIKE ... | WHERE ...]
            Sequence(
                OneOf("EXTENDED", optional=True),
                OneOf("FULL", optional=True),
                "TABLES",
                Sequence(
                    OneOf("FROM", "IN"),
                    Ref("DatabaseReferenceSegment"),
                    optional=True,
                ),
                _like_or_where,
            ),
            # SHOW TRIGGERS [{FROM | IN} db_name] [LIKE ... | WHERE ...]
            Sequence(
                "TRIGGERS",
                Sequence(
                    OneOf("FROM", "IN"),
                    Ref("DatabaseReferenceSegment"),
                    optional=True,
                ),
                _like_or_where,
            ),
            # SHOW [GLOBAL | SESSION] VARIABLES [LIKE ... | WHERE ...]
            Sequence(
                OneOf("GLOBAL", "SESSION", optional=True),
                "VARIABLES",
                _like_or_where,
            ),
            # SHOW WARNINGS [LIMIT ...]
            Sequence("WARNINGS", Ref("LimitClauseSegment", optional=True)),
            # SHOW COUNT(*) WARNINGS
            Sequence(
                Ref("NakedIdentifierSegment"),
                Bracketed(Ref("StarSegment")),
                "WARNINGS",
            ),
        ),
    )


class ImportTableStatementSegment(BaseSegment):
    """An IMPORT TABLE statement.

    https://dev.mysql.com/doc/refman/8.4/en/import-table.html
    """

    type = "import_table_statement"
    match_grammar = Sequence(
        "IMPORT",
        "TABLE",
        "FROM",
        Delimited(Ref("QuotedLiteralSegment")),
    )


class CacheIndexPartitionClauseSegment(SelectPartitionClauseSegment):
    """A CACHE INDEX partition clause, which also accepts ALL."""

    match_grammar = Sequence(
        "PARTITION",
        Bracketed(OneOf("ALL", Delimited(Ref("ObjectReferenceSegment")))),
    )


class CacheIndexStatementSegment(BaseSegment):
    """A CACHE INDEX statement.

    https://dev.mysql.com/doc/refman/8.4/en/cache-index.html
    """

    type = "cache_index_statement"
    _table_indexes = Sequence(
        Ref("TableReferenceSegment"),
        Sequence(
            OneOf("INDEX", "KEY"),
            Bracketed(Delimited(Ref("IndexReferenceSegment"))),
            optional=True,
        ),
    )
    match_grammar = Sequence(
        "CACHE",
        "INDEX",
        OneOf(
            Sequence(
                Ref("TableReferenceSegment"),
                Ref("CacheIndexPartitionClauseSegment"),
            ),
            Delimited(_table_indexes),
        ),
        "IN",
        OneOf("DEFAULT", Ref("SingleIdentifierGrammar")),
    )


class LoadIndexIntoCacheStatementSegment(BaseSegment):
    """A LOAD INDEX INTO CACHE statement.

    https://dev.mysql.com/doc/refman/8.4/en/load-index.html
    """

    type = "load_index_into_cache_statement"
    match_grammar = Sequence(
        "LOAD",
        "INDEX",
        "INTO",
        "CACHE",
        Delimited(
            Sequence(
                Ref("TableReferenceSegment"),
                Ref("CacheIndexPartitionClauseSegment", optional=True),
                Sequence(
                    OneOf("INDEX", "KEY"),
                    Bracketed(Delimited(Ref("IndexReferenceSegment"))),
                    optional=True,
                ),
                Sequence("IGNORE", "LEAVES", optional=True),
            ),
        ),
    )


class HandlerStatementSegment(BaseSegment):
    """A HANDLER statement.

    https://dev.mysql.com/doc/refman/8.4/en/handler.html
    """

    type = "handler_statement"
    match_grammar = Sequence(
        "HANDLER",
        Ref("TableReferenceSegment"),
        OneOf(
            Sequence("OPEN", Ref("AliasExpressionSegment", optional=True)),
            Sequence(
                "READ",
                OneOf(
                    "FIRST",
                    "NEXT",
                    Sequence(
                        Ref("IndexReferenceSegment"),
                        OneOf(
                            "FIRST",
                            "NEXT",
                            "PREV",
                            "LAST",
                            Sequence(
                                OneOf(
                                    Ref("EqualsSegment"),
                                    Ref("LessThanOrEqualToSegment"),
                                    Ref("GreaterThanOrEqualToSegment"),
                                    Ref("LessThanSegment"),
                                    Ref("GreaterThanSegment"),
                                ),
                                Bracketed(Delimited(Ref("ExpressionSegment"))),
                            ),
                        ),
                    ),
                ),
                Ref("WhereClauseSegment", optional=True),
                Ref("LimitClauseSegment", optional=True),
            ),
            "CLOSE",
        ),
    )


class BinlogStatementSegment(BaseSegment):
    """A BINLOG statement.

    https://dev.mysql.com/doc/refman/8.4/en/binlog.html
    """

    type = "binlog_statement"
    match_grammar = Sequence("BINLOG", Ref("QuotedLiteralSegment"))
