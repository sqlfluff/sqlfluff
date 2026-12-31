"""CodSpeed benchmarks for the Rust-backed SQLFluff pipeline.

Mirrors ``sqlfluff_bench_test.py`` with ``sqlfluffrs`` (``PyRsLexer`` and
``RustParser`` / ``use_rust_parser=True``), covering both Python rules and
Rust-native rules (``use_rust_rules=True``) so Rust lexer, parser, linting,
and fixing performance are tracked alongside the pure-Python baseline.

Run them with::

    pytest benchmarks/sqlfluff_rust_bench_test.py --codspeed

Requires ``sqlfluffrs`` to be built and installed; skipped automatically if
``sqlfluffrs`` is not importable.
"""

import pickle
from pathlib import Path

import pytest

from sqlfluff.core import FluffConfig, Linter
from sqlfluff.core.linter.runner import ParallelRunner
from sqlfluff.core.parser.lexer import PyRsLexer
from sqlfluff.core.parser.rust_parser import RustParser

pytestmark = pytest.mark.usefixtures("require_rust")

FIXTURES = Path(__file__).parent / "fixtures"

# Fixture file and dialect for each parsing benchmark.
PARSE_CASES = {
    "ansi": "ansi_model.sql",
    "bigquery": "bigquery.sql",
    "postgres": "postgres.sql",
    "snowflake": "snowflake.sql",
    "tsql": "tsql.sql",
}


def _read(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def _config(dialect: str, *, use_rust_rules: bool = False) -> FluffConfig:
    return FluffConfig(
        overrides={
            "dialect": dialect,
            "use_rust_parser": True,
            "use_rust_rules": use_rust_rules,
        }
    )


def _lex(sql: str, config: FluffConfig):
    assert PyRsLexer is not None
    tokens, violations = PyRsLexer(config=config).lex(sql)
    assert not violations
    return tokens


@pytest.mark.parametrize("dialect", ["ansi", "tsql"])
def test_lex(benchmark, dialect):
    """Lex a raw SQL file into tokens with the Rust lexer."""
    sql = _read(PARSE_CASES[dialect])
    config = _config(dialect)
    tokens = benchmark(_lex, sql, config)
    assert len(tokens) > 100


@pytest.mark.parametrize("dialect", list(PARSE_CASES))
def test_parse(benchmark, dialect):
    """Parse lexed tokens into a segment tree with the Rust parser."""
    assert RustParser is not None
    config = _config(dialect)
    tokens = _lex(_read(PARSE_CASES[dialect]), config)
    parser = RustParser(config=config)
    tree = benchmark(parser.parse, tokens)
    assert tree is not None
    assert "unparsable" not in tree.descendant_type_set


@pytest.mark.parametrize(
    "use_rust_rules", [False, True], ids=["py_rules", "rust_rules"]
)
def test_lint_rules(benchmark, use_rust_rules):
    """Apply every default rule to a Rust-parsed tree."""
    config = _config("ansi", use_rust_rules=use_rust_rules)
    linter = Linter(config=config)
    sql = _read("ansi_model.sql")

    def setup():
        # Segments cache some derived data, so each round gets a new tree.
        parsed = linter.parse_string(sql)
        return (parsed.tree,), {}

    violations = benchmark.pedantic(linter.lint, setup=setup, rounds=1)
    assert violations


@pytest.mark.parametrize("name", ["ansi_model.sql", "jinja_model.sql"])
@pytest.mark.parametrize(
    "use_rust_rules", [False, True], ids=["py_rules", "rust_rules"]
)
def test_lint_string(benchmark, name, use_rust_rules):
    """Run the full lint pipeline (template, lex, parse, rules) with Rust."""
    sql = _read(name)
    linter = Linter(config=_config("ansi", use_rust_rules=use_rust_rules))
    linted = benchmark(linter.lint_string, sql)
    assert linted.violations


@pytest.mark.parametrize(
    "use_rust_rules", [False, True], ids=["py_rules", "rust_rules"]
)
def test_fix_string(benchmark, use_rust_rules):
    """Run the full fix pipeline with Rust and produce the fixed SQL."""
    sql = _read("ansi_model.sql")
    linter = Linter(config=_config("ansi", use_rust_rules=use_rust_rules))

    def fix():
        return linter.lint_string(sql, fix=True).fix_string()

    fixed_sql, success = benchmark(fix)
    assert success
    assert fixed_sql != sql


@pytest.mark.parametrize("fix", [False, True], ids=["lint", "fix"])
@pytest.mark.parametrize(
    "use_rust_rules", [False, True], ids=["py_rules", "rust_rules"]
)
def test_ipc_roundtrip_linted_file(benchmark, fix, use_rust_rules):
    """Strip, pickle, and unpickle a Rust-linted LintedFile across worker IPC."""
    sql = _read("ansi_model.sql")
    linter = Linter(config=_config("ansi", use_rust_rules=use_rust_rules))
    linted = linter.lint_string(sql, fix=fix)
    assert linted.violations

    def roundtrip():
        stripped = ParallelRunner._without_unused_tree(linted, fix=fix)
        return pickle.loads(pickle.dumps(stripped))

    result = benchmark(roundtrip)
    assert result.violations
    if fix:
        fixed_sql, success = result.fix_string()
        assert success
        assert fixed_sql != sql
