"""Tests specific to the tsql dialect."""

import pytest

from sqlfluff.core import Linter
from sqlfluff.core.errors import SQLParseError
from sqlfluff.dialects.dialect_tsql import _optionally_quoted_name_in_set


def test_optionally_quoted_name_in_set_needs_a_name() -> None:
    """Test that an empty set of names is refused rather than matching nothing.

    An empty set, e.g. from a typo in a dialect.sets() label, would build
    parsers that silently match nothing.
    """
    with pytest.raises(ValueError, match="at least one name"):
        _optionally_quoted_name_in_set(bare_type="data_type_identifier")


def _parse_errors(sql: str) -> list[SQLParseError]:
    """Return parse errors from a T-SQL string."""
    parsed = Linter(dialect="tsql").parse_string(sql)
    return [v for v in parsed.violations if isinstance(v, SQLParseError)]


def test_tsql_recovers_after_unparsable_statement() -> None:
    """Later statements are still parsed after a T-SQL parse error.

    https://github.com/sqlfluff/sqlfluff/issues/4401
    """
    sql = "SELECT 1;\n!!!;\nSELECT 2;\n"
    parsed = Linter(dialect="tsql").parse_string(sql)
    errors = _parse_errors(sql)
    assert len(errors) == 1
    assert "!!!" in errors[0].desc()
    assert parsed.tree
    statements = list(parsed.tree.recursive_crawl("select_statement"))
    assert len(statements) == 2
    assert statements[1].raw.strip() == "SELECT 2"


def test_tsql_recovers_when_first_statement_is_unparsable() -> None:
    """A leading parse error should not hide the rest of the script."""
    sql = "SELECT FROM TABLE;\nSELECT 2;\n"
    parsed = Linter(dialect="tsql").parse_string(sql)
    errors = _parse_errors(sql)
    assert errors
    assert parsed.tree
    statements = list(parsed.tree.recursive_crawl("select_statement"))
    assert any(stmt.raw.strip() == "SELECT 2" for stmt in statements)


def test_tsql_noqa_on_parse_error_still_lints_later_statements() -> None:
    """`-- noqa: PRS` on one statement must not skip the rest of the file."""
    sql = (
        "CREATE ROLE SALES;\n"
        "SELECT COL1 FROM TABLE; -- noqa: PRS\n"
        'ALTER ROLE SALES ADD MEMBER "Barry";\n'
        "ALTER ROLE SALES DROP MEMBER 'Barry';\n"
        "SE:ECT COL2 FROM TABLE:\n"  # codespell:ignore ect
    )
    linted = Linter(dialect="tsql").lint_string(sql)
    parse_errors = [v for v in linted.violations if v.rule_code() == "PRS"]
    # The noqa covers the reserved-word FROM TABLE error. Later failures
    # should still be reported.
    assert parse_errors
    assert any(
        "DROP MEMBER" in v.desc() or "SE:ECT" in v.desc()  # codespell:ignore ect
        for v in parse_errors
    )


def test_tsql_optional_semicolons_still_parse() -> None:
    """Valid T-SQL without semicolons between statements still parses."""
    parsed = Linter(dialect="tsql").parse_string("SELECT 1\nSELECT 2\n")
    assert not parsed.violations
    statements = list(parsed.tree.recursive_crawl("select_statement"))
    assert len(statements) == 2


def test_tsql_recovers_before_go_batch_delimiter() -> None:
    """Recovery should stop at GO so the next batch is still parsed."""
    sql = "SELECT 1;\n!!!\nGO\nSELECT 2;\n"
    parsed = Linter(dialect="tsql").parse_string(sql)
    errors = _parse_errors(sql)
    assert errors
    statements = list(parsed.tree.recursive_crawl("select_statement"))
    assert any(stmt.raw.strip() == "SELECT 2" for stmt in statements)


def test_tsql_recovers_after_valid_begin_end_block() -> None:
    """A parse error after a complete BEGIN/END block should not hide later SQL."""
    sql = "BEGIN\nSELECT 1;\nEND;\n!!!;\nSELECT 3;\n"
    parsed = Linter(dialect="tsql").parse_string(sql)
    errors = _parse_errors(sql)
    assert errors
    statements = list(parsed.tree.recursive_crawl("select_statement"))
    raws = [stmt.raw.strip() for stmt in statements]
    assert "SELECT 1" in raws
    assert "SELECT 3" in raws
