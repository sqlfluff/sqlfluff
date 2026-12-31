"""CodSpeed benchmarks for the main SQLFluff pipeline.

Each benchmark measures one stage that runs for every file a user lints or
fixes: templating, lexing, parsing, applying the rules, and the full
``lint``/``fix`` round trip.

Run them with::

    pytest benchmarks --codspeed

The inputs live in ``benchmarks/fixtures`` rather than ``test/fixtures`` so
that editing a test case never changes what a benchmark measures.
"""

import pickle
from pathlib import Path

import pytest

from sqlfluff.core import FluffConfig, Lexer, Linter, Parser
from sqlfluff.core.linter.runner import MultiProcessRunner, ParallelRunner
from sqlfluff.core.templaters import JinjaTemplater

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


def _config(dialect: str) -> FluffConfig:
    # The Rust parser is optional and experimental: pin the Python parser so
    # results do not depend on whether `sqlfluffrs` is installed.
    return FluffConfig(overrides={"dialect": dialect, "use_rust_parser": False})


def _lex(sql: str, config: FluffConfig):
    tokens, violations = Lexer(config=config).lex(sql)
    assert not violations
    return tokens


def test_template_jinja(benchmark):
    """Render a dbt-style Jinja model with loops and builtin macros."""
    sql = _read("jinja_model.sql")
    config = _config("ansi")
    templater = JinjaTemplater()

    def render():
        return templater.process(in_str=sql, fname="jinja_model.sql", config=config)

    templated_file, violations = benchmark(render)
    assert not violations
    assert "credit_card_amount" in templated_file.templated_str


@pytest.mark.parametrize("dialect", ["ansi", "tsql"])
def test_lex(benchmark, dialect):
    """Lex a raw SQL file into tokens."""
    sql = _read(PARSE_CASES[dialect])
    config = _config(dialect)
    tokens = benchmark(_lex, sql, config)
    assert len(tokens) > 100


@pytest.mark.parametrize("dialect", list(PARSE_CASES))
def test_parse(benchmark, dialect):
    """Parse lexed tokens into a segment tree."""
    config = _config(dialect)
    tokens = _lex(_read(PARSE_CASES[dialect]), config)
    parser = Parser(config=config)
    tree = benchmark(parser.parse, tokens)
    assert tree is not None
    assert "unparsable" not in tree.descendant_type_set


def test_lint_rules(benchmark):
    """Apply every default rule to an already parsed tree."""
    config = _config("ansi")
    linter = Linter(config=config)
    sql = _read("ansi_model.sql")

    def setup():
        # Segments cache some derived data, so each round gets a new tree.
        parsed = linter.parse_string(sql)
        return (parsed.tree,), {}

    violations = benchmark.pedantic(linter.lint, setup=setup, rounds=1)
    assert violations


@pytest.mark.parametrize("name", ["ansi_model.sql", "jinja_model.sql"])
def test_lint_string(benchmark, name):
    """Run the full lint pipeline (template, lex, parse, rules) on a file."""
    sql = _read(name)
    linter = Linter(config=_config("ansi"))
    linted = benchmark(linter.lint_string, sql)
    assert linted.violations


def test_fix_string(benchmark):
    """Run the full fix pipeline on a file and produce the fixed SQL."""
    sql = _read("ansi_model.sql")
    linter = Linter(config=_config("ansi"))

    def fix():
        return linter.lint_string(sql, fix=True).fix_string()

    fixed_sql, success = benchmark(fix)
    assert success
    assert fixed_sql != sql


@pytest.mark.parametrize("fix", [False, True], ids=["lint", "fix"])
def test_ipc_roundtrip_linted_file(benchmark, fix):
    """Strip, pickle, and unpickle a LintedFile across the worker IPC boundary."""
    sql = _read("ansi_model.sql")
    linter = Linter(config=_config("ansi"))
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


def test_ipc_roundtrip_worker_config(benchmark):
    """Pickle and unpickle the root FluffConfig sent once to each worker."""
    config = _config("ansi")
    runner = MultiProcessRunner(
        Linter(config=config), config, processes=2, retain_files=False
    )

    def roundtrip():
        payload = runner._root_config_for_workers()
        assert payload is not None
        return pickle.loads(payload)

    restored = benchmark(roundtrip)
    assert restored.get("dialect") == "ansi"
