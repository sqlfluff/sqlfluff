"""Dispatch tests for Rust-native CP05 via `core.use_rust_rules`.

These exercise the real linter path: with `use_rust_rules=True`, CP05's
`_eval_rust` runs the detection in Rust over the arena and the linter applies
the resulting fixes. The tests assert (a) the fixed SQL is identical to the
stock Python path, and (b) the Rust path is actually engaged when enabled (and
not when disabled).
"""

from unittest import mock

import pytest

from sqlfluff.core import FluffConfig, Linter

try:
    import sqlfluffrs
    from sqlfluff.core.parser.rust_parser import _HAS_RUST_PARSER
except ImportError:  # pragma: no cover
    _HAS_RUST_PARSER = False


def _linter(policy, use_rust_rules, ignore_words=None, dialect="ansi"):
    lines = [
        "[sqlfluff]",
        f"dialect={dialect}",
        "rules=CP05",
        "use_rust_parser=True",
        f"use_rust_rules={use_rust_rules}",
        "[sqlfluff:rules:capitalisation.types]",
        f"extended_capitalisation_policy={policy}",
    ]
    if ignore_words:
        lines.append(f"ignore_words={ignore_words}")
    return Linter(config=FluffConfig.from_string("\n".join(lines) + "\n"))


def _fixed(policy, use_rust_rules, sql, ignore_words=None, dialect="ansi"):
    res = _linter(policy, use_rust_rules, ignore_words, dialect=dialect).lint_string(
        sql, fix=True
    )
    return res.fix_string()[0]


_SAMPLES = [
    "CREATE TABLE t (a int unsigned, b VARCHAR(15));",
    "CREATE TABLE t (did Integer, name VarChar(40), ts Time With Time Zone);",
    "CREATE TABLE t (account_id BiGinT, col2 timestamp with time zone);",
    "CREATE TABLE t (a INTEGER, b VARCHAR(40));",
    "CREATE TABLE t (a integer, b varchar(40));",
]


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
@pytest.mark.parametrize(
    "policy", ["consistent", "upper", "lower", "capitalise", "pascal", "camel", "snake"]
)
@pytest.mark.parametrize("sql", _SAMPLES)
def test__cp05_dispatch__fix_parity(policy, sql):
    """Fixing through the linter is identical with use_rust_rules on vs off."""
    assert _fixed(policy, "True", sql) == _fixed(policy, "False", sql)


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
@pytest.mark.parametrize(
    "dialect,sql",
    [
        (
            "bigquery",
            "select array<struct<first_name STRING, last_name STRING>>"
            "[struct('John' as first_name, 'Doe' as last_name)] as people from dual",
        ),
        (
            "postgres",
            "CREATE TYPE mood AS ENUM ('sad', 'ok', 'happy');\n"
            "CREATE TABLE t (name MOOD);\n",
        ),
    ],
)
@pytest.mark.parametrize("policy", ["consistent", "upper", "lower"])
def test__cp05_dispatch__nested_and_dialect_parity(dialect, sql, policy):
    """Nested container types and standalone type identifiers match Python."""

    def run(use_rust_rules):
        res = _linter(policy, use_rust_rules, dialect=dialect).lint_string(
            sql, fix=True
        )
        return [v.to_dict() for v in res.get_violations()], res.fix_string()[0]

    assert run("True") == run("False")


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
@pytest.mark.parametrize(
    "policy", ["consistent", "upper", "lower", "capitalise", "pascal", "camel", "snake"]
)
def test__cp05_dispatch__violation_parity(policy):
    """Violations, descriptions included, match with use_rust_rules on vs off."""

    def violations(use_rust_rules):
        res = _linter(policy, use_rust_rules).lint_string(
            "CREATE TABLE t (a BiGinT, b varchar(10));"
        )
        return [v.to_dict() for v in res.get_violations()]

    assert violations("True") == violations("False")


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
def test__cp05_dispatch__ignore_words_parity():
    """ignore_words is honoured identically on the Rust path."""
    sql = "CREATE TABLE t (a bigint, b varchar(10));"
    assert _fixed("upper", "True", sql, ignore_words="bigint") == _fixed(
        "upper", "False", sql, ignore_words="bigint"
    )


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
def test__cp05_dispatch__engages_rust_only_when_enabled():
    """The Rust detection is called when enabled, and not when disabled."""
    sql = "CREATE TABLE t (a int, b VARCHAR(10));"

    with mock.patch(
        "sqlfluffrs.cp05_violations", wraps=sqlfluffrs.cp05_violations
    ) as spy:
        _linter("consistent", "True").lint_string(sql, fix=True)
    assert spy.called, "expected the Rust detection to run when use_rust_rules=True"

    with mock.patch(
        "sqlfluffrs.cp05_violations", wraps=sqlfluffrs.cp05_violations
    ) as spy:
        _linter("consistent", "False").lint_string(sql, fix=True)
    assert not spy.called, "Rust detection must not run when use_rust_rules=False"


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
def test__cp05_dispatch__regex_ignore_falls_back_to_python():
    """ignore_words_regex isn't implemented natively -> Python fallback, no call."""
    cfg = FluffConfig.from_string(
        "[sqlfluff]\ndialect=ansi\nrules=CP05\nuse_rust_parser=True\n"
        "use_rust_rules=True\n"
        "[sqlfluff:rules:capitalisation.types]\n"
        "extended_capitalisation_policy=upper\nignore_words_regex=^x\n"
    )
    with mock.patch(
        "sqlfluffrs.cp05_violations", wraps=sqlfluffrs.cp05_violations
    ) as spy:
        Linter(config=cfg).lint_string("CREATE TABLE t (a bigint);", fix=True)
    assert not spy.called, "regex word-ignore should fall back to the Python rule"


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
def test__cp05_dispatch__not_hijacked_by_cp01_rust_path():
    """CP05's own _eval_rust must engage, not CP01's inherited one."""
    with (
        mock.patch(
            "sqlfluffrs.cp01_violations", wraps=sqlfluffrs.cp01_violations
        ) as cp01_spy,
        mock.patch(
            "sqlfluffrs.cp05_violations", wraps=sqlfluffrs.cp05_violations
        ) as cp05_spy,
    ):
        _linter("consistent", "True").lint_string(
            "CREATE TABLE t (a int, b VARCHAR(10));", fix=True
        )
    assert cp05_spy.called
    assert not cp01_spy.called


@pytest.mark.parametrize("policy", ["consistent", "upper", "lower"])
@pytest.mark.parametrize(
    "use_rust_parser,use_rust_rules",
    [
        (False, False),
        pytest.param(
            True,
            False,
            marks=pytest.mark.skipif(
                not _HAS_RUST_PARSER, reason="Rust parser not available"
            ),
        ),
        pytest.param(
            True,
            True,
            marks=pytest.mark.skipif(
                not _HAS_RUST_PARSER, reason="Rust parser not available"
            ),
        ),
    ],
)
def test__cp05_dispatch__clickhouse_datatypes_preserved(
    policy, use_rust_rules, use_rust_parser
):
    """Case-sensitive ClickHouse datatypes survive linting and repeated autofixes."""
    config = FluffConfig.from_string(
        "[sqlfluff]\ndialect=clickhouse\nrules=CP05\n"
        f"use_rust_parser={use_rust_parser}\nuse_rust_rules={use_rust_rules}\n"
        "[sqlfluff:rules:capitalisation.types]\n"
        f"extended_capitalisation_policy={policy}\n"
    )
    linter = Linter(config=config)
    sql = "CREATE TABLE t (a String, b UInt8, c LowCardinality(String)) ENGINE = MergeTree ORDER BY a;\n"
    result = linter.lint_string(sql, fix=True)
    assert not result.violations
    fixed = result.fix_string()[0]
    assert fixed == sql
    relinted = linter.lint_string(fixed, fix=True)
    assert not relinted.violations
    assert relinted.fix_string()[0] == fixed
