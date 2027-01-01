"""Tests for max_parse_depth limit (DoS mitigation)."""

import pytest

from sqlfluff.core import FluffConfig
from sqlfluff.core.errors import SQLParseError
from sqlfluff.core.linter.linter import Linter

# Limit low enough that very deep nesting triggers it, but above normal parse depth.
# Normal "SELECT 1" uses many grammar levels; we use 100 so simple SQL still parses.
MAX_DEPTH_LIMIT = 100
# Deep nesting to exceed the limit (each bracket adds depth).
NESTING_OVER_LIMIT = 120

MESSAGE_PREFIX = "Maximum parse depth exceeded"


def _linter_with_depth_limit(limit: int):
    """Linter with max_parse_depth set."""
    return Linter(
        config=FluffConfig(overrides={"dialect": "ansi", "max_parse_depth": limit})
    )


def test_max_parse_depth_exceeded_nested_brackets():
    """Deeply nested brackets exceed limit and raise SQLParseError."""
    linter = _linter_with_depth_limit(MAX_DEPTH_LIMIT)
    sql = "SELECT " + "(" * NESTING_OVER_LIMIT + "1" + ")" * NESTING_OVER_LIMIT
    parsed = linter.parse_string(sql)
    assert len(parsed.violations) >= 1
    err = parsed.violations[0]
    assert isinstance(err, SQLParseError)
    assert MESSAGE_PREFIX in err.desc()
    assert str(MAX_DEPTH_LIMIT) in err.desc()
    assert err.segment is not None
    assert err.line_no > 0
    assert err.line_pos > 0


def test_max_parse_depth_simple_sql_parses():
    """Simple SQL parses with default limit."""
    linter = Linter(config=FluffConfig(overrides={"dialect": "ansi"}))
    parsed = linter.parse_string("SELECT 1")
    assert not parsed.violations


def test_max_parse_depth_default_allows_nested_function_calls():
    """Modestly nested function calls parse under the default limit (issue #7805).

    Uses the shipped default, since dialect fixtures parse at a depth of 1024 and
    wouldn't catch the default being too low.
    """
    sql = """CREATE FUNCTION [dbo].[fn_StringWithoutSpace]
(
    @string NVARCHAR(MAX)
)
RETURNS NVARCHAR(MAX)
WITH INLINE = OFF
AS
BEGIN
    RETURN (
        SELECT LTRIM(RTRIM(REPLACE(REPLACE(REPLACE(REPLACE(
            @string,
            CHAR(160), CHAR(32)),
            CHAR(32),  '()'),
            ')(',      ''),
            '()',      CHAR(32))))
    )
END
"""
    linter = Linter(config=FluffConfig(overrides={"dialect": "tsql"}))
    parsed = linter.parse_string(sql)
    assert not any(
        isinstance(v, SQLParseError) and MESSAGE_PREFIX in v.desc()
        for v in parsed.violations
    )


def test_max_parse_depth_default_allows_simple_sql():
    """With default limit (600), simple SQL parses."""
    linter = Linter(config=FluffConfig(overrides={"dialect": "ansi"}))
    parsed = linter.parse_string("SELECT 1 FROM t")
    assert not parsed.violations


def test_default_max_parse_depth_matches_config_default():
    """FluffConfig exposes the shipped default config value."""
    config = FluffConfig(overrides={"dialect": "ansi"})
    assert config.get("max_parse_depth") == 600


def test_max_parse_depth_rust_parser_exceeds_limit():
    """Rust parser respects max_parse_depth and raises same error (when available)."""
    try:
        from sqlfluff.core.parser.rust_parser import _HAS_RUST_PARSER, RustParser
    except ImportError:
        _HAS_RUST_PARSER = False

    if not _HAS_RUST_PARSER:
        pytest.skip("Rust parser not available")

    from sqlfluff.core.parser import Lexer

    config = FluffConfig(
        overrides={"dialect": "ansi", "max_parse_depth": MAX_DEPTH_LIMIT}
    )
    parser = RustParser(config=config)
    lexer = Lexer(config=config)
    sql = "SELECT " + "(" * NESTING_OVER_LIMIT + "1" + ")" * NESTING_OVER_LIMIT
    segments, _ = lexer.lex(sql)

    with pytest.raises(SQLParseError) as exc_info:
        parser.parse(segments, fname="test.sql")
    assert MESSAGE_PREFIX in exc_info.value.desc()
    assert str(MAX_DEPTH_LIMIT) in exc_info.value.desc()
    assert exc_info.value.segment is not None
    assert exc_info.value.line_no > 0
    assert exc_info.value.line_pos > 0


def test_max_parse_depth_rust_parser_eof_position():
    """An error at EOF (pos == len(segments)) becomes a SQLParseError (#9747)."""
    try:
        from sqlfluff.core.parser.rust_parser import _HAS_RUST_PARSER, RustParser
    except ImportError:
        _HAS_RUST_PARSER = False

    if not _HAS_RUST_PARSER:
        pytest.skip("Rust parser not available")

    from sqlfluff.core.parser import Lexer

    config = FluffConfig(overrides={"dialect": "ansi", "max_parse_depth": 16})
    parser = RustParser(config=config)
    segments, _ = Lexer(config=config).lex("SELECT")

    with pytest.raises(SQLParseError) as exc_info:
        parser.parse(segments, fname="test.sql")
    assert MESSAGE_PREFIX in exc_info.value.desc()
    assert exc_info.value.segment is not None
    assert exc_info.value.segment.raw == "SELECT"

    parsed = _linter_with_depth_limit(16).parse_string("SELECT")
    assert len(parsed.violations) == 1
    violation = parsed.violations[0]
    assert isinstance(violation, SQLParseError)
    assert MESSAGE_PREFIX in violation.desc()
    assert violation.segment is not None


def test_parse_context_max_parse_depth_zero_disables_limit():
    """ParseContext.from_config with max_parse_depth=0 disables the depth limit.

    A value of 0 is treated as "no limit",
    so from_config should set max_parse_depth to 0 on the context.
    """
    from sqlfluff.core.parser.context import ParseContext

    config = FluffConfig(overrides={"dialect": "ansi", "max_parse_depth": 0})
    ctx = ParseContext.from_config(config)
    assert ctx.max_parse_depth == 0


def _accepts_at_depth(sql: str, use_rust: bool, limit: int) -> bool:
    """Return True if the parser accepts ``sql`` without hitting max_parse_depth."""
    config = FluffConfig(
        overrides={
            "dialect": "ansi",
            "use_rust_parser": use_rust,
            "max_parse_nodes": 0,
            "max_parse_depth": limit,
        }
    )
    return not any(
        v.rule_code() == "PRS" and MESSAGE_PREFIX in v.desc()
        for v in Linter(config=config).parse_string(sql).violations
    )


def _min_accepted_depth(sql: str, use_rust: bool, upper: int = 1000) -> int:
    """Binary-search the smallest max_parse_depth accepted by an engine."""
    lo, hi = 1, upper
    while lo < hi:
        mid = (lo + hi) // 2
        if _accepts_at_depth(sql, use_rust, mid):
            hi = mid
        else:
            lo = mid + 1
    return lo


def _nested_subqueries(depth: int) -> str:
    sql = "1"
    for _ in range(depth):
        sql = f"(SELECT {sql})"
    return f"SELECT {sql}"


@pytest.mark.parametrize(
    ("name", "sql"),
    [
        ("simple", "SELECT 1"),
        ("select_eof", "SELECT"),
        ("flat_plus_pair", "SELECT 1 + 1"),
        ("nested_brackets", "SELECT " + "(" * 10 + "1" + ")" * 10),
        ("nested_brackets_deep", "SELECT " + "(" * 25 + "1" + ")" * 25),
        ("nested_functions", "SELECT " + "f(" * 10 + "1" + ")" * 10),
        ("nested_subqueries", _nested_subqueries(5)),
        ("bracketed_arithmetic", "SELECT " + "(1 + " * 10 + "1" + ")" * 10),
        ("delimited_in_list", "SELECT a, b, c, d FROM t WHERE x IN (1, 2, 3)"),
        (
            "cte_join_with_exclude_and_term",
            "WITH a AS (SELECT 1 AS x), b AS (SELECT 2 AS x) "
            "SELECT a.x FROM a JOIN b ON a.x = b.x",
        ),
        (
            "window_function",
            "SELECT ROW_NUMBER() OVER (PARTITION BY a, b ORDER BY c DESC) FROM t",
        ),
    ],
)
def test_max_parse_depth_boundary_matches_between_python_and_rust(name: str, sql: str):
    """Python and Rust parsers enforce max_parse_depth at the exact same boundary."""
    try:
        from sqlfluff.core.parser.rust_parser import _HAS_RUST_PARSER
    except ImportError:  # pragma: no cover
        _HAS_RUST_PARSER = False

    if not _HAS_RUST_PARSER:  # pragma: no cover
        pytest.skip("Rust parser not available")

    py_threshold = _min_accepted_depth(sql, use_rust=False)
    rs_threshold = _min_accepted_depth(sql, use_rust=True)
    assert rs_threshold == py_threshold, (
        f"{name}: Rust threshold ({rs_threshold}) != Python threshold ({py_threshold})"
    )


@pytest.mark.parametrize(
    ("name", "sql"),
    [
        ("flat_plus_chain", "SELECT " + " + ".join(["1"] * 10)),
        (
            "nested_case",
            "SELECT CASE WHEN a = 1 THEN CASE WHEN b = 2 THEN 1 ELSE 0 END END",
        ),
        (
            "group_having",
            "SELECT a, COUNT(*) FROM t GROUP BY a HAVING COUNT(*) > 1 ORDER BY a",
        ),
    ],
)
def test_max_parse_depth_boundary_within_cache_tolerance(name: str, sql: str):
    """Queries with cache-hit differences stay within a small constant bound.

    Python's element-level ``longest_match`` cache memoizes empty results even
    under non-empty terminators (and for terminal ``Ref``s), whereas Rust's
    frame-level ``TableParseCache`` intentionally skips caching empty frames
    with active terminators and inline terminal ``Ref``s. That can leave a
    small constant offset (at most 3) that does not grow with nesting depth.
    """
    try:
        from sqlfluff.core.parser.rust_parser import _HAS_RUST_PARSER
    except ImportError:  # pragma: no cover
        _HAS_RUST_PARSER = False

    if not _HAS_RUST_PARSER:  # pragma: no cover
        pytest.skip("Rust parser not available")

    py_threshold = _min_accepted_depth(sql, use_rust=False)
    rs_threshold = _min_accepted_depth(sql, use_rust=True)
    assert abs(rs_threshold - py_threshold) <= 3, (
        f"{name}: Rust threshold ({rs_threshold}) diverged from "
        f"Python threshold ({py_threshold})"
    )
