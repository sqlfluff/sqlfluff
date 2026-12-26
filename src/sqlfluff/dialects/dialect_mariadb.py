"""MariaDB Dialect.

https://mariadb.com/kb/en/sql-statements-structure/
"""

from dataclasses import replace

from sqlfluff.core.dialects import load_raw_dialect
from sqlfluff.core.parser import (
    AnyNumberOf,
    AnySetOf,
    BaseSegment,
    Bracketed,
    Dedent,
    Delimited,
    Indent,
    KeywordSegment,
    Matchable,
    OneOf,
    OptionallyDelimited,
    ParseMode,
    Ref,
    Sequence,
    StringParser,
)
from sqlfluff.dialects import dialect_ansi as ansi
from sqlfluff.dialects import dialect_mysql as mysql
from sqlfluff.dialects.dialect_mariadb_keywords import (
    mariadb_reserved_keywords,
    mariadb_unreserved_keywords,
)

# ansi_dialect = load_raw_dialect("ansi")
mysql_dialect = load_raw_dialect("mysql")
mariadb_dialect = mysql_dialect.copy_as(
    "mariadb",
    formatted_name="MariaDB",
    docstring="""**Default Casing**: ``lowercase``

**Quotes**: String Literals: ``''``, ``""`` or ``@``,
Identifiers: |back_quotes|.

The dialect for `MariaDB <https://www.mariadb.org/>`_.""",
)
mariadb_dialect.update_keywords_set_from_multiline_string(
    "unreserved_keywords", mariadb_unreserved_keywords
)
mariadb_dialect.sets("reserved_keywords").clear()
mariadb_dialect.update_keywords_set_from_multiline_string(
    "reserved_keywords", mariadb_reserved_keywords
)

# MariaDB has no gb18030 character set, so `_gb18030'x'` is the column
# `_gb18030` with an alias.
# https://mariadb.com/docs/server/reference/data-types/string-data-types/character-sets/supported-character-sets-and-collations
mariadb_dialect.sets("character_set_names").discard("GB18030")

# The mariadb client differs from mysql's in two ways. A comment before a
# command on the same line stops it being a command. And, apparently by
# mistake, at the start of a statement `--` is a comment even with no space
# after it (`--x`), though it isn't anywhere else.
mariadb_dialect.client_commands = replace(
    mysql.mysql_client_commands,
    opaque_token_names=mysql.mysql_client_commands.opaque_token_names
    - {"dollar_quote", "dollar_quote_opener"},
    line_command_after_block_comment=False,
    dash_dash_comment_at_statement_start=True,
)

# MariaDB has no dollar-quoted strings: `$` is only an identifier character, so
# `$$` and `$a$` are names.
mariadb_dialect.set_lexer_matchers(
    [
        matcher
        for matcher in mariadb_dialect.get_lexer_matchers()
        if matcher.name not in ("dollar_quote", "dollar_quote_opener")
    ]
)

mariadb_dialect.add(
    # A value in the LIMIT of GROUP_CONCAT and JSON_ARRAYAGG.
    AggregateLimitValueGrammar=OneOf(
        Ref("NumericLiteralSegment"),
        Ref("ParameterSegment"),
        # A routine variable. LocalVariableNameSegment accepts any word,
        # reserved or not, so LIMIT's own ALL is excluded here explicitly.
        Ref("LocalVariableNameSegment", exclude=Ref.keyword("ALL")),
    ),
)

mariadb_dialect.replace(
    AddDropSystemVersioningGrammar=Sequence(
        OneOf("ADD", "DROP"),
        "SYSTEM",
        "VERSIONING",
    ),
    TriggerOrReplaceGrammar=Sequence("OR", "REPLACE"),
    AddPartitionIfNotExistsGrammar=Ref("IfNotExistsGrammar"),
    # Extend key-part lists (UNIQUE / PRIMARY KEY) with the MariaDB
    # application-time `WITHOUT OVERLAPS` modifier. The clause is optional, so
    # previously valid key lists parse identically.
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
                Sequence("WITHOUT", "OVERLAPS", optional=True),
            ),
        ),
    ),
    # Allow the MariaDB sequence value expressions `NEXT VALUE FOR seq` and
    # `PREVIOUS VALUE FOR seq` anywhere an expression is valid (SELECT, VALUES).
    # The dedicated segment is tried first so a leading NEXT/PREVIOUS is not
    # consumed as a column reference.
    Expression_C_Grammar=OneOf(
        Ref("SequenceValueForSegment"),
        mysql_dialect.get_grammar("Expression_C_Grammar"),
    ),
    # A column DEFAULT may use a sequence value expression, either bare
    # (`DEFAULT NEXT VALUE FOR seq`) or bracketed (`DEFAULT (NEXT VALUE FOR
    # seq)`) -- both are accepted by MariaDB. The base column-default grammar
    # only allows literals/functions, so it does not cover this.
    # MariaDB lets GROUP_CONCAT and JSON_ARRAYAGG end with a LIMIT clause:
    # `GROUP_CONCAT(v ORDER BY v SEPARATOR ',' LIMIT 2)`. MySQL does not.
    # https://mariadb.com/docs/server/reference/sql-functions/aggregate-functions/group_concat
    AggregateLimitClauseGrammar=Ref("AggregateLimitClauseSegment"),
    FunctionNameExclusionGrammar=mysql_dialect.get_grammar(
        "FunctionNameExclusionGrammar"
    ).copy(
        insert=[Ref("JsonArrayaggFunctionNameSegment")],
    ),
    ColumnConstraintDefaultGrammar=OneOf(
        Ref("SequenceValueForSegment"),
        Bracketed(Ref("SequenceValueForSegment")),
        mysql_dialect.get_grammar("ColumnConstraintDefaultGrammar"),
    ),
    # MariaDB gives function parameters the same form as procedure parameters,
    # including a direction (IN, OUT or INOUT), which MySQL forbids on
    # functions. The two-word IN OUT is Oracle mode only, so not accepted here.
    # https://mariadb.com/docs/server/reference/sql-statements/data-definition/create/create-function
    FunctionParameterGrammar=Ref("ProcedureParameterGrammar"),
    # A parameter may have a default value (`sp_opt_default`), used when the
    # caller leaves it out. MySQL has no parameter defaults.
    # https://mariadb.com/docs/server/reference/sql-statements/data-definition/create/create-procedure
    ProcedureParameterGrammar=mysql_dialect.get_grammar(
        "ProcedureParameterGrammar"
    ).copy(
        insert=[Sequence("DEFAULT", Ref("ExpressionSegment"), optional=True)],
    ),
)

mariadb_dialect.add(
    # A user or a role (`user_or_role` in the server's grammar): any account
    # reference, or CURRENT_ROLE. It belongs in DEFINER, GRANT and REVOKE
    # lists, role grants and SHOW GRANTS FOR, not where a statement names a
    # specific user account (CREATE USER, DROP USER, KILL USER), where
    # CURRENT_ROLE can never work.
    UserOrRoleGrammar=OneOf(
        Ref("RoleReferenceSegment"),
        Ref("CurrentRoleSegment"),
    ),
)


class SequenceValueForSegment(BaseSegment):
    """A MariaDB ``NEXT VALUE FOR`` / ``PREVIOUS VALUE FOR`` sequence expression.

    ``NEXT VALUE FOR seq`` is equivalent to ``NEXTVAL(seq)`` and
    ``PREVIOUS VALUE FOR seq`` to ``LASTVAL(seq)``.

    https://mariadb.com/kb/en/sequence-overview/
    """

    type = "sequence_value_for_expression"
    match_grammar: Matchable = Sequence(
        OneOf("NEXT", "PREVIOUS"),
        "VALUE",
        "FOR",
        Ref("SequenceReferenceSegment"),
    )


class ColumnConstraintSegment(mysql.ColumnConstraintSegment):
    """A column option; each CREATE TABLE column can have 0 or more."""

    match_grammar: Matchable = OneOf(
        mysql.ColumnConstraintSegment.match_grammar,
        Sequence(
            Sequence("GENERATED", "ALWAYS", optional=True),
            "AS",
            Bracketed(Ref("ExpressionSegment")),
            OneOf("PERSISTENT", "STORED", "VIRTUAL", optional=True),
        ),
        # System-versioned period columns:
        #   col TIMESTAMP(6) GENERATED ALWAYS AS ROW {START|END}
        # Here `GENERATED ALWAYS` is required (unlike the expression variant).
        Sequence(
            "GENERATED",
            "ALWAYS",
            "AS",
            "ROW",
            OneOf("START", "END"),
        ),
    )


class TemporalQuerySegment(BaseSegment):
    """A ``FOR SYSTEM_TIME`` clause for querying system-versioned tables.

    Fills the ANSI `TemporalQuerySegment` hook (``Nothing()`` by default), so the
    clause sits right after the table and before any alias — the position MariaDB
    documents. MySQL has no such clause, so this is confined to MariaDB.

    https://mariadb.com/kb/en/system-versioned-tables/
    """

    type = "temporal_query"
    match_grammar: Matchable = Sequence(
        "FOR",
        "SYSTEM_TIME",
        OneOf(
            "ALL",
            Sequence("AS", "OF", Ref("ExpressionSegment")),
            # `Expression_B_Grammar` for the lower bound stops the parse from
            # swallowing the `AND` (same guard ANSI uses for BETWEEN).
            Sequence(
                "BETWEEN",
                Ref("Expression_B_Grammar"),
                "AND",
                Ref("ExpressionSegment"),
            ),
            Sequence(
                "FROM",
                Ref("ExpressionSegment"),
                "TO",
                Ref("ExpressionSegment"),
            ),
        ),
    )


class ForPortionOfSegment(BaseSegment):
    """A ``FOR PORTION OF`` clause for application-time period DML.

    Used by `DELETE` and `UPDATE` on tables with an application-time period.
    MariaDB-only.

    https://mariadb.com/kb/en/application-time-periods/
    """

    type = "for_portion_of_clause"
    match_grammar: Matchable = Sequence(
        "FOR",
        "PORTION",
        "OF",
        Ref("SingleIdentifierGrammar"),
        "FROM",
        Ref("ExpressionSegment"),
        "TO",
        Ref("ExpressionSegment"),
    )


class PeriodSegment(BaseSegment):
    """A ``PERIOD FOR`` table element in `CREATE TABLE`.

    Covers both the system-time period (``PERIOD FOR SYSTEM_TIME(...)``) and
    application-time periods (``PERIOD FOR period_name(...)``). MariaDB-only.

    https://mariadb.com/kb/en/system-versioned-tables/
    https://mariadb.com/kb/en/application-time-periods/
    """

    type = "period_segment"
    match_grammar: Matchable = Sequence(
        "PERIOD",
        "FOR",
        OneOf("SYSTEM_TIME", Ref("SingleIdentifierGrammar")),
        Bracketed(Delimited(Ref("ColumnReferenceSegment"))),
    )


class TableConstraintSegment(mysql.TableConstraintSegment):
    """A table constraint, extended with the MariaDB ``PERIOD FOR`` element.

    `CREATE TABLE` routes both table constraints and column definitions through
    one `OneOf`, so adding `PeriodSegment` here lets `PERIOD FOR ...` appear as a
    table element without recopying the whole `CREATE TABLE` grammar.
    """

    match_grammar = mysql.TableConstraintSegment.match_grammar.copy(
        insert=[Ref("PeriodSegment")],
    )


class SystemTimePartitionSegment(BaseSegment):
    """A ``PARTITION BY SYSTEM_TIME`` clause for system-versioned tables.

    Rotates history rows into separate partitions, either by time
    (``INTERVAL n unit``) or by size (``LIMIT n``), optionally automatically
    (``AUTO``). MariaDB-only.

    https://mariadb.com/kb/en/partitioning-and-system-versioning/
    """

    type = "system_time_partition"
    match_grammar: Matchable = Sequence(
        "PARTITION",
        "BY",
        "SYSTEM_TIME",
        OneOf(
            Sequence(
                "INTERVAL",
                Ref("NumericLiteralSegment"),
                Ref("DatetimeUnitSegment"),
                Sequence("STARTS", Ref("ExpressionSegment"), optional=True),
            ),
            Sequence("LIMIT", Ref("NumericLiteralSegment")),
            optional=True,
        ),
        Ref.keyword("AUTO", optional=True),
        Sequence("PARTITIONS", Ref("NumericLiteralSegment"), optional=True),
        # Optional subpartitioning of the history partitions.
        Sequence(
            "SUBPARTITION",
            "BY",
            Ref.keyword("LINEAR", optional=True),
            OneOf(
                Sequence("HASH", Bracketed(Ref("ExpressionSegment"))),
                Sequence("KEY", Bracketed(Delimited(Ref("ColumnReferenceSegment")))),
            ),
            Sequence("SUBPARTITIONS", Ref("NumericLiteralSegment"), optional=True),
            optional=True,
        ),
        # Optional explicit partition list:
        # (PARTITION p0 HISTORY, ..., PARTITION pn CURRENT)
        Bracketed(
            Delimited(
                Sequence(
                    "PARTITION",
                    Ref("SingleIdentifierGrammar"),
                    OneOf("HISTORY", "CURRENT"),
                ),
            ),
            optional=True,
        ),
    )


def _create_table_grammar_with_system_time() -> Sequence:
    """Build the MariaDB `CREATE TABLE` grammar.

    MySQL's `CREATE TABLE` gathers table options (``ENGINE=``,
    ``WITH SYSTEM VERSIONING``, ``PARTITION BY HASH/KEY/RANGE/LIST``, ...) in a
    single trailing ``AnyNumberOf``. ``PARTITION BY SYSTEM_TIME`` must be a
    sibling alternative *inside* that block: appending it after the block does
    not work, because the generic ``option = value`` alternative would greedily
    consume ``PARTITION``/``BY``/``SYSTEM_TIME`` as bare option tokens first.
    Inserting it as the first alternative lets the longest-match pick it up.
    """
    grammar = mysql.CreateTableStatementSegment.match_grammar.copy()
    table_options = grammar._elements[-1].copy(
        insert=[Ref("SystemTimePartitionSegment", optional=True)], at=0
    )
    grammar._elements = [*grammar._elements[:-1], table_options]
    return grammar


class CreateTableStatementSegment(mysql.CreateTableStatementSegment):
    """`CREATE TABLE`, extended with MariaDB ``PARTITION BY SYSTEM_TIME``.

    MySQL's own ``PARTITION BY`` (HASH/KEY/RANGE/LIST) is left unchanged; the
    system-time partition clause is added as an additional alternative.

    https://mariadb.com/kb/en/partitioning-and-system-versioning/
    """

    match_grammar = _create_table_grammar_with_system_time()


class CreateUserStatementSegment(mysql.CreateUserStatementSegment):
    """`CREATE USER` statement.

    https://mariadb.com/kb/en/create-user/
    """

    match_grammar = mysql.CreateUserStatementSegment.match_grammar.copy(
        insert=[Ref("OrReplaceGrammar", optional=True)],
        before=Ref.keyword("USER"),
    )


class DeleteStatementSegment(BaseSegment):
    """A `DELETE` statement.

    https://mariadb.com/kb/en/delete/
    """

    type = "delete_statement"
    match_grammar = Sequence(
        "DELETE",
        OneOf(
            # System-versioned tables: purge history rows. Per the MariaDB docs
            # this is a distinct form that does NOT take LOW_PRIORITY/QUICK/
            # IGNORE, so it sits ahead of the standard branch (which owns those
            # modifiers) rather than sharing them.
            # DELETE HISTORY FROM tbl [PARTITION (...)]
            #   [BEFORE SYSTEM_TIME [TIMESTAMP|TRANSACTION] expression]
            # https://mariadb.com/kb/en/delete/
            Sequence(
                "HISTORY",
                "FROM",
                Indent,
                Ref("TableReferenceSegment"),
                Ref("SelectPartitionClauseSegment", optional=True),
                Dedent,
                Sequence(
                    "BEFORE",
                    "SYSTEM_TIME",
                    OneOf("TIMESTAMP", "TRANSACTION", optional=True),
                    Ref("ExpressionSegment"),
                    optional=True,
                ),
            ),
            # Standard DELETE, which alone carries the optional modifiers.
            Sequence(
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
                        # Application-time:
                        # DELETE ... FOR PORTION OF period FROM x TO y
                        Ref("ForPortionOfSegment", optional=True),
                        Ref("SelectPartitionClauseSegment", optional=True),
                        Ref("WhereClauseSegment", optional=True),
                        Ref("OrderByClauseSegment", optional=True),
                        Ref("LimitClauseSegment", optional=True),
                        Ref("ReturningClauseSegment", optional=True),
                    ),
                ),
            ),
        ),
    )


class FlushStatementSegment(mysql.FlushStatementSegment):
    """A `Flush` statement.

    https://mariadb.com/kb/en/flush/
    """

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
                Sequence("QUERY", "CACHE"),
                Sequence("SLOW", "LOGS"),
                Sequence(Ref.keyword("RESET", optional=True), "MASTER"),
                Sequence(OneOf("GLOBAL", "SESSION", optional=True), "STATUS"),
                Sequence(
                    "RELAY",
                    "LOGS",
                    Sequence("FOR", "CHANNEL", optional=True),
                    Ref("ObjectReferenceSegment"),
                ),
                "HOSTS",
                "LOGS",
                "PRIVILEGES",
                "CHANGED_PAGE_BITMAPS",
                "CLIENT_STATISTICS",
                "DES_KEY_FILE",
                "INDEX_STATISTICS",
                "QUERY_RESPONSE_TIME",
                "SLAVE",
                "SSL",
                "TABLE_STATISTICS",
                "USER_STATISTICS",
                "USER_VARIABLES",
                "USER_RESOURCES",
            ),
            Sequence(
                "TABLES",
                Sequence(
                    Delimited(Ref("TableReferenceSegment"), terminators=["WITH"]),
                    optional=True,
                ),
                Sequence(
                    "WITH",
                    "READ",
                    "LOCK",
                    Sequence("AND", "DISABLE", "CHECKPOINT", optional=True),
                    optional=True,
                ),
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


class GroupByClauseSegment(BaseSegment):
    """A `GROUP BY` clause like in `SELECT`."""

    type = "groupby_clause"

    match_grammar: Matchable = Sequence(
        "GROUP",
        "BY",
        Indent,
        Sequence(
            Delimited(
                Sequence(
                    OneOf(
                        Ref("ColumnReferenceSegment"),
                        # Can `GROUP BY 1`
                        Ref("NumericLiteralSegment"),
                        # Can `GROUP BY coalesce(col, 1)`
                        Ref("ExpressionSegment"),
                    ),
                    OneOf("ASC", "DESC", optional=True),
                ),
                terminators=[Ref("GroupByClauseTerminatorGrammar")],
            ),
        ),
        Ref("WithRollupClauseSegment", optional=True),
        Dedent,
    )


class InsertStatementSegment(BaseSegment):
    """An `INSERT` statement.

    https://mariadb.com/kb/en/insert/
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
        OneOf(
            Ref("ValuesClauseSegment"),
            Ref("SetClauseListSegment"),
            Ref(
                "SelectableGrammar",
                terminators=[Ref("ReturningClauseSegment")],
            ),
            optional=True,
        ),
        Ref("InsertRowAliasSegment", optional=True),
        Ref("UpsertClauseListSegment", optional=True),
        Ref("ReturningClauseSegment", optional=True),
    )


class ReplaceSegment(BaseSegment):
    """A `REPLACE` statement.

    As per https://mariadb.com/kb/en/replace/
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
                Ref("SelectStatementSegment"),
            ),
        ),
        Ref("ReturningClauseSegment", optional=True),
    )


class ReturningClauseSegment(BaseSegment):
    """This is a `RETURNING` clause.

    A RETURNING clause returns values modified by a
    INSERT, DELETE or REPLACE query.

    https://mariadb.com/kb/en/insert/
    https://mariadb.com/kb/en/delete/
    https://mariadb.com/kb/en/replace/
    """

    type = "returning_clause"

    match_grammar: Matchable = Sequence(
        "RETURNING",
        Indent,
        Delimited(
            Ref("SelectClauseElementSegment"),
            allow_trailing=True,
        ),
        Dedent,
        terminators=[Ref("SelectClauseTerminatorGrammar")],
        parse_mode=ParseMode.GREEDY_ONCE_STARTED,
    )


class SelectStatementSegment(mysql.SelectStatementSegment):
    """A `SELECT` statement.

    https://mariadb.com/kb/en/select/
    """

    # Inherit most of the parse grammar from the original.
    match_grammar = mysql.UnorderedSelectStatementSegment.match_grammar.copy(
        insert=[
            Ref("OrderByClauseSegment", optional=True),
            Ref("OffsetClauseSegment", optional=True),
            Ref("FetchClauseSegment", optional=True),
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
            Ref("ReturningClauseSegment"),
        ],
        # Overwrite the terminators, because we want to remove some from the
        # expression above.
        replace_terminators=True,
    )


class LimitClauseSegment(ansi.LimitClauseSegment):
    """A `LIMIT` clause, which can end with `ROWS EXAMINED`.

    https://mariadb.com/docs/server/ha-and-performance/optimization-and-tuning/query-optimizations/limit-rows-examined
    """

    _rows_examined = Sequence(
        "ROWS",
        "EXAMINED",
        OneOf(Ref("NumericLiteralSegment"), Ref("ExpressionSegment")),
    )

    match_grammar = OneOf(
        ansi.LimitClauseSegment.match_grammar.copy(
            insert=[Sequence(_rows_examined, optional=True)],
            before=Dedent,
        ),
        Sequence("LIMIT", Indent, _rows_examined, Dedent),
    )


class ForClauseSegment(mysql.ForClauseSegment):
    """A locking clause: `FOR UPDATE` or `LOCK IN SHARE MODE`.

    MariaDB allows `WAIT n`, `NOWAIT` or `SKIP LOCKED` after either form.
    https://mariadb.com/kb/en/select/
    """

    match_grammar = OneOf(
        Sequence(
            OneOf(
                Sequence("FOR", OneOf("UPDATE", "SHARE")),
                Sequence("LOCK", "IN", "SHARE", "MODE"),
            ),
            Sequence(
                "OF",
                Indent,
                Delimited(Ref("NakedIdentifierSegment")),
                Dedent,
                optional=True,
            ),
            OneOf(
                "NOWAIT",
                Sequence("WAIT", Ref("NumericLiteralSegment")),
                Sequence("SKIP", "LOCKED"),
                optional=True,
            ),
        ),
        optional=True,
    )


class WithRollupClauseSegment(BaseSegment):
    """A `WITH ROLLUP` clause after the `GROUP BY` clause."""

    type = "with_rollup_clause"

    match_grammar = Sequence(
        "WITH",
        "ROLLUP",
    )


class IndexTypeSegment(BaseSegment):
    """Index type specification: USING {BTREE | HASH | RTREE}."""

    type = "index_type"

    match_grammar = Sequence(
        "USING",
        OneOf("BTREE", "HASH", "RTREE"),
    )


class IndexOptionSegment(BaseSegment):
    """Index option specification for MariaDB."""

    type = "index_option"

    match_grammar = AnyNumberOf(
        # KEY_BLOCK_SIZE [=] value
        Sequence(
            "KEY_BLOCK_SIZE",
            Ref("EqualsSegment", optional=True),
            Ref("NumericLiteralSegment"),
        ),
        # index_type
        Ref("IndexTypeSegment"),
        # WITH PARSER parser_name
        Sequence(
            "WITH",
            "PARSER",
            Ref("ObjectReferenceSegment"),
        ),
        # COMMENT 'string'
        Sequence(
            "COMMENT",
            Ref("QuotedLiteralSegment"),
        ),
        # CLUSTERING={YES| NO}
        Sequence(
            "CLUSTERING",
            Ref("EqualsSegment", optional=True),
            OneOf("YES", "NO"),
        ),
        # IGNORED | NOT IGNORED
        OneOf(
            "IGNORED",
            Sequence("NOT", "IGNORED"),
        ),
    )


class AlgorithmOptionSegment(BaseSegment):
    """Algorithm option: ALGORITHM [=] {DEFAULT|INPLACE|COPY|NOCOPY|INSTANT}."""

    type = "algorithm_option"

    match_grammar = Sequence(
        "ALGORITHM",
        Ref("EqualsSegment", optional=True),
        OneOf("DEFAULT", "INPLACE", "COPY", "NOCOPY", "INSTANT"),
    )


class LockOptionSegment(BaseSegment):
    """Lock option: LOCK [=] {DEFAULT|NONE|SHARED|EXCLUSIVE}."""

    type = "lock_option"

    match_grammar = Sequence(
        "LOCK",
        Ref("EqualsSegment", optional=True),
        OneOf("DEFAULT", "NONE", "SHARED", "EXCLUSIVE"),
    )


class WaitOptionSegment(BaseSegment):
    """Wait option: WAIT n | NOWAIT. MariaDB only.

    Overrides the ``Nothing()`` placeholder declared in the MySQL dialect.
    Shared by ``CREATE INDEX`` and ``LOCK TABLES`` so both reuse the
    ``wait_option`` parse-tree node.
    """

    type = "wait_option"

    match_grammar = OneOf(
        Sequence("WAIT", Ref("NumericLiteralSegment")),
        "NOWAIT",
    )


class CreateIndexStatementSegment(mysql.CreateIndexStatementSegment):
    """A `CREATE INDEX` statement for MariaDB."""

    type = "create_index_statement"

    match_grammar = Sequence(
        "CREATE",
        Ref("OrReplaceGrammar", optional=True),
        OneOf("UNIQUE", "FULLTEXT", "SPATIAL", optional=True),
        "INDEX",
        Ref("IfNotExistsGrammar", optional=True),
        Ref("IndexReferenceSegment"),
        Ref("IndexTypeSegment", optional=True),
        "ON",
        Ref("TableReferenceSegment"),
        Ref("BracketedKeyPartListGrammar"),
        Ref("WaitOptionSegment", optional=True),
        Ref("IndexOptionSegment", optional=True),
        AnySetOf(
            Ref("AlgorithmOptionSegment"),
            Ref("LockOptionSegment"),
            optional=True,
        ),
    )


class AlterTableConstraintSegment(mysql.TableConstraintSegment):
    """A table constraint as used by ``ALTER TABLE ... ADD``.

    This is the MySQL ``TableConstraintSegment`` with MariaDB's ``IF NOT EXISTS``
    conditional clause added on each index/constraint variant. It is kept
    separate from the shared ``TableConstraintSegment`` (used by ``CREATE
    TABLE``) on purpose: ``IF NOT EXISTS`` is only valid on the ``ADD`` action of
    ``ALTER TABLE``, so ``CREATE TABLE`` still rejects it. The clause is strictly
    optional, so every ``ALTER TABLE`` that parsed before still parses
    identically.

    https://mariadb.com/docs/server/reference/sql-statements/data-definition/alter/alter-table
    """

    type = "table_constraint"
    match_grammar = OneOf(
        Sequence(
            Sequence(  # [ CONSTRAINT <Constraint name> ]
                "CONSTRAINT",
                Ref("ObjectReferenceSegment", optional=True),
                optional=True,
            ),
            OneOf(
                # UNIQUE [INDEX | KEY] [IF NOT EXISTS] [index_name] [index_type]
                # (key_part,...) [index_option] ...
                Sequence(
                    "UNIQUE",
                    OneOf("INDEX", "KEY", optional=True),
                    Ref("IfNotExistsGrammar", optional=True),
                    Ref("IndexReferenceSegment", optional=True),
                    Ref("IndexTypeGrammar", optional=True),
                    Ref("BracketedKeyPartListGrammar"),
                    Ref("IndexOptionsSegment", optional=True),
                ),
                # PRIMARY KEY [IF NOT EXISTS] [index_type] (key_part,...)
                # [index_option] ...
                Sequence(
                    Ref("PrimaryKeyGrammar"),
                    Ref("IfNotExistsGrammar", optional=True),
                    Ref("IndexTypeGrammar", optional=True),
                    # Columns making up PRIMARY KEY constraint
                    Ref("BracketedKeyPartListGrammar"),
                    Ref("IndexOptionsSegment", optional=True),
                ),
                # FOREIGN KEY [IF NOT EXISTS] [index_name] (col_name,...)
                # reference_definition
                Sequence(
                    # REFERENCES reftable [ ( refcolumn [, ... ] ) ]
                    Ref("ForeignKeyGrammar"),
                    Ref("IfNotExistsGrammar", optional=True),
                    Ref("IndexReferenceSegment", optional=True),
                    # Local columns making up FOREIGN KEY constraint
                    Ref("BracketedColumnReferenceListGrammar"),
                    "REFERENCES",
                    Ref("ColumnReferenceSegment"),
                    # Foreign columns making up FOREIGN KEY constraint
                    Ref("BracketedColumnReferenceListGrammar"),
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
        # {INDEX | KEY} [IF NOT EXISTS] [index_name] [index_type] (key_part,...)
        # [index_option] ...
        Sequence(
            OneOf("INDEX", "KEY"),
            Ref("IfNotExistsGrammar", optional=True),
            Ref("IndexReferenceSegment", optional=True),
            Ref("IndexTypeGrammar", optional=True),
            Ref("BracketedKeyPartListGrammar"),
            Ref("IndexOptionsSegment", optional=True),
        ),
        # {FULLTEXT | SPATIAL} [INDEX | KEY] [IF NOT EXISTS] [index_name]
        # (key_part,...) [index_option] ...
        Sequence(
            OneOf("FULLTEXT", "SPATIAL"),
            OneOf("INDEX", "KEY", optional=True),
            Ref("IfNotExistsGrammar", optional=True),
            Ref("IndexReferenceSegment", optional=True),
            Ref("BracketedKeyPartListGrammar"),
            Ref("IndexOptionsSegment", optional=True),
        ),
    )


class AlterTableStatementSegment(mysql.AlterTableStatementSegment):
    """An `ALTER TABLE` statement.

    Overriding MySQL to add MariaDB extensions:
    - Table-level ``IF EXISTS`` (between ``TABLE`` and table reference)
    - Column-level ``IF [NOT] EXISTS`` on ``ADD`` / ``DROP`` / ``CHANGE`` /
      ``MODIFY`` / ``ALTER {INDEX|KEY}`` actions (the ``ADD`` index/constraint
      clauses pick up ``IF NOT EXISTS`` via the ALTER-only
      `AlterTableConstraintSegment`; the remaining actions are handled here)
    - Partition-level ``DROP PARTITION IF EXISTS`` with comma-separated name list
      (``ADD PARTITION IF NOT EXISTS`` comes from `AddPartitionIfNotExistsGrammar`)

    Every added clause is strictly optional, so previously valid statements parse
    identically. MySQL does not support these clauses, so the change is confined
    to the MariaDB dialect.

    https://mariadb.com/docs/server/reference/sql-statements/data-definition/alter/alter-table
    """

    type = "alter_table_statement"
    match_grammar = Sequence(
        "ALTER",
        "TABLE",
        Ref("IfExistsGrammar", optional=True),
        Ref("TableReferenceSegment"),
        Delimited(
            OneOf(
                # Table options
                Ref("TableOptionsSegment"),
                # Online DDL options
                Ref("AlterTableOnlineDDLOptionSegment"),
                # Dialect-specific ALTER TABLE actions.
                Ref("AddDropSystemVersioningGrammar"),
                # Add an application-time period.
                Sequence(
                    "ADD",
                    "PERIOD",
                    Ref("IfNotExistsGrammar", optional=True),
                    "FOR",
                    Ref("SingleIdentifierGrammar"),
                    Bracketed(Delimited(Ref("ColumnReferenceSegment"))),
                ),
                # Drop an application-time period.
                Sequence(
                    "DROP",
                    "PERIOD",
                    Ref("IfExistsGrammar", optional=True),
                    "FOR",
                    Ref("SingleIdentifierGrammar"),
                ),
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
                    Ref("IfExistsGrammar", optional=True),
                    Ref("ColumnDefinitionSegment"),
                    OneOf(
                        "FIRST",
                        Sequence("AFTER", Ref("ColumnReferenceSegment")),
                        # Bracketed Version of the same
                        Ref("BracketedColumnReferenceListGrammar"),
                        optional=True,
                    ),
                ),
                # Add constraint. Uses an ALTER-only constraint grammar so that
                # `IF NOT EXISTS` is accepted here but not in CREATE TABLE.
                Sequence(
                    "ADD",
                    Ref("AlterTableConstraintSegment"),
                ),
                # Change column
                Sequence(
                    "CHANGE",
                    Ref.keyword("COLUMN", optional=True),
                    Ref("IfExistsGrammar", optional=True),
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
                            Ref("IfExistsGrammar", optional=True),
                            Ref("ColumnReferenceSegment"),
                        ),
                        Sequence(
                            OneOf("INDEX", "KEY", optional=True),
                            Ref("IfExistsGrammar", optional=True),
                            Ref("IndexReferenceSegment"),
                        ),
                        Ref("PrimaryKeyGrammar"),
                        Sequence(
                            Ref("ForeignKeyGrammar"),
                            Ref("IfExistsGrammar", optional=True),
                            Ref("ObjectReferenceSegment"),
                        ),
                        Sequence(
                            OneOf("CHECK", "CONSTRAINT"),
                            Ref("IfExistsGrammar", optional=True),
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
                    OneOf("INDEX", "KEY"),
                    Ref("IfExistsGrammar", optional=True),
                    Ref("IndexReferenceSegment"),
                    OneOf(
                        "VISIBLE",
                        "INVISIBLE",
                        "IGNORED",
                        Sequence("NOT", "IGNORED"),
                    ),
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
                            Ref("IfExistsGrammar", optional=True),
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
                # MariaDB: DROP PARTITION [IF EXISTS] p1[, p2 ...]
                # `IF EXISTS` is a MariaDB extension kept on the DROP verb only,
                # so TRUNCATE/etc. do not pick it up. Only ``PARTITION`` is valid
                # here (``DROP PARTITIONING`` is not MariaDB syntax; removing
                # partitioning uses ``REMOVE PARTITIONING``).
                Sequence(
                    "DROP",
                    "PARTITION",
                    Ref("IfExistsGrammar", optional=True),
                    Delimited(Ref("SingleIdentifierGrammar")),
                ),
                Ref("AlterTablePartitionDefinitionGrammar"),
                # All other partition actions, as in MySQL.
                Sequence(
                    OneOf(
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
    )


class CurrentRoleSegment(BaseSegment):
    """`CURRENT_ROLE`, with or without brackets: the session's active role.

    Typed like an account reference, as `CURRENT_USER` is.
    https://mariadb.com/docs/server/reference/sql-functions/secondary-functions/information-functions/current_role
    """

    type = "role_reference"
    match_grammar: Matchable = Sequence("CURRENT_ROLE", Bracketed(optional=True))


class DefinerSegment(mysql.DefinerSegment):
    """`DEFINER = user_or_role`.

    As in MySQL, a user or a role is named like any account. MariaDB also
    accepts CURRENT_ROLE here; in MySQL, CURRENT_ROLE() is only a function.
    https://mariadb.com/docs/server/reference/sql-statements/data-definition/create/create-procedure
    """

    match_grammar = Sequence(
        "DEFINER",
        Ref("EqualsSegment"),
        Ref("UserOrRoleGrammar"),
    )


class CreateProcedureStatementSegment(mysql.CreateProcedureStatementSegment):
    """A `CREATE PROCEDURE` statement.

    https://mariadb.com/docs/server/server-usage/stored-routines/stored-procedures/create-procedure
    """

    # OR REPLACE comes straight after CREATE, before any DEFINER.
    match_grammar = mysql.CreateProcedureStatementSegment.match_grammar.copy(
        insert=[Ref("OrReplaceGrammar", optional=True)],
        before=Ref("DefinerSegment", optional=True),
    )


class CreateFunctionStatementSegment(mysql.CreateFunctionStatementSegment):
    """A `CREATE FUNCTION` statement.

    https://mariadb.com/docs/server/reference/sql-statements/data-definition/create/create-function
    """

    # OR REPLACE comes straight after CREATE, before any DEFINER; AGGREGATE
    # comes just before FUNCTION.
    match_grammar = mysql.CreateFunctionStatementSegment.match_grammar.copy(
        insert=[Ref("OrReplaceGrammar", optional=True)],
        before=Ref("DefinerSegment", optional=True),
    ).copy(
        insert=[Ref.keyword("AGGREGATE", optional=True)],
        before=Ref("FunctionKeywordSegment"),
    )


class CreateEventStatementSegment(mysql.CreateEventStatementSegment):
    """A `CREATE EVENT` statement.

    MariaDB adds `OR REPLACE`, straight after `CREATE`.
    https://mariadb.com/docs/server/reference/sql-statements/data-definition/create/create-event
    """

    match_grammar = mysql.CreateEventStatementSegment.match_grammar.copy(
        insert=[Ref("OrReplaceGrammar", optional=True)],
        before=Ref("DefinerSegment", optional=True),
    )


class CursorFetchSegment(mysql.CursorFetchSegment):
    """A `FETCH` statement.

    MariaDB adds `FETCH GROUP NEXT ROW`, which an aggregate function uses to
    read its next row.
    https://mariadb.com/docs/server/server-usage/stored-routines/stored-functions/stored-aggregate-functions
    """

    match_grammar = OneOf(
        Sequence("FETCH", "GROUP", "NEXT", "ROW"),
        mysql.CursorFetchSegment.match_grammar,
    )


class UpdateStatementSegment(mysql.UpdateStatementSegment):
    """An `UPDATE` statement, extended with `FOR PORTION OF` (application-time).

    ``UPDATE t FOR PORTION OF period FROM x TO y SET ...``. The clause is
    optional, so previously valid UPDATE statements parse identically.
    MariaDB-only.

    https://mariadb.com/kb/en/application-time-periods/
    """

    match_grammar: Matchable = mysql.UpdateStatementSegment.match_grammar.copy(
        insert=[Ref("ForPortionOfSegment", optional=True)],
        before=Ref("SetClauseListSegment"),
    )


class TableOptionsSegment(mysql.TableOptionsSegment):
    """MariaDB table options for CREATE/ALTER TABLE statements.

    https://mariadb.com/kb/en/create-table/
    """

    type = "table_options"

    match_grammar = OptionallyDelimited(
        OneOf(
            # [STORAGE] ENGINE [=] engine_name
            Sequence(
                Ref.keyword("STORAGE", optional=True),
                "ENGINE",
                Ref("EqualsSegment", optional=True),
                OneOf(Ref("QuotedLiteralSegment"), Ref("NakedIdentifierSegment")),
            ),
            # AUTO_INCREMENT [=] number
            Sequence(
                "AUTO_INCREMENT",
                Ref("EqualsSegment", optional=True),
                Ref("NumericLiteralSegment"),
            ),
            # AVG_ROW_LENGTH [=] number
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
            # CONNECTION [=] 'connect_string'
            Sequence(
                "CONNECTION",
                Ref("EqualsSegment", optional=True),
                Ref("QuotedLiteralSegment"),
            ),
            # DATA DIRECTORY [=] 'absolute path to directory'
            Sequence(
                "DATA",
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
            # ENCRYPTED [=] {YES | NO}
            Sequence(
                "ENCRYPTED",
                Ref("EqualsSegment", optional=True),
                OneOf("YES", "NO"),
            ),
            # ENCRYPTION_KEY_ID [=] number
            Sequence(
                "ENCRYPTION_KEY_ID",
                Ref("EqualsSegment", optional=True),
                Ref("NumericLiteralSegment"),
            ),
            # IETF_QUOTES [=] {YES | NO}
            Sequence(
                "IETF_QUOTES",
                Ref("EqualsSegment", optional=True),
                OneOf("YES", "NO"),
            ),
            # INDEX DIRECTORY [=] 'absolute path to directory'
            Sequence(
                "INDEX",
                "DIRECTORY",
                Ref("EqualsSegment", optional=True),
                Ref("QuotedLiteralSegment"),
            ),
            # INSERT_METHOD [=] { NO | FIRST | LAST }
            Sequence(
                "INSERT_METHOD",
                Ref("EqualsSegment", optional=True),
                OneOf("NO", "FIRST", "LAST"),
            ),
            # KEY_BLOCK_SIZE [=] number
            Sequence(
                "KEY_BLOCK_SIZE",
                Ref("EqualsSegment", optional=True),
                Ref("NumericLiteralSegment"),
            ),
            # MAX_ROWS [=] number
            Sequence(
                "MAX_ROWS",
                Ref("EqualsSegment", optional=True),
                Ref("NumericLiteralSegment"),
            ),
            # MIN_ROWS [=] number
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
            # PAGE_CHECKSUM [=] {0 | 1}
            Sequence(
                "PAGE_CHECKSUM",
                Ref("EqualsSegment", optional=True),
                Ref("NumericLiteralSegment"),
            ),
            # PAGE_COMPRESSED [=] {0 | 1}
            Sequence(
                "PAGE_COMPRESSED",
                Ref("EqualsSegment", optional=True),
                Ref("NumericLiteralSegment"),
            ),
            # PAGE_COMPRESSION_LEVEL [=] {0 .. 9}
            Sequence(
                "PAGE_COMPRESSION_LEVEL",
                Ref("EqualsSegment", optional=True),
                Ref("NumericLiteralSegment"),
            ),
            # PASSWORD [=] 'string'
            Sequence(
                "PASSWORD",
                Ref("EqualsSegment", optional=True),
                Ref("QuotedLiteralSegment"),
            ),
            # ROW_FORMAT [=] {DEFAULT|DYNAMIC|FIXED|COMPRESSED|REDUNDANT|COMPACT|PAGE}
            Sequence(
                "ROW_FORMAT",
                Ref("EqualsSegment", optional=True),
                OneOf(
                    "DEFAULT",
                    "DYNAMIC",
                    "FIXED",
                    "COMPRESSED",
                    "REDUNDANT",
                    "COMPACT",
                    "PAGE",
                ),
            ),
            # SEQUENCE [=] {0|1}
            Sequence(
                "SEQUENCE",
                Ref("EqualsSegment", optional=True),
                Ref("NumericLiteralSegment"),
            ),
            # STATS_AUTO_RECALC [=] {DEFAULT|0|1}
            Sequence(
                "STATS_AUTO_RECALC",
                Ref("EqualsSegment", optional=True),
                OneOf(
                    "DEFAULT",
                    Ref("NumericLiteralSegment"),
                ),
            ),
            # STATS_PERSISTENT [=] {DEFAULT|0|1}
            Sequence(
                "STATS_PERSISTENT",
                Ref("EqualsSegment", optional=True),
                OneOf(
                    "DEFAULT",
                    Ref("NumericLiteralSegment"),
                ),
            ),
            # STATS_SAMPLE_PAGES [=] {DEFAULT|number}
            Sequence(
                "STATS_SAMPLE_PAGES",
                Ref("EqualsSegment", optional=True),
                OneOf(
                    "DEFAULT",
                    Ref("NumericLiteralSegment"),
                ),
            ),
            # TABLESPACE tablespace_name
            Sequence(
                "TABLESPACE",
                Ref("NakedIdentifierSegment"),
            ),
            # TRANSACTIONAL [=] {0 | 1}
            Sequence(
                "TRANSACTIONAL",
                Ref("EqualsSegment", optional=True),
                Ref("NumericLiteralSegment"),
            ),
            # UNION [=] (tbl_name[,tbl_name]...)
            Sequence(
                "UNION",
                Ref("EqualsSegment", optional=True),
                Bracketed(Delimited(Ref("TableReferenceSegment"))),
            ),
            # WITH SYSTEM VERSIONING
            Sequence(
                "WITH",
                "SYSTEM",
                "VERSIONING",
            ),
        ),
    )


class DropIndexStatementSegment(mysql.DropIndexStatementSegment):
    """A `DROP INDEX` statement.

    Adds MariaDB's ``IF EXISTS`` clause between ``INDEX`` and the index name.
    MySQL does not support it, so the change is confined to the MariaDB dialect.
    https://mariadb.com/kb/en/drop-index/
    """

    match_grammar = mysql.DropIndexStatementSegment.match_grammar.copy(
        insert=[Ref("IfExistsGrammar", optional=True)],
        before=Ref("IndexReferenceSegment"),
    )


class CreateViewStatementSegment(mysql.CreateViewStatementSegment):
    """A `CREATE VIEW` statement.

    Adds MariaDB's ``IF NOT EXISTS`` clause after the ``VIEW`` keyword. MySQL
    does not support it, so the change is confined to the MariaDB dialect.
    https://mariadb.com/kb/en/create-view/
    """

    match_grammar = mysql.CreateViewStatementSegment.match_grammar.copy(
        insert=[Ref("IfNotExistsGrammar", optional=True)],
        before=Ref("TableReferenceSegment"),
    )


class CreateSequenceStatementSegment(ansi.CreateSequenceStatementSegment):
    """A `CREATE SEQUENCE` statement.

    Adds MariaDB's ``IF NOT EXISTS`` clause. MySQL/ANSI do not support it, so
    the change is confined to the MariaDB dialect.
    https://mariadb.com/kb/en/create-sequence/
    """

    match_grammar = Sequence(
        "CREATE",
        "SEQUENCE",
        Ref("IfNotExistsGrammar", optional=True),
        Ref("SequenceReferenceSegment"),
        AnyNumberOf(Ref("CreateSequenceOptionsSegment"), optional=True),
    )


class AlterSequenceStatementSegment(ansi.AlterSequenceStatementSegment):
    """An `ALTER SEQUENCE` statement.

    Adds MariaDB's ``IF EXISTS`` clause. MariaDB only.
    https://mariadb.com/kb/en/alter-sequence/
    """

    match_grammar = Sequence(
        "ALTER",
        "SEQUENCE",
        Ref("IfExistsGrammar", optional=True),
        Ref("SequenceReferenceSegment"),
        AnyNumberOf(Ref("AlterSequenceOptionsSegment")),
    )


class DropSequenceStatementSegment(ansi.DropSequenceStatementSegment):
    """A `DROP SEQUENCE` statement.

    Adds MariaDB's ``IF EXISTS`` clause and comma-separated name list.
    MariaDB only.
    https://mariadb.com/kb/en/drop-sequence/
    """

    match_grammar = Sequence(
        "DROP",
        "SEQUENCE",
        Ref("IfExistsGrammar", optional=True),
        Delimited(Ref("SequenceReferenceSegment")),
    )


class FunctionSegment(mysql.FunctionSegment):
    """A scalar or aggregate function, with MariaDB's JSON_ARRAYAGG."""

    match_grammar = mysql.FunctionSegment.match_grammar.copy(
        insert=[
            Sequence(
                Ref("JsonArrayaggFunctionNameSegment"),
                Ref("JsonArrayaggFunctionContentsSegment"),
                # The parser accepts OVER here, although MariaDB cannot execute
                # JSON_ARRAYAGG as a window function yet.
                Ref("OverClauseSegment", optional=True),
            ),
        ],
        at=0,
    )


class AggregateLimitClauseSegment(BaseSegment):
    """The LIMIT clause of GROUP_CONCAT and JSON_ARRAYAGG.

    LIMIT {[offset,] row_count | row_count OFFSET offset}

    Narrower than a query's LIMIT: each value is a number, a `?` placeholder
    or a routine variable, never an expression or ALL.
    """

    type = "limit_clause"
    match_grammar: Matchable = Sequence(
        "LIMIT",
        Ref("AggregateLimitValueGrammar"),
        OneOf(
            Sequence(Ref("CommaSegment"), Ref("AggregateLimitValueGrammar")),
            Sequence("OFFSET", Ref("AggregateLimitValueGrammar")),
            optional=True,
        ),
    )


class JsonArrayaggFunctionNameSegment(BaseSegment):
    """JSON_ARRAYAGG function name segment.

    Need to specify as type function_name so that linting rules identify it properly.
    """

    type = "function_name"
    match_grammar: Matchable = StringParser(
        "JSON_ARRAYAGG", KeywordSegment, type="function_name_identifier"
    )


class JsonArrayaggFunctionContentsSegment(BaseSegment):
    """JSON_ARRAYAGG function contents.

    JSON_ARRAYAGG([DISTINCT] expr [ORDER BY ...] [LIMIT ...])

    https://mariadb.com/docs/server/reference/sql-functions/special-functions/json-functions/json_arrayagg
    """

    type = "function_contents"
    match_grammar: Matchable = Bracketed(
        Ref.keyword("DISTINCT", optional=True),
        Ref("ExpressionSegment"),
        Ref("AggregateOrderByClause", optional=True),
        Ref("AggregateLimitClauseGrammar", optional=True),
    )


class ShutdownStatementSegment(mysql.ShutdownStatementSegment):
    """A `SHUTDOWN` statement with MariaDB's optional replica wait clause.

    https://mariadb.com/docs/server/reference/sql-statements/administrative-sql-statements/shutdown
    """

    match_grammar: Matchable = Sequence(
        "SHUTDOWN",
        Sequence("WAIT", "FOR", "ALL", OneOf("REPLICAS", "SLAVES"), optional=True),
    )


class KillStatementSegment(mysql.KillStatementSegment):
    """A `KILL` statement, with MariaDB's additional forms.

    Adds ``HARD``/``SOFT``, ``QUERY ID`` and ``USER``. MariaDB only.
    ``CONNECTION`` or ``QUERY`` may also precede ``USER``: the server accepts
    ``KILL QUERY USER 'u'@'h'``, although the documented syntax omits it.
    https://mariadb.com/kb/en/kill/
    """

    match_grammar: Matchable = Sequence(
        "KILL",
        OneOf("HARD", "SOFT", optional=True),
        OneOf(
            Sequence("QUERY", "ID", Ref("ExpressionSegment")),
            Sequence(
                OneOf("CONNECTION", "QUERY", optional=True),
                OneOf(
                    Sequence("USER", Ref("RoleReferenceSegment")),
                    Ref("ExpressionSegment"),
                ),
            ),
        ),
    )
