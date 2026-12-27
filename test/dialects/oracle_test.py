"""Oracle dialect specific parser rejection tests.

Verifies that duplicate attributes and mutually-exclusive pairs in Oracle
physical-attribute segments are rejected at parse time (AnySetOf semantics).

Positive/valid-SQL cases belong in the SQL/YAML parse fixtures under
test/fixtures/dialects/oracle/ per project convention.
"""

import pytest

from sqlfluff.core import Linter


def _violations(sql: str) -> list:
    """Return all parse errors, including unparsable nodes anywhere in the tree.

    Top-level parse failures surface in parsed.violations, but content that
    cannot be matched inside a Bracketed clause is silently wrapped in an
    unparsable tree node without raising a SQLParseError. We collect both so
    that rejection tests for STORAGE(...) sub-parameters work correctly.
    """
    parsed = Linter(dialect="oracle").parse_string(sql)
    violations: list = list(parsed.violations)
    if parsed.tree:
        violations += list(parsed.tree.recursive_crawl("unparsable"))
    return violations


def test_merge_insert_requires_values_clause() -> None:
    """Oracle MERGE insert clauses cannot omit VALUES before WHERE."""
    assert _violations(
        "MERGE INTO target t USING source s ON (t.id = s.id) "
        "WHEN NOT MATCHED THEN INSERT (id) WHERE s.id > 0;"
    )


def test_merge_delete_requires_where_clause() -> None:
    """Oracle MERGE delete clauses cannot omit WHERE."""
    assert _violations(
        "MERGE INTO target t USING source s ON (t.id = s.id) "
        "WHEN MATCHED THEN UPDATE SET t.value = s.value DELETE;"
    )


# OraclePhysicalAttributesSegment - table-level attributes
@pytest.mark.parametrize(
    "sql",
    [
        # Duplicate scalar attributes
        pytest.param(
            "CREATE TABLE t (c NUMBER) PCTFREE 10 PCTFREE 20;",
            id="dup_pctfree",
        ),
        pytest.param(
            "CREATE TABLE t (c NUMBER) PCTUSED 40 PCTUSED 60;",
            id="dup_pctused",
        ),
        pytest.param(
            "CREATE TABLE t (c NUMBER) INITRANS 2 INITRANS 4;",
            id="dup_initrans",
        ),
        pytest.param(
            "CREATE TABLE t (c NUMBER) MAXTRANS 255 MAXTRANS 100;",
            id="dup_maxtrans",
        ),
        # Mutually exclusive pairs
        pytest.param(
            "CREATE TABLE t (c NUMBER) LOGGING NOLOGGING;",
            id="logging_nologging",
        ),
        pytest.param(
            "CREATE TABLE t (c NUMBER) MONITORING NOMONITORING;",
            id="monitoring_nomonitoring",
        ),
        pytest.param(
            "CREATE TABLE t (c NUMBER) ROWDEPENDENCIES NOROWDEPENDENCIES;",
            id="rowdep_norowdep",
        ),
        pytest.param(
            "CREATE TABLE t (c NUMBER) CACHE NOCACHE;",
            id="cache_nocache",
        ),
    ],
)
def test_table_physical_attrs_rejected(sql: str) -> None:
    """Duplicate or mutually-exclusive table physical attributes must produce a parse violation."""
    assert _violations(sql) != [], f"Expected violations but got none for:\n{sql}"


# StorageClauseSegment - STORAGE(...) sub-parameters
@pytest.mark.parametrize(
    "sql",
    [
        pytest.param(
            "CREATE TABLE t (c NUMBER) STORAGE (INITIAL 256K INITIAL 512K);",
            id="storage_dup_initial",
        ),
        pytest.param(
            "CREATE TABLE t (c NUMBER) STORAGE (NEXT 64K NEXT 128K);",
            id="storage_dup_next",
        ),
        pytest.param(
            "CREATE TABLE t (c NUMBER) STORAGE (MAXEXTENTS 100 MAXEXTENTS 200);",
            id="storage_dup_maxextents",
        ),
        pytest.param(
            "CREATE TABLE t (c NUMBER) STORAGE (PCTINCREASE 0 PCTINCREASE 10);",
            id="storage_dup_pctincrease",
        ),
        pytest.param(
            "CREATE TABLE t (c NUMBER) STORAGE (BUFFER_POOL DEFAULT BUFFER_POOL KEEP);",
            id="storage_dup_buffer_pool",
        ),
    ],
)
def test_storage_clause_rejected(sql: str) -> None:
    """Duplicate STORAGE sub-parameters must produce a parse violation."""
    assert _violations(sql) != [], f"Expected violations but got none for:\n{sql}"


# INMEMORY subclause AnySetOf enforcement
@pytest.mark.parametrize(
    "sql",
    [
        pytest.param(
            "CREATE TABLE t (c NUMBER) INMEMORY PRIORITY LOW PRIORITY HIGH;",
            id="inmemory_dup_priority",
        ),
    ],
)
def test_inmemory_subclauses_rejected(sql: str) -> None:
    """Duplicate INMEMORY subclauses must produce a parse violation."""
    assert _violations(sql) != [], f"Expected violations but got none for:\n{sql}"


# OracleIndexPhysicalAttributesSegment - index-level attributes
@pytest.mark.parametrize(
    "sql",
    [
        # Duplicate scalar attributes
        pytest.param(
            "CREATE INDEX i ON t (c) PCTFREE 10 PCTFREE 20;",
            id="index_dup_pctfree",
        ),
        # Mutually exclusive pairs
        pytest.param(
            "CREATE INDEX i ON t (c) LOGGING NOLOGGING;",
            id="index_logging_nologging",
        ),
        pytest.param(
            "CREATE INDEX i ON t (c) NOSORT REVERSE;",
            id="index_nosort_reverse",
        ),
        pytest.param(
            "CREATE INDEX i ON t (c) VISIBLE INVISIBLE;",
            id="index_visible_invisible",
        ),
    ],
)
def test_index_physical_attrs_rejected(sql: str) -> None:
    """Duplicate or mutually-exclusive index physical attributes must produce a parse violation."""
    assert _violations(sql) != [], f"Expected violations but got none for:\n{sql}"


# SQL*Plus PROMPT, ACCEPT and REMARK lexer anchoring (#9424).
@pytest.mark.parametrize(
    "sql, forbidden_type",
    [
        # Word boundary: PROMPT with any word char after it is an identifier,
        # not a prompt command.
        pytest.param(
            "SELECT x FROM PROMPT_LOG;",
            "prompt_command",
            id="prompt_log_identifier",
        ),
        pytest.param(
            "SELECT PROMPTED FROM t;",
            "prompt_command",
            id="prompted_identifier",
        ),
        # Start of line: ACC and REM in the middle of a statement are ordinary
        # words, even when followed by whitespace. Cross a newline so the old
        # greedy match would have consumed through it as a client command.
        pytest.param(
            "SELECT acc FROM t\nWHERE x = 1;",
            "accept_command",
            id="acc_identifier_crossing_newline",
        ),
        pytest.param(
            "SELECT a, rem FROM t\nWHERE x = 1;",
            "remark_command",
            id="rem_identifier_crossing_newline",
        ),
        # A qualified column or alias whose prefix abbreviates a SQL*Plus
        # command (``PRO``, ``PROM``, ``PROMP``, ``ACC``, ``REM``) at the start
        # of a line. ``\b`` matches between a letter and ``.``, so the old
        # pattern wrapped the whole line as a comment and the outer SELECT
        # fell apart. Verify the fix for every valid command prefix.
        pytest.param(
            "SELECT\n    pro.name\nFROM mytable pro;",
            "prompt_command",
            id="pro_qualified_column_indented",
        ),
        pytest.param(
            "SELECT\npro.name\nFROM mytable pro;",
            "prompt_command",
            id="pro_qualified_column_unindented",
        ),
        pytest.param(
            "SELECT\n\tpro.name\nFROM mytable pro;",
            "prompt_command",
            id="pro_qualified_column_tab_indented",
        ),
        pytest.param(
            "SELECT\n    acc.id\nFROM mytable acc;",
            "accept_command",
            id="acc_qualified_column_indented",
        ),
        pytest.param(
            "SELECT\n    rem.id\nFROM mytable rem;",
            "remark_command",
            id="rem_qualified_column_indented",
        ),
    ],
)
def test_sqlplus_command_not_matched_mid_line(sql: str, forbidden_type: str) -> None:
    """PROMPT/ACC/REM must not be lexed as client commands in the middle of a line."""
    parsed = Linter(dialect="oracle").parse_string(sql)
    assert parsed.tree is not None
    # A top-level parse failure (e.g. the first word of ``SELECT`` becoming an
    # unparsable section) surfaces in ``parsed.violations`` rather than as a
    # recursive ``unparsable`` child, so check both.
    assert not list(parsed.violations), (
        f"Unexpected parse violations in:\n{sql}\n"
        f"→ {[str(v) for v in parsed.violations]}"
    )
    found = list(parsed.tree.recursive_crawl(forbidden_type))
    assert not found, (
        f"Unexpected {forbidden_type} in:\n{sql}\n→ {[s.raw for s in found]}"
    )
    unparsable = list(parsed.tree.recursive_crawl("unparsable"))
    assert not unparsable, (
        f"Unexpected unparsable in:\n{sql}\n→ {[s.raw for s in unparsable]}"
    )


def test_sqlplus_command_survives_midline_unlexable() -> None:
    r"""A mid-line unlexable character must not re-enable the PROMPT matcher.

    ``\`` is not a valid Oracle token, so the lexer falls back to its
    last-resort matcher and wraps the character as ``unlexable``. The
    line-start state must survive that fallback: ``PROMPT`` later on the same
    line is an ordinary identifier, not a client command.
    """
    sql = "SELECT \\ PROMPT not a command FROM t;\n"
    parsed = Linter(dialect="oracle").parse_string(sql)
    assert parsed.tree is not None
    prompt_tokens = list(parsed.tree.recursive_crawl("prompt_command"))
    assert not prompt_tokens, (
        f"PROMPT after a mid-line unlexable must not become a command: "
        f"{[s.raw for s in prompt_tokens]}"
    )
    # The unlexable backslash itself remains on the line as expected.
    unlexable_raws = [s.raw for s in parsed.tree.recursive_crawl("unlexable")]
    assert "\\" in unlexable_raws


@pytest.mark.parametrize(
    "sql, expected_type, expected_raw",
    [
        # Control: PROMPT at start of line still works, in any case, with or
        # without an argument.
        pytest.param(
            "PROMPT hello",
            "prompt_command",
            "PROMPT hello",
            id="prompt_uppercase_at_start",
        ),
        pytest.param(
            "prompt hello there\n",
            "prompt_command",
            "prompt hello there",
            id="prompt_lowercase_at_start",
        ),
        pytest.param(
            "PRO hello",
            "prompt_command",
            "PRO hello",
            id="prompt_abbreviation",
        ),
        # Control: PROMPT on its own line after a SQL statement.
        pytest.param(
            "SELECT 1 FROM t;\nPROMPT hello",
            "prompt_command",
            "PROMPT hello",
            id="prompt_after_newline",
        ),
        # Control: ACCEPT / REMARK at start of line still work.
        pytest.param(
            "ACCEPT myvar",
            "accept_command",
            "ACCEPT myvar",
            id="accept_at_start",
        ),
        pytest.param(
            "REMARK a note here",
            "remark_command",
            "REMARK a note here",
            id="remark_at_start",
        ),
        # Control: indented PROMPT (leading inline whitespace) still works.
        # The whitespace lexer takes the indent as its own token, so the
        # client-command raw is just the command itself.
        pytest.param(
            "SELECT 1 FROM t;\n    PROMPT hello",
            "prompt_command",
            "PROMPT hello",
            id="prompt_indented_after_newline",
        ),
    ],
)
def test_sqlplus_command_matched_at_line_start(
    sql: str, expected_type: str, expected_raw: str
) -> None:
    """PROMPT/ACC/REM are still client commands when they start a line."""
    parsed = Linter(dialect="oracle").parse_string(sql)
    assert parsed.tree is not None
    found = [s for s in parsed.tree.recursive_crawl(expected_type)]
    assert found, f"Expected {expected_type} in:\n{sql}"
    assert found[0].raw == expected_raw, (
        f"{expected_type} raw mismatch:\n{sql}\n→ {found[0].raw!r} != {expected_raw!r}"
    )
