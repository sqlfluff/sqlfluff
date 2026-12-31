"""The PostgreSQL dialect."""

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
    Dedent,
    Delimited,
    IdentifierSegment,
    ImplicitIndent,
    Indent,
    KeywordSegment,
    LiteralKeywordSegment,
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
    WhitespaceSegment,
    WordSegment,
)
from sqlfluff.core.parser.grammar.lookbehind import is_distinct_from_lookbehind
from sqlfluff.dialects import dialect_ansi as ansi
from sqlfluff.dialects.dialect_postgres_keywords import (
    get_keywords,
    postgres_keywords,
    postgres_postgis_datatype_keywords,
)

ansi_dialect = load_raw_dialect("ansi")

postgres_dialect = ansi_dialect.copy_as(
    "postgres",
    formatted_name="PostgreSQL",
    docstring="""**Default Casing**: ``lowercase``

**Quotes**: String Literals: ``''``, Identifiers: ``""``.

This is based around the `PostgreSQL spec`_. Many other SQL
dialects are often based on the PostreSQL syntax. If you're running an unsupported
dialect, then this is often the dialect to use (until someone makes a specific
dialect).

.. _`PostgreSQL spec`: https://www.postgresql.org/docs/current/reference.html""",
)

postgres_dialect.insert_lexer_matchers(
    # JSON Operators: https://www.postgresql.org/docs/9.5/functions-json.html
    [
        StringLexer("right_arrow", "=>", CodeSegment),
    ],
    before="equals",
)

postgres_dialect.insert_lexer_matchers(
    # JSON Operators: https://www.postgresql.org/docs/9.5/functions-json.html
    [
        # Explanation for the regex
        # - (?s) Switch - .* includes newline characters
        # - U& - must start with U&
        # - '([^']|'')*'
        #   '                                       Begin single quote
        #    ([^']|'')*                             Any number of non-single quote
        #                                           characters or two single quotes
        #              '                            End single quote
        # - (\s*UESCAPE\s*'[^0-9A-Fa-f'+\-\s)]')?
        #    \s*UESCAPE\s*                          Whitespace, followed by UESCAPE,
        #                                           followed by whitespace
        #                 '[^0-9A-Fa-f'+\-\s)]'     Any character that isn't A-F, a-f,
        #                                           0-9, +-, or whitespace, in quotes
        #                                       ?   This last block is optional
        RegexLexer(
            "unicode_single_quote",
            r"(?si)U&'([^']|'')*'(\s*UESCAPE\s*'[^0-9A-Fa-f'+\-\s)]')?",
            CodeSegment,
        ),
        # This is similar to the Unicode regex, the key differences being:
        # - E - must start with E
        # - The final quote character must be preceded by:
        # (?<!\\)(?:\\\\)*(?<!')(?:'')     An even/zero number of \ followed by an
        # even/zero number of '
        # OR
        # (?<!\\)(?:\\\\)*\\(?<!')(?:'')*' An odd number of \ followed by an odd number
        # of '
        # There is no UESCAPE block
        RegexLexer(
            "escaped_single_quote",
            r"(?si)E(('')+?(?!')|'.*?((?<!\\)(?:\\\\)*(?<!')(?:'')*|(?<!\\)(?:\\\\)*\\"
            r"(?<!')(?:'')*')'(?!'))",
            CodeSegment,
        ),
        # Double quote Unicode string cannot be empty, and have no single quote escapes
        RegexLexer(
            "unicode_double_quote",
            r'(?si)U&".+?"(\s*UESCAPE\s*\'[^0-9A-Fa-f\'+\-\s)]\')?',
            CodeSegment,
        ),
        RegexLexer(
            "json_operator",
            r"->>?|#>>?|@[>@?]|<@|\?[|&]?|#-",
            SymbolSegment,
        ),
        # <%  word_similarity
        # %>  word_similarity (reverse)
        # <<%  strict_word_similarity
        # %>>  strict_word_similarity (reverse)
        # <<->  word_similarity distance
        # <->>  word_similarity distance (reverse)
        # <<<->  strict_word_similarity distance
        # <->>>  strict_word_similarity distance (reverse)
        RegexLexer(
            "pg_trgm_operator",
            r"<<<->|<->>>|<->>|<<->(?!>)|<<%|%>>|<%|%>",
            SymbolSegment,
        ),
        # L2 nearest neighbor (<->),
        # inner product (<#>),
        # cosine distance (<=>),
        # and L1 distance (<+>)
        RegexLexer(
            "pgvector_operator",
            r"<->|<#>|<=>|<\+>",
            SymbolSegment,
        ),
        # r"|".join(
        #     re.escape(operator)
        #     for operator in [
        #         "&&&",
        #         "&<|",
        #         "<<|",
        #         "@",
        #         "|&>",
        #         "|>>",
        #         "~=",
        #         "<->",
        #         "|=|",
        #         "<#>",
        #         "<<->>",
        #         "<<#>>",
        #     ]
        # )
        RegexLexer(
            "postgis_operator",
            r"\&\&\&|\&<\||<<\||@|\|\&>|\|>>|\~=|<\->|\|=\||<\#>|<<\->>|<<\#>>",
            SymbolSegment,
        ),
        StringLexer("at", "@", CodeSegment),
        # https://www.postgresql.org/docs/current/sql-syntax-lexical.html
        RegexLexer(
            "bit_string_literal",
            # binary (e.g. b'1001') or hex (e.g. X'1FF')
            r"[bBxX]'[0-9a-fA-F]*'",
            CodeSegment,
        ),
        # Hexadecimal, octal and binary integers (Postgres 16), e.g. 0x1F, 0o17,
        # 0b101. An underscore may come before any digit, including the first one
        # after the prefix (e.g. 0x_FF, 0o_1_755), as in scan.l.
        # The negative lookahead stops a match that runs into a word, e.g. 0x1Fz.
        # https://www.postgresql.org/docs/16/sql-syntax-lexical.html#SQL-SYNTAX-CONSTANTS-NUMERIC
        RegexLexer(
            "non_decimal_integer_literal",
            r"0(?:[xX](?:_?[0-9a-fA-F])+|[oO](?:_?[0-7])+|[bB](?:_?[01])+)(?![\w$])",
            LiteralSegment,
            segment_kwargs={"type": "numeric_literal"},
        ),
        StringLexer("full_text_search_operator", "!!", SymbolSegment),
        # The square and cube root operators. Not the start of a comment, as in
        # `a ||/* comment */ b`.
        RegexLexer("root_operator", r"\|\|?/(?!\*)", SymbolSegment),
        # `#` and `##` are operators in PostgreSQL, not comments as in ANSI. After
        # the JSON operators, so that `#>`, `#>>` and `#-` lex as one.
        RegexLexer("hash", r"##?", CodeSegment),
        # `^@` is the starts-with operator. Before the ANSI `^`, which would
        # otherwise split it into `^` and `@`.
        StringLexer("starts_with_operator", "^@", SymbolSegment),
    ],
    before="like_operator",
)

postgres_dialect.insert_lexer_matchers(
    [
        # Explanation for the regex
        # \\([^(\\\r\n)])+((\\\\)|(?=\n)|(?=\r\n))?
        # \\                                        Starts with backslash
        #   ([^\\\r\n])+                            Anything that is not a newline or a
        #                                           backslash
        #                 (
        #                  (\\\\)                   Double backslash
        #                        |                  OR
        #                         (?=\n)            The next character is a newline
        #                               |           OR
        #                                (?=\r\n)   The next 2 characters are a carriage
        #                                           return and a newline
        #                                        )
        #                                         ? The previous clause is optional
        RegexLexer(
            # For now we'll just treat meta syntax like comments and so just ignore
            # them. In future we may want to enhance this to actually parse them to
            # ensure they are valid meta commands.
            "meta_command",
            r"\\(?!gset|gexec|crosstabview\b|copy\b|set\b)"
            r"([^\\\r\n])+((\\\\)|(?=\n)|(?=\r\n))?",
            CommentSegment,
        ),
        RegexLexer(
            # pg_stat_statements which is an official postgres extension used for
            # storing the query logs replaces the actual literals used in the
            # query with $n where n is integer value. This grammar is for parsing
            # those literals.
            # ref: https://www.postgresql.org/docs/current/pgstatstatements.html
            "dollar_numeric_literal",
            r"\$\d+",
            LiteralSegment,
        ),
        RegexLexer(
            # Matches a `COPY ... FROM STDIN;` command followed by an inline data
            # block terminated by a line containing only `\.` (the format emitted
            # by pg_dump / psql). The raw data rows are not SQL, so the whole
            # construct is lexed as a single token to keep it out of the parser.
            # The pattern is self-anchored on the `COPY ... FROM STDIN;` prefix,
            # so it stays context-free; a `COPY ... FROM STDIN` without a trailing
            # `\.` data block does not match and parses as a normal statement.
            # The header may span multiple lines (e.g. a column list or `WITH`
            # options on their own lines). The scan toward the terminating `;`
            # must also skip over quoted string literals so option values like
            # `DELIMITER ';'` do not prematurely end the match. This still keeps
            # the match bounded to one statement, so it cannot absorb a preceding
            # statement to reach a later `FROM STDIN`.
            # Approach originally proposed in #7759 by @RedZapdos123.
            "postgres_copy_stdin_data_block",
            r"(?i)COPY\b(?:[^;']|'(?:[^']|'')*')*?\bFROM\b\s+STDIN\b(?:[^;']|'(?:[^']|'')*')*?;[ \t]*\r?\n"
            r"(?:[^\r\n]*\r?\n)*?\\\.[ \t]*(?=\r?\n|$)",
            CodeSegment,
        ),
        RegexLexer(
            # Matches the psql \copy meta-command, including the form with a
            # parenthesized query that can span multiple lines.
            # https://www.postgresql.org/docs/current/app-psql.html#APP-PSQL-META-COMMAND-COPY
            "psql_copy_command",
            r"\\copy\b(\s*\((?:[^()]*|\((?:[^()]*|\([^()]*\))*\))*\)[^\r\n]*|[^\r\n]+)",
            CodeSegment,
        ),
        RegexLexer(
            # Matches the psql \set meta-command.
            # https://www.postgresql.org/docs/current/app-psql.html#APP-PSQL-META-COMMAND-SET
            "psql_set_command",
            r"\\set\b[^\r\n]*",
            CodeSegment,
        ),
        RegexLexer(
            # For now we'll just treat meta syntax like comments and so just ignore
            # them. In future we may want to enhance this to actually parse them to
            # ensure they are valid meta commands.
            "meta_command_query_buffer",
            r"\\([^\\\r\n])+((\\g(set|exec))|(?=\n)|(?=\r\n))?",
            SymbolSegment,
        ),
    ],
    before="word",  # Final thing to search for - as psql specific
)

postgres_dialect.insert_lexer_matchers(
    [
        StringLexer("walrus_operator", ":=", CodeSegment),
    ],
    before="equals",
)

postgres_dialect.patch_lexer_matchers(
    [
        # Patching comments to remove hash comments
        RegexLexer(
            "inline_comment",
            r"(--)[^\n]*",
            CommentSegment,
            segment_kwargs={"trim_start": ("--",)},
        ),
        # In Postgres, the only escape character is ' for single quote strings
        RegexLexer(
            "single_quote",
            r"'([^']|'')*'",
            CodeSegment,
            segment_kwargs={
                "quoted_value": (r"'((?:[^']|'')*)'", 1),
                "escape_replacements": [(r"''", "'")],
            },
        ),
        # In Postgres, the escape character is "" for double quote strings
        RegexLexer(
            "double_quote",
            r'"([^"]|"")*"',
            CodeSegment,
            segment_kwargs={
                "quoted_value": (r'"((?:[^"]|"")*)"', 1),
                "escape_replacements": [(r'""', '"')],
            },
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
        RegexLexer("word", r"[\p{L}_][\p{L}\p{N}_$]*", WordSegment),
        # Numeric literal matches integers, decimals, and exponential formats,
        # Patch to support single underscores.
        # Pattern breakdown:
        # (?>                      Atomic grouping
        #                          (https://www.regular-expressions.info/atomic.html).
        #  \d+(_\d+)*\.\d+(_\d+)*  e.g. 123.456 or 123_000.456_000
        #  |\d+(_\d+)*\.(?![\.\w]) e.g. 123. or 1_23.
        #                          (N.B. negative lookahead assertion to ensure we
        #                          don't match range operators `..` in Exasol, and
        #                          that in bigquery we don't match the "."
        #                          in "asd-12.foo").
        #     |\.\d+(_\d+)*        e.g. .456 or .456_000
        #     |\d+(_\d+)*          e.g. 123 or 123_000
        # )
        # (\.?[eE][+-]?\d+)?          Optional exponential.
        # (
        #     (?<=\.)              If matched character ends with . (e.g. 123.) then
        #                          don't worry about word boundary check.
        #     |(?=\b)              Check that we are at word boundary to avoid matching
        #                          valid naked identifiers (e.g. 123column).
        # )
        RegexLexer(
            "numeric_literal",
            r"(?>\d+(_\d+)*\.\d+(_\d+)*"  # Decimal numbers with underscores
            r"|\d+(_\d+)*\.(?![\.\w])"  # Integer with trailing dot
            r"|\.\d+(_\d+)*"  # Decimal starting with dot
            r"|\d+(_\d+)*)"  # Integer with underscores
            r"(\.?[eE][+-]?\d+)?"  # Optional exponential
            r"((?<=\.)|(?=\b))",  # Word boundary check
            LiteralSegment,
        ),
    ]
)

postgres_dialect.sets("reserved_keywords").clear()
postgres_dialect.sets("reserved_keywords").update(
    get_keywords(postgres_keywords, "reserved")
)
postgres_dialect.sets("unreserved_keywords").update(
    get_keywords(postgres_keywords, "non-reserved")
)
postgres_dialect.sets("reserved_keywords").difference_update(
    get_keywords(postgres_keywords, "not-keyword")
)

postgres_dialect.sets("unreserved_keywords").difference_update(
    get_keywords(postgres_keywords, "not-keyword")
)

# Track the `col_name_keyword` class (PostgreSQL's
# `non-reserved-(cannot-be-function-or-type)` keywords, e.g. BETWEEN) in a
# dedicated dialect set. These may not be used as a bare data type name.
# Storing them in a set (rather than closing over `postgres_keywords`
# directly) lets child dialects such as Greenplum extend the exclusion with
# their own `cannot-be-function-or-type` keywords. See issue #6430.
postgres_dialect.sets("cannot_be_type_keywords").update(
    get_keywords(postgres_keywords, "non-reserved-(cannot-be-function-or-type)")
)

# XML argument keywords can also be type names. Keep the data type fallback
# available without letting these keywords set the identifier case in CP02.
postgres_dialect.sets("xml_argument_keywords").update(
    ["CONTENT", "DOCUMENT", "PASSING", "REF", "VERSION"]
)

# Native types handled by the generic datatype branch still follow CP05.
# https://www.postgresql.org/docs/current/datatype.html
postgres_dialect.sets("builtin_types").update(
    [
        "ACLITEM",
        "ANYARRAY",
        "ANYCOMPATIBLE",
        "ANYCOMPATIBLEARRAY",
        "ANYCOMPATIBLEMULTIRANGE",
        "ANYCOMPATIBLENONARRAY",
        "ANYCOMPATIBLERANGE",
        "ANYELEMENT",
        "ANYENUM",
        "ANYMULTIRANGE",
        "ANYNONARRAY",
        "ANYRANGE",
        "CID",
        "CSTRING",
        "DATEMULTIRANGE",
        "EVENT_TRIGGER",
        "FDW_HANDLER",
        "GTSVECTOR",
        "INDEX_AM_HANDLER",
        "INT2VECTOR",
        "INT4MULTIRANGE",
        "INT8MULTIRANGE",
        "INTERNAL",
        "JSONPATH",
        "LANGUAGE_HANDLER",
        "NAME",
        "NUMMULTIRANGE",
        "OID",
        "OID8",
        "OIDVECTOR",
        "PG_BRIN_BLOOM_SUMMARY",
        "PG_BRIN_MINMAX_MULTI_SUMMARY",
        "PG_DDL_COMMAND",
        "PG_DEPENDENCIES",
        "PG_MCV_LIST",
        "PG_NDISTINCT",
        "PG_NODE_TREE",
        "PG_SNAPSHOT",
        "RECORD",
        "REFCURSOR",
        "REGCLASS",
        "REGCOLLATION",
        "REGCONFIG",
        "REGDATABASE",
        "REGDICTIONARY",
        "REGNAMESPACE",
        "REGOPER",
        "REGOPERATOR",
        "REGPROC",
        "REGPROCEDURE",
        "REGROLE",
        "REGTYPE",
        "TABLE_AM_HANDLER",
        "TID",
        "TRIGGER",
        "TSM_HANDLER",
        "TSMULTIRANGE",
        "TSTZMULTIRANGE",
        "TXID_SNAPSHOT",
        "UNKNOWN",
        "VARBIT",
        "VOID",
        "XID",
        "XID8",
    ]
)

# Keep common extension types and their array aliases under CP05.
postgres_dialect.sets("builtin_types").update(
    [
        "CITEXT",
        "GEOGRAPHY",
        "GEOMETRY",
        "HSTORE",
        "LTREE",
        "RASTER",
        "VECTOR",
        "_CITEXT",
        "_GEOGRAPHY",
        "_GEOMETRY",
        "_HSTORE",
        "_LTREE",
        "_RASTER",
        "_VECTOR",
    ]
)

# Built-in array names from pg_catalog.pg_type also follow CP05. Match the
# catalog names explicitly so custom types such as _mood still follow CP02.
postgres_dialect.sets("builtin_types").update(
    [
        "_ACLITEM",
        "_BIT",
        "_BOOL",
        "_BOX",
        "_BPCHAR",
        "_BYTEA",
        "_CHAR",
        "_CID",
        "_CIDR",
        "_CIRCLE",
        "_CSTRING",
        "_DATE",
        "_DATEMULTIRANGE",
        "_DATERANGE",
        "_FLOAT4",
        "_FLOAT8",
        "_GTSVECTOR",
        "_INET",
        "_INT2",
        "_INT2VECTOR",
        "_INT4",
        "_INT4MULTIRANGE",
        "_INT4RANGE",
        "_INT8",
        "_INT8MULTIRANGE",
        "_INT8RANGE",
        "_INTERVAL",
        "_JSON",
        "_JSONB",
        "_JSONPATH",
        "_LINE",
        "_LSEG",
        "_MACADDR",
        "_MACADDR8",
        "_MONEY",
        "_NAME",
        "_NUMERIC",
        "_NUMMULTIRANGE",
        "_NUMRANGE",
        "_OID",
        "_OID8",
        "_OIDVECTOR",
        "_PATH",
        "_PG_LSN",
        "_PG_SNAPSHOT",
        "_POINT",
        "_POLYGON",
        "_RECORD",
        "_REFCURSOR",
        "_REGCLASS",
        "_REGCOLLATION",
        "_REGCONFIG",
        "_REGDATABASE",
        "_REGDICTIONARY",
        "_REGNAMESPACE",
        "_REGOPER",
        "_REGOPERATOR",
        "_REGPROC",
        "_REGPROCEDURE",
        "_REGROLE",
        "_REGTYPE",
        "_TEXT",
        "_TID",
        "_TIME",
        "_TIMESTAMP",
        "_TIMESTAMPTZ",
        "_TIMETZ",
        "_TSMULTIRANGE",
        "_TSQUERY",
        "_TSRANGE",
        "_TSTZMULTIRANGE",
        "_TSTZRANGE",
        "_TSVECTOR",
        "_TXID_SNAPSHOT",
        "_UUID",
        "_VARBIT",
        "_VARCHAR",
        "_XID",
        "_XID8",
        "_XML",
    ]
)

# `SOURCE` and `TARGET` are not PostgreSQL keywords in general, but the
# `MERGE ... WHEN NOT MATCHED BY {SOURCE,TARGET}` clauses (added in PostgreSQL
# 17) need them. Register them as unreserved so they remain usable as ordinary
# identifiers (e.g. a table aliased `AS source`) while the merge grammar can
# still match them.
postgres_dialect.sets("unreserved_keywords").update(["SOURCE", "TARGET"])

# `MAINTAIN` (PostgreSQL 17) is a privilege name rather than a keyword, and
# `PARAMETER` (PostgreSQL 15) is only needed for `GRANT ... ON PARAMETER`.
# Register them as unreserved so the GRANT/REVOKE grammar can match them while
# they stay usable as ordinary identifiers.
postgres_dialect.sets("unreserved_keywords").update(["MAINTAIN", "PARAMETER"])

# Add datetime units
postgres_dialect.sets("datetime_units").update(
    [
        "CENTURY",
        "DECADE",
        "DOW",
        "DOY",
        "EPOCH",
        "ISODOW",
        "ISOYEAR",
        "MICROSECONDS",
        "MILLENNIUM",
        "MILLISECONDS",
        "TIMEZONE",
        "TIMEZONE_HOUR",
        "TIMEZONE_MINUTE",
    ]
)

# Set the bare functions
postgres_dialect.sets("bare_functions").update(
    [
        "CURRENT_TIMESTAMP",
        "CURRENT_TIME",
        "CURRENT_DATE",
        "LOCALTIME",
        "LOCALTIMESTAMP",
        "CURRENT_CATALOG",
        "CURRENT_ROLE",
        "CURRENT_SCHEMA",
        "CURRENT_USER",
        "SESSION_USER",
        "SYSTEM_USER",
        "USER",
    ]
)

# Postgres doesn't have a dateadd function
# Also according to https://www.postgresql.org/docs/14/functions-datetime.html
# It quotes dateparts. So don't need this.
postgres_dialect.sets("date_part_function_name").clear()

# In Postgres, UNNEST() returns a "value table", similar to BigQuery
postgres_dialect.sets("value_table_functions").update(["UNNEST", "GENERATE_SERIES"])

postgres_dialect.add(
    # PostgreSQL 18 temporal foreign keys mark the range column with PERIOD.
    # https://www.postgresql.org/docs/18/sql-createtable.html
    BracketedForeignKeyColumnReferenceListGrammar=Bracketed(
        Delimited(
            OneOf(
                Sequence("PERIOD", Ref("ColumnReferenceSegment")),
                Ref("ColumnReferenceSegment"),
            )
        )
    ),
    JsonOperatorSegment=TypedParser(
        "json_operator", SymbolSegment, type="binary_operator"
    ),
    PostgisOperatorSegment=TypedParser(
        "postgis_operator", SymbolSegment, type="binary_operator"
    ),
    PgvectorOperatorSegment=TypedParser(
        "pgvector_operator", SymbolSegment, type="binary_operator"
    ),
    PgTrgmOperatorSegment=TypedParser(
        "pg_trgm_operator", SymbolSegment, type="binary_operator"
    ),
    # `#` is the bitwise XOR of integers and bit strings, and the point where two
    # geometric objects intersect. `##` is the closest point of one to the other.
    HashOperatorSegment=TypedParser("hash", SymbolSegment, type="binary_operator"),
    # `text ^@ text` is true if the first string starts with the second.
    # https://www.postgresql.org/docs/current/functions-string.html
    StartsWithOperatorSegment=TypedParser(
        "starts_with_operator", SymbolSegment, type="comparison_operator"
    ),
    SimpleGeometryGrammar=AnyNumberOf(Ref("NumericLiteralSegment")),
    # The arguments of FETCH and MOVE: [ direction ] [ FROM | IN ] cursor_name
    # Two alternatives, so that a cursor named like a direction keyword
    # (`FETCH next;`) is read as the cursor name.
    # https://www.postgresql.org/docs/current/sql-fetch.html
    CursorFetchArgumentsGrammar=OneOf(
        Sequence(
            Ref("CursorDirectionSegment"),
            OneOf("FROM", "IN", optional=True),
            Ref("ObjectReferenceSegment"),
        ),
        Sequence(
            OneOf("FROM", "IN", optional=True),
            Ref("ObjectReferenceSegment"),
        ),
    ),
    # The transaction modes of BEGIN, START TRANSACTION, SET TRANSACTION and
    # SET SESSION CHARACTERISTICS. The SQL standard puts commas between them, but
    # PostgreSQL also accepts them without (see the notes in the SET TRANSACTION
    # docs).
    # https://www.postgresql.org/docs/current/sql-set-transaction.html
    TransactionModeListGrammar=Sequence(
        Ref("TransactionModeGrammar"),
        AnyNumberOf(
            Sequence(Ref("CommaSegment", optional=True), Ref("TransactionModeGrammar")),
        ),
    ),
    TransactionModeGrammar=OneOf(
        Sequence(
            "ISOLATION",
            "LEVEL",
            OneOf(
                "SERIALIZABLE",
                Sequence("REPEATABLE", "READ"),
                Sequence("READ", OneOf("COMMITTED", "UNCOMMITTED")),
            ),
        ),
        Sequence("READ", OneOf("WRITE", "ONLY")),
        Sequence(Ref.keyword("NOT", optional=True), "DEFERRABLE"),
    ),
    # The query of `DECLARE ... CURSOR FOR`: a SELECT or VALUES command, in any
    # number of brackets, e.g. `((SELECT 1))`.
    # https://www.postgresql.org/docs/current/sql-declare.html
    CursorQueryGrammar=OneOf(
        Ref("WithCompoundStatementSegment"),
        Ref("SelectStatementSegment"),
        Ref("SetExpressionSegment"),
        Ref("ValuesClauseSegment"),
        Bracketed(Ref("CursorQueryGrammar")),
    ),
    # SQL/JSON ON EMPTY / ON ERROR behaviour. PostgreSQL's grammar accepts any
    # behaviour in every position and only rejects unsupported ones at analysis.
    # https://www.postgresql.org/docs/17/functions-json.html#FUNCTIONS-SQLJSON-TABLE
    JsonBehaviourGrammar=OneOf(
        "ERROR",
        "NULL",
        "TRUE",
        "FALSE",
        "UNKNOWN",
        Sequence("EMPTY", OneOf("ARRAY", "OBJECT", optional=True)),
        Sequence("DEFAULT", Ref("ExpressionSegment")),
    ),
    # Shared clauses of the SQL/JSON query functions and JSON_TABLE.
    # https://www.postgresql.org/docs/17/functions-json.html#FUNCTIONS-SQLJSON-QUERYING
    JsonFormatClauseGrammar=Sequence(
        "FORMAT",
        "JSON",
        Sequence("ENCODING", Ref("SingleIdentifierGrammar"), optional=True),
    ),
    JsonValueExpressionGrammar=Sequence(
        Ref("ExpressionSegment"),
        Ref("JsonFormatClauseGrammar", optional=True),
    ),
    JsonPassingClauseGrammar=Sequence(
        "PASSING",
        Delimited(
            Sequence(
                Ref("JsonValueExpressionGrammar"),
                "AS",
                Ref("SingleIdentifierGrammar"),
            ),
        ),
    ),
    JsonReturningClauseGrammar=Sequence(
        "RETURNING",
        Ref("DatatypeSegment"),
        Ref("JsonFormatClauseGrammar", optional=True),
    ),
    JsonWrapperClauseGrammar=Sequence(
        OneOf(
            "WITHOUT",
            Sequence("WITH", OneOf("CONDITIONAL", "UNCONDITIONAL", optional=True)),
        ),
        Ref.keyword("ARRAY", optional=True),
        "WRAPPER",
    ),
    JsonQuotesClauseGrammar=Sequence(
        OneOf("KEEP", "OMIT"),
        "QUOTES",
        Sequence("ON", "SCALAR", "STRING", optional=True),
    ),
    # N.B. this MultilineConcatenateDelimiterGrammar is only created
    # to parse multiline-concatenated string literals
    # and shouldn't be used in other contexts.
    # In general let the parser handle newlines and whitespace.
    MultilineConcatenateNewline=TypedParser(
        "newline",
        NewlineSegment,
        type="newline",
    ),
    MultilineConcatenateDelimiterGrammar=AnyNumberOf(
        Ref("MultilineConcatenateNewline"), min_times=1, allow_gaps=False
    ),
    # Add a Full equivalent which also allow keywords
    NakedIdentifierFullSegment=TypedParser(
        "word",
        IdentifierSegment,
        type="naked_identifier_all",
    ),
    PropertiesNakedIdentifierSegment=TypedParser(  # allows reserved keywords
        "word",
        CodeSegment,
        type="properties_naked_identifier",
    ),
    QualifiedParameterNameGrammar=Sequence(
        Ref("ParameterNameSegment"),
        Sequence(
            Ref("DotSegment"),
            Ref("ParameterNameSegment"),
            optional=True,
            allow_gaps=False,
        ),
        allow_gaps=False,
    ),
    SingleIdentifierFullGrammar=OneOf(
        Ref("NakedIdentifierSegment"),
        Ref("QuotedIdentifierSegment"),
        Ref("NakedIdentifierFullSegment"),
    ),
    DefinitionArgumentValueGrammar=OneOf(
        # This comes from def_arg:
        # https://github.com/postgres/postgres/blob/4380c2509d51febad34e1fac0cfaeb98aaa716c5/src/backend/parser/gram.y#L6331
        # TODO: this list is incomplete
        Ref("LiteralGrammar"),
        # This is a gross simplification of the grammar, which seems overly
        # permissive for the actual use cases here.  Grammar says this matches
        # reserved keywords.  Plus also unreserved keywords and IDENT:  func_type -->
        #     Typename --> SimpleTypename --> GenericType --> type_function_name -->
        #     { unreserved_keyword | type_func_name_keyword | IDENT }
        # We'll just match any normal code/keyword string here to keep it simple.
        Ref("PropertiesNakedIdentifierSegment"),
        # A qualified name, like `pg_catalog.snowball`, as pg_dump writes it.
        Ref("ObjectReferenceSegment"),
    ),
    CascadeRestrictGrammar=OneOf("CASCADE", "RESTRICT"),
    ExtendedTableReferenceGrammar=OneOf(
        Ref("TableReferenceSegment"),
        Sequence("ONLY", OptionallyBracketed(Ref("TableReferenceSegment"))),
        Sequence(Ref("TableReferenceSegment"), Ref("StarSegment")),
    ),
    RightArrowSegment=StringParser("=>", SymbolSegment, type="right_arrow"),
    OnKeywordAsIdentifierSegment=StringParser(
        "ON", IdentifierSegment, type="naked_identifier"
    ),
    # A boolean option value: TRUE, ON or 1 enable the option, and FALSE, OFF
    # or 0 disable it.
    # https://www.postgresql.org/docs/current/sql-explain.html
    OptionBooleanGrammar=OneOf(
        Ref("BooleanLiteralGrammar"),
        "ON",
        "OFF",
        Ref("NumericLiteralSegment"),
    ),
    DollarNumericLiteralSegment=TypedParser(
        "dollar_numeric_literal", LiteralSegment, type="dollar_numeric_literal"
    ),
    # The target in SET STATISTICS: a signed integer, or DEFAULT (Postgres 17).
    # gram.y set_statistics_value, used by ALTER TABLE, ALTER INDEX,
    # ALTER MATERIALIZED VIEW, ALTER FOREIGN TABLE and ALTER STATISTICS.
    # https://www.postgresql.org/docs/17/sql-altertable.html
    StatisticsTargetGrammar=OneOf(
        Sequence(
            Ref("SignedSegmentGrammar", optional=True),
            Ref("IntegerLiteralSegment"),
        ),
        "DEFAULT",
    ),
    # An integer literal, as ICONST in scan.l: decimal digits with optional `_`
    # separators, or a hexadecimal, octal or binary integer (Postgres 16, lexed
    # by `non_decimal_integer_literal`). Fractions and exponents (`0.5`, `1e2`)
    # are not integers. The prefixed forms come first so that `0x1F` is not cut
    # short at `0`.
    IntegerLiteralSegment=RegexParser(
        r"0[xX](?:_?[0-9a-fA-F])+|0[oO](?:_?[0-7])+|0[bB](?:_?[01])+"
        r"|[0-9]+(?:_[0-9]+)*",
        LiteralSegment,
        type="numeric_literal",
    ),
    ForeignDataWrapperGrammar=Sequence("FOREIGN", "DATA", "WRAPPER"),
    # The options of the OPTIONS clause: `name 'value' [, ...]`. The name can be
    # any word, even a reserved keyword like `null`, or a quoted identifier, which
    # is how pg_dump writes the ones PostgreSQL reserves (`"user" 'bob'`).
    # https://www.postgresql.org/docs/current/sql-createforeigntable.html
    OptionsListGrammar=Delimited(
        Sequence(
            OneOf(Ref("NakedIdentifierFullSegment"), Ref("QuotedIdentifierSegment")),
            Ref("QuotedLiteralSegment"),
        )
    ),
    OptionsGrammar=Sequence("OPTIONS", Bracketed(Ref("OptionsListGrammar"))),
    # The OPTIONS clause of the ALTER statements for foreign objects, which can
    # add, set or drop each option. `DROP` takes only the name.
    # https://www.postgresql.org/docs/current/sql-alterforeigntable.html
    AlterOptionsGrammar=Sequence(
        "OPTIONS",
        Bracketed(
            Delimited(
                OneOf(
                    Sequence(
                        OneOf("ADD", "SET"),
                        Ref("AlterOptionNameGrammar"),
                        Ref("QuotedLiteralSegment"),
                    ),
                    Sequence("DROP", Ref("AlterOptionNameGrammar")),
                    # No ADD, SET or DROP means ADD. This also lets an option be
                    # called `add`, `set` or `drop`, as in PostgreSQL.
                    Sequence(
                        Ref("AlterOptionNameGrammar"), Ref("QuotedLiteralSegment")
                    ),
                )
            )
        ),
    ),
    AlterOptionNameGrammar=OneOf(
        Ref("SingleIdentifierGrammar"),
        # A reserved keyword, like `null` or `select`.
        Ref("NakedIdentifierFullSegment"),
    ),
    # The HANDLER and VALIDATOR clauses of CREATE and ALTER FOREIGN DATA WRAPPER.
    # PostgreSQL accepts them in any order.
    # https://www.postgresql.org/docs/current/sql-createforeigndatawrapper.html
    ForeignDataWrapperFunctionGrammar=OneOf(
        Sequence("HANDLER", Ref("FunctionNameSegment")),
        Sequence("NO", "HANDLER"),
        Sequence("VALIDATOR", Ref("FunctionNameSegment")),
        Sequence("NO", "VALIDATOR"),
    ),
    # https://www.postgresql.org/docs/17/sql-createtable.html
    # https://www.postgresql.org/docs/17/sql-altertable.html
    ColumnStorageModeGrammar=OneOf("PLAIN", "EXTERNAL", "EXTENDED", "MAIN", "DEFAULT"),
    CreateUserMappingGrammar=Sequence("CREATE", "USER", "MAPPING"),
    SessionInformationUserFunctionsGrammar=OneOf(
        "USER", "CURRENT_ROLE", "CURRENT_USER", "SESSION_USER"
    ),
    # A role, as in `OWNER TO`. The keywords come first, so that `CURRENT_USER`,
    # which this dialect doesn't reserve, parses as a keyword, not a role name.
    # Unlike SessionInformationUserFunctionsGrammar, there's no `USER`, which
    # isn't a role specification.
    # https://www.postgresql.org/docs/current/sql-alterrole.html
    RoleSpecificationGrammar=OneOf(
        "CURRENT_ROLE",
        "CURRENT_USER",
        "SESSION_USER",
        Ref("RoleReferenceSegment"),
    ),
    # The user of CREATE, ALTER and DROP USER MAPPING. The keywords come first,
    # so that `USER` and `CURRENT_USER` parse as keywords rather than as role names.
    UserMappingUserGrammar=OneOf(
        "PUBLIC",
        Ref("SessionInformationUserFunctionsGrammar"),
        Ref("SingleIdentifierGrammar"),
    ),
    ImportForeignSchemaGrammar=Sequence("IMPORT", "FOREIGN", "SCHEMA"),
    CreateForeignTableGrammar=Sequence("CREATE", "FOREIGN", "TABLE"),
    IntervalUnitsGrammar=OneOf("YEAR", "MONTH", "DAY", "HOUR", "MINUTE", "SECOND"),
    # The fields that restrict an interval, in its type and after an interval
    # literal. Only SECOND takes a precision.
    # https://www.postgresql.org/docs/current/datatype-datetime.html#DATATYPE-INTERVAL-INPUT
    IntervalSecondGrammar=Sequence(
        "SECOND", Bracketed(Ref("NumericLiteralSegment"), optional=True)
    ),
    IntervalFieldsGrammar=OneOf(
        Sequence("YEAR", Sequence("TO", "MONTH", optional=True)),
        "MONTH",
        Sequence(
            "DAY",
            Sequence(
                "TO",
                OneOf("HOUR", "MINUTE", Ref("IntervalSecondGrammar")),
                optional=True,
            ),
        ),
        Sequence(
            "HOUR",
            Sequence(
                "TO", OneOf("MINUTE", Ref("IntervalSecondGrammar")), optional=True
            ),
        ),
        Sequence("MINUTE", Sequence("TO", Ref("IntervalSecondGrammar"), optional=True)),
        Ref("IntervalSecondGrammar"),
    ),
    WalrusOperatorSegment=StringParser(":=", SymbolSegment, type="assignment_operator"),
    # Colon prefix for psql variables (:var, :'var', :"var"). Distinct from
    # ColonSegment so the global `spacing_before = touch` on type "colon"
    # doesn't collapse the space before the variable (e.g. in
    # `status = :status`, only the space *within* the variable should be
    # removed, not the one before it).
    PsqlVariableColonSegment=StringParser(
        ":", SymbolSegment, type="psql_variable_colon"
    ),
    MetaCommandQueryBufferSegment=TypedParser(
        "meta_command_query_buffer", SymbolSegment, type="meta_command"
    ),
    PsqlCopyMetaCommandSegment=TypedParser(
        "psql_copy_command", CodeSegment, type="psql_copy_command"
    ),
    PostgresCopyStdinDataSegment=TypedParser(
        "postgres_copy_stdin_data_block",
        CodeSegment,
        type="postgres_copy_stdin_data_statement",
    ),
    PsqlSetMetaCommandSegment=TypedParser(
        "psql_set_command", CodeSegment, type="psql_set_command"
    ),
    FullTextSearchOperatorSegment=TypedParser(
        "full_text_search_operator", LiteralSegment, type="full_text_search_operator"
    ),
    # Square root `|/`, cube root `||/` and absolute value `@`.
    RootOperatorSegment=TypedParser(
        "root_operator", SymbolSegment, type="prefix_operator"
    ),
    AbsoluteValueOperatorSegment=StringParser(
        "@", SymbolSegment, type="prefix_operator"
    ),
    JsonTypeGrammar=OneOf("VALUE", "SCALAR", "ARRAY", "OBJECT"),
    JsonUniqueKeysGrammar=Sequence(
        OneOf("WITH", "WITHOUT"),
        "UNIQUE",
        Sequence("KEYS", optional=True),
    ),
    JsonTestGrammar=Sequence(
        "JSON",
        Ref("JsonTypeGrammar", optional=True),
        Ref("JsonUniqueKeysGrammar", optional=True),
    ),
    # PostgreSQL 18 allows RETURNING to rename the OLD and NEW row references.
    # https://www.postgresql.org/docs/18/sql-update.html
    ReturningOldNewAliasesGrammar=Sequence(
        "WITH",
        Bracketed(
            Delimited(
                Sequence(
                    OneOf("OLD", "NEW"),
                    "AS",
                    Ref("SingleIdentifierGrammar"),
                ),
            ),
        ),
    ),
    # `RENAME TO` and `SET SCHEMA` of a text search dictionary, parser or template.
    TextSearchObjectRenameOrSetSchemaGrammar=OneOf(
        Sequence("RENAME", "TO", Ref("ObjectReferenceSegment")),
        Sequence("SET", "SCHEMA", Ref("SchemaReferenceSegment")),
    ),
    # An operator with its argument types, like `public.=== (box, box)`. A
    # prefix operator has no left argument: `- (NONE, integer)`.
    OperatorSignatureGrammar=Sequence(
        Ref("OperatorNameSegment"),
        Bracketed(
            OneOf("NONE", Ref("DatatypeSegment")),
            Ref("CommaSegment"),
            Ref("DatatypeSegment"),
        ),
    ),
    # An `OPERATOR` or `FUNCTION` member of an operator class or family, as
    # used by `CREATE OPERATOR CLASS` and `ALTER OPERATOR FAMILY ... ADD`.
    OperatorClassMemberGrammar=OneOf(
        Sequence(
            "OPERATOR",
            Ref("NumericLiteralSegment"),
            OneOf(
                Ref("OperatorNameSegment"),
                Ref("QualifiedOperatorSegment"),
            ),
            Bracketed(Delimited(Ref("DatatypeSegment")), optional=True),
            OneOf(
                Sequence("FOR", "SEARCH"),
                Sequence(
                    "FOR",
                    "ORDER",
                    "BY",
                    Ref("OperatorFamilyReferenceSegment"),
                ),
                optional=True,
            ),
        ),
        Sequence(
            "FUNCTION",
            Ref("NumericLiteralSegment"),
            Bracketed(Delimited(Ref("DatatypeSegment")), optional=True),
            Ref("FunctionNameSegment"),
            Bracketed(Delimited(Ref("DatatypeSegment")), optional=True),
        ),
    ),
)

postgres_dialect.replace(
    LikeGrammar=OneOf("LIKE", "ILIKE", Sequence("SIMILAR", "TO")),
    # PostgreSQL 16 role membership options, e.g.
    # `WITH ADMIN OPTION, INHERIT FALSE, SET TRUE`. OPTION is a synonym for TRUE.
    # https://www.postgresql.org/docs/16/sql-grant.html
    GrantRoleOptionsGrammar=Sequence(
        "WITH",
        Delimited(
            Sequence(
                OneOf("ADMIN", "INHERIT", "SET"),
                OneOf("OPTION", Ref("BooleanLiteralGrammar")),
            )
        ),
    ),
    ArithmeticBinaryOperatorGrammar=ansi_dialect.get_grammar(
        "ArithmeticBinaryOperatorGrammar"
    ).copy(insert=[Ref("HashOperatorSegment")]),
    StringBinaryOperatorGrammar=OneOf(Ref("ConcatSegment"), "COLLATE"),
    BaseExpressionElementGrammar=OneOf(
        ansi_dialect.get_grammar("BaseExpressionElementGrammar"),
        Ref("CompositeValueExpansionSegment"),
    ),
    IsClauseGrammar=OneOf(
        Ref("NullLiteralSegment"),
        Ref("NanLiteralSegment"),
        Ref("UnknownLiteralSegment"),
        Ref("BooleanLiteralGrammar"),
        Ref("NormalizedGrammar"),
        Ref("JsonTestGrammar"),
    ),
    ComparisonOperatorGrammar=OneOf(
        Ref("EqualsSegment"),
        Ref("GreaterThanSegment"),
        Ref("LessThanSegment"),
        Ref("GreaterThanOrEqualToSegment"),
        Ref("LessThanOrEqualToSegment"),
        Ref("NotEqualToSegment"),
        Ref("LikeOperatorSegment"),
        Ref("StartsWithOperatorSegment"),
        Sequence("IS", "DISTINCT", "FROM"),
        Sequence("IS", "NOT", "DISTINCT", "FROM"),
        Ref("OverlapSegment"),
        Ref("NotExtendRightSegment"),
        Ref("NotExtendLeftSegment"),
        Ref("AdjacentSegment"),
        Ref("PostgisOperatorSegment"),
        Ref("PgvectorOperatorSegment"),
        Ref("PgTrgmOperatorSegment"),
        Ref("QualifiedOperatorSegment"),
    ),
    NakedIdentifierSegment=SegmentGenerator(
        # Generate the anti template from the set of reserved keywords
        lambda dialect: RegexParser(
            # Can’t begin with $ or digits,
            # must only contain digits, letters (including Unicode), underscore or $
            r"[\p{L}_][\p{L}\p{N}_$]*",
            IdentifierSegment,
            type="naked_identifier",
            anti_template=r"^("
            + r"|".join(sorted(dialect.sets("reserved_keywords")))
            + r")$",
            casefold=str.lower,
        )
    ),
    DatatypeIdentifierSegment=SegmentGenerator(
        # A user-defined type name. Per the PostgreSQL grammar a type name is
        # `unreserved_keyword | type_func_name_keyword | IDENT`; crucially it may
        # NOT be a `col_name_keyword` (the `cannot-be-function-or-type` class,
        # e.g. BETWEEN). Built-in types such as INT/VARCHAR are matched by
        # explicit branches in DatatypeSegment before this fallback is reached,
        # so excluding those keywords here does not affect them. Reserved
        # keywords remain accepted by a permissive fallback for compatibility.
        # The excluded class is
        # read from the `cannot_be_type_keywords` dialect set so child dialects
        # (e.g. Greenplum) that add their own such keywords are handled too.
        # See issue #6430.
        lambda dialect: OneOf(
            # User-defined type names follow the identifier casing policy.
            # Keep the reserved-word fallback below for special function syntax.
            RegexParser(
                r"[A-Z_][A-Z0-9_]*",
                IdentifierSegment,
                type="naked_identifier",
                anti_template=r"^("
                + r"|".join(
                    sorted(
                        {"NOT"}
                        | dialect.sets("builtin_types")
                        | dialect.sets("xml_argument_keywords")
                        | dialect.sets("cannot_be_type_keywords")
                        | dialect.sets("reserved_keywords")
                    )
                )
                + r")$",
                casefold=str.lower,
            ),
            RegexParser(
                r"[A-Z_][A-Z0-9_]*",
                CodeSegment,
                type="data_type_identifier",
                anti_template=r"^("
                + r"|".join(["NOT"] + sorted(dialect.sets("cannot_be_type_keywords")))
                + r")$",
            ),
            Ref("SingleIdentifierGrammar", exclude=Ref("NakedIdentifierSegment")),
        ),
    ),
    Expression_A_Unary_Operator_Grammar=ansi_dialect.get_grammar(
        "Expression_A_Unary_Operator_Grammar"
    ).copy(
        insert=[
            Ref("FullTextSearchOperatorSegment"),
            Ref("RootOperatorSegment"),
            Ref("AbsoluteValueOperatorSegment"),
        ]
    ),
    # The same operators where only a restricted expression is allowed, such as
    # the lower bound of BETWEEN.
    Expression_B_Unary_Operator_Grammar=ansi_dialect.get_grammar(
        "Expression_B_Unary_Operator_Grammar"
    ).copy(
        insert=[
            Ref("FullTextSearchOperatorSegment"),
            Ref("RootOperatorSegment"),
            Ref("AbsoluteValueOperatorSegment"),
        ]
    ),
    Expression_C_Grammar=Sequence(
        Ref("WalrusOperatorSegment", optional=True),
        OneOf(
            ansi_dialect.get_grammar("Expression_C_Grammar"),
            Sequence(
                Ref("FullTextSearchOperatorSegment", optional=True),
                Ref("ShorthandCastSegment"),
            ),
        ),
    ),
    ParameterNameSegment=RegexParser(
        # Like an identifier: Unicode letters, `""` in quotes, or `U&"..."`, which
        # goes first, as the name pattern would only match its `U`.
        r'U&"([^"]|"")*"(\s*UESCAPE\s*\'[^\']\')?'
        r'|[\p{L}_][\p{L}\p{N}_$]*|"([^"]|"")*"',
        CodeSegment,
        type="parameter",
    ),
    FunctionNameIdentifierSegment=OneOf(
        RegexParser(
            r"[A-Za-z_][A-Za-z0-9_$]*",
            CodeSegment,
            type="function_name_identifier",
            casefold=str.lower,
            ignore_case=False,
        ),
        # Keep the original match for non-ASCII spellings without case folding.
        RegexParser(
            r"[A-Z_][A-Z0-9_$]*",
            CodeSegment,
            type="function_name_identifier",
        ),
    ),
    FunctionContentsExpressionGrammar=OneOf(
        Ref("ExpressionSegment"),
        Ref("NamedArgumentSegment"),
        # VARIADIC function call argument
        # https://www.postgresql.org/docs/current/xfunc-sql.html#XFUNC-SQL-VARIADIC-FUNCTIONS
        Sequence(
            "VARIADIC", OneOf(Ref("ExpressionSegment"), Ref("NamedArgumentSegment"))
        ),
    ),
    FunctionContentsGrammar=AnyNumberOf(
        # SQL-standard regular-expression SUBSTRING syntax.
        Sequence(
            Ref("ExpressionSegment"),
            "SIMILAR",
            Ref("ExpressionSegment"),
            "ESCAPE",
            Ref("ExpressionSegment"),
        ),
        Ref("ExpressionSegment"),
        OptionallyBracketed(Ref("SetExpressionSegment")),
        # A Cast-like function
        Sequence(Ref("ExpressionSegment"), "AS", Ref("DatatypeSegment")),
        # Trim function
        Sequence(
            Ref("TrimParametersGrammar"),
            Ref("ExpressionSegment", optional=True, exclude=Ref.keyword("FROM")),
            "FROM",
            Ref("ExpressionSegment"),
        ),
        # An extract-like or substring-like function
        # https://www.postgresql.org/docs/current/functions-string.html
        Sequence(
            OneOf(Ref("DatetimeUnitSegment"), Ref("ExpressionSegment")),
            AnySetOf(
                Sequence("FROM", Ref("ExpressionSegment")),
                Sequence("FOR", Ref("ExpressionSegment")),
                optional=True,
            ),
        ),
        # json_serialize and json_value functions with RETURNING clause
        # https://www.postgresql.org/docs/current/functions-json.html
        Sequence(
            "RETURNING",
            Ref("DatatypeSegment"),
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
        Ref(
            "AggregateOrderByClause"
        ),  # used by string_agg (postgres), group_concat (exasol),listagg (snowflake)..
        Sequence(Ref.keyword("SEPARATOR"), Ref("LiteralGrammar")),
        # like a function call: POSITION ( 'QL' IN 'SQL')
        Sequence(
            OneOf(
                Ref("QuotedLiteralSegment"),
                Ref("SingleIdentifierGrammar"),
                Ref("ColumnReferenceSegment"),
                Ref("ExpressionSegment"),
            ),
            "IN",
            OneOf(
                Ref("QuotedLiteralSegment"),
                Ref("SingleIdentifierGrammar"),
                Ref("ColumnReferenceSegment"),
                Ref("ExpressionSegment"),
            ),
        ),
        Ref("IgnoreRespectNullsGrammar"),
        Ref("IndexColumnDefinitionSegment"),
        Ref("EmptyStructLiteralSegment"),
        Delimited(
            Sequence(
                Ref("ExpressionSegment"),
                OneOf("VALUE", Ref("ColonSegment")),
                Ref("ExpressionSegment"),
            )
        ),
    ),
    QuotedLiteralSegment=OneOf(
        # Postgres allows newline-concatenated string literals (#1488).
        # Since these string literals can have comments between them,
        # we use grammar to handle this.
        # Note we CANNOT use Delimited as it's greedy and swallows the
        # last Newline - see #2495
        Sequence(
            OneOf(
                TypedParser(
                    "single_quote",
                    LiteralSegment,
                    type="quoted_literal",
                ),
                TypedParser(
                    "escaped_single_quote",
                    LiteralSegment,
                    type="quoted_literal",
                ),
            ),
            AnyNumberOf(
                Ref("MultilineConcatenateDelimiterGrammar"),
                TypedParser(
                    "single_quote",
                    LiteralSegment,
                    type="quoted_literal",
                ),
            ),
        ),
        Sequence(
            TypedParser(
                "bit_string_literal",
                LiteralSegment,
                type="quoted_literal",
            ),
            AnyNumberOf(
                Ref("MultilineConcatenateDelimiterGrammar"),
                RegexParser(
                    r"(?i)'[0-9a-f]*'",
                    LiteralSegment,
                    type="quoted_literal",
                ),
            ),
        ),
        Sequence(
            TypedParser(
                "unicode_single_quote",
                LiteralSegment,
                type="quoted_literal",
            ),
            AnyNumberOf(
                Ref("MultilineConcatenateDelimiterGrammar"),
                RegexParser(
                    r"'([^']|'')*'",
                    LiteralSegment,
                    type="quoted_literal",
                ),
            ),
            Sequence(
                "UESCAPE",
                RegexParser(
                    r"'[^0-9A-Fa-f'+\-\s)]'", CodeSegment, "unicode_escape_value"
                ),
                optional=True,
            ),
        ),
        Delimited(
            TypedParser(
                "dollar_quote",
                LiteralSegment,
                type="quoted_literal",
            ),
            AnyNumberOf(
                Ref("MultilineConcatenateDelimiterGrammar"),
                TypedParser(
                    "dollar_quote",
                    LiteralSegment,
                    type="quoted_literal",
                ),
            ),
        ),
    ),
    QuotedIdentifierSegment=OneOf(
        TypedParser("double_quote", IdentifierSegment, type="quoted_identifier"),
        TypedParser(
            "unicode_double_quote", IdentifierSegment, type="quoted_identifier"
        ),
    ),
    PostFunctionGrammar=AnyNumberOf(
        Ref("WithinGroupClauseSegment"),
        Ref("OverClauseSegment"),
        # Filter clause supported by both Postgres and SQLite
        Ref("FilterClauseGrammar"),
    ),
    BinaryOperatorGrammar=OneOf(
        Ref("ArithmeticBinaryOperatorGrammar"),
        Ref("StringBinaryOperatorGrammar"),
        Ref("BooleanBinaryOperatorGrammar"),
        Ref("ComparisonOperatorGrammar"),
        # Add JSON operators
        Ref("JsonOperatorSegment"),
    ),
    FunctionParameterGrammar=Sequence(
        OneOf("IN", "OUT", "INOUT", "VARIADIC", optional=True),
        OneOf(
            Ref("DatatypeSegment"),
            Sequence(
                Ref("ParameterNameSegment"),
                OneOf("IN", "OUT", "INOUT", "VARIADIC", optional=True),
                OneOf(Ref("DatatypeSegment"), Ref("ColumnTypeReferenceSegment")),
            ),
        ),
        Sequence(
            OneOf("DEFAULT", Ref("EqualsSegment"), Ref("WalrusOperatorSegment")),
            # Aggregate options such as STYPE/MSTYPE can use array data types
            # (e.g. numeric[]), which are not valid expressions.
            OneOf(Ref("ExpressionSegment"), Ref("DatatypeSegment")),
            optional=True,
        ),
    ),
    FrameClauseUnitGrammar=OneOf("RANGE", "ROWS", "GROUPS"),
    # Postgres supports the non-standard ISNULL and NONNULL comparison operators. See
    # https://www.postgresql.org/docs/14/functions-comparison.html
    IsNullGrammar=Ref.keyword("ISNULL"),
    NotNullGrammar=Ref.keyword("NOTNULL"),
    PreTableFunctionKeywordsGrammar=OneOf("LATERAL"),
    ConditionalCrossJoinKeywordsGrammar=Nothing(),
    UnconditionalCrossJoinKeywordsGrammar=Ref.keyword("CROSS"),
    # PostgreSQL 14+ can name the join columns: `USING (id) AS j`.
    # https://www.postgresql.org/docs/current/sql-select.html
    JoinUsingAliasGrammar=Ref("AsAliasExpressionSegment"),
    SelectClauseTerminatorGrammar=OneOf(
        "INTO",
        Ref(
            "FromKeywordSegment",
            exclude=is_distinct_from_lookbehind,
        ),
        "WHERE",
        Sequence("ORDER", "BY"),
        "LIMIT",
        "RETURNING",
        Ref("CommaSegment"),
        Ref("SetOperatorSegment"),
        Ref("MetaCommandQueryBufferSegment"),
    ),
    LiteralGrammar=ansi_dialect.get_grammar("LiteralGrammar").copy(
        insert=[
            Ref("DollarNumericLiteralSegment"),
            Ref("PsqlVariableGrammar"),
        ],
        before=Ref("ArrayLiteralSegment"),
    ),
    FromClauseTerminatorGrammar=ansi_dialect.get_grammar(
        "FromClauseTerminatorGrammar"
    ).copy(
        insert=[Ref("ForClauseSegment")],
    ),
    WhereClauseTerminatorGrammar=OneOf(
        "LIMIT",
        Sequence("GROUP", "BY"),
        Sequence("ORDER", "BY"),
        "HAVING",
        "QUALIFY",
        "WINDOW",
        "OVERLAPS",
        "RETURNING",
        Sequence("ON", "CONFLICT"),
        Ref("ForClauseSegment"),
    ),
    OrderByClauseTerminators=OneOf(
        "LIMIT",
        "HAVING",
        "QUALIFY",
        # For window functions
        "WINDOW",
        Ref("FrameClauseUnitGrammar"),
        "SEPARATOR",
        Sequence("WITH", "DATA"),
        Ref("ForClauseSegment"),
    ),
    AccessorGrammar=AnyNumberOf(
        Ref("ArrayAccessorSegment"),
        # Add in semi structured expressions
        Ref("SemiStructuredAccessorSegment"),
    ),
    # PostgreSQL supports the non-standard "RETURNING" keyword, and therefore the
    # INSERT/UPDATE/DELETE/MERGE statements can also be used in subqueries.
    NonWithSelectableGrammar=OneOf(
        Ref("SetExpressionSegment"),
        OptionallyBracketed(Ref("SelectStatementSegment")),
        Ref("ExplicitTableSegment"),
        Ref("NonSetSelectableGrammar"),
        # moved from NonWithNonSelectableGrammar:
        Ref("UpdateStatementSegment"),
        Ref("InsertStatementSegment"),
        Ref("DeleteStatementSegment"),
        Ref("MergeStatementSegment"),
    ),
    NonWithNonSelectableGrammar=OneOf(),
    # The TABLE command can be used wherever a SELECT can.
    NonSetSelectableGrammar=ansi_dialect.get_grammar("NonSetSelectableGrammar").copy(
        insert=[Ref("UnorderedExplicitTableSegment")],
    ),
    # https://www.postgresql.org/docs/current/functions-datetime.html
    DateTimeLiteralGrammar=Sequence(
        OneOf("DATE", "TIME", "TIMESTAMP", "INTERVAL"),
        TypedParser("single_quote", LiteralSegment, type="date_constructor_literal"),
        Sequence(
            Ref("IntervalUnitsGrammar"),
            Sequence("TO", Ref("IntervalUnitsGrammar"), optional=True),
        ),
    ),
    BracketedSetExpressionGrammar=Bracketed(Ref("SetExpressionSegment")),
    ReferenceDefinitionGrammar=ansi_dialect.get_grammar(
        "ReferenceDefinitionGrammar"
    ).copy(
        insert=[Ref("BracketedForeignKeyColumnReferenceListGrammar", optional=True)],
        before=Ref("BracketedColumnReferenceListGrammar", optional=True),
        remove=[Ref("BracketedColumnReferenceListGrammar", optional=True)],
    ),
    ReferentialActionGrammar=OneOf(
        "CASCADE",
        Sequence(
            "SET",
            OneOf("DEFAULT", "NULL"),
            Bracketed(
                Delimited(Ref("ColumnReferenceSegment")),
                optional=True,
            ),
        ),
        "RESTRICT",
        Sequence("NO", "ACTION"),
    ),
    UnknownLiteralSegment=StringParser(
        "UNKNOWN", LiteralKeywordSegment, type="null_literal"
    ),
    NormalizedGrammar=Sequence(
        OneOf("NFC", "NFD", "NFKC", "NFKD", optional=True),
        "NORMALIZED",
    ),
)


class OperatorNameSegment(BaseSegment):
    """The name of an operator, like `===`, or `app.===` with its schema.

    The lexer only knows some operators, so it splits one it doesn't know, like
    `===`, into several tokens. The name is that run of tokens, with no gaps
    between them, so that layout rules keep it in one piece.

    https://www.postgresql.org/docs/current/sql-createoperator.html
    """

    type = "operator_name"
    match_grammar = Sequence(
        Sequence(Ref("SingleIdentifierGrammar"), Ref("DotSegment"), optional=True),
        AnyNumberOf(
            RegexParser(r"^[+\-*/<>=~!@#%^&|`?]+$", SymbolSegment, type="operator"),
            min_times=1,
            allow_gaps=False,
        ),
    )


class QualifiedOperatorSegment(BaseSegment):
    """An operator in `OPERATOR()` syntax, like `OPERATOR(pg_catalog.+)`.

    The schema is optional, as in PostgreSQL: `OPERATOR(+)` is valid too.

    https://www.postgresql.org/docs/current/sql-createoperator.html
    """

    type = "qualified_operator"

    match_grammar = Sequence("OPERATOR", Bracketed(Ref("OperatorNameSegment")))


class OverlapSegment(CompositeComparisonOperatorSegment):
    """Overlaps range operator."""

    match_grammar = Sequence(
        Ref("AmpersandSegment"), Ref("AmpersandSegment"), allow_gaps=False
    )


class NotExtendRightSegment(CompositeComparisonOperatorSegment):
    """Not extend right range operator."""

    match_grammar = Sequence(
        Ref("AmpersandSegment"), Ref("RawGreaterThanSegment"), allow_gaps=False
    )


class NotExtendLeftSegment(CompositeComparisonOperatorSegment):
    """Not extend left range operator."""

    match_grammar = Sequence(
        Ref("AmpersandSegment"), Ref("RawLessThanSegment"), allow_gaps=False
    )


class AdjacentSegment(CompositeComparisonOperatorSegment):
    """Adjacent range operator."""

    match_grammar = Sequence(
        Ref("MinusSegment"), Ref("PipeSegment"), Ref("MinusSegment"), allow_gaps=False
    )


class PsqlVariableGrammar(BaseSegment):
    """PSQl Variables :thing, :'thing', :"thing"."""

    type = "psql_variable"

    match_grammar = Sequence(
        OptionallyBracketed(
            Sequence(
                Ref("PsqlVariableColonSegment"),
                OneOf(
                    Ref("ParameterNameSegment"),
                    Ref("QuotedLiteralSegment"),
                ),
                allow_gaps=False,
            ),
        )
    )


class ArrayAccessorSegment(ansi.ArrayAccessorSegment):
    """Overwrites Array Accessor in ANSI to allow n many consecutive brackets.

    Postgres can also have array access like python [:2] or [2:] so
    numbers on either side of the slice segment are optional.
    """

    match_grammar = Bracketed(
        OneOf(
            # These three are for a single element access: [n]
            Ref("QualifiedNumericLiteralSegment"),
            Ref("NumericLiteralSegment"),
            Ref("ExpressionSegment"),
            # This is for slice access: [n:m], [:m], [n:], and [:]
            Sequence(
                OneOf(
                    Ref("QualifiedNumericLiteralSegment"),
                    Ref("NumericLiteralSegment"),
                    Ref("ExpressionSegment"),
                    optional=True,
                ),
                Ref("SliceSegment"),
                OneOf(
                    Ref("QualifiedNumericLiteralSegment"),
                    Ref("NumericLiteralSegment"),
                    Ref("ExpressionSegment"),
                    optional=True,
                ),
            ),
        ),
        bracket_type="square",
    )


class DateTimeTypeIdentifier(BaseSegment):
    """Date Time Type."""

    type = "datetime_type_identifier"
    match_grammar = OneOf(
        "DATE",
        Ref("TimeWithTZGrammar"),
        Sequence(
            "INTERVAL",
            OneOf(
                Ref("IntervalFieldsGrammar"),
                Bracketed(Ref("NumericLiteralSegment")),
                optional=True,
            ),
        ),
        Sequence(
            OneOf("TIMETZ", "TIMESTAMPTZ"),
            Bracketed(Ref("NumericLiteralSegment"), optional=True),
        ),
    )


class IntervalExpressionSegment(ansi.IntervalExpressionSegment):
    """An interval expression segment.

    As in ANSI, with the fields that can restrict an interval literal and the
    precision that can come before it.
    https://www.postgresql.org/docs/current/datatype-datetime.html#DATATYPE-INTERVAL-INPUT
    """

    match_grammar: Matchable = Sequence(
        "INTERVAL",
        OneOf(
            # INTERVAL '1-2' YEAR TO MONTH, INTERVAL '1.5' SECOND(3)
            Sequence(Ref("QuotedLiteralSegment"), Ref("IntervalFieldsGrammar")),
            # INTERVAL (3) '1.5 seconds'
            Sequence(
                Bracketed(Ref("NumericLiteralSegment")), Ref("QuotedLiteralSegment")
            ),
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
        ),
    )


class DateTimeLiteralGrammar(BaseSegment):
    """Literal Date Time."""

    type = "datetime_literal"
    match_grammar = Sequence(
        Ref("DateTimeTypeIdentifier", optional=True),
        Ref("QuotedLiteralSegment"),
    )


class DatatypeSegment(ansi.DatatypeSegment):
    """A data type segment.

    Supports timestamp with(out) time zone, and intervals with their fields.
    """

    match_grammar = Sequence(
        # Some dialects allow optional qualification of data types with schemas
        Sequence(
            Ref("SingleIdentifierGrammar"),
            Ref("DotSegment"),
            allow_gaps=False,
            optional=True,
        ),
        OneOf(
            Ref("WellKnownTextGeometrySegment"),
            Ref("DateTimeTypeIdentifier"),
            Ref("StructTypeSegment"),
            Ref("MapTypeSegment"),
            Sequence(
                OneOf(
                    # numeric types
                    "SMALLINT",
                    "INTEGER",
                    "INT",
                    "INT2",
                    "INT4",
                    "INT8",
                    "BIGINT",
                    "FLOAT4",
                    "FLOAT8",
                    "REAL",
                    Sequence("DOUBLE", "PRECISION"),
                    "SMALLSERIAL",
                    "SERIAL",
                    "SERIAL2",
                    "SERIAL4",
                    "SERIAL8",
                    "BIGSERIAL",
                    # numeric types [(precision)]
                    Sequence(
                        OneOf("FLOAT"),
                        Ref("BracketedArguments", optional=True),
                    ),
                    # numeric types [precision ["," scale])]
                    Sequence(
                        OneOf("DECIMAL", "DEC", "NUMERIC"),
                        Ref("BracketedArguments", optional=True),
                    ),
                    # monetary type
                    "MONEY",
                    # character types
                    OneOf(
                        Sequence(
                            OneOf(
                                "BPCHAR",
                                "CHAR",
                                # CHAR VARYING is not documented, but it's
                                # in the real grammar:
                                # https://github.com/postgres/postgres/blob/4380c2509d51febad34e1fac0cfaeb98aaa716c5/src/backend/parser/gram.y#L14262
                                Sequence("CHAR", "VARYING"),
                                "CHARACTER",
                                Sequence("CHARACTER", "VARYING"),
                                "NCHAR",
                                Sequence("NCHAR", "VARYING"),
                                Sequence("NATIONAL", "CHARACTER"),
                                Sequence("NATIONAL", "CHARACTER", "VARYING"),
                                Sequence("NATIONAL", "CHAR"),
                                Sequence("NATIONAL", "CHAR", "VARYING"),
                                "VARCHAR",
                            ),
                            Ref("BracketedArguments", optional=True),
                        ),
                        "TEXT",
                    ),
                    # binary type
                    "BYTEA",
                    # boolean types
                    OneOf("BOOLEAN", "BOOL"),
                    # geometric types
                    OneOf("POINT", "LINE", "LSEG", "BOX", "PATH", "POLYGON", "CIRCLE"),
                    # network address types
                    OneOf("CIDR", "INET", "MACADDR", "MACADDR8"),
                    # text search types
                    OneOf("TSVECTOR", "TSQUERY"),
                    # bit string types
                    Sequence(
                        "BIT",
                        OneOf("VARYING", optional=True),
                        Ref("BracketedArguments", optional=True),
                    ),
                    # uuid type
                    "UUID",
                    # xml type
                    "XML",
                    # json types
                    OneOf("JSON", "JSONB"),
                    # range types
                    "INT4RANGE",
                    "INT8RANGE",
                    "NUMRANGE",
                    "TSRANGE",
                    "TSTZRANGE",
                    "DATERANGE",
                    # pg_lsn type
                    "PG_LSN",
                    # pgvector types
                    Sequence(
                        "VECTOR",
                        Ref("BracketedArguments", optional=True),
                    ),
                ),
            ),
            # user defined data types
            Sequence(
                Ref("DatatypeIdentifierSegment"),
                Ref("BracketedArguments", optional=True),
            ),
        ),
        # array types
        OneOf(
            AnyNumberOf(Ref("ArrayTypeSuffixSegment")),
            Ref("ArrayTypeSegment"),
            Ref("SizedArrayTypeSegment"),
            optional=True,
        ),
    )


class ArrayTypeSegment(ansi.ArrayTypeSegment):
    """Prefix for array literals specifying the type."""

    type = "array_type"
    match_grammar = Ref.keyword("ARRAY")


class ArrayTypeSuffixSegment(BaseSegment):
    """The ``[]`` suffix that turns a scalar type into an array type.

    e.g. the ``[]`` in ``int[]``. It's its own segment so that layout rule
    LT01 keeps it touching the preceding type name rather than spacing it
    like a standalone square bracket (see issue #5005).
    """

    type = "array_type_suffix"
    match_grammar = Bracketed(
        Ref("ExpressionSegment", optional=True), bracket_type="square"
    )


class IndexAccessMethodSegment(BaseSegment):
    """Index access method (e.g. `USING gist`)."""

    type = "index_access_method"
    match_grammar = Ref("SingleIdentifierGrammar")


class OperatorClassReferenceSegment(ansi.ObjectReferenceSegment):
    """A reference to an operator class."""

    type = "operator_class_reference"


class OperatorFamilyReferenceSegment(ansi.ObjectReferenceSegment):
    """A reference to an operator family."""

    type = "operator_family_reference"


class DefinitionParameterSegment(BaseSegment):
    """A single definition parameter.

    https://github.com/postgres/postgres/blob/4380c2509d51febad34e1fac0cfaeb98aaa716c5/src/backend/parser/gram.y#L6320
    """

    type = "definition_parameter"
    match_grammar: Matchable = Sequence(
        Ref("PropertiesNakedIdentifierSegment"),
        Sequence(
            Ref("EqualsSegment"),
            # could also contain ParameterNameSegment:
            Ref("DefinitionArgumentValueGrammar"),
            optional=True,
        ),
    )


class DefinitionParametersSegment(BaseSegment):
    """List of definition parameters.

    https://github.com/postgres/postgres/blob/4380c2509d51febad34e1fac0cfaeb98aaa716c5/src/backend/parser/gram.y#L6313
    """

    type = "definition_parameters"
    match_grammar: Matchable = Bracketed(
        Delimited(
            Ref("DefinitionParameterSegment"),
        )
    )


class CreateCastStatementSegment(ansi.CreateCastStatementSegment):
    """A `CREATE CAST` statement.

    https://www.postgresql.org/docs/15/sql-createcast.html
    https://github.com/postgres/postgres/blob/4380c2509d51febad34e1fac0cfaeb98aaa716c5/src/backend/parser/gram.y#L8951
    """

    match_grammar: Matchable = Sequence(
        "CREATE",
        "CAST",
        Bracketed(
            Ref("DatatypeSegment"),
            "AS",
            Ref("DatatypeSegment"),
        ),
        OneOf(
            Sequence(
                "WITH",
                "FUNCTION",
                Ref("FunctionNameSegment"),
                Ref("FunctionParameterListGrammar", optional=True),
            ),
            Sequence("WITHOUT", "FUNCTION"),
            Sequence("WITH", "INOUT"),
        ),
        OneOf(
            Sequence("AS", "ASSIGNMENT", optional=True),
            Sequence("AS", "IMPLICIT", optional=True),
            optional=True,
        ),
    )


class DropCastStatementSegment(ansi.DropCastStatementSegment):
    """A `DROP CAST` statement.

    https://www.postgresql.org/docs/15/sql-dropcast.html
    https://github.com/postgres/postgres/blob/4380c2509d51febad34e1fac0cfaeb98aaa716c5/src/backend/parser/gram.y#L8995
    """

    match_grammar: Matchable = Sequence(
        "DROP",
        "CAST",
        Ref("IfExistsGrammar", optional=True),
        Bracketed(
            Ref("DatatypeSegment"),
            "AS",
            Ref("DatatypeSegment"),
        ),
        Ref("DropBehaviorGrammar", optional=True),
    )


class DropAggregateStatementSegment(BaseSegment):
    """A `DROP AGGREGATE` statement.

    https://www.postgresql.org/docs/15/sql-dropaggregate.html
    """

    type = "drop_aggregate_statement"
    match_grammar: Matchable = Sequence(
        "DROP",
        "AGGREGATE",
        Ref("IfExistsGrammar", optional=True),
        Delimited(
            Sequence(
                Ref("FunctionNameSegment"),
                OneOf(
                    Ref("FunctionParameterListGrammar"),
                    # Other argument lists, like `(*)` or one with ORDER BY. In
                    # brackets, so the drop behaviour after it isn't swallowed.
                    Bracketed(Anything()),
                    Ref("StarSegment"),
                ),
            ),
        ),
        Ref("DropBehaviorGrammar", optional=True),
    )


class CreateAggregateStatementSegment(BaseSegment):
    """A `CREATE AGGREGATE` statement.

    https://www.postgresql.org/docs/16/sql-createaggregate.html
    """

    type = "create_aggregate_statement"
    match_grammar: Matchable = Sequence(
        "CREATE",
        Ref("OrReplaceGrammar", optional=True),
        "AGGREGATE",
        Ref("FunctionNameSegment"),
        Bracketed(
            # TODO: Is this too permissive?
            Anything(),
        ),
        Bracketed(
            Delimited(
                Sequence(
                    MultiStringParser(["STYPE", "MSTYPE"], KeywordSegment),
                    Ref("EqualsSegment"),
                    Ref("DatatypeSegment"),
                ),
                Sequence(
                    MultiStringParser(
                        [
                            "SFUNC",
                            "FINALFUNC",
                            "COMBINEFUNC",
                            "SERIALFUNC",
                            "DESERIALFUNC",
                            "MSFUNC",
                            "MINVFUNC",
                            "MFINALFUNC",
                            "SUPPORT",
                        ],
                        KeywordSegment,
                    ),
                    Ref("EqualsSegment"),
                    OneOf(Ref("FunctionNameSegment"), Ref("QuotedLiteralSegment")),
                ),
                Sequence(
                    MultiStringParser(
                        ["INITCOND", "MINITCOND", "SSPACE", "MSSPACE"],
                        KeywordSegment,
                    ),
                    Ref("EqualsSegment"),
                    Ref("ExpressionSegment"),
                ),
                Sequence(
                    MultiStringParser(
                        ["FINALFUNC_MODIFY", "MFINALFUNC_MODIFY", "PARALLEL"],
                        KeywordSegment,
                    ),
                    Ref("EqualsSegment"),
                    OneOf(
                        Ref("QuotedLiteralSegment"),
                        MultiStringParser(
                            [
                                "READ_ONLY",
                                "SHAREABLE",
                                "READ_WRITE",
                                "SAFE",
                                "RESTRICTED",
                                "UNSAFE",
                            ],
                            KeywordSegment,
                        ),
                    ),
                ),
                Sequence(
                    StringParser("SORTOP", KeywordSegment),
                    Ref("EqualsSegment"),
                    OneOf(Ref("QualifiedOperatorSegment"), Ref("OperatorNameSegment")),
                ),
                Sequence(
                    MultiStringParser(
                        ["FINALFUNC_EXTRA", "MFINALFUNC_EXTRA", "HYPOTHETICAL"],
                        KeywordSegment,
                    ),
                    Sequence(
                        Ref("EqualsSegment"),
                        OneOf(
                            Ref("BooleanLiteralGrammar"),
                            MultiStringParser(["ON", "OFF"], KeywordSegment),
                            Ref("ExpressionSegment"),
                        ),
                        optional=True,
                    ),
                ),
                # Retain the existing permissive path for extension options.
                Ref("FunctionParameterGrammar"),
                optional=True,
            ),
        ),
    )


class AlterAggregateStatementSegment(BaseSegment):
    """A `ALTER AGGREGATE` statement.

    https://www.postgresql.org/docs/current/sql-alteraggregate.html
    """

    type = "alter_aggregate_statement"
    match_grammar: Matchable = Sequence(
        "ALTER",
        "AGGREGATE",
        Ref("FunctionNameSegment"),
        Bracketed(
            OneOf(
                Ref("FunctionParameterListGrammar"),
                Anything(),
                Ref("StarSegment"),
            )
        ),
        OneOf(
            Sequence(
                "RENAME",
                "TO",
                Ref("FunctionNameSegment"),
            ),
            Sequence(
                "OWNER",
                "TO",
                Ref("RoleSpecificationGrammar"),
            ),
            Sequence(
                "SET",
                "SCHEMA",
                Ref("SchemaReferenceSegment"),
            ),
        ),
    )


class RelationOptionSegment(BaseSegment):
    """Relation option element from reloptions.

    It is very similar to DefinitionParameterSegment except that it allows qualified
    names (e.g. namespace.attr = 5).

    https://github.com/postgres/postgres/blob/4380c2509d51febad34e1fac0cfaeb98aaa716c5/src/backend/parser/gram.y#L3016-L3035
    """

    type = "relation_option"
    match_grammar: Matchable = Sequence(
        Ref("PropertiesNakedIdentifierSegment"),
        Sequence(
            Ref("DotSegment"),
            Ref("PropertiesNakedIdentifierSegment"),
            optional=True,
        ),
        Sequence(
            Ref("EqualsSegment"),
            # could also contain ParameterNameSegment:
            Ref("DefinitionArgumentValueGrammar"),
            optional=True,
        ),
    )


class RelationOptionsSegment(BaseSegment):
    """List of relation options.

    https://github.com/postgres/postgres/blob/4380c2509d51febad34e1fac0cfaeb98aaa716c5/src/backend/parser/gram.y#L3003-L3014
    """

    type = "relation_options"
    match_grammar: Matchable = Bracketed(
        Delimited(
            Ref("RelationOptionSegment"),
        )
    )


class CreateFunctionStatementSegment(ansi.CreateFunctionStatementSegment):
    """A `CREATE FUNCTION` statement.

    This version in the ANSI dialect should be a "common subset" of the
    structure of the code for those dialects.
    postgres: https://www.postgresql.org/docs/13/sql-createfunction.html
    """

    match_grammar = Sequence(
        "CREATE",
        Ref("OrReplaceGrammar", optional=True),
        Ref("TemporaryGrammar", optional=True),
        "FUNCTION",
        Ref("IfNotExistsGrammar", optional=True),
        Ref("FunctionNameSegment"),
        Ref("FunctionParameterListGrammar"),
        Sequence(  # Optional function return type
            "RETURNS",
            OneOf(
                Sequence(
                    "TABLE",
                    Bracketed(
                        Delimited(
                            OneOf(
                                Ref("DatatypeSegment"),
                                Sequence(
                                    # A column of RETURNS TABLE is an output
                                    # parameter, like `OUT x int`.
                                    Ref("ParameterNameSegment"),
                                    OneOf(
                                        Ref("DatatypeSegment"),
                                        Ref("ColumnTypeReferenceSegment"),
                                    ),
                                ),
                            ),
                        )
                    ),
                    optional=True,
                ),
                Sequence(
                    "SETOF",
                    Ref("DatatypeSegment"),
                ),
                Ref("DatatypeSegment"),
            ),
            optional=True,
        ),
        Ref("FunctionDefinitionGrammar"),
    )


class DropFunctionStatementSegment(BaseSegment):
    """A `DROP FUNCTION` statement.

    As per the specification: https://www.postgresql.org/docs/14/sql-dropfunction.html
    """

    type = "drop_function_statement"

    match_grammar = Sequence(
        "DROP",
        "FUNCTION",
        Ref("IfExistsGrammar", optional=True),
        Delimited(
            Sequence(
                Ref("FunctionNameSegment"),
                Ref("FunctionParameterListGrammar", optional=True),
            )
        ),
        Ref("DropBehaviorGrammar", optional=True),
    )


class AlterFunctionStatementSegment(BaseSegment):
    """A `ALTER FUNCTION` statement.

    As per the specification: https://www.postgresql.org/docs/14/sql-alterfunction.html
    """

    type = "alter_function_statement"

    match_grammar = Sequence(
        "ALTER",
        "FUNCTION",
        Delimited(
            Sequence(
                Ref("FunctionNameSegment"),
                Ref("FunctionParameterListGrammar", optional=True),
            )
        ),
        OneOf(
            Ref("AlterFunctionActionSegment", optional=True),
            Sequence("RENAME", "TO", Ref("FunctionNameSegment")),
            Sequence("SET", "SCHEMA", Ref("SchemaReferenceSegment")),
            Sequence(
                "OWNER",
                "TO",
                Ref("RoleSpecificationGrammar"),
            ),
            Sequence(
                Ref.keyword("NO", optional=True),
                "DEPENDS",
                "ON",
                "EXTENSION",
                Ref("ExtensionReferenceSegment"),
            ),
        ),
    )


class AlterFunctionActionSegment(BaseSegment):
    """Alter Function Action Segment.

    https://www.postgresql.org/docs/14/sql-alterfunction.html
    """

    type = "alter_function_action_segment"

    match_grammar = Sequence(
        AnyNumberOf(
            OneOf(
                Sequence("CALLED", "ON", "NULL", "INPUT"),
                Sequence("RETURNS", "NULL", "ON", "NULL", "INPUT"),
                "STRICT",
            ),
            OneOf("IMMUTABLE", "STABLE", "VOLATILE"),
            Sequence(Ref.keyword("NOT", optional=True), "LEAKPROOF"),
            Sequence(
                Ref.keyword("EXTERNAL", optional=True),
                "SECURITY",
                OneOf("DEFINER", "INVOKER"),
            ),
            Sequence("PARALLEL", OneOf("UNSAFE", "RESTRICTED", "SAFE")),
            Sequence("COST", Ref("NumericLiteralSegment")),
            Sequence("ROWS", Ref("NumericLiteralSegment")),
            Sequence("SUPPORT", Ref("ParameterNameSegment")),
            Sequence(
                "SET",
                Ref("ParameterNameSegment"),
                OneOf(
                    Sequence(
                        OneOf("TO", Ref("EqualsSegment")),
                        # The same values as in `SET`.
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
                    Sequence("FROM", "CURRENT"),
                ),
            ),
            Sequence("RESET", OneOf("ALL", Ref("ParameterNameSegment"))),
            min_times=1,
        ),
        Ref.keyword("RESTRICT", optional=True),
    )


class AlterProcedureActionSegment(BaseSegment):
    """Alter Procedure Action Segment.

    https://www.postgresql.org/docs/14/sql-alterprocedure.html
    """

    type = "alter_procedure_action_segment"

    match_grammar = Sequence(
        AnyNumberOf(
            Sequence(
                Ref.keyword("EXTERNAL", optional=True),
                "SECURITY",
                OneOf("DEFINER", "INVOKER"),
            ),
            Sequence(
                "SET",
                Ref("ParameterNameSegment"),
                OneOf(
                    Sequence(
                        OneOf("TO", Ref("EqualsSegment")),
                        # The same values as in `SET`.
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
                    Sequence("FROM", "CURRENT"),
                ),
            ),
            Sequence("RESET", OneOf("ALL", Ref("ParameterNameSegment"))),
            min_times=1,
        ),
        Ref.keyword("RESTRICT", optional=True),
    )


class AlterProcedureStatementSegment(BaseSegment):
    """An `ALTER PROCEDURE` statement.

    https://www.postgresql.org/docs/14/sql-alterprocedure.html
    """

    type = "alter_procedure_statement"

    match_grammar = Sequence(
        "ALTER",
        "PROCEDURE",
        Delimited(
            Sequence(
                Ref("FunctionNameSegment"),
                Ref("FunctionParameterListGrammar", optional=True),
            )
        ),
        OneOf(
            Ref("AlterProcedureActionSegment", optional=True),
            Sequence("RENAME", "TO", Ref("FunctionNameSegment")),
            Sequence("SET", "SCHEMA", Ref("SchemaReferenceSegment")),
            Sequence(
                "OWNER",
                "TO",
                Ref("RoleSpecificationGrammar"),
            ),
            Sequence(
                Ref.keyword("NO", optional=True),
                "DEPENDS",
                "ON",
                "EXTENSION",
                Ref("ExtensionReferenceSegment"),
            ),
        ),
    )


class OffsetClauseSegment(ansi.OffsetClauseSegment):
    """A `OFFSET` clause like in `SELECT`.

    https://www.postgresql.org/docs/current/sql-select.html#SQL-LIMIT
    """

    type = "offset_clause"
    match_grammar: Matchable = Sequence(
        "OFFSET",
        Indent,
        OneOf(
            # Allow a number by itself OR
            Ref("NumericLiteralSegment"),
            # An arbitrary expression
            Ref("ExpressionSegment"),
        ),
        OneOf("ROW", "ROWS", optional=True),
        Dedent,
    )


class LimitClauseSegment(ansi.LimitClauseSegment):
    """A `LIMIT` clause like in `SELECT`.

    The `OFFSET` part takes an optional `ROW` or `ROWS`.
    https://www.postgresql.org/docs/current/sql-select.html#SQL-LIMIT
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
        OneOf(
            Sequence(
                "OFFSET",
                OneOf(
                    # Allow a number by itself OR
                    Ref("NumericLiteralSegment"),
                    # An arbitrary expression
                    Ref("ExpressionSegment"),
                ),
                OneOf("ROW", "ROWS", optional=True),
            ),
            Sequence(
                Ref("CommaSegment"),
                Ref("NumericLiteralSegment"),
            ),
            optional=True,
        ),
        Dedent,
    )


class OrderByClauseSegment(ansi.OrderByClauseSegment):
    """An `ORDER BY` clause.

    Adds PostgreSQL's ``USING operator`` sort option, which selects an
    explicit ordering operator instead of ``ASC``/``DESC``.
    https://www.postgresql.org/docs/current/queries-order.html
    """

    type = "orderby_clause"
    match_grammar: Matchable = Sequence(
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
                OneOf(
                    "ASC",
                    "DESC",
                    # PostgreSQL allows an explicit sort operator, e.g.
                    # `ORDER BY a USING <` or `ORDER BY a USING OPERATOR(schema.<)`.
                    Sequence("USING", Ref("ComparisonOperatorGrammar")),
                    optional=True,
                ),
                Sequence("NULLS", OneOf("FIRST", "LAST"), optional=True),
                Ref("WithFillSegment", optional=True),
            ),
            terminators=[Ref("LimitClauseSegment"), Ref("FrameClauseUnitGrammar")],
        ),
        Dedent,
    )


class CreateProcedureStatementSegment(BaseSegment):
    """A `CREATE PROCEDURE` statement.

    https://www.postgresql.org/docs/14/sql-createprocedure.html

    TODO: Just a basic statement for now, without full syntax.
    based on CreateFunctionStatementSegment without a return type.
    """

    type = "create_procedure_statement"

    match_grammar = Sequence(
        "CREATE",
        Ref("OrReplaceGrammar", optional=True),
        "PROCEDURE",
        Ref("FunctionNameSegment"),
        Ref("FunctionParameterListGrammar"),
        Ref("FunctionDefinitionGrammar"),
    )


class DropProcedureStatementSegment(BaseSegment):
    """A `DROP PROCEDURE` statement.

    https://www.postgresql.org/docs/11/sql-dropprocedure.html
    """

    type = "drop_procedure_statement"

    match_grammar = Sequence(
        "DROP",
        "PROCEDURE",
        Ref("IfExistsGrammar", optional=True),
        Delimited(
            Sequence(
                Ref("FunctionNameSegment"),
                Ref("FunctionParameterListGrammar", optional=True),
            ),
        ),
        OneOf(
            "CASCADE",
            "RESTRICT",
            optional=True,
        ),
    )


class AlterRoutineStatementSegment(BaseSegment):
    """An `ALTER ROUTINE` statement.

    https://www.postgresql.org/docs/current/sql-alterroutine.html
    """

    type = "alter_routine_statement"
    match_grammar = Sequence(
        "ALTER",
        "ROUTINE",
        Ref("FunctionNameSegment"),
        Ref("FunctionParameterListGrammar", optional=True),
        OneOf(
            # PostgreSQL takes the actions of `ALTER FUNCTION` here, and rejects
            # the ones a procedure doesn't have when the routine is a procedure.
            Ref("AlterFunctionActionSegment"),
            Sequence("RENAME", "TO", Ref("FunctionNameSegment")),
            Sequence(
                "OWNER",
                "TO",
                Ref("RoleSpecificationGrammar"),
            ),
            Sequence("SET", "SCHEMA", Ref("SchemaReferenceSegment")),
            Sequence(
                Ref.keyword("NO", optional=True),
                "DEPENDS",
                "ON",
                "EXTENSION",
                Ref("ExtensionReferenceSegment"),
            ),
        ),
    )


class DropRoutineStatementSegment(BaseSegment):
    """A `DROP ROUTINE` statement.

    https://www.postgresql.org/docs/current/sql-droproutine.html
    """

    type = "drop_routine_statement"
    match_grammar = Sequence(
        "DROP",
        "ROUTINE",
        Ref("IfExistsGrammar", optional=True),
        Delimited(
            Sequence(
                Ref("FunctionNameSegment"),
                Ref("FunctionParameterListGrammar", optional=True),
            ),
        ),
        Ref("DropBehaviorGrammar", optional=True),
    )


class WellKnownTextGeometrySegment(BaseSegment):
    """A Data Type Segment to identify Well Known Text Geometric Data Types.

    As specified in https://postgis.net/stuff/postgis-3.1.pdf

    This approach is to maximise 'accepted code' for the parser, rather than be overly
    restrictive.
    """

    type = "wkt_geometry_type"

    _geometry_type_keywords = [x[0] for x in postgres_postgis_datatype_keywords]

    match_grammar = OneOf(
        Sequence(
            OneOf(*_geometry_type_keywords),
            Bracketed(
                Delimited(
                    OptionallyBracketed(Delimited(Ref("SimpleGeometryGrammar"))),
                    # 2D Arrays of coordinates - to specify surfaces
                    Bracketed(
                        Delimited(Bracketed(Delimited(Ref("SimpleGeometryGrammar"))))
                    ),
                    Ref("WellKnownTextGeometrySegment"),
                )
            ),
        ),
        Sequence(
            OneOf("GEOMETRY", "GEOGRAPHY"),
            Bracketed(
                Sequence(
                    OneOf(*_geometry_type_keywords, "GEOMETRY", "GEOGRAPHY"),
                    Sequence(
                        Ref("CommaSegment"),
                        Ref("NumericLiteralSegment"),
                        optional=True,
                    ),
                ),
            ),
        ),
    )


class SemiStructuredAccessorSegment(BaseSegment):
    """A semi-structured data accessor segment."""

    type = "semi_structured_expression"
    match_grammar = Sequence(
        Ref("DotSegment"),
        Ref("SingleIdentifierGrammar"),
        Ref("ArrayAccessorSegment", optional=True),
        AnyNumberOf(
            Sequence(
                Ref("DotSegment"),
                Ref("SingleIdentifierGrammar"),
                allow_gaps=True,
            ),
            Ref("ArrayAccessorSegment", optional=True),
            allow_gaps=True,
        ),
        allow_gaps=True,
    )


class JsonTableColumnDefinitionSegment(BaseSegment):
    """A column definition in a JSON_TABLE COLUMNS clause.

    Column names describe the shape of the table produced by JSON_TABLE; they
    are not references to columns of an outer table, so they are modelled as
    identifiers rather than column references.

    https://www.postgresql.org/docs/17/functions-json.html#FUNCTIONS-SQLJSON-TABLE
    """

    type = "json_table_column_definition"

    _path_clause = Sequence("PATH", Ref("QuotedLiteralSegment"), optional=True)

    match_grammar: Matchable = OneOf(
        # name FOR ORDINALITY
        Sequence(
            Ref("SingleIdentifierGrammar"),
            "FOR",
            "ORDINALITY",
        ),
        # name type [FORMAT JSON] [PATH path] [wrapper] [quotes]
        #     [behaviour ON EMPTY] [behaviour ON ERROR]
        Sequence(
            Ref("SingleIdentifierGrammar"),
            Ref("DatatypeSegment"),
            Ref("JsonFormatClauseGrammar", optional=True),
            _path_clause,
            Ref("JsonWrapperClauseGrammar", optional=True),
            Ref("JsonQuotesClauseGrammar", optional=True),
            Sequence(Ref("JsonBehaviourGrammar"), "ON", "EMPTY", optional=True),
            Sequence(Ref("JsonBehaviourGrammar"), "ON", "ERROR", optional=True),
        ),
        # name type EXISTS [PATH path] [behaviour ON ERROR]
        Sequence(
            Ref("SingleIdentifierGrammar"),
            Ref("DatatypeSegment"),
            "EXISTS",
            _path_clause,
            Sequence(Ref("JsonBehaviourGrammar"), "ON", "ERROR", optional=True),
        ),
        # NESTED [PATH] path [AS name] COLUMNS (...)
        Sequence(
            "NESTED",
            Ref.keyword("PATH", optional=True),
            Ref("QuotedLiteralSegment"),
            Sequence("AS", Ref("SingleIdentifierGrammar"), optional=True),
            Ref("JsonTableColumnsClauseSegment"),
        ),
    )


class JsonTableColumnsClauseSegment(BaseSegment):
    """The COLUMNS clause in a JSON_TABLE function.

    https://www.postgresql.org/docs/17/functions-json.html#FUNCTIONS-SQLJSON-TABLE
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

    https://www.postgresql.org/docs/17/functions-json.html#FUNCTIONS-SQLJSON-TABLE
    """

    type = "function_contents"
    match_grammar: Matchable = Bracketed(
        Ref("JsonValueExpressionGrammar"),
        Ref("CommaSegment"),
        Ref("QuotedLiteralSegment"),
        Sequence("AS", Ref("SingleIdentifierGrammar"), optional=True),
        Ref("JsonPassingClauseGrammar", optional=True),
        Ref("JsonTableColumnsClauseSegment"),
        Sequence(Ref("JsonBehaviourGrammar"), "ON", "ERROR", optional=True),
    )


class JsonTableFunctionNameSegment(BaseSegment):
    """JSON_TABLE function name segment.

    Need to specify as type function_name so that linting rules identify it properly.
    """

    type = "function_name"
    match_grammar: Matchable = StringParser(
        "JSON_TABLE", WordSegment, type="function_name_identifier"
    )


class JsonQueryFunctionContentsSegment(BaseSegment):
    """JSON_EXISTS, JSON_QUERY and JSON_VALUE function contents.

    The three functions share one permissive grammar; PostgreSQL rejects
    clauses that don't apply to a given function at analysis time.

    https://www.postgresql.org/docs/17/functions-json.html#FUNCTIONS-SQLJSON-QUERYING
    """

    type = "function_contents"
    match_grammar: Matchable = Bracketed(
        Ref("JsonValueExpressionGrammar"),
        Ref("CommaSegment"),
        Ref("ExpressionSegment"),
        Ref("JsonPassingClauseGrammar", optional=True),
        Ref("JsonReturningClauseGrammar", optional=True),
        Ref("JsonWrapperClauseGrammar", optional=True),
        Ref("JsonQuotesClauseGrammar", optional=True),
        Sequence(Ref("JsonBehaviourGrammar"), "ON", "EMPTY", optional=True),
        Sequence(Ref("JsonBehaviourGrammar"), "ON", "ERROR", optional=True),
    )


class JsonQueryFunctionNameSegment(BaseSegment):
    """JSON_EXISTS, JSON_QUERY and JSON_VALUE function name segment.

    Need to specify as type function_name so that linting rules identify it properly.
    """

    type = "function_name"
    match_grammar: Matchable = OneOf(
        StringParser("JSON_EXISTS", WordSegment, type="function_name_identifier"),
        StringParser("JSON_QUERY", WordSegment, type="function_name_identifier"),
        StringParser("JSON_VALUE", WordSegment, type="function_name_identifier"),
    )


class FunctionSegment(ansi.FunctionSegment):
    """A scalar or aggregate function, with SQL/JSON query function support."""

    match_grammar = ansi.FunctionSegment.match_grammar.copy(
        insert=[
            Sequence(
                Ref("JsonTableFunctionNameSegment"),
                Ref("JsonTableFunctionContentsSegment"),
            ),
            Sequence(
                Ref("JsonQueryFunctionNameSegment"),
                Ref("JsonQueryFunctionContentsSegment"),
            ),
        ],
        at=0,
    )


class FunctionDefinitionGrammar(ansi.FunctionDefinitionGrammar):
    """This is the body of a `CREATE FUNCTION AS` statement.

    https://www.postgresql.org/docs/13/sql-createfunction.html
    """

    match_grammar = Sequence(
        AnyNumberOf(
            Ref("LanguageClauseSegment"),
            Sequence("TRANSFORM", "FOR", "TYPE", Ref("ParameterNameSegment")),
            Ref.keyword("WINDOW"),
            OneOf("IMMUTABLE", "STABLE", "VOLATILE"),
            Sequence(Ref.keyword("NOT", optional=True), "LEAKPROOF"),
            OneOf(
                Sequence("CALLED", "ON", "NULL", "INPUT"),
                Sequence("RETURNS", "NULL", "ON", "NULL", "INPUT"),
                "STRICT",
            ),
            Sequence(
                Ref.keyword("EXTERNAL", optional=True),
                "SECURITY",
                OneOf("INVOKER", "DEFINER"),
            ),
            Sequence("PARALLEL", OneOf("UNSAFE", "RESTRICTED", "SAFE")),
            Sequence("COST", Ref("NumericLiteralSegment")),
            Sequence("ROWS", Ref("NumericLiteralSegment")),
            Sequence("SUPPORT", Ref("ParameterNameSegment")),
            Sequence(
                "SET",
                Ref("ParameterNameSegment"),
                OneOf(
                    Sequence(
                        OneOf("TO", Ref("EqualsSegment")),
                        Delimited(
                            OneOf(
                                Ref("ParameterNameSegment"),
                                Ref("LiteralGrammar"),
                            ),
                        ),
                    ),
                    Sequence("FROM", "CURRENT"),
                ),
            ),
            Sequence(
                "AS",
                OneOf(
                    Ref("QuotedLiteralSegment"),
                    Sequence(
                        Ref("QuotedLiteralSegment"),
                        Ref("CommaSegment"),
                        Ref("QuotedLiteralSegment"),
                    ),
                ),
            ),
            Sequence(
                "RETURN",
                Ref("ExpressionSegment"),
            ),
            Sequence(
                "BEGIN",
                "ATOMIC",
                Indent,
                AnyNumberOf(
                    Sequence(
                        Ref("InsertStatementSegment"),
                        Ref("SemicolonSegment"),
                    ),
                    Sequence(
                        Ref("UpdateStatementSegment"),
                        Ref("SemicolonSegment"),
                    ),
                    Sequence(
                        OneOf(
                            Ref("WithCompoundStatementSegment"),
                            Ref("SetExpressionSegment"),
                            Ref("SelectStatementSegment"),
                        ),
                        Ref("SemicolonSegment"),
                    ),
                    Sequence(
                        "RETURN",
                        Ref("ExpressionSegment"),
                        Ref("SemicolonSegment"),
                    ),
                ),
                Dedent,
                "END",
            ),
        ),
        Sequence(
            "WITH",
            Bracketed(Delimited(Ref("ParameterNameSegment"))),
            optional=True,
        ),
    )


class IntoClauseSegment(BaseSegment):
    """Into Clause Segment.

    As specified in https://www.postgresql.org/docs/14/sql-selectinto.html
    """

    type = "into_clause"

    match_grammar = Sequence(
        "INTO",
        OneOf("TEMPORARY", "TEMP", "UNLOGGED", optional=True),
        Ref.keyword("TABLE", optional=True),
        Indent,
        Ref("TableReferenceSegment"),
        Dedent,
    )


class ForClauseSegment(BaseSegment):
    """`FOR ...` clause in `SELECT` statements.

    As specified in
    https://www.postgresql.org/docs/current/sql-select.html#SQL-FOR-UPDATE-SHARE.
    """

    type = "for_clause"

    match_grammar = Sequence(
        "FOR",
        OneOf(
            "UPDATE",
            Sequence("NO", "KEY", "UPDATE"),
            "SHARE",
            Sequence("KEY", "SHARE"),
        ),
        Sequence(
            "OF",
            Indent,
            Delimited(
                Ref("TableReferenceSegment"),
            ),
            Dedent,
            optional=True,
        ),
        OneOf(
            "NOWAIT",
            Sequence("SKIP", "LOCKED"),
            optional=True,
        ),
    )


class UnorderedSelectStatementSegment(ansi.UnorderedSelectStatementSegment):
    """Overrides ANSI Statement, to allow for SELECT INTO statements."""

    match_grammar = ansi.UnorderedSelectStatementSegment.match_grammar.copy(
        insert=[
            Ref("IntoClauseSegment", optional=True),
        ],
        before=Ref("FromClauseSegment", optional=True),
        terminators=[
            Sequence("WITH", Ref.keyword("NO", optional=True), "DATA"),
            Sequence("ON", "CONFLICT"),
            Ref.keyword("RETURNING"),
            Ref("WithCheckOptionSegment"),
            Ref("MetaCommandQueryBufferSegment"),
        ],
    )


class SelectStatementSegment(ansi.SelectStatementSegment):
    """Overrides ANSI as the parse grammar copy needs to be reapplied.

    As per https://www.postgresql.org/docs/current/sql-select.html
    """

    # Inherit most of the parse grammar from the unordered version.
    match_grammar: Matchable = UnorderedSelectStatementSegment.match_grammar.copy(
        insert=[
            Ref("NamedWindowSegment", optional=True),
            Ref("OrderByClauseSegment", optional=True),
            Ref("LimitClauseSegment", optional=True),
            Ref("OffsetClauseSegment", optional=True),
            Ref("FetchClauseSegment", optional=True),
            Ref("ForClauseSegment", optional=True),
        ],
        replace_terminators=True,
        terminators=[
            Ref("SetOperatorSegment"),
            Ref("WithNoSchemaBindingClauseSegment"),
            Ref("WithDataClauseSegment"),
            Sequence("ON", "CONFLICT"),
            Ref.keyword("RETURNING"),
            Ref("WithCheckOptionSegment"),
            Ref("MetaCommandQueryBufferSegment"),
        ],
    )


class SelectClauseSegment(ansi.SelectClauseSegment):
    """Overrides ANSI to allow INTO as a terminator."""

    match_grammar = Sequence(
        "SELECT",
        Ref("SelectClauseModifierSegment", optional=True),
        Indent,
        Delimited(
            Ref("SelectClauseElementSegment"),
            # In Postgres you don't need an element so make it optional
            optional=True,
            allow_trailing=True,
        ),
        Dedent,
        terminators=[
            "INTO",
            Ref(
                "FromKeywordSegment",
                exclude=is_distinct_from_lookbehind,
            ),
            "WHERE",
            Sequence("ORDER", "BY"),
            Sequence("ON", "CONFLICT"),
            "LIMIT",
            "RETURNING",
            Ref("SetOperatorSegment"),
            Sequence("WITH", Ref.keyword("NO", optional=True), "DATA"),
            Ref("WithCheckOptionSegment"),
            Ref("MetaCommandQueryBufferSegment"),
        ],
        parse_mode=ParseMode.GREEDY_ONCE_STARTED,
    )


class SelectClauseModifierSegment(ansi.SelectClauseModifierSegment):
    """Things that come after SELECT but before the columns."""

    match_grammar = OneOf(
        Sequence(
            "DISTINCT",
            Sequence(
                "ON",
                Bracketed(Delimited(Ref("ExpressionSegment"))),
                optional=True,
            ),
        ),
        "ALL",
    )


class WithinGroupClauseSegment(BaseSegment):
    """An WITHIN GROUP clause for window functions.

    https://www.postgresql.org/docs/current/functions-aggregate.html.
    """

    type = "withingroup_clause"
    match_grammar = Sequence(
        "WITHIN",
        "GROUP",
        Bracketed(Ref("OrderByClauseSegment", optional=True)),
    )


class GroupByClauseSegment(BaseSegment):
    """A `GROUP BY` clause like in `SELECT`.

    https://www.postgresql.org/docs/current/sql-select.html#SQL-GROUPBY
    """

    type = "groupby_clause"
    match_grammar = Sequence(
        "GROUP",
        "BY",
        # Set quantifier for grouping sets, e.g. `GROUP BY DISTINCT ROLLUP (a, b)`
        OneOf("ALL", "DISTINCT", optional=True),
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
                Bracketed(),  # Allows empty parentheses
            ),
            terminators=[
                Sequence("ORDER", "BY"),
                "LIMIT",
                "HAVING",
                "QUALIFY",
                "WINDOW",
                Ref("SetOperatorSegment"),
            ],
        ),
        Dedent,
    )


class CompositeValueExpansionSegment(BaseSegment):
    """A PostgreSQL-specific composite value expansion segment.

    This handles the PostgreSQL syntax where you can expand all columns
    from a composite-valued expression using the .* syntax. This feature
    is commonly used with set-returning functions that return composite types.

    The expansion operator (.*) takes a bracketed expression that evaluates
    to a composite value and expands it into its constituent columns.

    Examples:
        (JSONB_EACH_TEXT(config)).*       -- Expand JSON key-value pairs
        (myfunc(x)).*                     -- Expand function result columns
        (composite_column).*              -- Expand any composite column

    See: https://www.postgresql.org/docs/current/rowtypes.html
    """

    type = "composite_value_expansion"

    match_grammar = Sequence(
        # A bracketed expression that evaluates to a composite value
        # This can be a function call, column reference, or any expression
        # that returns a composite value in PostgreSQL
        Bracketed(Ref("ExpressionSegment")),
        Ref("DotSegment"),
        Ref("StarSegment"),
    )


class CreateRoleStatementSegment(ansi.CreateRoleStatementSegment):
    """A `CREATE ROLE` statement.

    As per:
    https://www.postgresql.org/docs/current/sql-createrole.html
    """

    type = "create_role_statement"

    match_grammar = Sequence(
        "CREATE",
        OneOf("ROLE", "USER"),
        Ref("RoleReferenceSegment"),
        Sequence(
            Ref.keyword("WITH", optional=True),
            AnySetOf(
                OneOf("SUPERUSER", "NOSUPERUSER"),
                OneOf("CREATEDB", "NOCREATEDB"),
                OneOf("CREATEROLE", "NOCREATEROLE"),
                OneOf("INHERIT", "NOINHERIT"),
                OneOf("LOGIN", "NOLOGIN"),
                OneOf("REPLICATION", "NOREPLICATION"),
                OneOf("BYPASSRLS", "NOBYPASSRLS"),
                Sequence("CONNECTION", "LIMIT", Ref("NumericLiteralSegment")),
                Sequence(
                    Ref.keyword("ENCRYPTED", optional=True),
                    "PASSWORD",
                    OneOf(Ref("QuotedLiteralSegment"), "NULL"),
                ),
                Sequence("VALID", "UNTIL", Ref("QuotedLiteralSegment")),
                Sequence("IN", "ROLE", Delimited(Ref("RoleReferenceSegment"))),
                Sequence("IN", "GROUP", Delimited(Ref("RoleReferenceSegment"))),
                Sequence("ROLE", Delimited(Ref("RoleReferenceSegment"))),
                Sequence("ADMIN", Delimited(Ref("RoleReferenceSegment"))),
                Sequence("USER", Delimited(Ref("RoleReferenceSegment"))),
                Sequence("SYSID", Ref("NumericLiteralSegment")),
            ),
            optional=True,
        ),
    )


class AlterRoleStatementSegment(BaseSegment):
    """An `ALTER ROLE` statement.

    As per:
    https://www.postgresql.org/docs/current/sql-alterrole.html
    """

    type = "alter_role_statement"

    match_grammar = Sequence(
        "ALTER",
        OneOf("ROLE", "USER"),
        OneOf(
            # role_specification
            Sequence(
                Ref("RoleSpecificationGrammar"),
                Ref.keyword("WITH", optional=True),
                AnySetOf(
                    OneOf("SUPERUSER", "NOSUPERUSER"),
                    OneOf("CREATEDB", "NOCREATEDB"),
                    OneOf("CREATEROLE", "NOCREATEROLE"),
                    OneOf("INHERIT", "NOINHERIT"),
                    OneOf("LOGIN", "NOLOGIN"),
                    OneOf("REPLICATION", "NOREPLICATION"),
                    OneOf("BYPASSRLS", "NOBYPASSRLS"),
                    Sequence("CONNECTION", "LIMIT", Ref("NumericLiteralSegment")),
                    Sequence(
                        Ref.keyword("ENCRYPTED", optional=True),
                        "PASSWORD",
                        OneOf(Ref("QuotedLiteralSegment"), "NULL"),
                    ),
                    Sequence("VALID", "UNTIL", Ref("QuotedLiteralSegment")),
                ),
            ),
            # name only
            Sequence(
                Ref("RoleReferenceSegment"),
                Sequence("RENAME", "TO", Ref("RoleReferenceSegment")),
            ),
            # role_specification | all
            Sequence(
                OneOf("ALL", Ref("RoleSpecificationGrammar")),
                Sequence(
                    "IN",
                    "DATABASE",
                    Ref("DatabaseReferenceSegment"),
                    optional=True,
                ),
                OneOf(
                    Sequence(
                        "SET",
                        Ref("ParameterNameSegment"),
                        OneOf(
                            Sequence(
                                OneOf("TO", Ref("EqualsSegment")),
                                OneOf(
                                    "DEFAULT",
                                    Delimited(
                                        Ref("LiteralGrammar"),
                                        Ref("NakedIdentifierSegment"),
                                        # https://github.com/postgres/postgres/blob/4380c2509d51febad34e1fac0cfaeb98aaa716c5/src/backend/parser/gram.y#L1810-L1815
                                        Ref("OnKeywordAsIdentifierSegment"),
                                    ),
                                ),
                            ),
                            Sequence(
                                "FROM",
                                "CURRENT",
                            ),
                        ),
                    ),
                    Sequence("RESET", OneOf(Ref("ParameterNameSegment"), "ALL")),
                ),
            ),
        ),
    )


class AlterGroupStatementSegment(BaseSegment):
    """An `ALTER GROUP` statement.

    https://www.postgresql.org/docs/current/sql-altergroup.html
    """

    # As in Redshift, which has its own version.
    type = "alter_group"

    match_grammar = Sequence(
        "ALTER",
        "GROUP",
        Ref("RoleSpecificationGrammar"),
        OneOf(
            Sequence(
                OneOf("ADD", "DROP"),
                "USER",
                Delimited(Ref("RoleReferenceSegment")),
            ),
            Sequence("RENAME", "TO", Ref("RoleReferenceSegment")),
        ),
    )


class DropRoleStatementSegment(ansi.DropRoleStatementSegment):
    """A `DROP ROLE` or `DROP GROUP` statement.

    `DROP GROUP` is an alias for `DROP ROLE`.

    https://www.postgresql.org/docs/current/sql-droprole.html
    https://www.postgresql.org/docs/current/sql-dropgroup.html
    """

    match_grammar = Sequence(
        "DROP",
        OneOf("ROLE", "GROUP"),
        Ref("IfExistsGrammar", optional=True),
        Delimited(Ref("SingleIdentifierGrammar")),
    )


class DropUserStatementSegment(ansi.DropUserStatementSegment):
    """A `DROP USER` statement, an alias for `DROP ROLE`.

    https://www.postgresql.org/docs/current/sql-dropuser.html
    """

    match_grammar = Sequence(
        "DROP",
        "USER",
        Ref("IfExistsGrammar", optional=True),
        Delimited(Ref("RoleReferenceSegment")),
    )


class ExplainStatementSegment(ansi.ExplainStatementSegment):
    """An `Explain` statement.

    EXPLAIN [ ( option [, ...] ) ] statement
    EXPLAIN [ ANALYZE ] [ VERBOSE ] statement

    where statement is any SELECT, INSERT, UPDATE, DELETE, MERGE, VALUES, EXECUTE,
    DECLARE, CREATE TABLE AS, or CREATE MATERIALIZED VIEW AS statement.

    https://www.postgresql.org/docs/current/sql-explain.html
    """

    explainable_stmt = ansi.ExplainStatementSegment.explainable_stmt.copy(
        insert=[
            Ref("ExecuteStatementSegment"),
            Ref("DeclareStatementSegment"),
            Ref("CreateTableAsStatementSegment"),
            Ref("CreateMaterializedViewStatementSegment"),
        ],
    )

    match_grammar = Sequence(
        "EXPLAIN",
        OneOf(
            Sequence(
                OneOf(
                    "ANALYZE",
                    "ANALYSE",
                    optional=True,
                ),
                Ref.keyword("VERBOSE", optional=True),
            ),
            Bracketed(Delimited(Ref("ExplainOptionSegment"))),
            optional=True,
        ),
        explainable_stmt,
    )


class ExplainOptionSegment(BaseSegment):
    """An `Explain` statement option.

    ANALYZE [ boolean ]
    VERBOSE [ boolean ]
    COSTS [ boolean ]
    SETTINGS [ boolean ]
    GENERIC_PLAN [ boolean ]
    BUFFERS [ boolean ]
    SERIALIZE [ { NONE | TEXT | BINARY } ]
    WAL [ boolean ]
    TIMING [ boolean ]
    SUMMARY [ boolean ]
    MEMORY [ boolean ]
    FORMAT { TEXT | XML | JSON | YAML }

    https://www.postgresql.org/docs/17/sql-explain.html
    """

    type = "explain_option"

    match_grammar = OneOf(
        Sequence(
            OneOf(
                "ANALYZE",
                "ANALYSE",
                "VERBOSE",
                "COSTS",
                "SETTINGS",
                "GENERIC_PLAN",
                "BUFFERS",
                "WAL",
                "TIMING",
                "SUMMARY",
                "MEMORY",
            ),
            Ref("OptionBooleanGrammar", optional=True),
        ),
        Sequence(
            "SERIALIZE",
            OneOf("NONE", "TEXT", "BINARY", optional=True),
        ),
        Sequence(
            "FORMAT",
            OneOf("TEXT", "XML", "JSON", "YAML"),
        ),
    )


class SecurityLabelStatementSegment(BaseSegment):
    """A `SECURITY LABEL` statement.

    https://www.postgresql.org/docs/current/sql-security-label.html
    """

    type = "security_label_statement"

    match_grammar = Sequence(
        "SECURITY",
        "LABEL",
        # Optional FOR provider clause
        Sequence(
            "FOR",
            Ref("ObjectReferenceSegment"),
            optional=True,
        ),
        "ON",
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
                "AGGREGATE",
                Ref("FunctionNameSegment"),
                Bracketed(
                    Ref("FunctionParameterListGrammar", optional=True),
                ),
            ),
            Sequence(
                "DATABASE",
                Ref("DatabaseReferenceSegment"),
            ),
            Sequence(
                "DOMAIN",
                Ref("ObjectReferenceSegment"),
            ),
            Sequence(
                "EVENT",
                "TRIGGER",
                Ref("ObjectReferenceSegment"),
            ),
            Sequence(
                "FOREIGN",
                "TABLE",
                Ref("TableReferenceSegment"),
            ),
            Sequence(
                "FUNCTION",
                Ref("FunctionNameSegment"),
                OptionallyBracketed(
                    Ref("FunctionParameterGrammar", optional=True),
                ),
            ),
            Sequence(
                "LARGE",
                "OBJECT",
                Ref("NumericLiteralSegment"),
            ),
            Sequence(
                "MATERIALIZED",
                "VIEW",
                Ref("TableReferenceSegment"),
            ),
            Sequence(
                Ref.keyword("PROCEDURAL", optional=True),
                "LANGUAGE",
                Ref("ObjectReferenceSegment"),
            ),
            Sequence(
                "PROCEDURE",
                Ref("FunctionNameSegment"),
                OptionallyBracketed(
                    Ref("FunctionParameterGrammar", optional=True),
                ),
            ),
            Sequence(
                "PUBLICATION",
                Ref("ObjectReferenceSegment"),
            ),
            Sequence(
                "ROLE",
                Ref("RoleReferenceSegment"),
            ),
            Sequence(
                "ROUTINE",
                Ref("FunctionNameSegment"),
                OptionallyBracketed(
                    Ref("FunctionParameterGrammar", optional=True),
                ),
            ),
            Sequence(
                "SCHEMA",
                Ref("SchemaReferenceSegment"),
            ),
            Sequence(
                "SEQUENCE",
                Ref("ObjectReferenceSegment"),
            ),
            Sequence(
                "SUBSCRIPTION",
                Ref("ObjectReferenceSegment"),
            ),
            Sequence(
                "TABLESPACE",
                Ref("ObjectReferenceSegment"),
            ),
            Sequence(
                "TYPE",
                Ref("ObjectReferenceSegment"),
            ),
            Sequence(
                "VIEW",
                Ref("TableReferenceSegment"),
            ),
        ),
        "IS",
        OneOf(
            Ref("QuotedLiteralSegment"),
            "NULL",
        ),
    )


class CreateSchemaStatementSegment(ansi.CreateSchemaStatementSegment):
    """A `CREATE SCHEMA` statement.

    https://www.postgresql.org/docs/15/sql-createschema.html
    https://github.com/postgres/postgres/blob/4380c2509d51febad34e1fac0cfaeb98aaa716c5/src/backend/parser/gram.y#L1493
    """

    match_grammar: Matchable = Sequence(
        "CREATE",
        "SCHEMA",
        Ref("IfNotExistsGrammar", optional=True),
        OneOf(
            Sequence(
                # schema name defaults to role if not provided
                Ref("SchemaReferenceSegment", optional=True),
                "AUTHORIZATION",
                Ref("RoleReferenceSegment"),
            ),
            Ref("SchemaReferenceSegment"),
        ),
    )


class CreateTableStatementSegment(ansi.CreateTableStatementSegment):
    """A `CREATE TABLE` statement.

    As specified in https://www.postgresql.org/docs/13/sql-createtable.html
    """

    match_grammar = Sequence(
        "CREATE",
        OneOf(
            Sequence(
                OneOf("GLOBAL", "LOCAL", optional=True),
                Ref("TemporaryGrammar", optional=True),
            ),
            "UNLOGGED",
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
                            Ref("ColumnDefinitionSegment"),
                            Ref("TableConstraintSegment"),
                            Sequence(
                                "LIKE",
                                Ref("TableReferenceSegment"),
                                AnyNumberOf(Ref("LikeOptionSegment"), optional=True),
                            ),
                        ),
                        optional=True,
                    )
                ),
                Sequence(
                    "INHERITS",
                    Bracketed(Delimited(Ref("TableReferenceSegment"))),
                    optional=True,
                ),
            ),
            # Create OF syntax:
            Sequence(
                "OF",
                Ref("ParameterNameSegment"),
                Bracketed(
                    Delimited(
                        Sequence(
                            Ref("ColumnReferenceSegment"),
                            Sequence("WITH", "OPTIONS", optional=True),
                            AnyNumberOf(Ref("ColumnConstraintSegment")),
                        ),
                        Ref("TableConstraintSegment"),
                    ),
                    optional=True,
                ),
            ),
            # Create PARTITION OF syntax
            Sequence(
                "PARTITION",
                "OF",
                Ref("TableReferenceSegment"),
                Bracketed(
                    Delimited(
                        Sequence(
                            Ref("ColumnReferenceSegment"),
                            Sequence("WITH", "OPTIONS", optional=True),
                            AnyNumberOf(Ref("ColumnConstraintSegment")),
                        ),
                        Ref("TableConstraintSegment"),
                    ),
                    optional=True,
                ),
                OneOf(
                    Sequence("FOR", "VALUES", Ref("PartitionBoundSpecSegment")),
                    "DEFAULT",
                ),
            ),
        ),
        AnyNumberOf(
            Sequence(
                "PARTITION",
                "BY",
                OneOf("RANGE", "LIST", "HASH"),
                Bracketed(
                    AnyNumberOf(
                        Delimited(
                            Sequence(
                                OneOf(
                                    Ref("ColumnReferenceSegment"),
                                    Ref("FunctionSegment"),
                                ),
                                AnyNumberOf(
                                    Sequence(
                                        "COLLATE",
                                        Ref("CollationReferenceSegment"),
                                        optional=True,
                                    ),
                                    Ref("ParameterNameSegment", optional=True),
                                ),
                            ),
                        )
                    )
                ),
            ),
            Sequence("USING", Ref("ParameterNameSegment")),
            OneOf(
                Sequence("WITH", Ref("RelationOptionsSegment")),
                Sequence("WITHOUT", "OIDS"),
            ),
            Sequence(
                "ON",
                "COMMIT",
                OneOf(Sequence("PRESERVE", "ROWS"), Sequence("DELETE", "ROWS"), "DROP"),
            ),
            Sequence("TABLESPACE", Ref("TablespaceReferenceSegment")),
        ),
    )


class CreateTableAsStatementSegment(BaseSegment):
    """A `CREATE TABLE AS` statement.

    As specified in https://www.postgresql.org/docs/13/sql-createtableas.html
    """

    type = "create_table_as_statement"

    match_grammar = Sequence(
        "CREATE",
        OneOf(
            Sequence(
                OneOf("GLOBAL", "LOCAL", optional=True),
                Ref("TemporaryGrammar"),
            ),
            "UNLOGGED",
            optional=True,
        ),
        "TABLE",
        Ref("IfNotExistsGrammar", optional=True),
        Ref("TableReferenceSegment"),
        AnyNumberOf(
            Bracketed(
                Delimited(Ref("ColumnReferenceSegment")),
                optional=True,
            ),
            Sequence("USING", Ref("ParameterNameSegment"), optional=True),
            OneOf(
                Sequence(
                    "WITH",
                    Bracketed(
                        Delimited(
                            Sequence(
                                Ref("ParameterNameSegment"),
                                Sequence(
                                    Ref("EqualsSegment"),
                                    OneOf(
                                        Ref("LiteralGrammar"),
                                        Ref("NakedIdentifierSegment"),
                                    ),
                                    optional=True,
                                ),
                            )
                        )
                    ),
                ),
                Sequence("WITHOUT", "OIDS"),
                optional=True,
            ),
            Sequence(
                "ON",
                "COMMIT",
                OneOf(Sequence("PRESERVE", "ROWS"), Sequence("DELETE", "ROWS"), "DROP"),
                optional=True,
            ),
            Sequence("TABLESPACE", Ref("TablespaceReferenceSegment"), optional=True),
        ),
        "AS",
        OneOf(
            OptionallyBracketed(Ref("SelectableGrammar")),
            Ref("ValuesClauseSegment"),
            OptionallyBracketed(Sequence("EXECUTE", Ref("FunctionSegment"))),
        ),
        Ref("WithDataClauseSegment", optional=True),
    )


class AlterTableStatementSegment(ansi.AlterTableStatementSegment):
    """An `ALTER TABLE` statement.

    Matches the definition in https://www.postgresql.org/docs/13/sql-altertable.html
    """

    match_grammar = Sequence(
        "ALTER",
        "TABLE",
        OneOf(
            Sequence(
                Ref("IfExistsGrammar", optional=True),
                Ref.keyword("ONLY", optional=True),
                Ref("TableReferenceSegment"),
                Ref("StarSegment", optional=True),
                OneOf(
                    Delimited(Ref("AlterTableActionSegment")),
                    Sequence(
                        "RENAME",
                        Ref.keyword("COLUMN", optional=True),
                        Ref("ColumnReferenceSegment"),
                        "TO",
                        Ref("ColumnReferenceSegment"),
                    ),
                    Sequence(
                        "RENAME",
                        "CONSTRAINT",
                        Ref("ParameterNameSegment"),
                        "TO",
                        Ref("ParameterNameSegment"),
                    ),
                ),
            ),
            Sequence(
                Ref("IfExistsGrammar", optional=True),
                Ref.keyword("ONLY", optional=True),
                Ref("TableReferenceSegment"),
                OneOf(
                    Sequence("RENAME", "TO", Ref("TableReferenceSegment")),
                    Sequence("SET", "SCHEMA", Ref("SchemaReferenceSegment")),
                    Sequence(
                        "ATTACH",
                        "PARTITION",
                        Ref("TableReferenceSegment"),
                        OneOf(
                            Sequence("FOR", "VALUES", Ref("PartitionBoundSpecSegment")),
                            "DEFAULT",
                        ),
                    ),
                    Sequence(
                        "DETACH",
                        "PARTITION",
                        Ref("TableReferenceSegment"),
                        Ref.keyword("CONCURRENTLY", optional=True),
                        Ref.keyword("FINALIZE", optional=True),
                    ),
                ),
            ),
            Sequence(
                "ALL",
                "IN",
                "TABLESPACE",
                Ref("TablespaceReferenceSegment"),
                Sequence(
                    "OWNED",
                    "BY",
                    Delimited(Ref("ObjectReferenceSegment")),
                    optional=True,
                ),
                "SET",
                "TABLESPACE",
                Ref("TablespaceReferenceSegment"),
                Ref.keyword("NOWAIT", optional=True),
            ),
        ),
    )


class AlterTableActionSegment(BaseSegment):
    """Alter Table Action Segment.

    https://www.postgresql.org/docs/13/sql-altertable.html
    """

    type = "alter_table_action_segment"

    match_grammar = OneOf(
        Sequence(
            "ADD",
            Ref.keyword("COLUMN", optional=True),
            Ref("IfNotExistsGrammar", optional=True),
            Ref("ColumnReferenceSegment"),
            Ref("DatatypeSegment"),
            Sequence("COLLATE", Ref("CollationReferenceSegment"), optional=True),
            AnyNumberOf(Ref("ColumnConstraintSegment")),
        ),
        Sequence(
            "DROP",
            Ref.keyword("COLUMN", optional=True),
            Ref("IfExistsGrammar", optional=True),
            Ref("ColumnReferenceSegment"),
            Ref("DropBehaviorGrammar", optional=True),
        ),
        Sequence(
            "ALTER",
            Ref.keyword("COLUMN", optional=True),
            Ref("ColumnReferenceSegment"),
            OneOf(
                Sequence(
                    Sequence("SET", "DATA", optional=True),
                    "TYPE",
                    Ref("DatatypeSegment"),
                    Sequence(
                        "COLLATE", Ref("CollationReferenceSegment"), optional=True
                    ),
                    Sequence("USING", OneOf(Ref("ExpressionSegment")), optional=True),
                ),
                Sequence(
                    "SET",
                    "DEFAULT",
                    OneOf(
                        OneOf(
                            Ref("LiteralGrammar"),
                            Ref("FunctionSegment"),
                            Ref("BareFunctionSegment"),
                            Ref("ExpressionSegment"),
                        )
                    ),
                ),
                Sequence("DROP", "DEFAULT"),
                Sequence(OneOf("SET", "DROP", optional=True), "NOT", "NULL"),
                Sequence("DROP", "EXPRESSION", Ref("IfExistsGrammar", optional=True)),
                Sequence(
                    "SET",
                    "EXPRESSION",
                    "AS",
                    Bracketed(Ref("ExpressionSegment")),
                ),
                Sequence(
                    "ADD",
                    "GENERATED",
                    OneOf("ALWAYS", Sequence("BY", "DEFAULT")),
                    "AS",
                    "IDENTITY",
                    Bracketed(
                        AnyNumberOf(Ref("AlterSequenceOptionsSegment")), optional=True
                    ),
                ),
                Sequence(
                    OneOf(
                        Sequence(
                            "SET",
                            "GENERATED",
                            OneOf("ALWAYS", Sequence("BY", "DEFAULT")),
                        ),
                        Sequence("SET", Ref("AlterSequenceOptionsSegment")),
                        Sequence(
                            "RESTART", Sequence("WITH", Ref("NumericLiteralSegment"))
                        ),
                    )
                ),
                Sequence(
                    "DROP",
                    "IDENTITY",
                    Ref("IfExistsGrammar", optional=True),
                ),
                Sequence("SET", "STATISTICS", Ref("StatisticsTargetGrammar")),
                Sequence("SET", Ref("RelationOptionsSegment")),
                # Documentation says you can only provide keys in RESET options, but the
                # actual grammar lets you pass in values too.
                Sequence("RESET", Ref("RelationOptionsSegment")),
                Sequence("SET", "STORAGE", Ref("ColumnStorageModeGrammar")),
                Sequence("SET", "COMPRESSION", Ref("ParameterNameSegment")),
            ),
        ),
        Sequence("ADD", Ref("TableConstraintSegment")),
        Sequence("ADD", Ref("TableConstraintUsingIndexSegment")),
        Sequence(
            "ALTER",
            "CONSTRAINT",
            Ref("ParameterNameSegment"),
            OneOf("DEFERRABLE", Sequence("NOT", "DEFERRABLE"), optional=True),
            OneOf(
                Sequence("INITIALLY", "DEFERRED"),
                Sequence("INITIALLY", "IMMEDIATE"),
                optional=True,
            ),
            # [ ENFORCED | NOT ENFORCED ] (PostgreSQL 18)
            OneOf("ENFORCED", Sequence("NOT", "ENFORCED"), optional=True),
            # [ INHERIT | NO INHERIT ] (PostgreSQL 18)
            OneOf("INHERIT", Sequence("NO", "INHERIT"), optional=True),
        ),
        Sequence("VALIDATE", "CONSTRAINT", Ref("ParameterNameSegment")),
        Sequence(
            "DROP",
            "CONSTRAINT",
            Ref("IfExistsGrammar", optional=True),
            Ref("ParameterNameSegment"),
            Ref("DropBehaviorGrammar", optional=True),
        ),
        Sequence(
            OneOf("ENABLE", "DISABLE"),
            "TRIGGER",
            OneOf(Ref("ParameterNameSegment"), "ALL", "USER"),
        ),
        Sequence(
            "ENABLE", OneOf("REPLICA", "ALWAYS"), "TRIGGER", Ref("ParameterNameSegment")
        ),
        Sequence(
            OneOf(
                "ENABLE",
                "DISABLE",
                Sequence("ENABLE", "REPLICA"),
                Sequence("ENABLE", "ALWAYS"),
            ),
            "RULE",
            Ref("ParameterNameSegment"),
        ),
        Sequence(
            OneOf("DISABLE", "ENABLE", "FORCE", Sequence("NO", "FORCE")),
            "ROW",
            "LEVEL",
            "SECURITY",
        ),
        Sequence("CLUSTER", "ON", Ref("ParameterNameSegment")),
        Sequence("SET", "WITHOUT", OneOf("CLUSTER", "OIDS")),
        Sequence("SET", "TABLESPACE", Ref("TablespaceReferenceSegment")),
        # `SET ACCESS METHOD` was added in PostgreSQL 15, and accepting
        # `DEFAULT` (meaning `default_table_access_method`) in PostgreSQL 17.
        # https://www.postgresql.org/docs/current/sql-altertable.html
        Sequence(
            "SET",
            "ACCESS",
            "METHOD",
            OneOf(Ref("ParameterNameSegment"), "DEFAULT"),
        ),
        Sequence("SET", OneOf("LOGGED", "UNLOGGED")),
        Sequence("SET", Ref("RelationOptionsSegment")),
        # Documentation says you can only provide keys in RESET options, but the
        # actual grammar lets you pass in values too.
        Sequence("RESET", Ref("RelationOptionsSegment")),
        Sequence(
            Ref.keyword("NO", optional=True), "INHERIT", Ref("TableReferenceSegment")
        ),
        Sequence("OF", Ref("ParameterNameSegment")),
        Sequence("NOT", "OF"),
        Sequence(
            "OWNER",
            "TO",
            Ref("RoleSpecificationGrammar"),
        ),
        Sequence(
            "REPLICA",
            "IDENTITY",
            OneOf(
                "DEFAULT",
                Sequence("USING", "INDEX", Ref("IndexReferenceSegment")),
                "FULL",
                "NOTHING",
            ),
        ),
    )


class VersionIdentifierSegment(BaseSegment):
    """A reference to an version."""

    type = "version_identifier"
    # match grammar (don't allow whitespace)
    match_grammar: Matchable = OneOf(
        Ref("QuotedLiteralSegment"),
        Ref("NakedIdentifierSegment"),
    )


class CreateExtensionStatementSegment(BaseSegment):
    """A `CREATE EXTENSION` statement.

    https://www.postgresql.org/docs/9.1/sql-createextension.html
    """

    type = "create_extension_statement"
    match_grammar: Matchable = Sequence(
        "CREATE",
        "EXTENSION",
        Ref("IfNotExistsGrammar", optional=True),
        Ref("ExtensionReferenceSegment"),
        Ref.keyword("WITH", optional=True),
        Sequence("SCHEMA", Ref("SchemaReferenceSegment"), optional=True),
        Sequence("VERSION", Ref("VersionIdentifierSegment"), optional=True),
        Sequence("FROM", Ref("VersionIdentifierSegment"), optional=True),
        Ref.keyword("CASCADE", optional=True),
    )


class DropExtensionStatementSegment(BaseSegment):
    """A `DROP EXTENSION` statement.

    https://www.postgresql.org/docs/14/sql-dropextension.html
    """

    type = "drop_extension_statement"
    match_grammar: Matchable = Sequence(
        "DROP",
        "EXTENSION",
        Ref("IfExistsGrammar", optional=True),
        Ref("ExtensionReferenceSegment"),
        Ref("DropBehaviorGrammar", optional=True),
    )


class AlterExtensionStatementSegment(BaseSegment):
    """An `ALTER EXTENSION` statement.

    https://www.postgresql.org/docs/16/sql-alterextension.html
    """

    type = "alter_extension_statement"
    match_grammar: Matchable = Sequence(
        "ALTER",
        "EXTENSION",
        Ref("ExtensionReferenceSegment"),
        OneOf(
            Sequence(
                "UPDATE",
                Sequence(
                    "TO",
                    Ref("LiteralGrammar"),
                    optional=True,
                ),
            ),
            Sequence(
                "SET",
                "SCHEMA",
                OneOf(Ref("SchemaReferenceSegment"), "CURRENT_SCHEMA"),
            ),
            Sequence(
                OneOf(
                    "ADD",
                    "DROP",
                ),
                OneOf(
                    Sequence(
                        OneOf(
                            Sequence("ACCESS", "METHOD"),
                            "COLLATION",
                            "CONVERSION",
                            "DOMAIN",
                            Sequence("EVENT", "TRIGGER"),
                            Sequence("FOREIGN", "DATA", "WRAPPER"),
                            Sequence("FOREIGN", "TABLE"),
                            Sequence(
                                Ref.keyword("PROCEDURAL", optional=True),
                                "LANGUAGE",
                            ),
                            "SCHEMA",
                            "SEQUENCE",
                            "SERVER",
                            Sequence(
                                "TEXT",
                                "SEARCH",
                                OneOf(
                                    "CONFIGURATION",
                                    "DICTIONARY",
                                    "PARSER",
                                    "TEMPLATE",
                                ),
                            ),
                            "TYPE",
                        ),
                        Ref("ObjectReferenceSegment"),
                    ),
                    Sequence(
                        OneOf(
                            Sequence("MATERIALIZED", "VIEW"),
                            "TABLE",
                            "VIEW",
                        ),
                        Ref("TableReferenceSegment"),
                    ),
                    Sequence(
                        "AGGREGATE",
                        Ref("FunctionNameSegment"),
                        Bracketed(
                            Sequence(
                                # TODO: Is this too permissive?
                                Anything(),
                                optional=True,
                            ),
                            optional=True,
                        ),
                    ),
                    Sequence(
                        "CAST",
                        Bracketed(
                            Sequence(
                                Ref("ObjectReferenceSegment"),
                                "AS",
                                Ref("ObjectReferenceSegment"),
                            ),
                        ),
                    ),
                    Sequence(
                        OneOf(
                            "FUNCTION",
                            "PROCEDURE",
                            "ROUTINE",
                        ),
                        Delimited(
                            Sequence(
                                Ref("FunctionNameSegment"),
                                Ref("FunctionParameterListGrammar", optional=True),
                            ),
                        ),
                    ),
                    Sequence(
                        "OPERATOR",
                        OneOf(
                            Ref("OperatorSignatureGrammar"),
                            Sequence(
                                OneOf("CLASS", "FAMILY"),
                                Ref("ObjectReferenceSegment"),
                                "USING",
                                Ref("IndexAccessMethodSegment"),
                            ),
                        ),
                    ),
                    Sequence("TRANSFORM", "FOR", "TYPE", Ref("ParameterNameSegment")),
                ),
            ),
        ),
    )


class CreateForeignDataWrapperStatementSegment(BaseSegment):
    """A CREATE FOREIGN DATA WRAPPER Statement.

    https://www.postgresql.org/docs/current/sql-createforeigndatawrapper.html
    """

    type = "create_foreign_data_wrapper"
    match_grammar: Matchable = Sequence(
        "CREATE",
        Ref("ForeignDataWrapperGrammar"),
        Ref("SingleIdentifierGrammar"),
        Indent,
        AnyNumberOf(Ref("ForeignDataWrapperFunctionGrammar")),
        Ref("OptionsGrammar", optional=True),
        Dedent,
    )


class AlterForeignDataWrapperStatementSegment(BaseSegment):
    """An ALTER FOREIGN DATA WRAPPER Statement.

    https://www.postgresql.org/docs/current/sql-alterforeigndatawrapper.html
    """

    type = "alter_foreign_data_wrapper_statement"
    match_grammar: Matchable = Sequence(
        "ALTER",
        Ref("ForeignDataWrapperGrammar"),
        Ref("SingleIdentifierGrammar"),
        OneOf(
            Sequence(
                Indent,
                AnyNumberOf(Ref("ForeignDataWrapperFunctionGrammar"), min_times=1),
                Ref("AlterOptionsGrammar", optional=True),
                Dedent,
            ),
            Sequence(Indent, Ref("AlterOptionsGrammar"), Dedent),
            Sequence(
                "OWNER",
                "TO",
                Ref("RoleSpecificationGrammar"),
            ),
            Sequence("RENAME", "TO", Ref("SingleIdentifierGrammar")),
        ),
    )


class DropForeignDataWrapperStatementSegment(BaseSegment):
    """A DROP FOREIGN DATA WRAPPER Statement.

    https://www.postgresql.org/docs/current/sql-dropforeigndatawrapper.html
    """

    type = "drop_foreign_data_wrapper_statement"
    match_grammar: Matchable = Sequence(
        "DROP",
        Ref("ForeignDataWrapperGrammar"),
        Ref("IfExistsGrammar", optional=True),
        Delimited(Ref("SingleIdentifierGrammar")),
        Ref("CascadeRestrictGrammar", optional=True),
    )


class SubscriptionReferenceSegment(ansi.ObjectReferenceSegment):
    """A subscription reference."""

    type = "subscription_reference"


class PublicationReferenceSegment(ansi.ObjectReferenceSegment):
    """A reference to a publication."""

    type = "publication_reference"
    match_grammar: Matchable = Ref("SingleIdentifierGrammar")


class PublicationTableSegment(BaseSegment):
    """Specification for a single table object in a publication."""

    type = "publication_table"
    match_grammar: Matchable = Sequence(
        Ref("ExtendedTableReferenceGrammar"),
        Ref("BracketedColumnReferenceListGrammar", optional=True),
        Sequence("WHERE", Bracketed(Ref("ExpressionSegment")), optional=True),
    )


class PublicationObjectsSegment(BaseSegment):
    """Specification for one or more objects in a publication.

    Unlike the underlying PG grammar which has one object per PublicationObjSpec and
    so requires one to track the previous object type if it's a "continuation object
    type", this grammar groups together the continuation objects, e.g.
    "TABLE a, b, TABLE c, d" results in two segments: one containing references
    "a, b", and the other containing "c, d".

    https://www.postgresql.org/docs/15/sql-createpublication.html
    https://github.com/postgres/postgres/blob/4380c2509d51febad34e1fac0cfaeb98aaa716c5/src/backend/parser/gram.y#L10435-L10530
    """

    type = "publication_objects"
    match_grammar: Matchable = OneOf(
        Sequence(
            "TABLE",
            Delimited(
                Ref("PublicationTableSegment"),
                terminators=[Sequence(Ref("CommaSegment"), OneOf("TABLE", "TABLES"))],
            ),
        ),
        Sequence(
            "TABLES",
            "IN",
            "SCHEMA",
            Delimited(
                OneOf(Ref("SchemaReferenceSegment"), "CURRENT_SCHEMA"),
                terminators=[Sequence(Ref("CommaSegment"), OneOf("TABLE", "TABLES"))],
            ),
        ),
    )


class CreatePublicationStatementSegment(BaseSegment):
    """A `CREATE PUBLICATION` statement.

    https://www.postgresql.org/docs/15/sql-createpublication.html
    https://github.com/postgres/postgres/blob/4380c2509d51febad34e1fac0cfaeb98aaa716c5/src/backend/parser/gram.y#L10390-L10530
    """

    type = "create_publication_statement"
    match_grammar: Matchable = Sequence(
        "CREATE",
        "PUBLICATION",
        Ref("PublicationReferenceSegment"),
        OneOf(
            Sequence("FOR", "ALL", "TABLES"),
            Sequence("FOR", Delimited(Ref("PublicationObjectsSegment"))),
            optional=True,
        ),
        Sequence(
            "WITH",
            Ref("DefinitionParametersSegment"),
            optional=True,
        ),
    )


class AlterPublicationStatementSegment(BaseSegment):
    """A `ALTER PUBLICATION` statement.

    https://www.postgresql.org/docs/15/sql-alterpublication.html
    https://github.com/postgres/postgres/blob/4380c2509d51febad34e1fac0cfaeb98aaa716c5/src/backend/parser/gram.y#L10549
    """

    type = "alter_publication_statement"
    match_grammar: Matchable = Sequence(
        "ALTER",
        "PUBLICATION",
        Ref("PublicationReferenceSegment"),
        OneOf(
            Sequence("SET", Ref("DefinitionParametersSegment")),
            Sequence("ADD", Delimited(Ref("PublicationObjectsSegment"))),
            Sequence("SET", Delimited(Ref("PublicationObjectsSegment"))),
            Sequence("DROP", Delimited(Ref("PublicationObjectsSegment"))),
            Sequence("RENAME", "TO", Ref("PublicationReferenceSegment")),
            Sequence(
                "OWNER",
                "TO",
                Ref("RoleSpecificationGrammar"),
            ),
        ),
    )


class DropPublicationStatementSegment(BaseSegment):
    """A `DROP PUBLICATION` statement.

    https://www.postgresql.org/docs/15/sql-droppublication.html
    """

    type = "drop_publication_statement"
    match_grammar: Matchable = Sequence(
        "DROP",
        "PUBLICATION",
        Ref("IfExistsGrammar", optional=True),
        Delimited(Ref("PublicationReferenceSegment")),
        Ref("DropBehaviorGrammar", optional=True),
    )


class CreateMaterializedViewStatementSegment(BaseSegment):
    """A `CREATE MATERIALIZED VIEW` statement.

    As specified in https://www.postgresql.org/docs/14/sql-creatematerializedview.html
    """

    type = "create_materialized_view_statement"

    match_grammar = Sequence(
        "CREATE",
        Ref("OrReplaceGrammar", optional=True),
        "MATERIALIZED",
        "VIEW",
        Ref("IfNotExistsGrammar", optional=True),
        Ref("TableReferenceSegment"),
        Ref("BracketedColumnReferenceListGrammar", optional=True),
        Sequence("USING", Ref("ParameterNameSegment"), optional=True),
        Sequence("WITH", Ref("RelationOptionsSegment"), optional=True),
        Sequence("TABLESPACE", Ref("TablespaceReferenceSegment"), optional=True),
        "AS",
        OneOf(
            OptionallyBracketed(Ref("SelectableGrammar")),
            Ref("ValuesClauseSegment"),
            OptionallyBracketed(Sequence("EXECUTE", Ref("FunctionSegment"))),
        ),
        Ref("WithDataClauseSegment", optional=True),
    )


class AlterMaterializedViewStatementSegment(BaseSegment):
    """A `ALTER MATERIALIZED VIEW` statement.

    As specified in https://www.postgresql.org/docs/14/sql-altermaterializedview.html
    """

    type = "alter_materialized_view_statement"

    match_grammar = Sequence(
        "ALTER",
        "MATERIALIZED",
        "VIEW",
        OneOf(
            Sequence(
                Ref("IfExistsGrammar", optional=True),
                Ref("TableReferenceSegment"),
                OneOf(
                    Delimited(Ref("AlterMaterializedViewActionSegment")),
                    Sequence(
                        "RENAME",
                        Sequence("COLUMN", optional=True),
                        Ref("ColumnReferenceSegment"),
                        "TO",
                        Ref("ColumnReferenceSegment"),
                    ),
                    Sequence("RENAME", "TO", Ref("TableReferenceSegment")),
                    Sequence("SET", "SCHEMA", Ref("SchemaReferenceSegment")),
                ),
            ),
            Sequence(
                Ref("TableReferenceSegment"),
                Ref.keyword("NO", optional=True),
                "DEPENDS",
                "ON",
                "EXTENSION",
                Ref("ExtensionReferenceSegment"),
            ),
            Sequence(
                "ALL",
                "IN",
                "TABLESPACE",
                Ref("TablespaceReferenceSegment"),
                Sequence(
                    "OWNED",
                    "BY",
                    Delimited(Ref("ObjectReferenceSegment")),
                    optional=True,
                ),
                "SET",
                "TABLESPACE",
                Ref("TablespaceReferenceSegment"),
                Sequence("NOWAIT", optional=True),
            ),
        ),
    )


class AlterMaterializedViewActionSegment(BaseSegment):
    """Alter Materialized View Action Segment.

    https://www.postgresql.org/docs/14/sql-altermaterializedview.html
    """

    type = "alter_materialized_view_action_segment"

    match_grammar = OneOf(
        Sequence(
            "ALTER",
            Ref.keyword("COLUMN", optional=True),
            Ref("ColumnReferenceSegment"),
            OneOf(
                Sequence("SET", "STATISTICS", Ref("StatisticsTargetGrammar")),
                Sequence(
                    "SET",
                    Bracketed(
                        Delimited(
                            Sequence(
                                Ref("QualifiedParameterNameGrammar"),
                                Ref("EqualsSegment"),
                                Ref("LiteralGrammar"),
                            ),
                        )
                    ),
                ),
                Sequence(
                    "RESET",
                    Bracketed(Delimited(Ref("QualifiedParameterNameGrammar"))),
                ),
                Sequence("SET", "STORAGE", Ref("ColumnStorageModeGrammar")),
                Sequence("SET", "COMPRESSION", Ref("ParameterNameSegment")),
            ),
        ),
        Sequence("CLUSTER", "ON", Ref("ParameterNameSegment")),
        Sequence("SET", "WITHOUT", "CLUSTER"),
        # `SET ACCESS METHOD` was added in PostgreSQL 15.
        # https://www.postgresql.org/docs/current/sql-altermaterializedview.html
        Sequence(
            "SET",
            "ACCESS",
            "METHOD",
            OneOf(Ref("ParameterNameSegment"), "DEFAULT"),
        ),
        Sequence(
            "SET",
            Bracketed(
                Delimited(
                    Sequence(
                        Ref("QualifiedParameterNameGrammar"),
                        Sequence(
                            Ref("EqualsSegment"), Ref("LiteralGrammar"), optional=True
                        ),
                    )
                )
            ),
        ),
        Sequence(
            "RESET",
            Bracketed(Delimited(Ref("QualifiedParameterNameGrammar"))),
        ),
        Sequence(
            "OWNER",
            "TO",
            Ref("RoleSpecificationGrammar"),
        ),
    )


class RefreshMaterializedViewStatementSegment(BaseSegment):
    """A `REFRESH MATERIALIZED VIEW` statement.

    As specified in https://www.postgresql.org/docs/14/sql-refreshmaterializedview.html
    """

    type = "refresh_materialized_view_statement"

    match_grammar = Sequence(
        "REFRESH",
        "MATERIALIZED",
        "VIEW",
        Ref.keyword("CONCURRENTLY", optional=True),
        Ref("TableReferenceSegment"),
        Ref("WithDataClauseSegment", optional=True),
    )


class DropMaterializedViewStatementSegment(BaseSegment):
    """A `DROP MATERIALIZED VIEW` statement.

    As specified in https://www.postgresql.org/docs/14/sql-dropmaterializedview.html
    """

    type = "drop_materialized_view_statement"

    match_grammar = Sequence(
        "DROP",
        "MATERIALIZED",
        "VIEW",
        Ref("IfExistsGrammar", optional=True),
        Delimited(Ref("TableReferenceSegment")),
        Ref("DropBehaviorGrammar", optional=True),
    )


class WithCheckOptionSegment(BaseSegment):
    """WITH [ CASCADED | LOCAL ] CHECK OPTION for Postgres' CREATE VIEWS.

    https://www.postgresql.org/docs/14/sql-createview.html
    """

    type = "with_check_option"
    match_grammar: Matchable = Sequence(
        "WITH", OneOf("CASCADED", "LOCAL"), "CHECK", "OPTION"
    )


class AlterPolicyStatementSegment(BaseSegment):
    """An ALTER POLICY statement.

    As specified in https://www.postgresql.org/docs/current/sql-alterpolicy.html
    """

    type = "alter_policy_statement"

    match_grammar = Sequence(
        "ALTER",
        "POLICY",
        Ref("ObjectReferenceSegment"),
        "ON",
        Ref("TableReferenceSegment"),
        OneOf(
            Sequence("RENAME", "TO", Ref("ObjectReferenceSegment")),
            AnySetOf(
                Sequence(
                    "TO",
                    Delimited("PUBLIC", Ref("RoleSpecificationGrammar")),
                ),
                Sequence("USING", Bracketed(Ref("ExpressionSegment"))),
                Sequence(
                    "WITH",
                    "CHECK",
                    Bracketed(Ref("ExpressionSegment")),
                ),
                min_times=1,
            ),
        ),
    )


class CreateViewStatementSegment(BaseSegment):
    """An `Create VIEW` statement.

    As specified in https://www.postgresql.org/docs/14/sql-createview.html
    """

    type = "create_view_statement"

    match_grammar = Sequence(
        "CREATE",
        Ref("OrReplaceGrammar", optional=True),
        Ref("TemporaryGrammar", optional=True),
        Ref.keyword("RECURSIVE", optional=True),
        "VIEW",
        Ref("TableReferenceSegment"),
        Ref("BracketedColumnReferenceListGrammar", optional=True),
        Sequence("WITH", Ref("RelationOptionsSegment"), optional=True),
        "AS",
        OneOf(
            OptionallyBracketed(Ref("SelectableGrammar")),
            Ref("ValuesClauseSegment"),
        ),
        Ref("WithCheckOptionSegment", optional=True),
    )


class AlterViewStatementSegment(BaseSegment):
    """An `ALTER VIEW` statement.

    As specified in https://www.postgresql.org/docs/14/sql-alterview.html
    """

    type = "alter_view_statement"

    match_grammar = Sequence(
        "ALTER",
        "VIEW",
        Ref("IfExistsGrammar", optional=True),
        Ref("TableReferenceSegment"),
        OneOf(
            Sequence(
                "ALTER",
                Ref.keyword("COLUMN", optional=True),
                Ref("ColumnReferenceSegment"),
                OneOf(
                    Sequence(
                        "SET",
                        "DEFAULT",
                        OneOf(
                            Ref("LiteralGrammar"),
                            Ref("FunctionSegment"),
                            Ref("BareFunctionSegment"),
                            Ref("ExpressionSegment"),
                        ),
                    ),
                    Sequence("DROP", "DEFAULT"),
                ),
            ),
            Sequence(
                "OWNER",
                "TO",
                Ref("RoleSpecificationGrammar"),
            ),
            Sequence(
                "RENAME",
                Ref.keyword("COLUMN", optional=True),
                Ref("ColumnReferenceSegment"),
                "TO",
                Ref("ColumnReferenceSegment"),
            ),
            Sequence("RENAME", "TO", Ref("TableReferenceSegment")),
            Sequence("SET", "SCHEMA", Ref("SchemaReferenceSegment")),
            Sequence(
                "SET",
                Bracketed(
                    Delimited(
                        Sequence(
                            Ref("QualifiedParameterNameGrammar"),
                            Sequence(
                                Ref("EqualsSegment"),
                                Ref("LiteralGrammar"),
                                optional=True,
                            ),
                        )
                    )
                ),
            ),
            Sequence(
                "RESET",
                Bracketed(Delimited(Ref("QualifiedParameterNameGrammar"))),
            ),
        ),
    )


class DropViewStatementSegment(ansi.DropViewStatementSegment):
    """A `DROP VIEW` statement.

    https://www.postgresql.org/docs/15/sql-dropview.html
    https://github.com/postgres/postgres/blob/4380c2509d51febad34e1fac0cfaeb98aaa716c5/src/backend/parser/gram.y#L6698-L6719
    """

    match_grammar: Matchable = Sequence(
        "DROP",
        "VIEW",
        Ref("IfExistsGrammar", optional=True),
        Delimited(Ref("TableReferenceSegment")),
        Ref("DropBehaviorGrammar", optional=True),
    )


class CreateDatabaseStatementSegment(ansi.CreateDatabaseStatementSegment):
    """A `CREATE DATABASE` statement.

    As specified in https://www.postgresql.org/docs/current/sql-createdatabase.html
    """

    match_grammar = Sequence(
        "CREATE",
        "DATABASE",
        Ref("DatabaseReferenceSegment"),
        Ref.keyword("WITH", optional=True),
        AnyNumberOf(
            Sequence(
                "OWNER",
                Ref("EqualsSegment", optional=True),
                Ref("ObjectReferenceSegment"),
            ),
            Sequence(
                "TEMPLATE",
                Ref("EqualsSegment", optional=True),
                Ref("ObjectReferenceSegment"),
            ),
            Sequence(
                "ENCODING",
                Ref("EqualsSegment", optional=True),
                OneOf(
                    Ref("QuotedLiteralSegment"),
                    Ref("SingleIdentifierGrammar"),
                    Ref("NumericLiteralSegment"),
                    "DEFAULT",
                ),
            ),
            Sequence(
                "STRATEGY",
                Ref("EqualsSegment", optional=True),
                OneOf(
                    Ref("SingleIdentifierGrammar"),
                    Ref("QuotedLiteralSegment"),
                    "DEFAULT",
                ),
            ),
            Sequence(
                "LOCALE_PROVIDER",
                Ref("EqualsSegment", optional=True),
                OneOf(
                    Ref("SingleIdentifierGrammar"),
                    Ref("QuotedLiteralSegment"),
                    "DEFAULT",
                ),
            ),
            Sequence(
                "ICU_LOCALE",
                Ref("EqualsSegment", optional=True),
                OneOf(
                    Ref("QuotedLiteralSegment"),
                    Ref("SingleIdentifierGrammar"),
                    "DEFAULT",
                ),
            ),
            Sequence(
                "ICU_RULES",
                Ref("EqualsSegment", optional=True),
                OneOf(
                    Ref("QuotedLiteralSegment"),
                    "DEFAULT",
                ),
            ),
            Sequence(
                "BUILTIN_LOCALE",
                Ref("EqualsSegment", optional=True),
                OneOf(
                    Ref("QuotedLiteralSegment"),
                    Ref("SingleIdentifierGrammar"),
                    "DEFAULT",
                ),
            ),
            Sequence(
                "COLLATION_VERSION",
                Ref("EqualsSegment", optional=True),
                OneOf(
                    Ref("QuotedLiteralSegment"),
                    Ref("SingleIdentifierGrammar"),
                    "DEFAULT",
                ),
            ),
            OneOf(
                # LOCALE This is a shortcut for setting LC_COLLATE and LC_CTYPE at once.
                # If you specify this, you cannot specify either of those parameters.
                Sequence(
                    "LOCALE",
                    Ref("EqualsSegment", optional=True),
                    OneOf(
                        Ref("QuotedLiteralSegment"),
                        Ref("SingleIdentifierGrammar"),
                        "DEFAULT",
                    ),
                ),
                AnyNumberOf(
                    Sequence(
                        "LC_COLLATE",
                        Ref("EqualsSegment", optional=True),
                        OneOf(
                            Ref("QuotedLiteralSegment"),
                            Ref("SingleIdentifierGrammar"),
                            "DEFAULT",
                        ),
                    ),
                    Sequence(
                        "LC_CTYPE",
                        Ref("EqualsSegment", optional=True),
                        OneOf(
                            Ref("QuotedLiteralSegment"),
                            Ref("SingleIdentifierGrammar"),
                            "DEFAULT",
                        ),
                    ),
                ),
            ),
            Sequence(
                "TABLESPACE",
                Ref("EqualsSegment", optional=True),
                OneOf(Ref("TablespaceReferenceSegment"), "DEFAULT"),
            ),
            Sequence(
                "ALLOW_CONNECTIONS",
                Ref("EqualsSegment", optional=True),
                Ref("OptionBooleanGrammar"),
            ),
            Sequence(
                "CONNECTION",
                "LIMIT",
                Ref("EqualsSegment", optional=True),
                Ref("NumericLiteralSegment"),
            ),
            Sequence(
                "IS_TEMPLATE",
                Ref("EqualsSegment", optional=True),
                Ref("OptionBooleanGrammar"),
            ),
            Sequence(
                "OID",
                Ref("EqualsSegment", optional=True),
                Ref("NumericLiteralSegment"),
            ),
        ),
    )


class AlterDatabaseStatementSegment(BaseSegment):
    """A `ALTER DATABASE` statement.

    As specified in https://www.postgresql.org/docs/14/sql-alterdatabase.html
    """

    type = "alter_database_statement"

    match_grammar = Sequence(
        "ALTER",
        "DATABASE",
        Ref("DatabaseReferenceSegment"),
        OneOf(
            Sequence(
                Ref.keyword("WITH", optional=True),
                AnyNumberOf(
                    Sequence("ALLOW_CONNECTIONS", Ref("OptionBooleanGrammar")),
                    Sequence(
                        "CONNECTION",
                        "LIMIT",
                        Ref("NumericLiteralSegment"),
                    ),
                    Sequence("IS_TEMPLATE", Ref("OptionBooleanGrammar")),
                    min_times=1,
                ),
            ),
            Sequence("RENAME", "TO", Ref("DatabaseReferenceSegment")),
            Sequence(
                "OWNER",
                "TO",
                Ref("RoleSpecificationGrammar"),
            ),
            Sequence("SET", "TABLESPACE", Ref("TablespaceReferenceSegment")),
            Sequence(
                "SET",
                Ref("ParameterNameSegment"),
                OneOf(
                    Sequence(
                        OneOf("TO", Ref("EqualsSegment")),
                        OneOf(
                            "DEFAULT",
                            Delimited(
                                Ref("LiteralGrammar"),
                                Ref("NakedIdentifierSegment"),
                                # https://github.com/postgres/postgres/blob/4380c2509d51febad34e1fac0cfaeb98aaa716c5/src/backend/parser/gram.y#L1810-L1815
                                Ref("OnKeywordAsIdentifierSegment"),
                                Ref("QuotedIdentifierSegment"),
                            ),
                        ),
                    ),
                    Sequence("FROM", "CURRENT"),
                ),
            ),
            Sequence("RESET", OneOf("ALL", Ref("ParameterNameSegment"))),
            optional=True,
        ),
    )


class DropDatabaseStatementSegment(ansi.DropDatabaseStatementSegment):
    """A `DROP DATABASE` statement.

    As specified in https://www.postgresql.org/docs/14/sql-dropdatabase.html
    """

    match_grammar = Sequence(
        "DROP",
        "DATABASE",
        Ref("IfExistsGrammar", optional=True),
        Ref("DatabaseReferenceSegment"),
        Sequence(
            Ref.keyword("WITH", optional=True),
            Bracketed("FORCE"),
            optional=True,
        ),
    )


class CreateSubscriptionStatementSegment(BaseSegment):
    """A `CREATE SUBSCRIPTION` statement.

    https://www.postgresql.org/docs/current/sql-createsubscription.html
    """

    type = "create_subscription"
    match_grammar = Sequence(
        "CREATE",
        "SUBSCRIPTION",
        Ref("SubscriptionReferenceSegment"),
        "CONNECTION",
        Ref("QuotedLiteralSegment"),
        "PUBLICATION",
        Delimited(Ref("PublicationReferenceSegment")),
        Sequence(
            "WITH",
            Ref("DefinitionParametersSegment"),
            optional=True,
        ),
    )


class AlterSubscriptionStatementSegment(BaseSegment):
    """An `ALTER SUBSCRIPTION` statement.

    https://www.postgresql.org/docs/current/sql-altersubscription.html
    """

    type = "alter_subscription"
    match_grammar = Sequence(
        "ALTER",
        "SUBSCRIPTION",
        Ref("SubscriptionReferenceSegment"),
        OneOf(
            Sequence("CONNECTION", Ref("QuotedLiteralSegment")),
            Sequence(
                OneOf(
                    "SET",
                    "ADD",
                    "DROP",
                ),
                "PUBLICATION",
                Delimited(Ref("PublicationReferenceSegment")),
                Sequence(
                    "WITH",
                    Ref("DefinitionParametersSegment"),
                    optional=True,
                ),
            ),
            Sequence(
                "REFRESH",
                "PUBLICATION",
                Sequence(
                    "WITH",
                    Ref("DefinitionParametersSegment"),
                    optional=True,
                ),
            ),
            "ENABLE",
            "DISABLE",
            Sequence(
                "SET",
                Ref("DefinitionParametersSegment"),
            ),
            Sequence(
                "SKIP",
                Bracketed(
                    Ref("ParameterNameSegment"),
                    Ref("RawEqualsSegment"),
                    Ref("ExpressionSegment"),
                ),
            ),
            Sequence(
                "OWNER",
                "TO",
                OneOf(
                    Ref("ObjectReferenceSegment"),
                    "CURRENT_ROLE",
                    "CURRENT_USER",
                    "CURRENT_SESSION",
                ),
            ),
            Sequence("RENAME", "TO", Ref("SubscriptionReferenceSegment")),
        ),
    )


class DropSubscriptionStatementSegment(BaseSegment):
    """An `DROP SUBSCRIPTION` statement.

    https://www.postgresql.org/docs/current/sql-dropsubscription.html
    """

    type = "drop_subscription"
    match_grammar = Sequence(
        "DROP",
        "SUBSCRIPTION",
        Ref("IfExistsGrammar", optional=True),
        Ref("SubscriptionReferenceSegment"),
        OneOf("CASCADE", "RESTRICT", optional=True),
    )


class VacuumStatementSegment(BaseSegment):
    """A `VACUUM` statement.

    https://www.postgresql.org/docs/18/sql-vacuum.html
    https://github.com/postgres/postgres/blob/4380c2509d51febad34e1fac0cfaeb98aaa716c5/src/backend/parser/gram.y#L11658
    """

    type = "vacuum_statement"
    match_grammar = Sequence(
        "VACUUM",
        OneOf(
            Sequence(
                Ref.keyword("FULL", optional=True),
                Ref.keyword("FREEZE", optional=True),
                Ref.keyword("VERBOSE", optional=True),
                OneOf("ANALYZE", "ANALYSE", optional=True),
            ),
            Bracketed(
                Delimited(
                    Sequence(
                        OneOf(
                            "FULL",
                            "FREEZE",
                            "VERBOSE",
                            "ANALYZE",
                            "ANALYSE",
                            "DISABLE_PAGE_SKIPPING",
                            "SKIP_LOCKED",
                            "INDEX_CLEANUP",
                            "PROCESS_MAIN",
                            "PROCESS_TOAST",
                            "TRUNCATE",
                            "PARALLEL",
                            "SKIP_DATABASE_STATS",
                            "ONLY_DATABASE_STATS",
                            "BUFFER_USAGE_LIMIT",
                        ),
                        OneOf(
                            Ref("LiteralGrammar"),
                            Ref("NakedIdentifierSegment"),
                            # https://github.com/postgres/postgres/blob/4380c2509d51febad34e1fac0cfaeb98aaa716c5/src/backend/parser/gram.y#L1810-L1815
                            Ref("OnKeywordAsIdentifierSegment"),
                            optional=True,
                        ),
                    ),
                ),
            ),
            optional=True,
        ),
        Delimited(
            Sequence(
                # ONLY and * are PostgreSQL 18+.
                Ref.keyword("ONLY", optional=True),
                Ref("TableReferenceSegment"),
                Ref("StarSegment", optional=True),
                Ref("BracketedColumnReferenceListGrammar", optional=True),
            ),
            optional=True,
        ),
    )


class LikeOptionSegment(BaseSegment):
    """Like Option Segment.

    As specified in https://www.postgresql.org/docs/13/sql-createtable.html
    """

    type = "like_option_segment"

    match_grammar = Sequence(
        OneOf("INCLUDING", "EXCLUDING"),
        OneOf(
            "COMMENTS",
            "CONSTRAINTS",
            "DEFAULTS",
            "GENERATED",
            "IDENTITY",
            "INDEXES",
            "STATISTICS",
            "STORAGE",
            "ALL",
        ),
    )


class ColumnConstraintSegment(ansi.ColumnConstraintSegment):
    """A column option; each CREATE TABLE column can have 0 or more.

    https://www.postgresql.org/docs/13/sql-altertable.html
    """

    # Column constraint from
    # https://www.postgresql.org/docs/12/sql-createtable.html
    match_grammar = Sequence(
        Sequence(
            "CONSTRAINT",
            Ref("ObjectReferenceSegment"),  # Constraint name
            optional=True,
        ),
        OneOf(
            # NOT NULL [ NO INHERIT ] (NO INHERIT added in PostgreSQL 18) | NULL
            Sequence("NOT", "NULL", Sequence("NO", "INHERIT", optional=True)),
            "NULL",
            Sequence(
                "CHECK",
                Bracketed(Ref("ExpressionSegment")),
                Sequence("NO", "INHERIT", optional=True),
            ),
            Sequence(  # DEFAULT <value>
                "DEFAULT",
                OneOf(
                    Ref("ShorthandCastSegment"),
                    Ref("LiteralGrammar"),
                    Ref("FunctionSegment"),
                    Ref("BareFunctionSegment"),
                    Ref("ExpressionSegment"),
                ),
            ),
            Sequence(
                "GENERATED",
                "ALWAYS",
                "AS",
                Bracketed(Ref("ExpressionSegment")),
                OneOf("STORED", "VIRTUAL", optional=True),
            ),
            Sequence(
                "GENERATED",
                OneOf("ALWAYS", Sequence("BY", "DEFAULT")),
                "AS",
                "IDENTITY",
                Bracketed(
                    AnyNumberOf(Ref("AlterSequenceOptionsSegment")), optional=True
                ),
            ),
            Sequence(
                "UNIQUE",
                Sequence(
                    "NULLS",
                    Ref.keyword("NOT", optional=True),
                    "DISTINCT",
                    optional=True,
                ),
                Sequence("WITH", Ref("DefinitionParametersSegment"), optional=True),
                Sequence(
                    "USING",
                    "INDEX",
                    "TABLESPACE",
                    Ref("TablespaceReferenceSegment"),
                    optional=True,
                ),
            ),
            Sequence(
                "PRIMARY",
                "KEY",
                Sequence("WITH", Ref("DefinitionParametersSegment"), optional=True),
                Sequence(
                    "USING",
                    "INDEX",
                    "TABLESPACE",
                    Ref("TablespaceReferenceSegment"),
                    optional=True,
                ),
            ),
            Ref("ReferenceDefinitionGrammar"),  # REFERENCES reftable [ ( refcolumn) ]
        ),
        OneOf("DEFERRABLE", Sequence("NOT", "DEFERRABLE"), optional=True),
        OneOf(
            Sequence("INITIALLY", "DEFERRED"),
            Sequence("INITIALLY", "IMMEDIATE"),
            optional=True,
        ),
        # [ ENFORCED | NOT ENFORCED ] (PostgreSQL 18)
        OneOf("ENFORCED", Sequence("NOT", "ENFORCED"), optional=True),
        Sequence("NOT", "VALID", optional=True),
    )


class ForeignTableColumnConstraintSegment(ansi.ColumnConstraintSegment):
    """A column option for a foreign table.

    Each CREATE FOREIGN TABLE column can have 0 or more.

    https://www.postgresql.org/docs/16/sql-createforeigntable.html
    """

    match_grammar = Sequence(
        # [ CONSTRAINT constraint_name ]
        Sequence(
            "CONSTRAINT",
            Ref("ObjectReferenceSegment"),
            optional=True,
        ),
        OneOf(
            # NOT NULL | NULL
            Sequence(Ref.keyword("NOT", optional=True), "NULL"),
            # CHECK ( expression ) [ NO INHERIT ]
            Sequence(
                "CHECK",
                Bracketed(Ref("ExpressionSegment")),
                Sequence("NO", "INHERIT", optional=True),
            ),
            # DEFAULT default_expr
            Sequence(
                "DEFAULT",
                OneOf(
                    Ref("ShorthandCastSegment"),
                    Ref("LiteralGrammar"),
                    Ref("FunctionSegment"),
                    Ref("BareFunctionSegment"),
                    Ref("ExpressionSegment"),
                ),
            ),
            # GENERATED ALWAYS AS ( generation_expr ) [ STORED | VIRTUAL ]
            Sequence(
                "GENERATED",
                "ALWAYS",
                "AS",
                Bracketed(Ref("ExpressionSegment")),
                OneOf("STORED", "VIRTUAL", optional=True),
            ),
        ),
    )


class PartitionBoundSpecSegment(BaseSegment):
    """Partition bound spec.

    As per https://www.postgresql.org/docs/13/sql-altertable.html.
    """

    type = "partition_bound_spec"
    match_grammar = OneOf(
        Sequence(
            "IN",
            Bracketed(Delimited(Ref("ExpressionSegment"))),
        ),
        Sequence(
            "FROM",
            Bracketed(
                Delimited(
                    OneOf(Ref("ExpressionSegment"), "MINVALUE", "MAXVALUE"),
                )
            ),
            "TO",
            Bracketed(
                Delimited(
                    OneOf(Ref("ExpressionSegment"), "MINVALUE", "MAXVALUE"),
                )
            ),
        ),
        Sequence(
            "WITH",
            Bracketed(
                Sequence(
                    "MODULUS",
                    Ref("NumericLiteralSegment"),
                    Ref("CommaSegment"),
                    "REMAINDER",
                    Ref("NumericLiteralSegment"),
                )
            ),
        ),
    )


class TableConstraintSegment(ansi.TableConstraintSegment):
    """A table constraint, e.g. for CREATE TABLE.

    As specified in https://www.postgresql.org/docs/13/sql-altertable.html
    """

    # ( column_name [, ... ] [, last_column_name WITHOUT OVERLAPS ] )
    # https://www.postgresql.org/docs/18/sql-createtable.html
    _temporal_column_list = Bracketed(
        Delimited(Ref("ColumnReferenceSegment")),
        Sequence("WITHOUT", "OVERLAPS", optional=True),
    )

    match_grammar = Sequence(
        Sequence(  # [ CONSTRAINT <Constraint name> ]
            "CONSTRAINT", Ref("ObjectReferenceSegment"), optional=True
        ),
        OneOf(
            # NOT NULL column_name [ NO INHERIT ] [ NOT VALID ] (PostgreSQL 18)
            Sequence(
                "NOT",
                "NULL",
                Ref("ColumnReferenceSegment"),
            ),
            Sequence(
                "CHECK",
                Bracketed(Ref("ExpressionSegment")),
                Sequence("NO", "INHERIT", optional=True),
            ),
            Sequence(  # UNIQUE ( column_name [, ... ] )
                "UNIQUE",
                Sequence(
                    "NULLS",
                    Ref.keyword("NOT", optional=True),
                    "DISTINCT",
                    optional=True,
                ),
                _temporal_column_list,
                Ref("IndexParametersSegment", optional=True),
            ),
            Sequence(  # PRIMARY KEY ( column_name [, ... ] ) index_parameters
                Ref("PrimaryKeyGrammar"),
                # Columns making up PRIMARY KEY constraint
                _temporal_column_list,
                Ref("IndexParametersSegment", optional=True),
            ),
            Sequence(
                "EXCLUDE",
                Sequence("USING", Ref("IndexAccessMethodSegment"), optional=True),
                Bracketed(Delimited(Ref("ExclusionConstraintElementSegment"))),
                Ref("IndexParametersSegment", optional=True),
                Sequence("WHERE", Bracketed(Ref("ExpressionSegment")), optional=True),
            ),
            Sequence(  # FOREIGN KEY ( column_name [, ... ] )
                # REFERENCES reftable [ ( refcolumn [, ... ] ) ]
                "FOREIGN",
                "KEY",
                # Local columns making up FOREIGN KEY constraint
                Ref("BracketedForeignKeyColumnReferenceListGrammar"),
                Ref(
                    "ReferenceDefinitionGrammar"
                ),  # REFERENCES reftable [ ( refcolumn) ]
            ),
        ),
        AnyNumberOf(
            OneOf("DEFERRABLE", Sequence("NOT", "DEFERRABLE")),
            OneOf(
                Sequence("INITIALLY", "DEFERRED"), Sequence("INITIALLY", "IMMEDIATE")
            ),
            # [ ENFORCED | NOT ENFORCED ] (PostgreSQL 18)
            OneOf("ENFORCED", Sequence("NOT", "ENFORCED")),
            Sequence("NOT", "VALID"),
            Sequence("NO", "INHERIT"),
        ),
    )


class ForeignTableTableConstraintSegment(ansi.TableConstraintSegment):
    """A table constraint on a foreign table, e.g. for CREATE FOREIGN TABLE.

    As specified in https://www.postgresql.org/docs/16/sql-createforeigntable.html
    """

    match_grammar = Sequence(
        # [ CONSTRAINT constraint_name ]
        Sequence(
            "CONSTRAINT",
            Ref("ObjectReferenceSegment"),
            optional=True,
        ),
        # CHECK ( expression ) [ NO INHERIT ]
        Sequence(
            "CHECK",
            Bracketed(Ref("ExpressionSegment")),
            Sequence("NO", "INHERIT", optional=True),
        ),
    )


class TableConstraintUsingIndexSegment(BaseSegment):
    """table_constraint_using_index.

    As specified in: https://www.postgresql.org/docs/13/sql-altertable.html.
    """

    type = "table_constraint"
    match_grammar = Sequence(
        Sequence(  # [ CONSTRAINT <Constraint name> ]
            "CONSTRAINT", Ref("ObjectReferenceSegment"), optional=True
        ),
        Sequence(
            OneOf("UNIQUE", Ref("PrimaryKeyGrammar")),
            "USING",
            "INDEX",
            Ref("IndexReferenceSegment"),
        ),
        OneOf("DEFERRABLE", Sequence("NOT", "DEFERRABLE"), optional=True),
        OneOf(
            Sequence("INITIALLY", "DEFERRED"),
            Sequence("INITIALLY", "IMMEDIATE"),
            optional=True,
        ),
    )


class SetConstraintsStatementSegment(BaseSegment):
    """`SET CONSTRAINTS` statement.

    https://www.postgresql.org/docs/current/sql-set-constraints.html
    """

    type = "set_constraint_statement"
    match_grammar = Sequence(
        "SET",
        "CONSTRAINTS",
        OneOf("ALL", Delimited(Ref("ObjectReferenceSegment"))),
        OneOf("DEFERRED", "IMMEDIATE"),
    )


class IndexParametersSegment(BaseSegment):
    """index_parameters.

    As specified in https://www.postgresql.org/docs/13/sql-altertable.html.
    """

    type = "index_parameters"

    match_grammar = Sequence(
        Sequence("INCLUDE", Ref("BracketedColumnReferenceListGrammar"), optional=True),
        Sequence("WITH", Ref("DefinitionParametersSegment"), optional=True),
        Sequence(
            "USING",
            "INDEX",
            "TABLESPACE",
            Ref("TablespaceReferenceSegment"),
            optional=True,
        ),
    )


class IndexElementOptionsSegment(BaseSegment):
    """Index element options segment.

    https://github.com/postgres/postgres/blob/4380c2509d51febad34e1fac0cfaeb98aaa716c5/src/backend/parser/gram.y#L8057
    """

    type = "index_element_options"

    match_grammar = Sequence(
        Sequence("COLLATE", Ref("CollationReferenceSegment"), optional=True),
        Sequence(
            Ref(
                "OperatorClassReferenceSegment",
                exclude=Sequence("NULLS", OneOf("FIRST", "LAST")),
            ),
            Ref("RelationOptionsSegment", optional=True),  # args for opclass
            optional=True,
        ),
        OneOf("ASC", "DESC", optional=True),
        Sequence("NULLS", OneOf("FIRST", "LAST"), optional=True),
    )


class IndexElementSegment(BaseSegment):
    """Index element segment.

    As found in https://www.postgresql.org/docs/15/sql-altertable.html.
    https://github.com/postgres/postgres/blob/4380c2509d51febad34e1fac0cfaeb98aaa716c5/src/backend/parser/gram.y#L8089
    """

    type = "index_element"
    match_grammar = Sequence(
        OneOf(
            Ref("ColumnReferenceSegment"),
            # TODO: This is still not perfect.  This corresponds to
            # func_expr_windowless in the grammar and we don't currently
            # implement everything it provides.
            Ref("FunctionSegment"),
            Bracketed(Ref("ExpressionSegment")),
        ),
        Ref("IndexElementOptionsSegment", optional=True),
    )


class ExclusionConstraintElementSegment(BaseSegment):
    """Exclusion constraint element segment.

    As found in https://www.postgresql.org/docs/15/sql-altertable.html.
    https://github.com/postgres/postgres/blob/4380c2509d51febad34e1fac0cfaeb98aaa716c5/src/backend/parser/gram.y#L4277
    """

    type = "exclusion_constraint_element"
    match_grammar = Sequence(
        Ref("IndexElementSegment"),
        "WITH",
        Ref("ComparisonOperatorGrammar"),
    )


class AccessPermissionSegment(ansi.AccessPermissionSegment):
    """An access permission, with the PostgreSQL-only privileges.

    Adds `MAINTAIN` (PostgreSQL 17) and the `SET` / `ALTER SYSTEM` privileges
    on configuration parameters (PostgreSQL 15).
    https://www.postgresql.org/docs/current/sql-grant.html
    """

    match_grammar = ansi.AccessPermissionSegment.match_grammar.copy(
        insert=[
            Ref.keyword("MAINTAIN"),
            Sequence("ALTER", "SYSTEM"),
            Ref.keyword("SET"),
        ],
    )


class AccessTargetSegment(ansi.AccessTargetSegment):
    """The roles that a `GRANT` or `REVOKE` applies to.

    Adds `CURRENT_ROLE`, `CURRENT_USER` and `SESSION_USER`, which can be mixed
    with role names and `PUBLIC` in one list.
    https://www.postgresql.org/docs/current/sql-grant.html
    """

    match_grammar = ansi.AccessTargetSegment.match_grammar.copy(
        insert=[Delimited("PUBLIC", Ref("RoleSpecificationGrammar"))],
        at=0,
    )


class AccessObjectSegment(ansi.AccessObjectSegment):
    """An access object, with `PARAMETER` for configuration parameters.

    https://www.postgresql.org/docs/current/sql-grant.html
    """

    match_grammar = ansi.AccessObjectSegment.match_grammar.copy(
        insert=[
            Sequence(
                "PARAMETER",
                Delimited(
                    Sequence(
                        Ref("ParameterNameSegment"),
                        AnyNumberOf(
                            Sequence(
                                Ref("DotSegment"),
                                Ref("ParameterNameSegment"),
                                allow_gaps=False,
                            ),
                        ),
                        allow_gaps=False,
                    ),
                    terminators=["TO", "FROM"],
                ),
            ),
        ],
        at=0,
    )


class AlterDefaultPrivilegesStatementSegment(BaseSegment):
    """`ALTER DEFAULT PRIVILEGES` statement.

    ```
    ALTER DEFAULT PRIVILEGES
    [ FOR { ROLE | USER } target_role [, ...] ]
    [ IN SCHEMA schema_name [, ...] ]
    abbreviated_grant_or_revoke
    ```

    https://www.postgresql.org/docs/13/sql-alterdefaultprivileges.html
    """

    type = "alter_default_privileges_statement"
    match_grammar = Sequence(
        "ALTER",
        "DEFAULT",
        "PRIVILEGES",
        Sequence(
            "FOR",
            OneOf("ROLE", "USER"),
            Delimited(
                Ref("ObjectReferenceSegment"),
                terminators=["IN", "GRANT", "REVOKE"],
            ),
            optional=True,
        ),
        Sequence(
            "IN",
            "SCHEMA",
            Delimited(
                Ref("SchemaReferenceSegment"),
                terminators=["GRANT", "REVOKE"],
            ),
            optional=True,
        ),
        OneOf(
            Ref("AlterDefaultPrivilegesGrantSegment"),
            Ref("AlterDefaultPrivilegesRevokeSegment"),
        ),
    )


class AlterDefaultPrivilegesObjectPrivilegesSegment(BaseSegment):
    """`ALTER DEFAULT PRIVILEGES` object privileges.

    https://www.postgresql.org/docs/13/sql-alterdefaultprivileges.html
    """

    type = "alter_default_privileges_object_privilege"
    match_grammar = OneOf(
        Sequence("ALL", Ref.keyword("PRIVILEGES", optional=True)),
        Delimited(
            "CREATE",
            "DELETE",
            "EXECUTE",
            "INSERT",
            "MAINTAIN",
            "REFERENCES",
            "SELECT",
            "TRIGGER",
            "TRUNCATE",
            "UPDATE",
            "USAGE",
            terminators=["ON"],
        ),
    )


class AlterDefaultPrivilegesSchemaObjectsSegment(BaseSegment):
    """`ALTER DEFAULT PRIVILEGES` schema object types.

    https://www.postgresql.org/docs/13/sql-alterdefaultprivileges.html
    """

    type = "alter_default_privileges_schema_object"
    match_grammar = OneOf(
        "TABLES",
        "FUNCTIONS",
        "ROUTINES",
        "SEQUENCES",
        "TYPES",
        "SCHEMAS",
        Sequence("LARGE", "OBJECTS"),
    )


class AlterDefaultPrivilegesToFromRolesSegment(BaseSegment):
    """The segment after `TO` / `FROM`  in `ALTER DEFAULT PRIVILEGES`.

    `{ [ GROUP ] role_name | PUBLIC } [, ...]`

    https://www.postgresql.org/docs/13/sql-alterdefaultprivileges.html
    """

    type = "alter_default_privileges_to_from_roles"
    match_grammar = OneOf(
        Sequence(
            Ref.keyword("GROUP", optional=True),
            Ref("RoleReferenceSegment"),
        ),
        "PUBLIC",
    )


class AlterDefaultPrivilegesGrantSegment(BaseSegment):
    """`GRANT` for `ALTER DEFAULT PRIVILEGES`.

    https://www.postgresql.org/docs/13/sql-alterdefaultprivileges.html
    """

    type = "alter_default_privileges_grant"
    match_grammar = Sequence(
        "GRANT",
        Ref("AlterDefaultPrivilegesObjectPrivilegesSegment"),
        "ON",
        Ref("AlterDefaultPrivilegesSchemaObjectsSegment"),
        "TO",
        Delimited(
            Ref("AlterDefaultPrivilegesToFromRolesSegment"),
            terminators=["WITH"],
        ),
        Sequence("WITH", "GRANT", "OPTION", optional=True),
    )


class AlterDefaultPrivilegesRevokeSegment(BaseSegment):
    """`REVOKE` for `ALTER DEFAULT PRIVILEGES`.

    https://www.postgresql.org/docs/13/sql-alterdefaultprivileges.html
    """

    type = "alter_default_privileges_revoke"
    match_grammar = Sequence(
        "REVOKE",
        Sequence("GRANT", "OPTION", "FOR", optional=True),
        Ref("AlterDefaultPrivilegesObjectPrivilegesSegment"),
        "ON",
        Ref("AlterDefaultPrivilegesSchemaObjectsSegment"),
        "FROM",
        Delimited(
            Ref("AlterDefaultPrivilegesToFromRolesSegment"),
            terminators=["RESTRICT", "CASCADE"],
        ),
        Ref("DropBehaviorGrammar", optional=True),
    )


class DropOwnedStatementSegment(BaseSegment):
    """A `DROP OWNED` statement.

    https://www.postgresql.org/docs/15/sql-drop-owned.html
    https://github.com/postgres/postgres/blob/4380c2509d51febad34e1fac0cfaeb98aaa716c5/src/backend/parser/gram.y#L6667
    """

    type = "drop_owned_statement"

    match_grammar = Sequence(
        "DROP",
        "OWNED",
        "BY",
        Delimited(
            Ref("RoleSpecificationGrammar"),
        ),
        Ref("DropBehaviorGrammar", optional=True),
    )


class ReassignOwnedStatementSegment(BaseSegment):
    """A `REASSIGN OWNED` statement.

    https://www.postgresql.org/docs/15/sql-reassign-owned.html
    https://github.com/postgres/postgres/blob/4380c2509d51febad34e1fac0cfaeb98aaa716c5/src/backend/parser/gram.y#L6678
    """

    type = "reassign_owned_statement"

    match_grammar = Sequence(
        "REASSIGN",
        "OWNED",
        "BY",
        Delimited(
            Ref("RoleSpecificationGrammar"),
        ),
        "TO",
        Ref("RoleSpecificationGrammar"),
    )


class CommentOnStatementSegment(BaseSegment):
    """`COMMENT ON` statement.

    https://www.postgresql.org/docs/13/sql-comment.html
    """

    type = "comment_clause"

    match_grammar = Sequence(
        "COMMENT",
        "ON",
        Sequence(
            OneOf(
                Sequence(
                    OneOf(
                        "TABLE",
                        # TODO: Create a ViewReferenceSegment
                        "VIEW",
                    ),
                    Ref("TableReferenceSegment"),
                ),
                Sequence(
                    "CAST",
                    Bracketed(
                        Sequence(
                            Ref("ObjectReferenceSegment"),
                            "AS",
                            Ref("ObjectReferenceSegment"),
                        ),
                    ),
                ),
                Sequence(
                    "COLUMN",
                    # TODO: Does this correctly emit a Table Reference?
                    Ref("ColumnReferenceSegment"),
                ),
                Sequence(
                    "CONSTRAINT",
                    Ref("ObjectReferenceSegment"),
                    Sequence(
                        "ON",
                        Ref.keyword("DOMAIN", optional=True),
                        Ref("ObjectReferenceSegment"),
                    ),
                ),
                Sequence(
                    "DATABASE",
                    Ref("DatabaseReferenceSegment"),
                ),
                Sequence(
                    "EXTENSION",
                    Ref("ExtensionReferenceSegment"),
                ),
                Sequence(
                    "FUNCTION",
                    Ref("FunctionNameSegment"),
                    Sequence(Ref("FunctionParameterListGrammar"), optional=True),
                ),
                Sequence(
                    "INDEX",
                    Ref("IndexReferenceSegment"),
                ),
                Sequence(
                    "LARGE",
                    "OBJECT",
                    Ref("NumericLiteralSegment"),
                ),
                Sequence(
                    "OPERATOR",
                    OneOf(
                        Ref("OperatorSignatureGrammar"),
                        Sequence(
                            OneOf("CLASS", "FAMILY"),
                            Ref("ObjectReferenceSegment"),
                            "USING",
                            Ref("IndexAccessMethodSegment"),
                        ),
                    ),
                ),
                Sequence(
                    "SCHEMA",
                    Ref("SchemaReferenceSegment"),
                ),
                # TODO: Split out individual items if they have references
                Sequence(
                    OneOf(
                        "COLLATION",
                        "CONVERSION",
                        "DOMAIN",
                        "LANGUAGE",
                        "POLICY",
                        "PUBLICATION",
                        "ROLE",
                        "RULE",
                        "SEQUENCE",
                        "SERVER",
                        "STATISTICS",
                        "SUBSCRIPTION",
                        "TABLESPACE",
                        "TRIGGER",
                        "TYPE",
                        Sequence("ACCESS", "METHOD"),
                        Sequence("EVENT", "TRIGGER"),
                        Sequence("FOREIGN", "DATA", "WRAPPER"),
                        Sequence("FOREIGN", "TABLE"),
                        Sequence("MATERIALIZED", "VIEW"),
                        Sequence("TEXT", "SEARCH", "CONFIGURATION"),
                        Sequence("TEXT", "SEARCH", "DICTIONARY"),
                        Sequence("TEXT", "SEARCH", "PARSER"),
                        Sequence("TEXT", "SEARCH", "TEMPLATE"),
                    ),
                    Ref("ObjectReferenceSegment"),
                    Sequence("ON", Ref("ObjectReferenceSegment"), optional=True),
                ),
                Sequence(
                    OneOf(
                        "AGGREGATE",
                        "PROCEDURE",
                        "ROUTINE",
                    ),
                    Ref("FunctionNameSegment"),
                    Bracketed(
                        Sequence(
                            # TODO: Is this too permissive?
                            Anything(),
                            optional=True,
                        ),
                        optional=True,
                    ),
                ),
            ),
            Sequence("IS", OneOf(Ref("QuotedLiteralSegment"), "NULL")),
        ),
    )


class CreateIndexStatementSegment(ansi.CreateIndexStatementSegment):
    """A `CREATE INDEX` statement.

    As specified in https://www.postgresql.org/docs/13/sql-createindex.html
    """

    match_grammar = Sequence(
        "CREATE",
        Ref.keyword("UNIQUE", optional=True),
        "INDEX",
        Ref.keyword("CONCURRENTLY", optional=True),
        Sequence(
            Ref("IfNotExistsGrammar", optional=True),
            Ref("IndexReferenceSegment"),
            optional=True,
        ),
        "ON",
        Ref.keyword("ONLY", optional=True),
        Ref("TableReferenceSegment"),
        Sequence("USING", Ref("IndexAccessMethodSegment"), optional=True),
        Bracketed(Delimited(Ref("IndexElementSegment"))),
        Sequence(
            "INCLUDE", Bracketed(Delimited(Ref("IndexElementSegment"))), optional=True
        ),
        Sequence("NULLS", Ref.keyword("NOT", optional=True), "DISTINCT", optional=True),
        Sequence("WITH", Ref("RelationOptionsSegment"), optional=True),
        Sequence("TABLESPACE", Ref("TablespaceReferenceSegment"), optional=True),
        Sequence("WHERE", Ref("ExpressionSegment"), optional=True),
    )


class AlterIndexStatementSegment(BaseSegment):
    """An ALTER INDEX segment.

    As per https://www.postgresql.org/docs/14/sql-alterindex.html
    """

    type = "alter_index_statement"

    match_grammar = Sequence(
        "ALTER",
        "INDEX",
        OneOf(
            Sequence(
                Ref("IfExistsGrammar", optional=True),
                Ref("IndexReferenceSegment"),
                OneOf(
                    Sequence("RENAME", "TO", Ref("IndexReferenceSegment")),
                    Sequence("SET", "TABLESPACE", Ref("TablespaceReferenceSegment")),
                    Sequence("ATTACH", "PARTITION", Ref("IndexReferenceSegment")),
                    Sequence(
                        Ref.keyword("NO", optional=True),
                        "DEPENDS",
                        "ON",
                        "EXTENSION",
                        Ref("ExtensionReferenceSegment"),
                    ),
                    Sequence(
                        "SET",
                        Bracketed(
                            Delimited(
                                Sequence(
                                    Ref("ParameterNameSegment"),
                                    Sequence(
                                        Ref("EqualsSegment"),
                                        Ref("LiteralGrammar"),
                                        optional=True,
                                    ),
                                )
                            )
                        ),
                    ),
                    Sequence(
                        "RESET", Bracketed(Delimited(Ref("ParameterNameSegment")))
                    ),
                    Sequence(
                        "ALTER",
                        Ref.keyword("COLUMN", optional=True),
                        Ref("NumericLiteralSegment"),
                        "SET",
                        "STATISTICS",
                        Ref("StatisticsTargetGrammar"),
                    ),
                ),
            ),
            Sequence(
                "ALL",
                "IN",
                "TABLESPACE",
                Ref("TablespaceReferenceSegment"),
                Sequence(
                    "OWNED", "BY", Delimited(Ref("RoleReferenceSegment")), optional=True
                ),
                "SET",
                "TABLESPACE",
                Ref("TablespaceReferenceSegment"),
                Ref.keyword("NOWAIT", optional=True),
            ),
        ),
    )


class ReindexStatementSegment(BaseSegment):
    """A Reindex Statement Segment.

    As per https://www.postgresql.org/docs/14/sql-reindex.html
    """

    type = "reindex_statement_segment"

    match_grammar = Sequence(
        "REINDEX",
        Bracketed(
            Delimited(
                Sequence("CONCURRENTLY", Ref("OptionBooleanGrammar", optional=True)),
                Sequence(
                    "TABLESPACE",
                    Ref("TablespaceReferenceSegment"),
                ),
                Sequence("VERBOSE", Ref("OptionBooleanGrammar", optional=True)),
            ),
            optional=True,
        ),
        OneOf(
            Sequence(
                "INDEX",
                Ref.keyword("CONCURRENTLY", optional=True),
                Ref("IndexReferenceSegment"),
            ),
            Sequence(
                "TABLE",
                Ref.keyword("CONCURRENTLY", optional=True),
                Ref("TableReferenceSegment"),
            ),
            Sequence(
                "SCHEMA",
                Ref.keyword("CONCURRENTLY", optional=True),
                Ref("SchemaReferenceSegment"),
            ),
            Sequence(
                OneOf("DATABASE", "SYSTEM"),
                Ref.keyword("CONCURRENTLY", optional=True),
                Ref("DatabaseReferenceSegment"),
            ),
        ),
    )


class DropIndexStatementSegment(ansi.DropIndexStatementSegment):
    """A `DROP INDEX` statement.

    https://www.postgresql.org/docs/15/sql-dropindex.html
    https://github.com/postgres/postgres/blob/4380c2509d51febad34e1fac0cfaeb98aaa716c5/src/backend/parser/gram.y#L6698-L6719
    https://github.com/postgres/postgres/blob/4380c2509d51febad34e1fac0cfaeb98aaa716c5/src/backend/parser/gram.y#L6808-L6829
    """

    match_grammar: Matchable = Sequence(
        "DROP",
        "INDEX",
        Ref.keyword("CONCURRENTLY", optional=True),
        Ref("IfExistsGrammar", optional=True),
        Delimited(Ref("IndexReferenceSegment")),
        Ref("DropBehaviorGrammar", optional=True),
    )


class FrameClauseSegment(ansi.FrameClauseSegment):
    """A frame clause for window functions.

    As specified in https://www.postgresql.org/docs/13/sql-expressions.html
    """

    _frame_extent = ansi.FrameClauseSegment._frame_extent

    _frame_exclusion = Sequence(
        "EXCLUDE",
        OneOf(Sequence("CURRENT", "ROW"), "GROUP", "TIES", Sequence("NO", "OTHERS")),
        optional=True,
    )

    match_grammar = Sequence(
        Ref("FrameClauseUnitGrammar"),
        OneOf(_frame_extent, Sequence("BETWEEN", _frame_extent, "AND", _frame_extent)),
        _frame_exclusion,
    )


class CreateSequenceOptionsSegment(ansi.CreateSequenceOptionsSegment):
    """Options for Create Sequence statement.

    As specified in https://www.postgresql.org/docs/13/sql-createsequence.html
    """

    match_grammar = OneOf(
        Sequence("AS", Ref("DatatypeSegment")),
        Sequence(
            "INCREMENT",
            Ref.keyword("BY", optional=True),
            Ref("SignedSegmentGrammar", optional=True),
            Ref("NumericLiteralSegment"),
        ),
        OneOf(
            Sequence(
                "MINVALUE",
                Ref("SignedSegmentGrammar", optional=True),
                Ref("NumericLiteralSegment"),
            ),
            Sequence("NO", "MINVALUE"),
        ),
        OneOf(
            Sequence(
                "MAXVALUE",
                Ref("SignedSegmentGrammar", optional=True),
                Ref("NumericLiteralSegment"),
            ),
            Sequence("NO", "MAXVALUE"),
        ),
        Sequence(
            "START",
            Ref.keyword("WITH", optional=True),
            Ref("SignedSegmentGrammar", optional=True),
            Ref("NumericLiteralSegment"),
        ),
        Sequence("CACHE", Ref("NumericLiteralSegment")),
        OneOf("CYCLE", Sequence("NO", "CYCLE")),
        Sequence("OWNED", "BY", OneOf("NONE", Ref("ColumnReferenceSegment"))),
    )


class CreateSequenceStatementSegment(BaseSegment):
    """Create Sequence Statement.

    As specified in https://www.postgresql.org/docs/13/sql-createsequence.html
    """

    type = "create_sequence_statement"

    match_grammar = Sequence(
        "CREATE",
        Ref("TemporaryGrammar", optional=True),
        "SEQUENCE",
        Ref("IfNotExistsGrammar", optional=True),
        Ref("SequenceReferenceSegment"),
        AnyNumberOf(Ref("CreateSequenceOptionsSegment"), optional=True),
    )


class AlterSequenceOptionsSegment(ansi.AlterSequenceOptionsSegment):
    """Dialect-specific options for ALTER SEQUENCE statement.

    As specified in https://www.postgresql.org/docs/13/sql-altersequence.html
    """

    match_grammar = OneOf(
        Sequence("AS", Ref("DatatypeSegment")),
        Sequence(
            "INCREMENT",
            Ref.keyword("BY", optional=True),
            Ref("SignedSegmentGrammar", optional=True),
            Ref("NumericLiteralSegment"),
        ),
        OneOf(
            Sequence(
                "MINVALUE",
                Ref("SignedSegmentGrammar", optional=True),
                Ref("NumericLiteralSegment"),
            ),
            Sequence("NO", "MINVALUE"),
        ),
        OneOf(
            Sequence(
                "MAXVALUE",
                Ref("SignedSegmentGrammar", optional=True),
                Ref("NumericLiteralSegment"),
            ),
            Sequence("NO", "MAXVALUE"),
        ),
        # N.B. The SEQUENCE NAME keywords are undocumented but are produced
        # by the pg_dump utility. See discussion in issue #1857.
        Sequence("SEQUENCE", "NAME", Ref("SequenceReferenceSegment")),
        Sequence(
            "START",
            Ref.keyword("WITH", optional=True),
            Ref("SignedSegmentGrammar", optional=True),
            Ref("NumericLiteralSegment"),
        ),
        Sequence(
            "RESTART",
            Ref.keyword("WITH", optional=True),
            Ref("SignedSegmentGrammar", optional=True),
            Ref("NumericLiteralSegment"),
        ),
        Sequence("CACHE", Ref("NumericLiteralSegment")),
        Sequence(Ref.keyword("NO", optional=True), "CYCLE"),
        Sequence("OWNED", "BY", OneOf("NONE", Ref("ColumnReferenceSegment"))),
    )


class AlterSequenceStatementSegment(ansi.AlterSequenceStatementSegment):
    """Alter Sequence Statement.

    As specified in https://www.postgresql.org/docs/13/sql-altersequence.html
    """

    match_grammar = Sequence(
        "ALTER",
        "SEQUENCE",
        Ref("IfExistsGrammar", optional=True),
        Ref("SequenceReferenceSegment"),
        OneOf(
            AnyNumberOf(Ref("AlterSequenceOptionsSegment", optional=True)),
            Sequence(
                "OWNER",
                "TO",
                Ref("RoleSpecificationGrammar"),
            ),
            Sequence("RENAME", "TO", Ref("SequenceReferenceSegment")),
            Sequence("SET", "SCHEMA", Ref("SchemaReferenceSegment")),
        ),
    )


class DropSequenceStatementSegment(ansi.DropSequenceStatementSegment):
    """Drop Sequence Statement.

    As specified in https://www.postgresql.org/docs/13/sql-dropsequence.html
    """

    match_grammar = Sequence(
        "DROP",
        "SEQUENCE",
        Ref("IfExistsGrammar", optional=True),
        Delimited(Ref("SequenceReferenceSegment")),
        Ref("DropBehaviorGrammar", optional=True),
    )


class StatisticsReferenceSegment(ansi.ObjectReferenceSegment):
    """Statistics Reference."""

    type = "statistics_reference"


class CreateStatisticsStatementSegment(BaseSegment):
    """Create Statistics Segment.

    As specified in https://www.postgresql.org/docs/16/sql-createstatistics.html
    """

    type = "create_statistics_statement"

    match_grammar = Sequence(
        "CREATE",
        "STATISTICS",
        Sequence(
            Ref("IfNotExistsGrammar", optional=True),
            Ref("StatisticsReferenceSegment"),
            optional=True,
        ),
        Bracketed(
            Delimited(
                "DEPENDENCIES",
                "MCV",
                "NDISTINCT",
                "CORRELATION",
            ),
            optional=True,
        ),
        "ON",
        Delimited(
            Ref("ColumnReferenceSegment"),
            Ref("ExpressionSegment"),
        ),
        "FROM",
        Ref("TableReferenceSegment"),
    )


class AlterStatisticsStatementSegment(BaseSegment):
    """Alter Statistics Segment.

    As specified in https://www.postgresql.org/docs/16/sql-alterstatistics.html
    """

    type = "alter_statistics_statement"

    match_grammar = Sequence(
        "ALTER",
        "STATISTICS",
        Ref("IfExistsGrammar", optional=True),
        Ref("StatisticsReferenceSegment"),
        OneOf(
            Sequence(
                "OWNER",
                "TO",
                Ref("RoleSpecificationGrammar"),
            ),
            Sequence(
                "RENAME",
                "TO",
                Ref("StatisticsReferenceSegment"),
            ),
            Sequence(
                "SET",
                OneOf(
                    Sequence(
                        "SCHEMA",
                        Ref("SchemaReferenceSegment"),
                    ),
                    Sequence(
                        "STATISTICS",
                        Ref("StatisticsTargetGrammar"),
                    ),
                ),
            ),
        ),
    )


class DropStatisticsStatementSegment(BaseSegment):
    """Alter Statistics Segment.

    As specified in https://www.postgresql.org/docs/16/sql-dropstatistics.html
    """

    type = "drop_statistics_statement"

    match_grammar = Sequence(
        "DROP",
        "STATISTICS",
        Ref("IfExistsGrammar", optional=True),
        Delimited(Ref("StatisticsReferenceSegment")),
        OneOf(
            "CASCADE",
            "RESTRICT",
            optional=True,
        ),
    )


class AnalyzeStatementSegment(BaseSegment):
    """Analyze Statement Segment.

    As specified in https://www.postgresql.org/docs/18/sql-analyze.html
    """

    type = "analyze_statement"

    _option = OneOf(
        Sequence(
            OneOf("VERBOSE", "SKIP_LOCKED"), Ref("OptionBooleanGrammar", optional=True)
        ),
        Sequence(
            "BUFFER_USAGE_LIMIT",
            OneOf(Ref("NumericLiteralSegment"), Ref("QuotedLiteralSegment")),
        ),
    )

    _tables_and_columns = Sequence(
        # ONLY and * are PostgreSQL 18+.
        Ref.keyword("ONLY", optional=True),
        Ref("TableReferenceSegment"),
        Ref("StarSegment", optional=True),
        Bracketed(Delimited(Ref("ColumnReferenceSegment")), optional=True),
    )

    match_grammar = Sequence(
        OneOf("ANALYZE", "ANALYSE"),
        OneOf(Bracketed(Delimited(_option)), "VERBOSE", optional=True),
        Delimited(_tables_and_columns, optional=True),
    )


class CheckpointStatementSegment(BaseSegment):
    """A `CHECKPOINT` statement.

    https://www.postgresql.org/docs/current/sql-checkpoint.html
    """

    type = "checkpoint_statement"
    match_grammar = Ref.keyword("CHECKPOINT")


# Adding PostgreSQL specific statements
class StatementSegment(ansi.StatementSegment):
    """A generic segment, to any of its child subsegments."""

    match_grammar = ansi.StatementSegment.match_grammar.copy(
        insert=[
            Ref("AlterDefaultPrivilegesStatementSegment"),
            Ref("DropOwnedStatementSegment"),
            Ref("ReassignOwnedStatementSegment"),
            Ref("CommentOnStatementSegment"),
            Ref("AnalyzeStatementSegment"),
            Ref("CheckpointStatementSegment"),
            Ref("CreateTableAsStatementSegment"),
            Ref("AlterTriggerStatementSegment"),
            Ref("CreateEventTriggerStatementSegment"),
            Ref("AlterEventTriggerStatementSegment"),
            Ref("DropEventTriggerStatementSegment"),
            Ref("CreateTransformStatementSegment"),
            Ref("DropTransformStatementSegment"),
            Ref("CreateLanguageStatementSegment"),
            Ref("AlterLanguageStatementSegment"),
            Ref("DropLanguageStatementSegment"),
            Ref("SetStatementSegment"),
            Ref("SetTransactionStatementSegment"),
            Ref("AlterSystemStatementSegment"),
            Ref("AlterPolicyStatementSegment"),
            Ref("CreatePolicyStatementSegment"),
            Ref("DropPolicyStatementSegment"),
            Ref("CreateRuleStatementSegment"),
            Ref("AlterRuleStatementSegment"),
            Ref("DropRuleStatementSegment"),
            Ref("CreateDomainStatementSegment"),
            Ref("AlterDomainStatementSegment"),
            Ref("DropDomainStatementSegment"),
            Ref("CreateMaterializedViewStatementSegment"),
            Ref("AlterMaterializedViewStatementSegment"),
            Ref("DropMaterializedViewStatementSegment"),
            Ref("RefreshMaterializedViewStatementSegment"),
            Ref("AlterDatabaseStatementSegment"),
            Ref("DropDatabaseStatementSegment"),
            Ref("VacuumStatementSegment"),
            Ref("AlterFunctionStatementSegment"),
            Ref("CreateViewStatementSegment"),
            Ref("AlterViewStatementSegment"),
            Ref("ListenStatementSegment"),
            Ref("NotifyStatementSegment"),
            Ref("UnlistenStatementSegment"),
            Ref("LoadStatementSegment"),
            Ref("ResetStatementSegment"),
            Ref("DiscardStatementSegment"),
            Ref("AlterProcedureStatementSegment"),
            Ref("CreateProcedureStatementSegment"),
            Ref("DropProcedureStatementSegment"),
            Ref("AlterRoutineStatementSegment"),
            Ref("DropRoutineStatementSegment"),
            Ref("CopyStatementSegment"),
            Ref("DoStatementSegment"),
            Ref("AlterIndexStatementSegment"),
            Ref("ReindexStatementSegment"),
            Ref("AlterRoleStatementSegment"),
            Ref("AlterGroupStatementSegment"),
            Ref("CreateExtensionStatementSegment"),
            Ref("DropExtensionStatementSegment"),
            Ref("AlterExtensionStatementSegment"),
            Ref("CreateSubscriptionStatementSegment"),
            Ref("AlterSubscriptionStatementSegment"),
            Ref("DropSubscriptionStatementSegment"),
            Ref("CreatePublicationStatementSegment"),
            Ref("AlterPublicationStatementSegment"),
            Ref("DropPublicationStatementSegment"),
            Ref("CreateTypeStatementSegment"),
            Ref("AlterTypeStatementSegment"),
            Ref("CreateTextSearchConfigurationStatementSegment"),
            Ref("AlterTextSearchConfigurationStatementSegment"),
            Ref("DropTextSearchConfigurationStatementSegment"),
            Ref("CreateTextSearchObjectStatementSegment"),
            Ref("AlterTextSearchObjectStatementSegment"),
            Ref("DropTextSearchObjectStatementSegment"),
            Ref("AlterSchemaStatementSegment"),
            Ref("LockTableStatementSegment"),
            Ref("ClusterStatementSegment"),
            Ref("CreateCollationStatementSegment"),
            Ref("AlterCollationStatementSegment"),
            Ref("DropCollationStatementSegment"),
            Ref("CreateConversionStatementSegment"),
            Ref("AlterConversionStatementSegment"),
            Ref("DropConversionStatementSegment"),
            Ref("AlterLargeObjectStatementSegment"),
            Ref("CreateTablespaceStatementSegment"),
            Ref("AlterTablespaceStatementSegment"),
            Ref("DropTablespaceStatementSegment"),
            Ref("CallStoredProcedureSegment"),
            Ref("CreateServerStatementSegment"),
            Ref("AlterServerStatementSegment"),
            Ref("DropServerStatementSegment"),
            Ref("CreateUserMappingStatementSegment"),
            Ref("ImportForeignSchemaStatementSegment"),
            Ref("AlterUserMappingStatementSegment"),
            Ref("DropUserMappingStatementSegment"),
            Ref("CreateForeignTableStatementSegment"),
            Ref("DropAggregateStatementSegment"),
            Ref("CreateAggregateStatementSegment"),
            Ref("AlterAggregateStatementSegment"),
            Ref("CreateStatisticsStatementSegment"),
            Ref("AlterStatisticsStatementSegment"),
            Ref("DropStatisticsStatementSegment"),
            Ref("ShowStatementSegment"),
            Ref("SetConstraintsStatementSegment"),
            Ref("CreateForeignDataWrapperStatementSegment"),
            Ref("AlterForeignDataWrapperStatementSegment"),
            Ref("DropForeignDataWrapperStatementSegment"),
            Ref("MetaCommandQueryBufferStatement"),
            Ref("DropForeignTableStatement"),
            Ref("CreateOperatorStatementSegment"),
            Ref("AlterOperatorStatementSegment"),
            Ref("DropOperatorStatementSegment"),
            Ref("CreateOperatorFamilyStatementSegment"),
            Ref("AlterOperatorFamilyStatementSegment"),
            Ref("DropOperatorFamilyStatementSegment"),
            Ref("CreateOperatorClassStatementSegment"),
            Ref("AlterOperatorClassStatementSegment"),
            Ref("DropOperatorClassStatementSegment"),
            Ref("CreateAccessMethodStatementSegment"),
            Ref("DropAccessMethodStatementSegment"),
            Ref("AlterForeignTableStatementSegment"),
            Ref("SecurityLabelStatementSegment"),
            Ref("PrepareStatementSegment"),
            Ref("ExecuteStatementSegment"),
            Ref("DeallocateStatementSegment"),
            Ref("SetSessionAuthorizationStatementSegment"),
            Ref("ResetSessionAuthorizationStatementSegment"),
            Ref("DeclareStatementSegment"),
            Ref("FetchStatementSegment"),
            Ref("MoveStatementSegment"),
            Ref("CloseStatementSegment"),
        ],
    )


class CreateTriggerStatementSegment(ansi.CreateTriggerStatementSegment):
    """Create Trigger Statement.

    As Specified in https://www.postgresql.org/docs/14/sql-createtrigger.html
    """

    match_grammar = Sequence(
        "CREATE",
        Ref("OrReplaceGrammar", optional=True),
        Ref.keyword("CONSTRAINT", optional=True),
        "TRIGGER",
        Ref("TriggerReferenceSegment"),
        OneOf("BEFORE", "AFTER", Sequence("INSTEAD", "OF")),
        Delimited(
            "INSERT",
            "DELETE",
            "TRUNCATE",
            Sequence(
                "UPDATE",
                Sequence(
                    "OF",
                    Delimited(
                        Ref("ColumnReferenceSegment"),
                        terminators=["OR", "ON"],
                    ),
                    optional=True,
                ),
            ),
            delimiter="OR",
        ),
        "ON",
        Ref("TableReferenceSegment"),
        AnyNumberOf(
            Sequence("FROM", Ref("TableReferenceSegment")),
            OneOf(
                Sequence("NOT", "DEFERRABLE"),
                Sequence(
                    Ref.keyword("DEFERRABLE", optional=True),
                    OneOf(
                        Sequence("INITIALLY", "IMMEDIATE"),
                        Sequence("INITIALLY", "DEFERRED"),
                    ),
                ),
            ),
            Sequence(
                "REFERENCING",
                OneOf("OLD", "NEW"),
                "TABLE",
                "AS",
                Ref("TableReferenceSegment"),
                Sequence(
                    OneOf("OLD", "NEW"),
                    "TABLE",
                    "AS",
                    Ref("TableReferenceSegment"),
                    optional=True,
                ),
            ),
            Sequence(
                "FOR", Ref.keyword("EACH", optional=True), OneOf("ROW", "STATEMENT")
            ),
            Sequence("WHEN", Bracketed(Ref("ExpressionSegment"))),
        ),
        Sequence(
            "EXECUTE",
            OneOf("FUNCTION", "PROCEDURE"),
            Ref("FunctionSegment"),
        ),
    )


class AlterTriggerStatementSegment(BaseSegment):
    """Alter Trigger Statement.

    As Specified in https://www.postgresql.org/docs/14/sql-altertrigger.html
    """

    type = "alter_trigger"

    match_grammar = Sequence(
        "ALTER",
        "TRIGGER",
        Ref("TriggerReferenceSegment"),
        "ON",
        Ref("TableReferenceSegment"),
        OneOf(
            Sequence("RENAME", "TO", Ref("TriggerReferenceSegment")),
            Sequence(
                Ref.keyword("NO", optional=True),
                "DEPENDS",
                "ON",
                "EXTENSION",
                Ref("ExtensionReferenceSegment"),
            ),
        ),
    )


class DropTriggerStatementSegment(ansi.DropTriggerStatementSegment):
    """Drop Trigger Statement.

    As Specified in https://www.postgresql.org/docs/14/sql-droptrigger.html
    """

    match_grammar = Sequence(
        "DROP",
        "TRIGGER",
        Ref("IfExistsGrammar", optional=True),
        Ref("TriggerReferenceSegment"),
        "ON",
        Ref("TableReferenceSegment"),
        Ref("DropBehaviorGrammar", optional=True),
    )


class CreateEventTriggerStatementSegment(BaseSegment):
    """A `CREATE EVENT TRIGGER` statement.

    https://www.postgresql.org/docs/current/sql-createeventtrigger.html
    """

    type = "create_event_trigger_statement"

    # filter_variable IN (filter_value [, ... ])
    _filter = Sequence(
        Ref("SingleIdentifierGrammar"),
        "IN",
        Bracketed(Delimited(Ref("QuotedLiteralSegment"))),
    )

    match_grammar = Sequence(
        "CREATE",
        "EVENT",
        "TRIGGER",
        Ref("TriggerReferenceSegment"),
        "ON",
        # The event, e.g. ddl_command_start
        Ref("SingleIdentifierGrammar"),
        Sequence(
            "WHEN",
            _filter,
            AnyNumberOf(Sequence("AND", _filter)),
            optional=True,
        ),
        "EXECUTE",
        OneOf("FUNCTION", "PROCEDURE"),
        Ref("FunctionSegment"),
    )


class AlterEventTriggerStatementSegment(BaseSegment):
    """An `ALTER EVENT TRIGGER` statement.

    https://www.postgresql.org/docs/current/sql-altereventtrigger.html
    """

    type = "alter_event_trigger_statement"
    match_grammar = Sequence(
        "ALTER",
        "EVENT",
        "TRIGGER",
        Ref("TriggerReferenceSegment"),
        OneOf(
            "DISABLE",
            Sequence("ENABLE", OneOf("REPLICA", "ALWAYS", optional=True)),
            Sequence(
                "OWNER",
                "TO",
                Ref("RoleSpecificationGrammar"),
            ),
            Sequence("RENAME", "TO", Ref("TriggerReferenceSegment")),
        ),
    )


class DropEventTriggerStatementSegment(BaseSegment):
    """A `DROP EVENT TRIGGER` statement.

    https://www.postgresql.org/docs/current/sql-dropeventtrigger.html
    """

    type = "drop_event_trigger_statement"
    match_grammar = Sequence(
        "DROP",
        "EVENT",
        "TRIGGER",
        Ref("IfExistsGrammar", optional=True),
        Ref("TriggerReferenceSegment"),
        Ref("DropBehaviorGrammar", optional=True),
    )


class CreateTransformStatementSegment(BaseSegment):
    """A `CREATE TRANSFORM` statement.

    https://www.postgresql.org/docs/current/sql-createtransform.html
    """

    type = "create_transform_statement"
    match_grammar = Sequence(
        "CREATE",
        Ref("OrReplaceGrammar", optional=True),
        "TRANSFORM",
        "FOR",
        Ref("DatatypeSegment"),
        "LANGUAGE",
        Ref("SingleIdentifierGrammar"),
        Bracketed(
            Delimited(
                Sequence(
                    OneOf("FROM", "TO"),
                    "SQL",
                    "WITH",
                    "FUNCTION",
                    Ref("FunctionNameSegment"),
                    Ref("FunctionParameterListGrammar", optional=True),
                ),
            ),
        ),
    )


class DropTransformStatementSegment(BaseSegment):
    """A `DROP TRANSFORM` statement.

    https://www.postgresql.org/docs/current/sql-droptransform.html
    """

    type = "drop_transform_statement"
    match_grammar = Sequence(
        "DROP",
        "TRANSFORM",
        Ref("IfExistsGrammar", optional=True),
        "FOR",
        Ref("DatatypeSegment"),
        "LANGUAGE",
        Ref("SingleIdentifierGrammar"),
        Ref("DropBehaviorGrammar", optional=True),
    )


class CreateLanguageStatementSegment(BaseSegment):
    """A `CREATE LANGUAGE` statement.

    https://www.postgresql.org/docs/current/sql-createlanguage.html
    """

    type = "create_language_statement"
    match_grammar = Sequence(
        "CREATE",
        Ref("OrReplaceGrammar", optional=True),
        Ref.keyword("TRUSTED", optional=True),
        Ref.keyword("PROCEDURAL", optional=True),
        "LANGUAGE",
        Ref("ObjectReferenceSegment"),
        # Without a handler, this is the obsolete form that PostgreSQL runs as
        # `CREATE EXTENSION`.
        Sequence(
            Indent,
            "HANDLER",
            Ref("FunctionNameSegment"),
            Sequence("INLINE", Ref("FunctionNameSegment"), optional=True),
            OneOf(
                Sequence("VALIDATOR", Ref("FunctionNameSegment")),
                Sequence("NO", "VALIDATOR"),
                optional=True,
            ),
            Dedent,
            optional=True,
        ),
    )


class AlterLanguageStatementSegment(BaseSegment):
    """An `ALTER LANGUAGE` statement.

    https://www.postgresql.org/docs/current/sql-alterlanguage.html
    """

    type = "alter_language_statement"
    match_grammar = Sequence(
        "ALTER",
        Ref.keyword("PROCEDURAL", optional=True),
        "LANGUAGE",
        Ref("ObjectReferenceSegment"),
        OneOf(
            Sequence("RENAME", "TO", Ref("ObjectReferenceSegment")),
            Sequence(
                "OWNER",
                "TO",
                Ref("RoleSpecificationGrammar"),
            ),
        ),
    )


class DropLanguageStatementSegment(BaseSegment):
    """A `DROP LANGUAGE` statement.

    https://www.postgresql.org/docs/current/sql-droplanguage.html
    """

    type = "drop_language_statement"
    match_grammar = Sequence(
        "DROP",
        Ref.keyword("PROCEDURAL", optional=True),
        "LANGUAGE",
        Ref("IfExistsGrammar", optional=True),
        Delimited(Ref("ObjectReferenceSegment")),
        Ref("DropBehaviorGrammar", optional=True),
    )


class AliasExpressionSegment(ansi.AliasExpressionSegment):
    """A reference to an object with an `AS` clause.

    The optional AS keyword allows both implicit and explicit aliasing.
    """

    match_grammar = Sequence(
        Indent,
        Ref("AsAliasOperatorSegment", optional=True),
        OneOf(
            Sequence(
                Ref("SingleIdentifierGrammar"),
                Bracketed(Ref("SingleIdentifierListSegment"), optional=True),
            ),
            Sequence(
                Ref("SingleIdentifierGrammar", optional=True),
                Bracketed(
                    Delimited(
                        Sequence(Ref("ParameterNameSegment"), Ref("DatatypeSegment"))
                    )
                ),
            ),
        ),
        Dedent,
    )


class OperationClassReferenceSegment(ansi.ObjectReferenceSegment):
    """A reference to an operation class."""

    type = "operation_class_reference"


class ConflictActionSegment(BaseSegment):
    """A Conflict Action Statement used within an INSERT statement.

    As specified in https://www.postgresql.org/docs/14/sql-insert.html
    """

    type = "conflict_action"

    match_grammar = Sequence(
        "DO",
        OneOf(
            "NOTHING",
            Sequence(
                "UPDATE",
                Indent,
                "SET",
                ImplicitIndent,
                Delimited(
                    OneOf(
                        Sequence(
                            Ref("ColumnReferenceSegment"),
                            Ref("EqualsSegment"),
                            OneOf(Ref("ExpressionSegment"), "DEFAULT"),
                        ),
                        Sequence(
                            Bracketed(Delimited(Ref("ColumnReferenceSegment"))),
                            Ref("EqualsSegment"),
                            Ref.keyword("ROW", optional=True),
                            Bracketed(
                                Delimited(OneOf(Ref("ExpressionSegment"), "DEFAULT"))
                            ),
                        ),
                        Sequence(
                            Bracketed(Delimited(Ref("ColumnReferenceSegment"))),
                            Ref("EqualsSegment"),
                            Bracketed(Ref("SelectableGrammar")),
                        ),
                    )
                ),
                Dedent,
                Sequence("WHERE", Ref("ExpressionSegment"), optional=True),
                Dedent,
            ),
        ),
    )


class ConflictTargetSegment(BaseSegment):
    """A Conflict Target Statement used within an INSERT statement.

    As specified in https://www.postgresql.org/docs/14/sql-insert.html
    """

    type = "conflict_target"

    match_grammar = OneOf(
        Sequence(
            Bracketed(
                Delimited(
                    Sequence(
                        OneOf(
                            Ref("ColumnReferenceSegment"),
                            Bracketed(Ref("ExpressionSegment")),
                            Ref("FunctionSegment"),
                        ),
                        Sequence(
                            "COLLATE",
                            Ref("CollationReferenceSegment"),
                            optional=True,
                        ),
                        Ref("OperationClassReferenceSegment", optional=True),
                    )
                )
            ),
            Sequence("WHERE", Ref("ExpressionSegment"), optional=True),
        ),
        Sequence("ON", "CONSTRAINT", Ref("ParameterNameSegment")),
    )


class InsertStatementSegment(ansi.InsertStatementSegment):
    """An `INSERT` statement.

    https://www.postgresql.org/docs/14/sql-insert.html
    """

    match_grammar = Sequence(
        "INSERT",
        "INTO",
        Indent,
        Ref("TableReferenceSegment"),
        Ref("AsAliasExpressionSegment", optional=True),
        Ref("BracketedColumnReferenceListGrammar", optional=True),
        Dedent,
        Sequence("OVERRIDING", OneOf("SYSTEM", "USER"), "VALUE", optional=True),
        OneOf(
            Sequence("DEFAULT", "VALUES"),
            Ref("SelectableGrammar"),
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
            Ref("ReturningOldNewAliasesGrammar", optional=True),
            Indent,
            Delimited(
                OneOf(
                    Ref("StarSegment"),
                    Sequence(
                        Ref("ExpressionSegment"),
                        Ref("AsAliasExpressionSegment", optional=True),
                    ),
                ),
            ),
            Dedent,
            optional=True,
        ),
    )


class MergeMatchedClauseSegment(ansi.MergeMatchedClauseSegment):
    """The `WHEN MATCHED` clause within a `MERGE` statement.

    Overriding ANSI to allow `DO NOTHING`, which Postgres accepts as a merge
    action alongside `UPDATE` and `DELETE`.
    https://www.postgresql.org/docs/current/sql-merge.html
    """

    type = "merge_when_matched_clause"
    match_grammar: Matchable = Sequence(
        "WHEN",
        "MATCHED",
        Sequence("AND", Ref("ExpressionSegment"), optional=True),
        "THEN",
        Indent,
        OneOf(
            Ref("MergeUpdateClauseSegment"),
            Ref("MergeDeleteClauseSegment"),
            Sequence("DO", "NOTHING"),
        ),
        Dedent,
    )


class MergeNotMatchedClauseSegment(ansi.MergeNotMatchedClauseSegment):
    """The `WHEN NOT MATCHED [BY TARGET]` clause within a `MERGE` statement.

    Overriding ANSI to allow the optional `BY TARGET` qualifier (a PostgreSQL 17
    synonym for the plain `WHEN NOT MATCHED`) and `DO NOTHING`, which Postgres
    accepts as a merge action alongside `INSERT`.
    https://www.postgresql.org/docs/current/sql-merge.html
    """

    type = "merge_when_not_matched_clause"
    match_grammar: Matchable = Sequence(
        "WHEN",
        "NOT",
        "MATCHED",
        Sequence("BY", "TARGET", optional=True),
        Sequence("AND", Ref("ExpressionSegment"), optional=True),
        "THEN",
        Indent,
        OneOf(
            Ref("MergeInsertClauseSegment"),
            Sequence("DO", "NOTHING"),
        ),
        Dedent,
    )


class MergeInsertClauseSegment(ansi.MergeInsertClauseSegment):
    """`INSERT` clause within the `MERGE` statement.

    Overriding ANSI to allow `OVERRIDING { SYSTEM | USER } VALUE` and
    `DEFAULT VALUES`, as in the `INSERT` statement.
    https://www.postgresql.org/docs/current/sql-merge.html
    """

    match_grammar: Matchable = Sequence(
        "INSERT",
        Indent,
        Ref("BracketedColumnReferenceListGrammar", optional=True),
        Dedent,
        Sequence("OVERRIDING", OneOf("SYSTEM", "USER"), "VALUE", optional=True),
        OneOf(
            Ref("ValuesClauseSegment"),
            Sequence("DEFAULT", "VALUES"),
        ),
    )


class DropTypeStatementSegment(ansi.DropTypeStatementSegment):
    """Drop Type Statement.

    As specified in https://www.postgresql.org/docs/14/sql-droptype.html
    """

    match_grammar = Sequence(
        "DROP",
        "TYPE",
        Ref("IfExistsGrammar", optional=True),
        Delimited(Ref("DatatypeSegment")),
        Ref("DropBehaviorGrammar", optional=True),
    )


class SetStatementSegment(BaseSegment):
    """Set Statement.

    As specified in https://www.postgresql.org/docs/14/sql-set.html
    Also: https://www.postgresql.org/docs/15/sql-set-role.html (still a VariableSetStmt)
    https://github.com/postgres/postgres/blob/4380c2509d51febad34e1fac0cfaeb98aaa716c5/src/backend/parser/gram.y#L1584
    """

    type = "set_statement"

    match_grammar = Sequence(
        "SET",
        OneOf("SESSION", "LOCAL", optional=True),
        OneOf(
            Sequence(
                Ref("ParameterNameSegment"),
                OneOf("TO", Ref("EqualsSegment")),
                OneOf(
                    "DEFAULT",
                    Delimited(
                        Ref("LiteralGrammar"),
                        Ref("NakedIdentifierSegment"),
                        Ref("QuotedIdentifierSegment"),
                        # https://github.com/postgres/postgres/blob/4380c2509d51febad34e1fac0cfaeb98aaa716c5/src/backend/parser/gram.y#L1810-L1815
                        Ref("OnKeywordAsIdentifierSegment"),
                    ),
                ),
            ),
            Sequence(
                "TIME",
                "ZONE",
                OneOf(
                    "LOCAL",
                    "DEFAULT",
                    Ref("QuotedLiteralSegment"),
                    Ref("NumericLiteralSegment"),
                    Ref("QualifiedNumericLiteralSegment"),
                    Ref("IntervalExpressionSegment"),
                    Ref("NakedIdentifierSegment"),
                    Ref("QuotedIdentifierSegment"),
                ),
            ),
            Sequence("SCHEMA", Ref("QuotedLiteralSegment")),
            Sequence("ROLE", OneOf("NONE", Ref("RoleReferenceSegment"))),
        ),
    )


class SetTransactionStatementSegment(BaseSegment):
    """A `SET TRANSACTION` or `SET SESSION CHARACTERISTICS` statement.

    https://www.postgresql.org/docs/current/sql-set-transaction.html
    """

    type = "set_transaction_statement"

    match_grammar = Sequence(
        "SET",
        OneOf(
            # SET TRANSACTION transaction_mode [, ...]
            # SET TRANSACTION SNAPSHOT snapshot_id
            # PostgreSQL's grammar also takes SESSION or LOCAL before these.
            Sequence(
                OneOf("SESSION", "LOCAL", optional=True),
                "TRANSACTION",
                OneOf(
                    Sequence("SNAPSHOT", Ref("QuotedLiteralSegment")),
                    Ref("TransactionModeListGrammar"),
                ),
            ),
            # SET SESSION CHARACTERISTICS AS TRANSACTION transaction_mode [, ...]
            # As with SET SESSION AUTHORIZATION, SESSION or LOCAL can come first.
            Sequence(
                OneOf(
                    Sequence(Ref.keyword("LOCAL", optional=True), "SESSION"),
                    Sequence(Ref.keyword("SESSION", optional=True), "SESSION"),
                ),
                "CHARACTERISTICS",
                "AS",
                "TRANSACTION",
                Ref("TransactionModeListGrammar"),
            ),
        ),
    )


class AlterSystemStatementSegment(BaseSegment):
    """An `ALTER SYSTEM` statement.

    As specified in https://www.postgresql.org/docs/current/sql-altersystem.html
    """

    type = "alter_system_statement"

    match_grammar = Sequence(
        "ALTER",
        "SYSTEM",
        OneOf(
            Sequence(
                "SET",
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
            Sequence("RESET", OneOf("ALL", Ref("ParameterNameSegment"))),
        ),
    )


class CreatePolicyStatementSegment(BaseSegment):
    """A `CREATE POLICY` statement.

    As Specified in https://www.postgresql.org/docs/14/sql-createpolicy.html
    """

    type = "create_policy_statement"
    match_grammar = Sequence(
        "CREATE",
        "POLICY",
        Ref("ObjectReferenceSegment"),
        "ON",
        Ref("TableReferenceSegment"),
        Sequence("AS", OneOf("PERMISSIVE", "RESTRICTIVE"), optional=True),
        Sequence(
            "FOR", OneOf("ALL", "SELECT", "INSERT", "UPDATE", "DELETE"), optional=True
        ),
        Sequence(
            "TO",
            Delimited("PUBLIC", Ref("RoleSpecificationGrammar")),
            optional=True,
        ),
        Sequence("USING", Bracketed(Ref("ExpressionSegment")), optional=True),
        Sequence("WITH", "CHECK", Bracketed(Ref("ExpressionSegment")), optional=True),
    )


class CallStoredProcedureSegment(BaseSegment):
    """This is a CALL statement used to execute a stored procedure.

    https://www.postgresql.org/docs/14/sql-call.html
    """

    type = "call_statement"

    match_grammar = Sequence(
        "CALL",
        Ref("FunctionSegment"),
    )


class CreateDomainStatementSegment(BaseSegment):
    """A `CREATE Domain` statement.

    As Specified in https://www.postgresql.org/docs/current/sql-createdomain.html
    """

    type = "create_domain_statement"
    match_grammar = Sequence(
        "CREATE",
        "DOMAIN",
        Ref("ObjectReferenceSegment"),
        Sequence("AS", optional=True),
        Ref("DatatypeSegment"),
        # The synopsis puts COLLATE and DEFAULT before the constraints, but
        # PostgreSQL takes them in any order, and pg_dump writes `NOT NULL DEFAULT 1`.
        AnyNumberOf(
            Sequence("COLLATE", Ref("CollationReferenceSegment")),
            Sequence("DEFAULT", Ref("ExpressionSegment")),
            Sequence(
                Sequence(
                    "CONSTRAINT",
                    Ref("ObjectReferenceSegment"),
                    optional=True,
                ),
                OneOf(
                    Sequence(Ref.keyword("NOT", optional=True), "NULL"),
                    Sequence("CHECK", Ref("ExpressionSegment")),
                ),
            ),
        ),
    )


class AlterDomainStatementSegment(BaseSegment):
    """An `ALTER DOMAIN` statement.

    As Specified in https://www.postgresql.org/docs/current/sql-alterdomain.html
    """

    type = "alter_domain_statement"
    match_grammar: Matchable = Sequence(
        "ALTER",
        "DOMAIN",
        Ref("ObjectReferenceSegment"),
        OneOf(
            Sequence(
                "SET",
                "DEFAULT",
                Ref("ExpressionSegment"),
            ),
            Sequence(
                "DROP",
                "DEFAULT",
            ),
            Sequence(OneOf("SET", "DROP"), "NOT", "NULL"),
            Sequence(
                "ADD",
                Sequence(
                    "CONSTRAINT",
                    Ref("ObjectReferenceSegment"),
                    optional=True,
                ),
                OneOf(
                    Sequence(Ref.keyword("NOT", optional=True), "NULL"),
                    Sequence("CHECK", Ref("ExpressionSegment")),
                ),
                Sequence("NOT", "VALID", optional=True),
            ),
            Sequence(
                "DROP",
                "CONSTRAINT",
                Ref("IfExistsGrammar", optional=True),
                Ref("ObjectReferenceSegment"),
                OneOf("RESTRICT", "CASCADE", optional=True),
            ),
            Sequence(
                "RENAME",
                "CONSTRAINT",
                Ref("ObjectReferenceSegment"),
                "TO",
                Ref("ObjectReferenceSegment"),
            ),
            Sequence(
                "VALIDATE",
                "CONSTRAINT",
                Ref("ObjectReferenceSegment"),
            ),
            Sequence(
                "OWNER",
                "TO",
                Ref("RoleSpecificationGrammar"),
            ),
            Sequence(
                "RENAME",
                "TO",
                Ref("ObjectReferenceSegment"),
            ),
            Sequence(
                "SET",
                "SCHEMA",
                Ref("ObjectReferenceSegment"),
            ),
        ),
    )


class DropDomainStatementSegment(BaseSegment):
    """Drop Domain Statement.

    As Specified in https://www.postgresql.org/docs/current/sql-dropdomain.html
    """

    type = "drop_domain_statement"
    match_grammar = Sequence(
        "DROP",
        "DOMAIN",
        Ref("IfExistsGrammar", optional=True),
        Delimited(Ref("ObjectReferenceSegment")),
        Ref("DropBehaviorGrammar", optional=True),
    )


class DropPolicyStatementSegment(BaseSegment):
    """A `DROP POLICY` statement.

    As Specified in https://www.postgresql.org/docs/14/sql-droppolicy.html
    """

    type = "drop_policy_statement"
    match_grammar = Sequence(
        "DROP",
        "POLICY",
        Ref("IfExistsGrammar", optional=True),
        Ref("ObjectReferenceSegment"),
        "ON",
        Ref("TableReferenceSegment"),
        Ref("DropBehaviorGrammar", optional=True),
    )


class CreateRuleStatementSegment(BaseSegment):
    """A `CREATE RULE` statement.

    https://www.postgresql.org/docs/current/sql-createrule.html
    """

    # A rule action is a SELECT, INSERT, UPDATE, DELETE or NOTIFY command.
    _rule_action = OneOf(
        Ref("SelectableGrammar"),
        Ref("NotifyStatementSegment"),
    )

    type = "create_rule_statement"
    match_grammar = Sequence(
        "CREATE",
        Ref("OrReplaceGrammar", optional=True),
        "RULE",
        Ref("ObjectReferenceSegment"),
        "AS",
        "ON",
        OneOf("SELECT", "INSERT", "UPDATE", "DELETE"),
        "TO",
        Ref("TableReferenceSegment"),
        Ref("WhereClauseSegment", optional=True),
        "DO",
        OneOf("ALSO", "INSTEAD", optional=True),
        OneOf(
            "NOTHING",
            # `( command ; command ... )`, where PostgreSQL also allows empty
            # commands, so extra and trailing semicolons.
            Bracketed(
                AnyNumberOf(Ref("DelimiterGrammar")),
                Delimited(
                    _rule_action,
                    delimiter=AnyNumberOf(Ref("DelimiterGrammar"), min_times=1),
                    allow_trailing=True,
                    optional=True,
                ),
            ),
            _rule_action,
        ),
    )


class AlterRuleStatementSegment(BaseSegment):
    """An `ALTER RULE` statement.

    https://www.postgresql.org/docs/current/sql-alterrule.html
    """

    type = "alter_rule_statement"
    match_grammar = Sequence(
        "ALTER",
        "RULE",
        Ref("ObjectReferenceSegment"),
        "ON",
        Ref("TableReferenceSegment"),
        "RENAME",
        "TO",
        Ref("ObjectReferenceSegment"),
    )


class DropRuleStatementSegment(BaseSegment):
    """A `DROP RULE` statement.

    https://www.postgresql.org/docs/current/sql-droprule.html
    """

    type = "drop_rule_statement"
    match_grammar = Sequence(
        "DROP",
        "RULE",
        Ref("IfExistsGrammar", optional=True),
        Ref("ObjectReferenceSegment"),
        "ON",
        Ref("TableReferenceSegment"),
        Ref("DropBehaviorGrammar", optional=True),
    )


class LoadStatementSegment(BaseSegment):
    """A `LOAD` statement.

    As Specified in https://www.postgresql.org/docs/14/sql-load.html
    """

    type = "load_statement"
    match_grammar = Sequence(
        "LOAD",
        Ref("QuotedLiteralSegment"),
    )


class ResetStatementSegment(BaseSegment):
    """A `RESET` statement.

    As Specified in https://www.postgresql.org/docs/14/sql-reset.html
    Also, RESET ROLE from: https://www.postgresql.org/docs/15/sql-set-role.html
    """

    type = "reset_statement"
    match_grammar = Sequence(
        "RESET",
        OneOf(
            "ALL",
            "ROLE",
            Sequence("TIME", "ZONE"),
            Ref("ParameterNameSegment"),
        ),
    )


class DiscardStatementSegment(BaseSegment):
    """A `DISCARD` statement.

    As Specified in https://www.postgresql.org/docs/14/sql-discard.html
    """

    type = "discard_statement"
    match_grammar = Sequence(
        "DISCARD",
        OneOf(
            "ALL",
            "PLANS",
            "SEQUENCES",
            "TEMPORARY",
            "TEMP",
        ),
    )


class TransactionStatementSegment(ansi.TransactionStatementSegment):
    """A transaction control statement.

    `BEGIN`, `START TRANSACTION`, `COMMIT`, `END`, `ROLLBACK` and `ABORT`, with
    savepoints and two-phase commit.

    https://www.postgresql.org/docs/current/sql-begin.html
    https://www.postgresql.org/docs/current/sql-start-transaction.html
    https://www.postgresql.org/docs/current/sql-commit.html
    https://www.postgresql.org/docs/current/sql-rollback.html
    https://www.postgresql.org/docs/current/sql-abort.html
    https://www.postgresql.org/docs/current/sql-savepoint.html
    https://www.postgresql.org/docs/current/sql-release-savepoint.html
    https://www.postgresql.org/docs/current/sql-rollback-to.html
    https://www.postgresql.org/docs/current/sql-prepare-transaction.html
    https://www.postgresql.org/docs/current/sql-commit-prepared.html
    https://www.postgresql.org/docs/current/sql-rollback-prepared.html
    """

    _and_chain = Sequence("AND", Ref.keyword("NO", optional=True), "CHAIN")

    match_grammar = OneOf(
        # BEGIN [ WORK | TRANSACTION ] [ transaction_mode [, ...] ]
        Sequence(
            "BEGIN",
            OneOf("TRANSACTION", "WORK", optional=True),
            Ref("TransactionModeListGrammar", optional=True),
        ),
        # START TRANSACTION [ transaction_mode [, ...] ]
        Sequence(
            "START",
            "TRANSACTION",
            Ref("TransactionModeListGrammar", optional=True),
        ),
        # COMMIT | END | ABORT [ WORK | TRANSACTION ] [ AND [ NO ] CHAIN ]
        Sequence(
            OneOf("COMMIT", "END", "ABORT"),
            OneOf("TRANSACTION", "WORK", optional=True),
            Sequence(_and_chain, optional=True),
        ),
        # ROLLBACK [ WORK | TRANSACTION ] [ AND [ NO ] CHAIN ]
        # ROLLBACK [ WORK | TRANSACTION ] TO [ SAVEPOINT ] savepoint_name
        Sequence(
            "ROLLBACK",
            OneOf("TRANSACTION", "WORK", optional=True),
            OneOf(
                _and_chain,
                Sequence(
                    "TO",
                    Ref.keyword("SAVEPOINT", optional=True),
                    Ref("ObjectReferenceSegment"),
                ),
                optional=True,
            ),
        ),
        # SAVEPOINT savepoint_name
        Sequence("SAVEPOINT", Ref("ObjectReferenceSegment")),
        # RELEASE [ SAVEPOINT ] savepoint_name
        Sequence(
            "RELEASE",
            Ref.keyword("SAVEPOINT", optional=True),
            Ref("ObjectReferenceSegment"),
        ),
        # PREPARE TRANSACTION transaction_id
        Sequence("PREPARE", "TRANSACTION", Ref("QuotedLiteralSegment")),
        # COMMIT PREPARED transaction_id
        # ROLLBACK PREPARED transaction_id
        Sequence(
            OneOf("COMMIT", "ROLLBACK"),
            "PREPARED",
            Ref("QuotedLiteralSegment"),
        ),
    )


class ListenStatementSegment(BaseSegment):
    """A `LISTEN` statement.

    As Specified in https://www.postgresql.org/docs/14/sql-listen.html
    """

    type = "listen_statement"
    match_grammar = Sequence("LISTEN", Ref("SingleIdentifierGrammar"))


class NotifyStatementSegment(BaseSegment):
    """A `NOTIFY` statement.

    As Specified in https://www.postgresql.org/docs/14/sql-notify.html
    """

    type = "notify_statement"
    match_grammar = Sequence(
        "NOTIFY",
        Ref("SingleIdentifierGrammar"),
        Sequence(
            Ref("CommaSegment"),
            Ref("QuotedLiteralSegment"),
            optional=True,
        ),
    )


class UnlistenStatementSegment(BaseSegment):
    """A `UNLISTEN` statement.

    As Specified in https://www.postgresql.org/docs/14/sql-unlisten.html
    """

    type = "unlisten_statement"
    match_grammar = Sequence(
        "UNLISTEN",
        OneOf(
            Ref("SingleIdentifierGrammar"),
            Ref("StarSegment"),
        ),
    )


class TruncateStatementSegment(ansi.TruncateStatementSegment):
    """`TRUNCATE TABLE` statement.

    https://www.postgresql.org/docs/14/sql-truncate.html
    """

    match_grammar = Sequence(
        "TRUNCATE",
        Ref.keyword("TABLE", optional=True),
        Indent,
        Delimited(
            OneOf(
                Sequence(
                    Ref.keyword("ONLY", optional=True),
                    Ref("TableReferenceSegment"),
                ),
                Sequence(
                    Ref("TableReferenceSegment"),
                    Ref("StarSegment", optional=True),
                ),
            ),
        ),
        Dedent,
        Sequence(
            OneOf("RESTART", "CONTINUE"),
            "IDENTITY",
            optional=True,
        ),
        Ref(
            "DropBehaviorGrammar",
            optional=True,
        ),
    )


class CopyStatementSegment(BaseSegment):
    """A `COPY` statement.

    As Specified in https://www.postgresql.org/docs/current/sql-copy.html
    """

    type = "copy_statement"

    _target_subset = OneOf(
        Ref("QuotedLiteralSegment"),
        Sequence(
            "PROGRAM",
            OneOf(Ref("QuotedLiteralSegment"), Ref("PsqlVariableGrammar")),
        ),
        Ref("PsqlVariableGrammar"),
    )

    _table_definition = Sequence(
        Ref("TableReferenceSegment"),
        Bracketed(Delimited(Ref("ColumnReferenceSegment")), optional=True),
    )

    _option = Sequence(
        Ref.keyword("WITH", optional=True),
        Bracketed(
            Delimited(
                AnySetOf(
                    Sequence(
                        "FORMAT",
                        OneOf(
                            Ref("SingleIdentifierGrammar"),
                            "BINARY",
                        ),
                    ),
                    Sequence("FREEZE", Ref("OptionBooleanGrammar", optional=True)),
                    Sequence("DELIMITER", Ref("QuotedLiteralSegment")),
                    Sequence("NULL", Ref("QuotedLiteralSegment")),
                    # PostgreSQL 16+
                    Sequence("DEFAULT", Ref("QuotedLiteralSegment")),
                    Sequence(
                        "HEADER",
                        OneOf(Ref("OptionBooleanGrammar"), "MATCH", optional=True),
                    ),
                    Sequence("QUOTE", Ref("QuotedLiteralSegment")),
                    Sequence("ESCAPE", Ref("QuotedLiteralSegment")),
                    Sequence(
                        "FORCE_QUOTE",
                        OneOf(
                            Bracketed(Delimited(Ref("ColumnReferenceSegment"))),
                            Ref("StarSegment"),
                        ),
                    ),
                    Sequence(
                        "FORCE_NOT_NULL",
                        OneOf(
                            Bracketed(Delimited(Ref("ColumnReferenceSegment"))),
                            Ref("StarSegment"),
                        ),
                    ),
                    Sequence(
                        "FORCE_NULL",
                        OneOf(
                            Bracketed(Delimited(Ref("ColumnReferenceSegment"))),
                            Ref("StarSegment"),
                        ),
                    ),
                    # PostgreSQL 17+
                    Sequence("ON_ERROR", OneOf("STOP", "IGNORE")),
                    # PostgreSQL 18+
                    Sequence("REJECT_LIMIT", Ref("NumericLiteralSegment")),
                    Sequence("ENCODING", Ref("QuotedLiteralSegment")),
                    # PostgreSQL 17+ (SILENT added in 18)
                    Sequence("LOG_VERBOSITY", OneOf("DEFAULT", "VERBOSE", "SILENT")),
                )
            )
        ),
        optional=True,
    )

    _postgres9_compatible_stdin_options = Sequence(
        Ref.keyword("WITH", optional=True),
        AnySetOf(
            Sequence("BINARY"),
            Sequence(
                "DELIMITER",
                Ref.keyword("AS", optional=True),
                Ref("QuotedLiteralSegment"),
            ),
            Sequence(
                "NULL", Ref.keyword("AS", optional=True), Ref("QuotedLiteralSegment")
            ),
            Sequence(
                "CSV",
                OneOf(
                    "HEADER",
                    Sequence(
                        "QUOTE",
                        Ref.keyword("AS", optional=True),
                        Ref("QuotedLiteralSegment"),
                    ),
                    Sequence(
                        "ESCAPE",
                        Ref.keyword("AS", optional=True),
                        Ref("QuotedLiteralSegment"),
                    ),
                    Sequence(
                        "FORCE",
                        "NOT",
                        "NULL",
                        Delimited(Ref("ColumnReferenceSegment")),
                    ),
                    optional=True,
                ),
            ),
            optional=True,
        ),
        optional=True,
    )

    _postgres9_compatible_stdout_options = Sequence(
        Ref.keyword("WITH", optional=True),
        AnySetOf(
            Sequence("BINARY"),
            Sequence(
                "DELIMITER",
                Ref.keyword("AS", optional=True),
                Ref("QuotedLiteralSegment"),
            ),
            Sequence(
                "NULL", Ref.keyword("AS", optional=True), Ref("QuotedLiteralSegment")
            ),
            Sequence(
                "CSV",
                OneOf(
                    "HEADER",
                    Sequence(
                        "QUOTE",
                        Ref.keyword("AS", optional=True),
                        Ref("QuotedLiteralSegment"),
                    ),
                    Sequence(
                        "ESCAPE",
                        Ref.keyword("AS", optional=True),
                        Ref("QuotedLiteralSegment"),
                    ),
                    Sequence(
                        "FORCE",
                        "QUOTE",
                        OneOf(
                            Bracketed(Delimited(Ref("ColumnReferenceSegment"))),
                            Ref("StarSegment"),
                        ),
                    ),
                    optional=True,
                ),
            ),
            optional=True,
        ),
        optional=True,
    )

    match_grammar = Sequence(
        "COPY",
        OneOf(
            Sequence(
                _table_definition,
                "FROM",
                OneOf(
                    _target_subset,
                    Sequence("STDIN"),
                ),
                _option,
                Sequence("WHERE", Ref("ExpressionSegment"), optional=True),
            ),
            Sequence(
                _table_definition,
                "FROM",
                OneOf(
                    Ref("QuotedLiteralSegment"),
                    Ref("PsqlVariableGrammar"),
                    Sequence("STDIN"),
                ),
                _postgres9_compatible_stdin_options,
            ),
            Sequence(
                OneOf(_table_definition, Bracketed(Ref("SelectableGrammar"))),
                "TO",
                OneOf(
                    _target_subset,
                    Sequence("STDOUT"),
                ),
                _option,
            ),
            Sequence(
                OneOf(_table_definition, Bracketed(Ref("SelectableGrammar"))),
                "TO",
                OneOf(
                    Ref("QuotedLiteralSegment"),
                    Ref("PsqlVariableGrammar"),
                    Sequence("STDOUT"),
                ),
                _postgres9_compatible_stdout_options,
            ),
        ),
    )


class LanguageClauseSegment(BaseSegment):
    """Clause specifying language used for executing anonymous code blocks."""

    type = "language_clause"

    match_grammar = Sequence(
        "LANGUAGE",
        OneOf(Ref("SingleIdentifierGrammar"), Ref("SingleQuotedIdentifierSegment")),
    )


class DoStatementSegment(BaseSegment):
    """A `DO` statement for executing anonymous code blocks.

    As specified in https://www.postgresql.org/docs/14/sql-do.html
    """

    type = "do_statement"

    match_grammar = Sequence(
        "DO",
        OneOf(
            Sequence(
                Ref("LanguageClauseSegment", optional=True),
                Ref("QuotedLiteralSegment"),
            ),
            Sequence(
                Ref("QuotedLiteralSegment"),
                Ref("LanguageClauseSegment", optional=True),
            ),
        ),
    )


class CTEDefinitionSegment(ansi.CTEDefinitionSegment):
    """A CTE Definition from a WITH statement.

    https://www.postgresql.org/docs/17/queries-with.html

    Data-Modifying Statements (INSERT, UPDATE, DELETE, MERGE) in WITH are
    matched by ansi.SelectableGrammar > NonWithSelectableGrammar.
    """

    match_grammar = Sequence(
        Ref("SingleIdentifierGrammar"),
        Ref("CTEColumnList", optional=True),
        "AS",
        Sequence(Ref.keyword("NOT", optional=True), "MATERIALIZED", optional=True),
        Bracketed(
            Ref("SelectableGrammar"),
            parse_mode=ParseMode.GREEDY,
        ),
        OneOf(
            Sequence(
                "SEARCH",
                OneOf(
                    "BREADTH",
                    "DEPTH",
                ),
                "FIRST",
                "BY",
                Ref("ColumnReferenceSegment"),
                "SET",
                Ref("ColumnReferenceSegment"),
            ),
            Sequence(
                "CYCLE",
                Ref("ColumnReferenceSegment"),
                "SET",
                Ref("ColumnReferenceSegment"),
                "USING",
                Ref("ColumnReferenceSegment"),
            ),
            optional=True,
        ),
    )


class ValuesClauseSegment(ansi.ValuesClauseSegment):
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
                ),
                parse_mode=ParseMode.GREEDY,
            ),
        ),
        Dedent,
        Ref("AliasExpressionSegment", optional=True),
        Ref("OrderByClauseSegment", optional=True),
        Ref("LimitClauseSegment", optional=True),
    )


class UnorderedExplicitTableSegment(BaseSegment):
    """A `TABLE` command, short for `SELECT * FROM table_name`.

    This version has no ORDER BY, LIMIT etc., so that in a set expression
    those clauses belong to the set expression.

    https://www.postgresql.org/docs/current/sql-select.html#SQL-TABLE
    """

    type = "explicit_table"
    match_grammar: Matchable = Sequence(
        "TABLE",
        Ref.keyword("ONLY", optional=True),
        Ref("TableReferenceSegment"),
        Ref("StarSegment", optional=True),
    )


class ExplicitTableSegment(UnorderedExplicitTableSegment):
    """A `TABLE` command, which can be followed by ORDER BY, LIMIT etc.

    https://www.postgresql.org/docs/current/sql-select.html#SQL-TABLE
    """

    match_grammar: Matchable = UnorderedExplicitTableSegment.match_grammar.copy(
        insert=[
            Ref("OrderByClauseSegment", optional=True),
            Ref("LimitClauseSegment", optional=True),
            Ref("OffsetClauseSegment", optional=True),
            Ref("FetchClauseSegment", optional=True),
            Ref("ForClauseSegment", optional=True),
        ],
    )


class DeleteStatementSegment(ansi.DeleteStatementSegment):
    """A `DELETE` statement.

    https://www.postgresql.org/docs/14/sql-delete.html
    """

    match_grammar = Sequence(
        "DELETE",
        "FROM",
        Ref.keyword("ONLY", optional=True),
        Indent,
        Ref("TableReferenceSegment"),
        Ref("StarSegment", optional=True),
        Ref("AliasExpressionSegment", optional=True),
        Dedent,
        Sequence(
            "USING",
            Indent,
            Delimited(
                Sequence(
                    Ref("TableExpressionSegment"),
                    Ref("AliasExpressionSegment", optional=True),
                ),
            ),
            Dedent,
            optional=True,
        ),
        Ref("JoinClauseSegment", optional=True),
        OneOf(
            Sequence("WHERE", "CURRENT", "OF", Ref("ObjectReferenceSegment")),
            Ref("WhereClauseSegment"),
            optional=True,
        ),
        Sequence(
            "RETURNING",
            Ref("ReturningOldNewAliasesGrammar", optional=True),
            Indent,
            Delimited(
                OneOf(
                    Ref("StarSegment"),
                    Sequence(
                        Ref("ExpressionSegment"),
                        Ref("AliasExpressionSegment", optional=True),
                    ),
                ),
            ),
            Dedent,
            optional=True,
        ),
    )


class SetClauseSegment(BaseSegment):
    """SQL 1992 set clause.

    <set clause> ::=
              <object column> <equals operator> <update source>

         <update source> ::=
                <value expression>
              | <null specification>
              | DEFAULT

         <object column> ::= <column name>
    """

    type = "set_clause"

    match_grammar: Matchable = Sequence(
        OneOf(
            Sequence(
                Ref("ColumnReferenceSegment"),
                Ref("ArrayAccessorSegment", optional=True),
                Ref("EqualsSegment"),
                OneOf(
                    Ref("LiteralGrammar"),
                    Ref("BareFunctionSegment"),
                    Ref("FunctionSegment"),
                    Ref("ColumnReferenceSegment"),
                    Ref("ExpressionSegment"),
                    "DEFAULT",
                ),
                AnyNumberOf(Ref("ShorthandCastSegment")),
            ),
            Sequence(
                Bracketed(
                    Delimited(
                        Ref("ColumnReferenceSegment"),
                    ),
                ),
                Ref("EqualsSegment"),
                Bracketed(
                    OneOf(
                        # Potentially a bracketed SELECT
                        Ref("SelectableGrammar"),
                        # Or a delimited list of literals
                        Delimited(
                            Sequence(
                                OneOf(
                                    Ref("LiteralGrammar"),
                                    Ref("BareFunctionSegment"),
                                    Ref("FunctionSegment"),
                                    Ref("ColumnReferenceSegment"),
                                    Ref("ExpressionSegment"),
                                    "DEFAULT",
                                ),
                                AnyNumberOf(Ref("ShorthandCastSegment")),
                            ),
                        ),
                    ),
                ),
            ),
        ),
    )


class UpdateStatementSegment(BaseSegment):
    """An `Update` statement.

    https://www.postgresql.org/docs/current/sql-update.html
    """

    type = "update_statement"
    match_grammar: Matchable = Sequence(
        # TODO add [ WITH [ RECURSIVE ] with_query [, ...] ]
        "UPDATE",
        Ref.keyword("ONLY", optional=True),
        Indent,
        Ref("TableReferenceSegment"),
        # SET is not a reserved word in all dialects (e.g. RedShift)
        # So specifically exclude as an allowed implicit alias to avoid parsing errors
        Ref("AliasExpressionSegment", exclude=Ref.keyword("SET"), optional=True),
        Dedent,
        Ref("SetClauseListSegment"),
        Ref("FromClauseSegment", optional=True),
        OneOf(
            Sequence("WHERE", "CURRENT", "OF", Ref("ObjectReferenceSegment")),
            Ref("WhereClauseSegment"),
            optional=True,
        ),
        Sequence(
            "RETURNING",
            Ref("ReturningOldNewAliasesGrammar", optional=True),
            Indent,
            Delimited(
                OneOf(
                    Ref("StarSegment"),
                    Sequence(
                        Ref("ExpressionSegment"),
                        Ref("AliasExpressionSegment", optional=True),
                    ),
                ),
            ),
            Dedent,
            optional=True,
        ),
    )


class CreateTypeStatementSegment(BaseSegment):
    """A `CREATE TYPE` statement.

    https://www.postgresql.org/docs/current/sql-createtype.html
    """

    type = "create_type_statement"
    match_grammar: Matchable = Sequence(
        "CREATE",
        "TYPE",
        Ref("DatatypeSegment"),
        Sequence("AS", OneOf("ENUM", "RANGE", optional=True), optional=True),
        Bracketed(Delimited(Anything(), optional=True), optional=True),
    )


class CreateTextSearchConfigurationStatementSegment(BaseSegment):
    """A `CREATE TEXT SEARCH CONFIGURATION` statement.

    https://www.postgresql.org/docs/current/sql-createtsconfig.html
    """

    type = "create_text_search_configuration_statement"
    match_grammar: Matchable = Sequence(
        "CREATE",
        "TEXT",
        "SEARCH",
        "CONFIGURATION",
        Ref("ObjectReferenceSegment"),
        Bracketed(
            OneOf(
                Sequence("PARSER", Ref("EqualsSegment"), Ref("ObjectReferenceSegment")),
                Sequence("COPY", Ref("EqualsSegment"), Ref("ObjectReferenceSegment")),
            )
        ),
    )


class AlterTextSearchConfigurationStatementSegment(BaseSegment):
    """An `ALTER TEXT SEARCH CONFIGURATION` statement.

    https://www.postgresql.org/docs/current/sql-altertsconfig.html
    """

    type = "alter_text_search_configuration_statement"
    match_grammar: Matchable = Sequence(
        "ALTER",
        "TEXT",
        "SEARCH",
        "CONFIGURATION",
        Ref("ObjectReferenceSegment"),
        OneOf(
            Sequence(
                "ADD",
                "MAPPING",
                "FOR",
                Delimited(Ref("ObjectReferenceSegment")),
                "WITH",
                Delimited(Ref("ObjectReferenceSegment")),
            ),
            Sequence(
                "ALTER",
                "MAPPING",
                "FOR",
                Delimited(Ref("ObjectReferenceSegment")),
                "WITH",
                Delimited(Ref("ObjectReferenceSegment")),
            ),
            Sequence(
                "ALTER",
                "MAPPING",
                "REPLACE",
                Ref("ObjectReferenceSegment"),
                "WITH",
                Ref("ObjectReferenceSegment"),
            ),
            Sequence(
                "ALTER",
                "MAPPING",
                "FOR",
                Delimited(Ref("ObjectReferenceSegment")),
                "REPLACE",
                Ref("ObjectReferenceSegment"),
                "WITH",
                Ref("ObjectReferenceSegment"),
            ),
            Sequence(
                "DROP",
                "MAPPING",
                Ref("IfExistsGrammar", optional=True),
                "FOR",
                Delimited(Ref("ObjectReferenceSegment")),
            ),
            Sequence(
                "RENAME",
                "TO",
                Ref("ObjectReferenceSegment"),
            ),
            Sequence(
                "OWNER",
                "TO",
                Ref("RoleSpecificationGrammar"),
            ),
            Sequence(
                "SET",
                "SCHEMA",
                Ref("ObjectReferenceSegment"),
            ),
        ),
    )


class DropTextSearchConfigurationStatementSegment(BaseSegment):
    """A `DROP TEXT SEARCH CONFIGURATION` statement.

    https://www.postgresql.org/docs/current/sql-droptsconfig.html
    """

    type = "drop_text_search_configuration_statement"
    match_grammar: Matchable = Sequence(
        "DROP",
        "TEXT",
        "SEARCH",
        "CONFIGURATION",
        Ref("IfExistsGrammar", optional=True),
        Ref("ObjectReferenceSegment"),
        Ref("DropBehaviorGrammar", optional=True),
    )


class CreateTextSearchObjectStatementSegment(BaseSegment):
    """A `CREATE TEXT SEARCH DICTIONARY`, `PARSER` or `TEMPLATE` statement.

    https://www.postgresql.org/docs/current/sql-createtsdictionary.html
    https://www.postgresql.org/docs/current/sql-createtsparser.html
    https://www.postgresql.org/docs/current/sql-createtstemplate.html
    """

    type = "create_text_search_object_statement"
    match_grammar: Matchable = Sequence(
        "CREATE",
        "TEXT",
        "SEARCH",
        OneOf("DICTIONARY", "PARSER", "TEMPLATE"),
        Ref("ObjectReferenceSegment"),
        Ref("DefinitionParametersSegment"),
    )


class AlterTextSearchObjectStatementSegment(BaseSegment):
    """An `ALTER TEXT SEARCH DICTIONARY`, `PARSER` or `TEMPLATE` statement.

    https://www.postgresql.org/docs/current/sql-altertsdictionary.html
    https://www.postgresql.org/docs/current/sql-altertsparser.html
    https://www.postgresql.org/docs/current/sql-altertstemplate.html
    """

    type = "alter_text_search_object_statement"
    match_grammar: Matchable = Sequence(
        "ALTER",
        "TEXT",
        "SEARCH",
        OneOf(
            Sequence(
                "DICTIONARY",
                Ref("ObjectReferenceSegment"),
                OneOf(
                    # The options of the dictionary's template.
                    Ref("DefinitionParametersSegment"),
                    Sequence(
                        "OWNER",
                        "TO",
                        Ref("RoleSpecificationGrammar"),
                    ),
                    Ref("TextSearchObjectRenameOrSetSchemaGrammar"),
                ),
            ),
            Sequence(
                OneOf("PARSER", "TEMPLATE"),
                Ref("ObjectReferenceSegment"),
                Ref("TextSearchObjectRenameOrSetSchemaGrammar"),
            ),
        ),
    )


class DropTextSearchObjectStatementSegment(BaseSegment):
    """A `DROP TEXT SEARCH DICTIONARY`, `PARSER` or `TEMPLATE` statement.

    https://www.postgresql.org/docs/current/sql-droptsdictionary.html
    https://www.postgresql.org/docs/current/sql-droptsparser.html
    https://www.postgresql.org/docs/current/sql-droptstemplate.html
    """

    type = "drop_text_search_object_statement"
    match_grammar: Matchable = Sequence(
        "DROP",
        "TEXT",
        "SEARCH",
        OneOf("DICTIONARY", "PARSER", "TEMPLATE"),
        Ref("IfExistsGrammar", optional=True),
        Delimited(Ref("ObjectReferenceSegment")),
        Ref("DropBehaviorGrammar", optional=True),
    )


class AlterTypeStatementSegment(BaseSegment):
    """An `ALTER TYPE` statement.

    https://www.postgresql.org/docs/current/sql-altertype.html
    """

    type = "alter_type_statement"
    match_grammar: Matchable = Sequence(
        "ALTER",
        "TYPE",
        Ref("DatatypeSegment"),
        OneOf(
            Sequence(
                "OWNER",
                "TO",
                Ref("RoleSpecificationGrammar"),
            ),
            Sequence(
                "RENAME",
                "VALUE",
                Ref("QuotedLiteralSegment"),
                "TO",
                Ref("QuotedLiteralSegment"),
            ),
            Sequence(
                "RENAME",
                "TO",
                Ref("ObjectReferenceSegment"),
            ),
            Sequence(
                "SET",
                "SCHEMA",
                Ref("SchemaReferenceSegment"),
            ),
            Delimited(
                Sequence(
                    "ADD",
                    "ATTRIBUTE",
                    Ref("ColumnReferenceSegment"),
                    Ref("DatatypeSegment"),
                    Sequence(
                        "COLLATE",
                        Ref("CollationReferenceSegment"),
                        optional=True,
                    ),
                    Ref("CascadeRestrictGrammar", optional=True),
                ),
                Sequence(
                    "ALTER",
                    "ATTRIBUTE",
                    Ref("ColumnReferenceSegment"),
                    Sequence("SET", "DATA", optional=True),
                    "TYPE",
                    Ref("DatatypeSegment"),
                    Sequence(
                        "COLLATE",
                        Ref("CollationReferenceSegment"),
                        optional=True,
                    ),
                    Ref("CascadeRestrictGrammar", optional=True),
                ),
                Sequence(
                    "DROP",
                    "ATTRIBUTE",
                    Ref("IfExistsGrammar", optional=True),
                    Ref("ColumnReferenceSegment"),
                    Ref("CascadeRestrictGrammar", optional=True),
                ),
                Sequence(
                    "RENAME",
                    "ATTRIBUTE",
                    Ref("ColumnReferenceSegment"),
                    "TO",
                    Ref("ColumnReferenceSegment"),
                    Ref("CascadeRestrictGrammar", optional=True),
                ),
            ),
            Sequence(
                "ADD",
                "VALUE",
                Ref("IfNotExistsGrammar", optional=True),
                Ref("QuotedLiteralSegment"),
                Sequence(
                    OneOf("BEFORE", "AFTER"), Ref("QuotedLiteralSegment"), optional=True
                ),
            ),
        ),
    )


class CreateCollationStatementSegment(BaseSegment):
    """A `CREATE COLLATION` statement.

    https://www.postgresql.org/docs/current/sql-createcollation.html
    """

    type = "create_collation_statement"
    match_grammar: Matchable = Sequence(
        "CREATE",
        "COLLATION",
        Ref("IfNotExistsGrammar", optional=True),
        Ref("ObjectReferenceSegment"),
        OneOf(
            Ref("DefinitionParametersSegment"),
            Sequence(
                "FROM",
                Ref("ObjectReferenceSegment"),
            ),
        ),
    )


class AlterCollationStatementSegment(BaseSegment):
    """An `ALTER COLLATION` statement.

    https://www.postgresql.org/docs/current/sql-altercollation.html
    """

    type = "alter_collation_statement"
    match_grammar = Sequence(
        "ALTER",
        "COLLATION",
        Ref("ObjectReferenceSegment"),
        OneOf(
            Sequence("REFRESH", "VERSION"),
            Sequence("RENAME", "TO", Ref("ObjectReferenceSegment")),
            Sequence(
                "OWNER",
                "TO",
                Ref("RoleSpecificationGrammar"),
            ),
            Sequence("SET", "SCHEMA", Ref("SchemaReferenceSegment")),
        ),
    )


class DropCollationStatementSegment(BaseSegment):
    """A `DROP COLLATION` statement.

    https://www.postgresql.org/docs/current/sql-dropcollation.html
    """

    type = "drop_collation_statement"
    match_grammar = Sequence(
        "DROP",
        "COLLATION",
        Ref("IfExistsGrammar", optional=True),
        Ref("ObjectReferenceSegment"),
        Ref("DropBehaviorGrammar", optional=True),
    )


class CreateConversionStatementSegment(BaseSegment):
    """A `CREATE CONVERSION` statement.

    https://www.postgresql.org/docs/current/sql-createconversion.html
    """

    type = "create_conversion_statement"
    match_grammar = Sequence(
        "CREATE",
        Ref.keyword("DEFAULT", optional=True),
        "CONVERSION",
        Ref("ObjectReferenceSegment"),
        "FOR",
        Ref("QuotedLiteralSegment"),
        "TO",
        Ref("QuotedLiteralSegment"),
        "FROM",
        Ref("FunctionNameSegment"),
    )


class AlterConversionStatementSegment(BaseSegment):
    """An `ALTER CONVERSION` statement.

    https://www.postgresql.org/docs/current/sql-alterconversion.html
    """

    type = "alter_conversion_statement"
    match_grammar = Sequence(
        "ALTER",
        "CONVERSION",
        Ref("ObjectReferenceSegment"),
        OneOf(
            Sequence("RENAME", "TO", Ref("ObjectReferenceSegment")),
            Sequence("OWNER", "TO", Ref("RoleSpecificationGrammar")),
            Sequence("SET", "SCHEMA", Ref("SchemaReferenceSegment")),
        ),
    )


class DropConversionStatementSegment(BaseSegment):
    """A `DROP CONVERSION` statement.

    https://www.postgresql.org/docs/current/sql-dropconversion.html
    """

    type = "drop_conversion_statement"
    match_grammar = Sequence(
        "DROP",
        "CONVERSION",
        Ref("IfExistsGrammar", optional=True),
        # The synopsis shows one name, but PostgreSQL also accepts a list:
        # `DROP CONVERSION c1, c2`.
        Delimited(Ref("ObjectReferenceSegment")),
        Ref("DropBehaviorGrammar", optional=True),
    )


class AlterLargeObjectStatementSegment(BaseSegment):
    """An `ALTER LARGE OBJECT` statement.

    https://www.postgresql.org/docs/current/sql-alterlargeobject.html
    """

    type = "alter_large_object_statement"
    match_grammar = Sequence(
        "ALTER",
        "LARGE",
        "OBJECT",
        Ref("NumericLiteralSegment"),
        "OWNER",
        "TO",
        Ref("RoleSpecificationGrammar"),
    )


class CreateTablespaceStatementSegment(BaseSegment):
    """A `CREATE TABLESPACE` statement.

    https://www.postgresql.org/docs/current/sql-createtablespace.html
    """

    type = "create_tablespace_statement"
    match_grammar = Sequence(
        "CREATE",
        "TABLESPACE",
        Ref("TablespaceReferenceSegment"),
        Sequence(
            "OWNER",
            Ref("RoleSpecificationGrammar"),
            optional=True,
        ),
        "LOCATION",
        Ref("QuotedLiteralSegment"),
        Sequence("WITH", Ref("RelationOptionsSegment"), optional=True),
    )


class AlterTablespaceStatementSegment(BaseSegment):
    """An `ALTER TABLESPACE` statement.

    https://www.postgresql.org/docs/current/sql-altertablespace.html
    """

    type = "alter_tablespace_statement"
    match_grammar = Sequence(
        "ALTER",
        "TABLESPACE",
        Ref("TablespaceReferenceSegment"),
        OneOf(
            Sequence("RENAME", "TO", Ref("TablespaceReferenceSegment")),
            Sequence(
                "OWNER",
                "TO",
                Ref("RoleSpecificationGrammar"),
            ),
            Sequence(OneOf("SET", "RESET"), Ref("RelationOptionsSegment")),
        ),
    )


class DropTablespaceStatementSegment(BaseSegment):
    """A `DROP TABLESPACE` statement.

    https://www.postgresql.org/docs/current/sql-droptablespace.html
    """

    type = "drop_tablespace_statement"
    match_grammar = Sequence(
        "DROP",
        "TABLESPACE",
        Ref("IfExistsGrammar", optional=True),
        Ref("TablespaceReferenceSegment"),
    )


class AlterSchemaStatementSegment(BaseSegment):
    """An `ALTER SCHEMA` statement.

    https://www.postgresql.org/docs/current/sql-alterschema.html
    """

    type = "alter_schema_statement"
    match_grammar = Sequence(
        "ALTER",
        "SCHEMA",
        Ref("SchemaReferenceSegment"),
        OneOf(
            Sequence(
                "RENAME",
                "TO",
                Ref("SchemaReferenceSegment"),
            ),
            Sequence(
                "OWNER",
                "TO",
                Ref("RoleReferenceSegment"),
            ),
        ),
    )


class LockTableStatementSegment(BaseSegment):
    """An `LOCK TABLE` statement.

    https://www.postgresql.org/docs/14/sql-lock.html
    """

    type = "lock_table_statement"
    match_grammar: Matchable = Sequence(
        "LOCK",
        Ref.keyword("TABLE", optional=True),
        Ref.keyword("ONLY", optional=True),
        OneOf(
            Delimited(
                Ref("TableReferenceSegment"),
            ),
            Ref("StarSegment"),
        ),
        Sequence(
            "IN",
            OneOf(
                Sequence("ACCESS", "SHARE"),
                Sequence("ROW", "SHARE"),
                Sequence("ROW", "EXCLUSIVE"),
                Sequence("SHARE", "UPDATE", "EXCLUSIVE"),
                "SHARE",
                Sequence("SHARE", "ROW", "EXCLUSIVE"),
                "EXCLUSIVE",
                Sequence("ACCESS", "EXCLUSIVE"),
            ),
            "MODE",
            optional=True,
        ),
        Ref.keyword("NOWAIT", optional=True),
    )


class ClusterOptionSegment(BaseSegment):
    """A parenthesised option in a `CLUSTER` statement.

    https://www.postgresql.org/docs/current/sql-cluster.html
    """

    type = "cluster_option"
    match_grammar = Sequence(
        "VERBOSE",
        Ref("OptionBooleanGrammar", optional=True),
    )


class ClusterStatementSegment(BaseSegment):
    """A `CLUSTER` statement.

    PostgreSQL accepts either the legacy bare `VERBOSE` keyword or a
    parenthesised option list. Both are kept so that older maintenance
    scripts keep parsing.

    https://www.postgresql.org/docs/current/sql-cluster.html
    """

    type = "cluster_statement"
    match_grammar = Sequence(
        "CLUSTER",
        Sequence(
            Bracketed(Delimited(Ref("ClusterOptionSegment"))),
            optional=True,
        ),
        Ref.keyword("VERBOSE", optional=True),
        OneOf(
            Sequence(
                Ref("TableReferenceSegment"),
                Sequence("USING", Ref("IndexReferenceSegment"), optional=True),
            ),
            Sequence(Ref("IndexReferenceSegment"), "ON", Ref("TableReferenceSegment")),
            optional=True,
        ),
    )


class TableReferenceSegment(ansi.ObjectReferenceSegment):
    """A reference to a table, CTE, subquery or alias.

    We override this for Postgres to allow keywords after the first part of a
    qualified name (e.g. ``my_schema.case``), as ColumnReferenceSegment does.
    """

    type = "table_reference"
    match_grammar: Matchable = Sequence(
        Ref("SingleIdentifierGrammar"),
        AnyNumberOf(
            Sequence(
                Ref("ObjectReferenceDelimiterGrammar"),
                Ref("SingleIdentifierFullGrammar"),
                allow_gaps=False,
            ),
        ),
        allow_gaps=False,
    )


class ColumnReferenceSegment(ansi.ObjectReferenceSegment):
    """A reference to column, field or alias.

    We override this for Postgres to allow keywords in fully qualified column
    names (using Full segments), similar to how this is done in BigQuery.
    """

    type = "column_reference"
    match_grammar: Matchable = Sequence(
        Ref("SingleIdentifierGrammar"),
        Sequence(
            OneOf(Ref("DotSegment"), Sequence(Ref("DotSegment"), Ref("DotSegment"))),
            Delimited(
                Ref("SingleIdentifierFullGrammar"),
                delimiter=OneOf(
                    Ref("DotSegment"), Sequence(Ref("DotSegment"), Ref("DotSegment"))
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
            ),
            allow_gaps=False,
            optional=True,
        ),
        allow_gaps=False,
    )


class NamedArgumentSegment(BaseSegment):
    """Named argument to a function.

    https://www.postgresql.org/docs/current/sql-syntax-calling-funcs.html#SQL-SYNTAX-CALLING-FUNCS-NAMED
    """

    type = "named_argument"
    match_grammar = Sequence(
        Ref("NakedIdentifierSegment"),
        OneOf(
            Ref("RightArrowSegment"), Ref("WalrusOperatorSegment"), Ref("EqualsSegment")
        ),
        Ref("ExpressionSegment"),
    )


class TableExpressionSegment(ansi.TableExpressionSegment):
    """The main table expression e.g. within a FROM clause.

    Override from ANSI to allow optional WITH ORDINALITY clause
    """

    match_grammar: Matchable = OneOf(
        # `ONLY` comes first, otherwise `ONLY (t)` is read as a function
        # called `ONLY`.
        Sequence("ONLY", OptionallyBracketed(Ref("TableReferenceSegment"))),
        Sequence(
            "ROWS",
            "FROM",
            Bracketed(
                Delimited(
                    Sequence(
                        Ref("FunctionSegment"),
                        Sequence(
                            "AS",
                            Bracketed(
                                Delimited(
                                    Sequence(
                                        Ref("SingleIdentifierGrammar"),
                                        Ref("DatatypeSegment"),
                                    )
                                )
                            ),
                            optional=True,
                        ),
                    )
                )
            ),
            Sequence("WITH", "ORDINALITY", optional=True),
        ),
        Ref("ValuesClauseSegment"),
        Ref("BareFunctionSegment"),
        Sequence(
            Ref("FunctionSegment"),
            Sequence("WITH", "ORDINALITY", optional=True),
        ),
        # `TABLE` is a reserved word in PostgreSQL, so `(TABLE t)` is a TABLE
        # command, not a table named `table` with the alias `t`.
        Ref(
            "TableReferenceSegment",
            exclude=Sequence("TABLE", Ref("SingleIdentifierGrammar")),
        ),
        # Nested Selects
        Bracketed(Ref("SelectableGrammar")),
        Bracketed(Ref("MergeStatementSegment")),
    )


class ServerReferenceSegment(ansi.ObjectReferenceSegment):
    """A reference to a server."""

    type = "server_reference"


class CreateServerStatementSegment(BaseSegment):
    """Create server statement.

    https://www.postgresql.org/docs/15/sql-createserver.html
    """

    type = "create_server_statement"

    match_grammar: Matchable = Sequence(
        "CREATE",
        "SERVER",
        Ref("IfNotExistsGrammar", optional=True),
        Ref("ServerReferenceSegment"),
        Sequence("TYPE", Ref("QuotedLiteralSegment"), optional=True),
        Sequence("VERSION", Ref("VersionIdentifierSegment"), optional=True),
        Ref("ForeignDataWrapperGrammar"),
        Ref("ObjectReferenceSegment"),
        Ref("OptionsGrammar", optional=True),
    )


class AlterServerStatementSegment(BaseSegment):
    """An `ALTER SERVER` statement.

    https://www.postgresql.org/docs/current/sql-alterserver.html
    """

    type = "alter_server_statement"
    match_grammar: Matchable = Sequence(
        "ALTER",
        "SERVER",
        Ref("ServerReferenceSegment"),
        OneOf(
            Sequence(
                Indent,
                # PostgreSQL also takes `VERSION NULL`, which clears the version.
                Sequence("VERSION", OneOf(Ref("QuotedLiteralSegment"), "NULL")),
                Ref("AlterOptionsGrammar", optional=True),
                Dedent,
            ),
            Sequence(Indent, Ref("AlterOptionsGrammar"), Dedent),
            Sequence(
                "OWNER",
                "TO",
                Ref("RoleSpecificationGrammar"),
            ),
            Sequence("RENAME", "TO", Ref("ServerReferenceSegment")),
        ),
    )


class DropServerStatementSegment(BaseSegment):
    """A `DROP SERVER` statement.

    https://www.postgresql.org/docs/current/sql-dropserver.html
    """

    type = "drop_server_statement"
    match_grammar: Matchable = Sequence(
        "DROP",
        "SERVER",
        Ref("IfExistsGrammar", optional=True),
        Delimited(Ref("ServerReferenceSegment")),
        Ref("DropBehaviorGrammar", optional=True),
    )


class CreateUserMappingStatementSegment(BaseSegment):
    """Create user mapping statement.

    https://www.postgresql.org/docs/15/sql-createusermapping.html
    """

    type = "create_user_mapping_statement"

    match_grammar: Matchable = Sequence(
        Ref("CreateUserMappingGrammar"),
        Ref("IfNotExistsGrammar", optional=True),
        "FOR",
        Ref("UserMappingUserGrammar"),
        "SERVER",
        Ref("ServerReferenceSegment"),
        Ref("OptionsGrammar", optional=True),
    )


class AlterUserMappingStatementSegment(BaseSegment):
    """An `ALTER USER MAPPING` statement.

    https://www.postgresql.org/docs/current/sql-alterusermapping.html
    """

    type = "alter_user_mapping_statement"
    match_grammar: Matchable = Sequence(
        "ALTER",
        "USER",
        "MAPPING",
        "FOR",
        Ref("UserMappingUserGrammar"),
        "SERVER",
        Ref("ServerReferenceSegment"),
        Indent,
        Ref("AlterOptionsGrammar"),
        Dedent,
    )


class DropUserMappingStatementSegment(BaseSegment):
    """A `DROP USER MAPPING` statement.

    https://www.postgresql.org/docs/current/sql-dropusermapping.html
    """

    type = "drop_user_mapping_statement"
    match_grammar: Matchable = Sequence(
        "DROP",
        "USER",
        "MAPPING",
        Ref("IfExistsGrammar", optional=True),
        "FOR",
        Ref("UserMappingUserGrammar"),
        "SERVER",
        Ref("ServerReferenceSegment"),
    )


class ImportForeignSchemaStatementSegment(BaseSegment):
    """Import foreign schema statement.

    https://www.postgresql.org/docs/15/sql-importforeignschema.html
    """

    type = "import_foreign_schema_statement"

    match_grammar: Matchable = Sequence(
        Ref("ImportForeignSchemaGrammar"),
        Ref("SchemaReferenceSegment"),
        Sequence(
            OneOf(Sequence("LIMIT", "TO"), "EXCEPT"),
            Bracketed(Delimited(Ref("NakedIdentifierFullSegment"))),
            optional=True,
        ),
        "FROM",
        "SERVER",
        Ref("ServerReferenceSegment"),
        "INTO",
        Ref("SchemaReferenceSegment"),
        Ref("OptionsGrammar", optional=True),
    )


class CreateForeignTableStatementSegment(BaseSegment):
    """Create foreign table statement.

    https://www.postgresql.org/docs/current/sql-createforeigntable.html
    """

    type = "create_foreign_table_statement"

    match_grammar: Matchable = OneOf(
        Sequence(
            Ref("CreateForeignTableGrammar"),
            Ref("IfNotExistsGrammar", optional=True),
            Ref("TableReferenceSegment"),
            Bracketed(
                Delimited(
                    OneOf(
                        Sequence(
                            Ref("ColumnReferenceSegment"),
                            Ref("DatatypeSegment"),
                            Ref("OptionsGrammar", optional=True),
                            Sequence(
                                "COLLATE",
                                Ref("CollationReferenceSegment"),
                                optional=True,
                            ),
                            AnyNumberOf(Ref("ForeignTableColumnConstraintSegment")),
                        ),
                        Ref("ForeignTableTableConstraintSegment"),
                    ),
                ),
                optional=True,
            ),
            Sequence(
                "INHERITS",
                Bracketed(Delimited(Ref("TableReferenceSegment"))),
                optional=True,
            ),
            Sequence(
                "SERVER",
                Ref("ServerReferenceSegment"),
            ),
            Ref("OptionsGrammar", optional=True),
        ),
        Sequence(
            Ref("CreateForeignTableGrammar"),
            Ref("IfNotExistsGrammar", optional=True),
            Ref("TableReferenceSegment"),
            Sequence(
                "PARTITION",
                "OF",
                Ref("TableReferenceSegment"),
                Bracketed(
                    Delimited(
                        OneOf(
                            Sequence(
                                Ref("ColumnReferenceSegment"),
                                Sequence("WITH", "OPTIONS", optional=True),
                                AnyNumberOf(Ref("ForeignTableColumnConstraintSegment")),
                            ),
                            Ref("ForeignTableTableConstraintSegment"),
                        )
                    ),
                    optional=True,
                ),
                OneOf(
                    Sequence("FOR", "VALUES", Ref("PartitionBoundSpecSegment")),
                    "DEFAULT",
                ),
            ),
            Sequence(
                "SERVER",
                Ref("ServerReferenceSegment"),
            ),
            Ref("OptionsGrammar", optional=True),
        ),
    )


class OverlapsClauseSegment(ansi.OverlapsClauseSegment):
    """An `OVERLAPS` clause.

    https://www.postgresql.org/docs/current/functions-datetime.html
    """

    match_grammar: Matchable = Sequence(
        OneOf(
            Sequence(
                Bracketed(
                    OneOf(
                        Ref("ColumnReferenceSegment"),
                        Ref("DateTimeLiteralGrammar"),
                        Ref("ShorthandCastSegment"),
                        Ref("FunctionContentsExpressionGrammar"),
                    ),
                    Ref("CommaSegment"),
                    OneOf(
                        Ref("ColumnReferenceSegment"),
                        Ref("DateTimeLiteralGrammar"),
                        Ref("ShorthandCastSegment"),
                        Ref("FunctionContentsExpressionGrammar"),
                    ),
                )
            ),
            Ref("ColumnReferenceSegment"),
        ),
        "OVERLAPS",
        OneOf(
            Sequence(
                Bracketed(
                    OneOf(
                        Ref("ColumnReferenceSegment"),
                        Ref("DateTimeLiteralGrammar"),
                        Ref("ShorthandCastSegment"),
                        Ref("FunctionContentsExpressionGrammar"),
                    ),
                    Ref("CommaSegment"),
                    OneOf(
                        Ref("ColumnReferenceSegment"),
                        Ref("DateTimeLiteralGrammar"),
                        Ref("ShorthandCastSegment"),
                        Ref("FunctionContentsExpressionGrammar"),
                    ),
                )
            ),
            Ref("ColumnReferenceSegment"),
        ),
    )


class ShowStatementSegment(BaseSegment):
    """A SHOW Statement.

    As per https://www.postgresql.org/docs/16/sql-show.html
    """

    type = "show_statement"

    match_grammar = Sequence(
        "SHOW",
        OneOf(
            "ALL",
            "IS_SUPERUSER",
            "LC_COLLATE",
            "LC_CTYPE",
            "SERVER_ENCODING",
            "SERVER_VERSION",
            Sequence("TIME", "ZONE"),
            Ref("ParameterNameSegment"),
        ),
    )


class MetaCommandQueryBufferStatement(BaseSegment):
    """A statement that uses meta-commands to change query buffer (e.g. gset and gexec).

    https://www.postgresql.org/docs/current/app-psql.html#APP-PSQL-META-COMMAND-GEXEC
    """

    type = "meta_command_statement"

    match_grammar = Sequence(
        AnyNumberOf(
            Sequence(
                Ref("SelectableGrammar"),
                Ref("MetaCommandQueryBufferSegment", optional=True),
            )
        )
    )


class PsqlCopyMetaCommandStatementSegment(BaseSegment):
    r"""A psql \copy meta-command statement.

    https://www.postgresql.org/docs/current/app-psql.html#APP-PSQL-META-COMMAND-COPY
    """

    type = "psql_copy_meta_command_statement"

    match_grammar = Sequence(
        Ref("PsqlCopyMetaCommandSegment"),
    )


class PsqlSetMetaCommandStatementSegment(BaseSegment):
    r"""A psql \set meta-command statement.

    https://www.postgresql.org/docs/current/app-psql.html#APP-PSQL-META-COMMAND-SET
    """

    type = "psql_set_meta_command_statement"

    match_grammar = Sequence(
        Ref("PsqlSetMetaCommandSegment"),
    )


class PostgresCopyStdinDataStatementSegment(BaseSegment):
    r"""A `COPY ... FROM STDIN` command with an inline data block.

    The command line and the raw data rows terminated by ``\.`` (as emitted by
    ``pg_dump`` / ``psql``) are lexed as a single token, so the non-SQL data
    does not surface as an unparsable section.
    """

    type = "postgres_copy_stdin_data_statement"

    match_grammar = Sequence(
        Ref("PostgresCopyStdinDataSegment"),
    )


class DropForeignTableStatement(BaseSegment):
    """A `DROP FOREIGN TABLE` Statement.

    https://www.postgresql.org/docs/current/sql-dropforeigntable.html
    """

    type = "drop_foreign_table_statement"

    match_grammar = Sequence(
        "DROP",
        "FOREIGN",
        "TABLE",
        Ref("IfExistsGrammar", optional=True),
        Delimited(
            Ref("TableReferenceSegment"),
        ),
        Ref("CascadeRestrictGrammar", optional=True),
    )


class ColumnTypeReferenceSegment(BaseSegment):
    """A column type reference segment (e.g. `table_name.column_name%type`).

    https://www.postgresql.org/docs/current/sql-createfunction.html
    """

    type = "column_type_reference"

    match_grammar = Sequence(
        Ref("ColumnReferenceSegment"), Ref("ModuloSegment"), "TYPE"
    )


class CreateOperatorStatementSegment(BaseSegment):
    """A `CREATE OPERATOR` statement.

    As specified in https://www.postgresql.org/docs/17/sql-createoperator.html
    """

    type = "create_operator_statement"

    match_grammar = Sequence(
        "CREATE",
        "OPERATOR",
        Ref("OperatorNameSegment"),
        Bracketed(
            Delimited(
                Sequence(
                    OneOf("LEFTARG", "RIGHTARG"),
                    Ref("EqualsSegment"),
                    Ref("DatatypeSegment"),
                    optional=True,
                ),
                Sequence(
                    OneOf("COMMUTATOR", "NEGATOR"),
                    Ref("EqualsSegment"),
                    OneOf(
                        Ref("OperatorNameSegment"),
                        # pg_dump writes `OPERATOR(schema.name)`.
                        Ref("QualifiedOperatorSegment"),
                    ),
                    optional=True,
                ),
                Sequence(
                    OneOf("RESTRICT", "JOIN", OneOf("PROCEDURE", "FUNCTION")),
                    Ref("EqualsSegment"),
                    Ref("FunctionNameSegment"),
                    optional=True,
                ),
                Ref.keyword("HASHES", optional=True),
                Ref.keyword("MERGES", optional=True),
            )
        ),
    )


class AlterOperatorStatementSegment(BaseSegment):
    """An `ALTER OPERATOR` statement.

    https://www.postgresql.org/docs/current/sql-alteroperator.html
    """

    type = "alter_operator_statement"

    match_grammar = Sequence(
        "ALTER",
        "OPERATOR",
        Ref("OperatorSignatureGrammar"),
        OneOf(
            Sequence(
                "OWNER",
                "TO",
                Ref("RoleSpecificationGrammar"),
            ),
            Sequence("SET", "SCHEMA", Ref("SchemaReferenceSegment")),
            Sequence(
                "SET",
                Bracketed(
                    Delimited(
                        Sequence(
                            OneOf("RESTRICT", "JOIN"),
                            Ref("EqualsSegment"),
                            OneOf("NONE", Ref("FunctionNameSegment")),
                        ),
                        Sequence(
                            OneOf("COMMUTATOR", "NEGATOR"),
                            Ref("EqualsSegment"),
                            OneOf(
                                Ref("OperatorNameSegment"),
                                Ref("QualifiedOperatorSegment"),
                            ),
                        ),
                        "HASHES",
                        "MERGES",
                    ),
                ),
            ),
        ),
    )


class DropOperatorStatementSegment(BaseSegment):
    """A `DROP OPERATOR` statement.

    https://www.postgresql.org/docs/current/sql-dropoperator.html
    """

    type = "drop_operator_statement"

    match_grammar = Sequence(
        "DROP",
        "OPERATOR",
        Ref("IfExistsGrammar", optional=True),
        Delimited(Ref("OperatorSignatureGrammar")),
        Ref("DropBehaviorGrammar", optional=True),
    )


class CreateOperatorFamilyStatementSegment(BaseSegment):
    """A `CREATE OPERATOR FAMILY` statement.

    https://www.postgresql.org/docs/current/sql-createopfamily.html
    """

    type = "create_operator_family_statement"
    match_grammar: Matchable = Sequence(
        "CREATE",
        "OPERATOR",
        "FAMILY",
        Ref("OperatorFamilyReferenceSegment"),
        "USING",
        Ref("IndexAccessMethodSegment"),
    )


class OperatorFamilyAddMemberSegment(BaseSegment):
    """An `ADD` member clause of `ALTER OPERATOR FAMILY`.

    https://www.postgresql.org/docs/current/sql-alteropfamily.html
    """

    type = "operator_family_add_member"
    match_grammar: Matchable = Ref("OperatorClassMemberGrammar")


class OperatorFamilyDropMemberSegment(BaseSegment):
    """A `DROP` member clause of `ALTER OPERATOR FAMILY`.

    https://www.postgresql.org/docs/current/sql-alteropfamily.html
    """

    type = "operator_family_drop_member"
    match_grammar: Matchable = Sequence(
        OneOf("OPERATOR", "FUNCTION"),
        Ref("NumericLiteralSegment"),
        Bracketed(Delimited(Ref("DatatypeSegment"))),
    )


class AlterOperatorFamilyStatementSegment(BaseSegment):
    """An `ALTER OPERATOR FAMILY` statement.

    https://www.postgresql.org/docs/current/sql-alteropfamily.html
    """

    type = "alter_operator_family_statement"
    match_grammar: Matchable = Sequence(
        "ALTER",
        "OPERATOR",
        "FAMILY",
        Ref("OperatorFamilyReferenceSegment"),
        "USING",
        Ref("IndexAccessMethodSegment"),
        OneOf(
            Sequence(
                "ADD",
                Delimited(Ref("OperatorFamilyAddMemberSegment")),
            ),
            Sequence(
                "DROP",
                Delimited(Ref("OperatorFamilyDropMemberSegment")),
            ),
            Sequence("RENAME", "TO", Ref("OperatorFamilyReferenceSegment")),
            Sequence(
                "OWNER",
                "TO",
                Ref("RoleSpecificationGrammar"),
            ),
            Sequence("SET", "SCHEMA", Ref("SchemaReferenceSegment")),
        ),
    )


class DropOperatorFamilyStatementSegment(BaseSegment):
    """A `DROP OPERATOR FAMILY` statement.

    https://www.postgresql.org/docs/current/sql-dropopfamily.html
    """

    type = "drop_operator_family_statement"
    match_grammar: Matchable = Sequence(
        "DROP",
        "OPERATOR",
        "FAMILY",
        Ref("IfExistsGrammar", optional=True),
        Delimited(Ref("OperatorFamilyReferenceSegment")),
        "USING",
        Ref("IndexAccessMethodSegment"),
        Ref("DropBehaviorGrammar", optional=True),
    )


class OperatorClassItemSegment(BaseSegment):
    """An `OPERATOR`, `FUNCTION` or `STORAGE` item of `CREATE OPERATOR CLASS`.

    https://www.postgresql.org/docs/current/sql-createopclass.html
    """

    type = "operator_class_item"
    match_grammar: Matchable = OneOf(
        Ref("OperatorClassMemberGrammar"),
        Sequence("STORAGE", Ref("DatatypeSegment")),
    )


class CreateOperatorClassStatementSegment(BaseSegment):
    """A `CREATE OPERATOR CLASS` statement.

    https://www.postgresql.org/docs/current/sql-createopclass.html
    """

    type = "create_operator_class_statement"
    match_grammar: Matchable = Sequence(
        "CREATE",
        "OPERATOR",
        "CLASS",
        Ref("OperatorClassReferenceSegment"),
        Ref.keyword("DEFAULT", optional=True),
        "FOR",
        "TYPE",
        Ref("DatatypeSegment"),
        "USING",
        Ref("IndexAccessMethodSegment"),
        Sequence("FAMILY", Ref("OperatorFamilyReferenceSegment"), optional=True),
        "AS",
        Delimited(Ref("OperatorClassItemSegment")),
    )


class AlterOperatorClassStatementSegment(BaseSegment):
    """An `ALTER OPERATOR CLASS` statement.

    https://www.postgresql.org/docs/current/sql-alteropclass.html
    """

    type = "alter_operator_class_statement"
    match_grammar: Matchable = Sequence(
        "ALTER",
        "OPERATOR",
        "CLASS",
        Ref("OperatorClassReferenceSegment"),
        "USING",
        Ref("IndexAccessMethodSegment"),
        OneOf(
            Sequence("RENAME", "TO", Ref("OperatorClassReferenceSegment")),
            Sequence(
                "OWNER",
                "TO",
                Ref("RoleSpecificationGrammar"),
            ),
            Sequence("SET", "SCHEMA", Ref("SchemaReferenceSegment")),
        ),
    )


class DropOperatorClassStatementSegment(BaseSegment):
    """A `DROP OPERATOR CLASS` statement.

    https://www.postgresql.org/docs/current/sql-dropopclass.html
    """

    type = "drop_operator_class_statement"
    match_grammar: Matchable = Sequence(
        "DROP",
        "OPERATOR",
        "CLASS",
        Ref("IfExistsGrammar", optional=True),
        Delimited(Ref("OperatorClassReferenceSegment")),
        "USING",
        Ref("IndexAccessMethodSegment"),
        Ref("DropBehaviorGrammar", optional=True),
    )


class CreateAccessMethodStatementSegment(BaseSegment):
    """A `CREATE ACCESS METHOD` statement.

    https://www.postgresql.org/docs/current/sql-create-access-method.html
    """

    type = "create_access_method_statement"
    match_grammar = Sequence(
        "CREATE",
        "ACCESS",
        "METHOD",
        Ref("ObjectReferenceSegment"),
        Indent,
        "TYPE",
        OneOf("TABLE", "INDEX"),
        "HANDLER",
        Ref("FunctionNameSegment"),
        Dedent,
    )


class DropAccessMethodStatementSegment(BaseSegment):
    """A `DROP ACCESS METHOD` statement.

    https://www.postgresql.org/docs/current/sql-drop-access-method.html
    """

    type = "drop_access_method_statement"
    match_grammar = Sequence(
        "DROP",
        "ACCESS",
        "METHOD",
        Ref("IfExistsGrammar", optional=True),
        # The synopsis shows one name, but PostgreSQL also accepts a list:
        # `DROP ACCESS METHOD a, b` drops both.
        Delimited(Ref("ObjectReferenceSegment")),
        Ref("DropBehaviorGrammar", optional=True),
    )


class AlterForeignTableStatementSegment(BaseSegment):
    """An `ALTER TABLE` statement.

    https://www.postgresql.org/docs/17/sql-alterforeigntable.html
    """

    type = "alter_foreign_table_statement"

    match_grammar = Sequence(
        "ALTER",
        "FOREIGN",
        "TABLE",
        Sequence(
            Ref("IfExistsGrammar", optional=True),
            Ref.keyword("ONLY", optional=True),
            Ref("TableReferenceSegment"),
            Ref("StarSegment", optional=True),
            OneOf(
                Delimited(Ref("AlterForeignTableActionSegment")),
                Sequence(
                    "RENAME",
                    Ref.keyword("COLUMN", optional=True),
                    Ref("ColumnReferenceSegment"),
                    "TO",
                    Ref("ColumnReferenceSegment"),
                ),
                Sequence("RENAME", "TO", Ref("TableReferenceSegment")),
            ),
        ),
    )


class AlterForeignTableActionSegment(AlterTableActionSegment):
    """Alter Foreign Table Action Segment.

    https://www.postgresql.org/docs/17/sql-alterforeigntable.html
    """

    type = "alter_foreign_table_action_segment"

    match_grammar = AlterTableActionSegment.match_grammar.copy(
        insert=[
            Sequence(
                Sequence(
                    "ALTER",
                    Ref.keyword("COLUMN", optional=True),
                    Ref("ColumnReferenceSegment"),
                    optional=True,
                ),
                Ref("AlterOptionsGrammar"),
            )
        ]
    )


class PrepareStatementSegment(BaseSegment):
    """A `PREPARE` statement.

    https://www.postgresql.org/docs/current/sql-prepare.html
    """

    type = "prepare_statement"
    match_grammar = Sequence(
        "PREPARE",
        Ref("ObjectReferenceSegment"),
        Bracketed(Delimited(Ref("DatatypeSegment")), optional=True),
        "AS",
        OneOf(
            Ref("SelectableGrammar"),
            Ref("MergeStatementSegment"),
        ),
    )


class ExecuteStatementSegment(BaseSegment):
    """A `EXECUTE` statement.

    https://www.postgresql.org/docs/current/sql-execute.html
    """

    type = "execute_statement"
    match_grammar = Sequence(
        "EXECUTE",
        Ref("ObjectReferenceSegment"),
        Bracketed(Delimited(Ref("ExpressionSegment")), optional=True),
    )


class DeallocateStatementSegment(BaseSegment):
    """A `DEALLOCATE` statement.

    https://www.postgresql.org/docs/current/sql-deallocate.html
    """

    type = "deallocate_statement"
    match_grammar = Sequence(
        "DEALLOCATE",
        Ref.keyword("PREPARE", optional=True),
        OneOf(
            Ref("ObjectReferenceSegment"),
            "ALL",
        ),
    )


class DeclareStatementSegment(BaseSegment):
    """A `DECLARE` statement, which defines a cursor.

    https://www.postgresql.org/docs/current/sql-declare.html
    """

    type = "declare_statement"
    match_grammar = Sequence(
        "DECLARE",
        Ref("ObjectReferenceSegment"),
        # PostgreSQL accepts these options in any order.
        AnySetOf(
            "BINARY",
            OneOf("ASENSITIVE", "INSENSITIVE"),
            Sequence(Ref.keyword("NO", optional=True), "SCROLL"),
        ),
        "CURSOR",
        Sequence(OneOf("WITH", "WITHOUT"), "HOLD", optional=True),
        "FOR",
        Ref("CursorQueryGrammar"),
    )


class CursorDirectionSegment(BaseSegment):
    """The direction of a `FETCH` or `MOVE` statement.

    https://www.postgresql.org/docs/current/sql-fetch.html
    """

    type = "cursor_direction"

    # A possibly-signed integer constant
    _count = Sequence(
        Ref("SignedSegmentGrammar", optional=True),
        Ref("NumericLiteralSegment"),
    )

    match_grammar = OneOf(
        "NEXT",
        "PRIOR",
        "FIRST",
        "LAST",
        Sequence(OneOf("ABSOLUTE", "RELATIVE"), _count),
        _count,
        "ALL",
        Sequence(
            OneOf("FORWARD", "BACKWARD"),
            OneOf(_count, "ALL", optional=True),
        ),
    )


class FetchStatementSegment(BaseSegment):
    """A `FETCH` statement, which reads rows from a cursor.

    https://www.postgresql.org/docs/current/sql-fetch.html
    """

    type = "fetch_statement"
    match_grammar = Sequence("FETCH", Ref("CursorFetchArgumentsGrammar"))


class MoveStatementSegment(BaseSegment):
    """A `MOVE` statement, which repositions a cursor.

    https://www.postgresql.org/docs/current/sql-move.html
    """

    type = "move_statement"
    match_grammar = Sequence("MOVE", Ref("CursorFetchArgumentsGrammar"))


class CloseStatementSegment(BaseSegment):
    """A `CLOSE` statement, which closes a cursor.

    https://www.postgresql.org/docs/current/sql-close.html
    """

    type = "close_statement"
    match_grammar = Sequence(
        "CLOSE",
        OneOf(Ref("ObjectReferenceSegment"), "ALL"),
    )


class SetSessionAuthorizationStatementSegment(BaseSegment):
    """A `SET SESSION AUTHORIZATION` statement.

    https://www.postgresql.org/docs/current/sql-set-session-authorization.html
    """

    type = "set_session_authorization_statement"

    match_grammar = Sequence(
        "SET",
        OneOf(
            Sequence(Ref.keyword("LOCAL", optional=True), "SESSION"),
            Sequence(Ref.keyword("SESSION", optional=True), "SESSION"),
        ),
        "AUTHORIZATION",
        OneOf(Ref("RoleReferenceSegment"), "DEFAULT"),
    )


class ResetSessionAuthorizationStatementSegment(BaseSegment):
    """A `RESET SESSION AUTHORIZATION` statement.

    https://www.postgresql.org/docs/current/sql-set-session-authorization.html
    """

    type = "reset_session_authorization_statement"

    match_grammar = Sequence("RESET", "SESSION", "AUTHORIZATION")


class ColumnDefinitionSegment(ansi.ColumnDefinitionSegment):
    """A column definition, e.g. for CREATE TABLE or ALTER TABLE.

    As specified in https://www.postgresql.org/docs/current/sql-createtable.html
    """

    type = "column_definition"
    match_grammar: Matchable = Sequence(
        Ref("SingleIdentifierGrammar"),
        Ref("DatatypeSegment"),
        AnyNumberOf(
            # A single COLLATE segment can come before or
            # after constraint segments
            Ref("ColumnConstraintSegment"),
            Sequence(
                "COLLATE",
                Ref("CollationReferenceSegment"),
            ),
            # Column STORAGE (PostgreSQL 16+) and COMPRESSION (PostgreSQL 14+).
            # https://www.postgresql.org/docs/17/sql-createtable.html
            Sequence("STORAGE", Ref("ColumnStorageModeGrammar")),
            Sequence("COMPRESSION", Ref("ParameterNameSegment")),
        ),
    )


class MergeMatchSegment(ansi.MergeMatchSegment):
    """Contains PostgreSQL specific merge operations.

    PostgreSQL 17 added a ``WHEN NOT MATCHED BY SOURCE`` clause (and made
    ``BY TARGET`` an accepted synonym for the plain ``WHEN NOT MATCHED``) in
    addition to the standard matched / not matched clauses.

    https://www.postgresql.org/docs/17/sql-merge.html
    """

    match_grammar: Matchable = AnyNumberOf(
        Ref("MergeMatchedClauseSegment"),
        Ref("MergeNotMatchedClauseSegment"),
        Ref("MergeNotMatchedBySourceClauseSegment"),
        min_times=1,
    )


class MergeNotMatchedBySourceClauseSegment(BaseSegment):
    """The ``WHEN NOT MATCHED BY SOURCE`` clause within a ``MERGE`` statement.

    A ``NOT MATCHED BY SOURCE`` clause combines with an ``UPDATE``, ``DELETE`` or
    ``DO NOTHING`` rather than an ``INSERT``, so it is closer to a matched clause
    than to the standard not matched clause.
    """

    type = "merge_when_not_matched_by_source_clause"
    match_grammar: Matchable = Sequence(
        "WHEN",
        "NOT",
        "MATCHED",
        "BY",
        "SOURCE",
        Sequence("AND", Ref("ExpressionSegment"), optional=True),
        "THEN",
        Indent,
        OneOf(
            Ref("MergeUpdateClauseSegment"),
            Ref("MergeDeleteClauseSegment"),
            Sequence("DO", "NOTHING"),
        ),
        Dedent,
    )


class FileSegment(BaseFileSegment):
    r"""A segment representing a whole file or script.

    This is also the default "root" segment of the dialect,
    and so is usually instantiated directly. It therefore
    has no match_grammar.

    Override ANSI to allow psql meta-commands (``\copy``, ``\set``) at the
    file level without requiring a semicolon delimiter.
    """

    match_grammar = AnyNumberOf(
        Ref("PostgresCopyStdinDataStatementSegment"),
        Ref("PsqlCopyMetaCommandStatementSegment"),
        Ref("PsqlSetMetaCommandStatementSegment"),
        Delimited(
            Ref("StatementSegment"),
            delimiter=AnyNumberOf(Ref("DelimiterGrammar"), min_times=1),
            allow_gaps=True,
            allow_trailing=True,
        ),
    )


class MergeStatementSegment(ansi.MergeStatementSegment):
    """A `MERGE` statement.

    https://www.postgresql.org/docs/17/sql-merge.html

    PostgreSQL 17 added a `RETURNING` clause to `MERGE`, matching the one
    already supported on `INSERT`, `UPDATE` and `DELETE`. Output expressions
    may use the `merge_action()` function to report which action produced a
    given row.
    """

    match_grammar = (
        ansi.MergeStatementSegment.match_grammar.copy(
            insert=[Ref.keyword("ONLY", optional=True)],
            at=1,
        )
        .copy(
            insert=[Ref.keyword("ONLY", optional=True)],
            at=6,
        )
        .copy(
            insert=[
                Sequence(
                    "RETURNING",
                    Ref("ReturningOldNewAliasesGrammar", optional=True),
                    Indent,
                    Delimited(
                        OneOf(
                            Ref("StarSegment"),
                            Sequence(
                                Ref("ExpressionSegment"),
                                Ref("AliasExpressionSegment", optional=True),
                            ),
                        ),
                    ),
                    Dedent,
                    optional=True,
                ),
            ],
        )
    )
