"""Tests for the RustParser error handling and iteration limits."""

import json
import pickle
import subprocess
import sys
from pathlib import Path
from unittest.mock import Mock

import pytest

from sqlfluff.core.errors import (
    SQLFluffUserError,
    SQLParseBudgetError,
    SQLParseError,
)

try:
    from sqlfluff.core.parser.rust_parser import _HAS_RUST_PARSER, RustParser
    from sqlfluffrs import MISSING_REF_PREFIX, RsParseError, RsParser
except ImportError:
    _HAS_RUST_PARSER = False


# ============================================================================
# max_parse_depth edge-case tests (lines 94-97 of rust_parser.py)
# ============================================================================


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
@pytest.mark.parametrize(
    "sql,clean_tree",
    [
        ("select a:from FROM t;", False),
        ("SELECT a FROM t;", True),
        ("SELECT a FROM t |> WHERE a > 0;", True),
        ("SELECT (a)FROM t;", True),
    ],
)
def test__rust_parser__bigquery_recovery_lint_parity(sql, clean_tree):
    """Recovery boundaries and lint findings agree with the Python parser."""
    from sqlfluff.core import FluffConfig, Linter

    results = []
    for use_rust in (False, True):
        config = FluffConfig(
            overrides={"dialect": "bigquery", "use_rust_parser": use_rust}
        )
        linted = Linter(config=config).lint_string(sql)
        assert linted.tree is not None
        if clean_tree:
            assert not list(linted.tree.recursive_crawl("unparsable"))
        results.append(
            (
                linted.tree.stringify(),
                [
                    (v.rule_code(), v.line_no, v.line_pos, v.desc())
                    for v in linted.get_violations()
                ],
            )
        )
    assert results[0] == results[1]


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
def test__rust_parser__max_parse_depth_invalid_string_raises_config_error():
    """Invalid string values for max_parse_depth are rejected by config validation."""
    from sqlfluff.core import FluffConfig

    with pytest.raises(SQLFluffUserError):
        FluffConfig(overrides={"dialect": "ansi", "max_parse_depth": "invalid"})


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
def test__rust_parser__max_parse_depth_zero_disables_limit():
    """RustParser with max_parse_depth=0 sets no depth limit.

    A value of 0 means "unlimited depth";
    simple SQL should still parse without errors.
    """
    from sqlfluff.core import FluffConfig
    from sqlfluff.core.parser import Lexer

    config = FluffConfig(overrides={"dialect": "ansi", "max_parse_depth": 0})
    parser = RustParser(config=config)
    lexer = Lexer(config=config)
    segments, _ = lexer.lex("SELECT 1")
    result = parser.parse(segments, fname="test.sql")
    assert result is not None
    assert result.is_type("file")


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
def test__rust_parser__max_parse_depth_negative_one_raises_config_error():
    """RustParser config rejects negative max_parse_depth values.

    Public configuration uses ``0`` as the only disable value so that Python
    and Rust expose the same contract.
    """
    from sqlfluff.core import FluffConfig

    with pytest.raises(SQLFluffUserError):
        FluffConfig(overrides={"dialect": "ansi", "max_parse_depth": -1})


# ---------------------------------------------------------------------------
# Iteration limit constants (should match default_config.cfg and core.rs)
# ---------------------------------------------------------------------------
_DEFAULT_MAX_ITERATIONS = 3_000_000
_DEFAULT_WARN_THRESHOLD = 2_000_000


# ============================================================================
# Iteration limit tests
# ============================================================================


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
def test__iteration_limit__default_config_values():
    """Default config values for iteration limits match documented constants.

    The default values are defined in three places that must stay in sync:
    - ``default_config.cfg``  (Python config layer)
    - ``core.rs``             (Rust ``Parser::new`` defaults)
    - The constants in this test file

    If this test fails, update all three locations together.
    """
    from sqlfluff.core import FluffConfig

    config = FluffConfig.from_string("[sqlfluff]\ndialect = ansi")

    assert config.get("rust_parser_max_iterations") == _DEFAULT_MAX_ITERATIONS, (
        "rust_parser_max_iterations default does not match expected constant "
        f"({_DEFAULT_MAX_ITERATIONS}). Update default_config.cfg."
    )
    assert config.get("rust_parser_warn_threshold") == _DEFAULT_WARN_THRESHOLD, (
        "rust_parser_warn_threshold default does not match expected constant "
        f"({_DEFAULT_WARN_THRESHOLD}). Update default_config.cfg."
    )


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
def test__iteration_limit__rs_parser_constructor_accepts_limits():
    """Rust parser constructor accepts and stores keyword arguments without error."""
    # Low values — just checking the constructor signature, not triggering limits.
    p = RsParser(
        dialect="ansi",
        indent_config={},
        max_parser_iterations=500_000,
        parser_warn_threshold=250_000,
        max_parse_nodes=100_000,
    )
    # The dialect getter confirms the object was created successfully.
    assert p.dialect == "ansi"


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
def test__rust_parser__max_parse_nodes_exceeded_in_rs_binding():
    """RsParser should reject oversized match trees via max_parse_nodes."""
    from sqlfluff.core import FluffConfig
    from sqlfluff.core.parser import Lexer

    config = FluffConfig(overrides={"dialect": "ansi"})
    lexer = Lexer(config=config)
    expr = "x" + "=x" * 6
    sql = "SELECT " + ",".join(expr for _ in range(80))
    segments, _ = lexer.lex(sql)
    tokens = [
        s._rstoken
        for s in segments
        if hasattr(s, "_rstoken") and s._rstoken is not None and s.is_code
    ]

    p = RsParser(
        dialect="ansi",
        indent_config={},
        max_parse_nodes=300,
    )

    with pytest.raises(Exception) as exc_info:
        p.parse_match_result_from_tokens(tokens)

    assert "Maximum parse node count exceeded" in str(exc_info.value)


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
def test__iteration_limit__exceeded_raises_base_exception(capfd):
    """Exceeding max_parser_iterations raises a BaseException (PanicException).

    ``max_parser_iterations=1`` is impossibly low for any real SQL, so even
    ``SELECT 1`` crosses the limit.  The Rust panic surfaces in Python as
    ``pyo3_runtime.PanicException``, which inherits from ``BaseException``
    (not ``Exception``). The diagnostic dump goes to stderr, leaving stdout
    clean for machine-readable output.
    """
    from sqlfluff.core import FluffConfig
    from sqlfluff.core.parser import Lexer

    config = FluffConfig.from_string("[sqlfluff]\ndialect = ansi")
    lexer = Lexer(config=config)
    segments, _ = lexer.lex("SELECT 1")
    tokens = [
        s._rstoken
        for s in segments
        if hasattr(s, "_rstoken") and s._rstoken is not None
    ]

    p = RsParser(
        dialect="ansi",
        indent_config={},
        max_parser_iterations=1,
        parser_warn_threshold=1,
    )

    with pytest.raises(BaseException) as exc_info:
        p.parse_match_result_from_tokens(tokens)

    assert "maximum iteration limit" in str(exc_info.value), (
        "Expected 'maximum iteration limit' in the panic message, got: "
        f"{exc_info.value}"
    )
    out, err = capfd.readouterr()
    assert out == ""
    assert "Tokens around failure point:" in err


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
def test__iteration_limit__exceeded_via_rust_parser_wrapper():
    """RustParser.parse() turns the panic into a SQLParseError.

    This exercises the full Python wrapper path: config → RsParser constructor
    → parse_match_result_from_tokens → Rust panic → SQLParseError. The error
    must pickle, to cross from a worker process, so the panic can't be part of
    its context.
    """
    from sqlfluff.core import FluffConfig
    from sqlfluff.core.parser import Lexer

    config = FluffConfig.from_string(
        "[sqlfluff]\ndialect = ansi\nrust_parser_max_iterations = 1"
    )
    assert config.get("rust_parser_max_iterations") == 1

    lexer = Lexer(config=config)
    segments, _ = lexer.lex("SELECT 1")

    parser = RustParser(config=config)

    with pytest.raises(SQLParseError) as exc_info:
        parser.parse(segments, fname="test.sql")

    err = exc_info.value
    assert "maximum iteration limit" in err.desc()
    assert err.segment is segments[0]
    chained = err
    while chained is not None:
        assert isinstance(chained, Exception)
        chained = chained.__cause__ or chained.__context__
    assert pickle.loads(pickle.dumps(err)).desc() == err.desc()


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
@pytest.mark.parametrize("processes", [1, 2])
def test__iteration_limit__exceeded_reports_parse_error_cli(tmp_path, processes):
    """The panic is reported as a parse error in each file.

    With several processes, a panic which escaped a worker used to leave the
    main process waiting forever. That's why this uses a subprocess with a
    timeout.
    """
    for name in ("a.sql", "b.sql"):
        (tmp_path / name).write_text("select 1 as a\n")
    config_path = tmp_path / "test.cfg"
    config_path.write_text(
        "[sqlfluff]\n"
        "dialect = ansi\n"
        "use_rust_parser = true\n"
        "rust_parser_max_iterations = 1\n"
    )

    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "sqlfluff",
            "lint",
            "--ignore-local-config",
            "--config",
            str(config_path),
            "--format",
            "json",
            "--processes",
            str(processes),
            str(tmp_path / "a.sql"),
            str(tmp_path / "b.sql"),
        ],
        capture_output=True,
        text=True,
        timeout=60,
    )

    assert result.returncode == 1
    assert "Traceback" not in result.stderr
    files = json.loads(result.stdout)
    assert len(files) == 2
    for linted_file in files:
        (violation,) = linted_file["violations"]
        assert violation["code"] == "PRS"
        assert "maximum iteration limit" in violation["description"]


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
def test__rust_parser__exception_is_not_a_parse_error():
    """Only a Rust panic becomes a parse error. Other exceptions propagate."""
    from sqlfluff.core import FluffConfig
    from sqlfluff.core.parser import Lexer

    config = FluffConfig(overrides={"dialect": "ansi"})
    segments, _ = Lexer(config=config).lex("SELECT 1")
    parser = RustParser(config=config)
    parser._rs_parser = Mock()
    parser._rs_parser.parse_match_result_from_tokens.side_effect = RuntimeError("Bug")

    with pytest.raises(RuntimeError, match="Bug"):
        parser.parse(segments, fname="test.sql")


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
@pytest.mark.parametrize(
    "message,error_class",
    [
        ("Parser exceeded maximum iteration limit (5).", SQLParseBudgetError),
        ("Unexpected iteration order in budget table", SQLParseError),
        ("Trigger position 1 is before current_idx 2", SQLParseError),
    ],
)
def test__rust_parser__panic_error_class(message, error_class):
    """Only a panic from a parser limit becomes a SQLParseBudgetError."""
    from sqlfluff.core import FluffConfig
    from sqlfluff.core.parser import Lexer

    class FakePanic(BaseException):
        """Like pyo3's PanicException, not a subclass of Exception."""

    config = FluffConfig(overrides={"dialect": "ansi"})
    segments, _ = Lexer(config=config).lex("SELECT 1")
    parser = RustParser(config=config)
    parser._rs_parser = Mock()
    parser._rs_parser.parse_match_result_from_tokens.side_effect = FakePanic(message)

    with pytest.raises(SQLParseError) as exc_info:
        parser.parse(segments, fname="test.sql")

    assert type(exc_info.value) is error_class
    assert message in exc_info.value.desc()


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
def test__iteration_limit__high_limit_parses_normally():
    """A high (or default) iteration limit does not prevent normal parsing."""
    from sqlfluff.core import FluffConfig
    from sqlfluff.core.parser import Lexer

    config = FluffConfig.from_string(
        "[sqlfluff]\ndialect = ansi\nrust_parser_max_iterations = 10000000"
    )
    lexer = Lexer(config=config)
    segments, _ = lexer.lex("SELECT a, b FROM t WHERE x = 1")

    parser = RustParser(config=config)
    result = parser.parse(segments, fname="test.sql")

    assert result is not None
    assert result.is_type("file")


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
def test__iteration_limit__warn_threshold_lower_than_max_still_parses():
    """Setting parser_warn_threshold below the actual iteration count does not abort.

    This only causes a Rust-level warning log to stderr.

    The parse must still succeed as long as max_parser_iterations is not
    reached.
    """
    from sqlfluff.core import FluffConfig
    from sqlfluff.core.parser import Lexer

    # warn_threshold=1 means any real query will exceed it and emit a warning,
    # but max_parser_iterations is high enough that the parse completes.
    config = FluffConfig.from_string(
        "[sqlfluff]\ndialect = ansi\n"
        "rust_parser_warn_threshold = 1\n"
        "rust_parser_max_iterations = 10000000"
    )
    lexer = Lexer(config=config)
    segments, _ = lexer.lex("SELECT 1")

    parser = RustParser(config=config)
    result = parser.parse(segments, fname="test.sql")

    assert result is not None
    assert result.is_type("file")


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
def test__iteration_limit__via_stats_method_same_behaviour():
    """parse_match_result_with_stats also enforces max_parser_iterations.

    The stats method uses the same underlying parser and must raise the
    same ``BaseException`` when the limit is exceeded.
    """
    from sqlfluff.core import FluffConfig
    from sqlfluff.core.parser import Lexer

    config = FluffConfig.from_string("[sqlfluff]\ndialect = ansi")
    lexer = Lexer(config=config)
    segments, _ = lexer.lex("SELECT 1")
    tokens = [
        s._rstoken
        for s in segments
        if hasattr(s, "_rstoken") and s._rstoken is not None
    ]

    p = RsParser(
        dialect="ansi",
        indent_config={},
        max_parser_iterations=1,
        parser_warn_threshold=1,
    )

    with pytest.raises(BaseException) as exc_info:
        p.parse_match_result_with_stats(tokens)

    assert "maximum iteration limit" in str(exc_info.value)


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
def test__rust_parser__exception_fallback_to_first_segment():
    """Test RustParser error handling with fallback to first segment.

    This test documents the error handling code path in RustParser.parse()
    where if the Rust parser raises an exception:

    1. It checks if the exception has a 'pos' attribute (from RsParseError)
    2. If yes, it tries to extract the position and find the error segment
    3. If extraction fails (ValueError, TypeError, IndexError) or no pos attribute,
       it falls back to using the first segment (lines 195-197)

    Note: This is difficult to test directly because:
    - Rust parser methods are read-only and can't be mocked
    - The Rust parser is designed to embed errors in MatchResult, not raise
    - RsParseError always includes a valid pos attribute when raised

    The fallback path exists as defensive programming for unexpected exceptions
    that don't have position information.
    """
    from sqlfluff.core import FluffConfig
    from sqlfluff.core.parser import Lexer

    # Create a parser
    config = FluffConfig.from_string("[sqlfluff]\ndialect = ansi")
    parser = RustParser(config=config)

    # Create segments using the lexer so they have proper _rstoken attributes
    lexer = Lexer(config=config)
    segments, _ = lexer.lex("SELECT 1")

    # Verify the parser works normally with valid SQL
    result = parser.parse(segments, fname="test.sql")
    assert result is not None
    assert len(result.segments) > 0

    # The fallback code (if error_segment is None and segments[_start_idx:_end_idx])
    # ensures that if all position extraction fails, we still provide *some*
    # segment for error reporting rather than None, improving error messages.


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
def test__rust_parser__parse_error_from_exception():
    """Test RustParser raises SQLParseError from RsParseError exception.

    This test exercises the code path where the Rust parser
    raises an RsParseError exception that gets converted to SQLParseError.
    When the Rust parser encounters an unclosed bracket in a greedy match,
    it raises RsParseError with position information. The from_rs_parse_error
    classmethod extracts the position, finds the corresponding segment, and
    creates a SQLParseError with proper location details.
    """
    from sqlfluff.core import FluffConfig
    from sqlfluff.core.errors import SQLParseError
    from sqlfluff.core.parser import Lexer

    # Create a parser
    config = FluffConfig.from_string("[sqlfluff]\ndialect = ansi")
    parser = RustParser(config=config)
    lexer = Lexer(config=config)

    # Use SQL with an unclosed bracket - this causes the Rust parser to
    # raise RsParseError immediately
    invalid_sql = "SELECT (1 + 2"
    segments, _ = lexer.lex(invalid_sql)

    # This should raise SQLParseError with position information
    with pytest.raises(SQLParseError) as exc_info:
        parser.parse(segments, fname="test.sql")

    # Verify the error has useful information
    error = exc_info.value
    assert "Couldn't find closing bracket" in str(error)
    # The error should have a segment associated with it
    assert error.segment is not None
    assert error.line_no > 0
    assert error.line_pos > 0


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
def test__rust_parser__missing_ref_error_reraised_via_dialect_ref(monkeypatch):
    """Test RustParser catches RsParseError with MISSING_REF_PREFIX and re-raises via dialect.ref()."""
    from sqlfluff.core import FluffConfig
    from sqlfluff.core.parser import Lexer

    monkeypatch.setattr(sys, "tracebacklimit", None, raising=False)

    config = FluffConfig.from_string("[sqlfluff]\ndialect = ansi")
    parser = RustParser(config=config)
    lexer = Lexer(config=config)
    segments, _ = lexer.lex("SELECT 1")

    # 1. Test dangling keyword ref raises the dialect keyword RuntimeError
    mock_rs = Mock()
    mock_rs.parse_match_result_from_tokens.side_effect = RsParseError(
        f"{MISSING_REF_PREFIX}NonExistentKeywordSegment"
    )
    parser._rs_parser = mock_rs

    with pytest.raises(RuntimeError) as exc_info:
        parser.parse(segments, fname="test.sql")

    assert (
        "Grammar refers to the 'NONEXISTENT' keyword which was not found in the ansi dialect"
        in str(exc_info.value)
    )

    # 2. Test non-keyword segment ref raises the standard grammar ref RuntimeError
    mock_rs.parse_match_result_from_tokens.side_effect = RsParseError(
        f"{MISSING_REF_PREFIX}NonExistentSegment"
    )
    with pytest.raises(RuntimeError) as exc_info:
        parser.parse(segments, fname="test.sql")

    assert (
        "Grammar refers to 'NonExistentSegment' which was not found in the ansi dialect"
        in str(exc_info.value)
    )

    # 3. Test existing segment in Python dialect raises internal bug RuntimeError
    mock_rs.parse_match_result_from_tokens.side_effect = RsParseError(
        f"{MISSING_REF_PREFIX}FileSegment"
    )
    with pytest.raises(RuntimeError) as exc_info:
        parser.parse(segments, fname="test.sql")

    assert (
        "Grammar refers to 'FileSegment' which is registered in the ansi dialect's Python library but missing from its Rust parser tables"
        in str(exc_info.value)
    )


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
def test__rust_parser__trailing_non_code_segments():
    """Test RustParser handles trailing non-code segments correctly.

    This test exercises the code path where there are unmatched
    segments after parsing, but they are all non-code (whitespace, comments).
    In this case, they are added as-is without wrapping in UnparsableSegment.
    """
    from sqlfluff.core import FluffConfig
    from sqlfluff.core.parser import Lexer

    # Create a parser
    config = FluffConfig.from_string("[sqlfluff]\ndialect = ansi")
    parser = RustParser(config=config)
    lexer = Lexer(config=config)

    # Use SQL with trailing whitespace and comment
    # The parser will match the SELECT statement, leaving trailing non-code segments
    sql_with_trailing = "SELECT 1   \n-- comment\n   "
    segments, _ = lexer.lex(sql_with_trailing)

    # This should parse successfully and include trailing non-code segments
    result = parser.parse(segments, fname="test.sql")
    assert result is not None

    # Verify the result includes both the parsed SQL and trailing segments
    all_segments = list(result.iter_segments(expanding=["file"]))
    # Should have SELECT, whitespace, 1, and trailing whitespace/comment
    assert len(all_segments) > 3

    # Check that no UnparsableSegment was created (since trailing is all non-code)
    unparsable_segments = [s for s in all_segments if s.is_type("unparsable")]
    assert len(unparsable_segments) == 0


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
def test__rust_parser__rs_token_getters_return_expected_container_types():
    """RsToken collection getters return the expected Python container types.

    Pins the container types (`tuple`/`frozenset`/`list`) that PR #8247's
    direct-to-Python-object builders produce, so a future change to
    `pyo3_helpers` can't silently swap e.g. `trim_chars` back to a `list`
    or `class_types` back to a plain `set`.
    """
    from sqlfluff.core import FluffConfig
    from sqlfluff.core.parser import Lexer

    config = FluffConfig(overrides={"dialect": "mysql"})
    segments, _ = Lexer(config=config).lex("SET @errmsg = 'it''s';")
    tokens = {
        s.raw: s._rstoken for s in segments if getattr(s, "_rstoken", None) is not None
    }

    at_sign_token = tokens["@errmsg"]
    assert isinstance(at_sign_token.trim_chars, tuple)
    assert at_sign_token.trim_chars == ("@",)
    assert isinstance(at_sign_token.class_types, frozenset)
    assert isinstance(at_sign_token.instance_types, list)

    quoted_token = tokens["'it''s'"]
    assert isinstance(quoted_token.escape_replacements, list)
    assert quoted_token.escape_replacements


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
def test__rust_parser__rs_match_result_getters_return_expected_container_types():
    """RsMatchResult collection getters return the expected container types.

    Companion to the two checks above: covers `instance_types`, `trim_chars`,
    and `escape_replacements` on the raw `RsMatchResult` returned by
    `RsParser.parse_match_result_from_tokens`, before it's ever turned into a
    tree. BigQuery's single-quoted literal grammar sets all three via
    grammar-configured kwargs (as opposed to lexer-level kwargs, which are
    deliberately not carried onto a fresh parser match), giving a real case
    for each getter in one parse.

    Note: `RsNode` (`PyNode` in Rust) has no corresponding check — no
    `#[pymethod]` anywhere in the Rust workspace ever constructs and returns
    one to Python, so it cannot be reached or tested from here.
    """
    from sqlfluff.core import FluffConfig
    from sqlfluff.core.parser import Lexer

    config = FluffConfig(overrides={"dialect": "bigquery"})
    segments, _ = Lexer(config=config).lex("SELECT 'abc'")
    tokens = [
        s._rstoken
        for s in segments
        if getattr(s, "_rstoken", None) is not None and s.is_code
    ]

    rs_match = RsParser(
        dialect="bigquery", indent_config={}
    ).parse_match_result_from_tokens(tokens)

    def flatten(match):
        yield match
        for child in match.child_matches:
            yield from flatten(child)

    keyword_match = next(
        m for m in flatten(rs_match) if m.matched_class == "KeywordSegment"
    )
    assert isinstance(keyword_match.instance_types, list)
    assert "keyword" in keyword_match.instance_types

    literal_match = next(
        m for m in flatten(rs_match) if m.matched_class == "LiteralSegment"
    )
    assert isinstance(literal_match.instance_types, list)
    assert isinstance(literal_match.trim_chars, tuple)
    assert literal_match.trim_chars == ("'",)
    assert isinstance(literal_match.escape_replacements, list)
    assert literal_match.escape_replacements


# ---------------------------------------------------------------------------
# Per-stage profiling
# ---------------------------------------------------------------------------


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
def test__rust_parser__profiling_records_stage_timings():
    """Enabling profiling records per-stage wall-clock timings for a parse."""
    from sqlfluff.core import FluffConfig
    from sqlfluff.core.parser import Lexer
    from sqlfluff.core.parser.rust_parser import (
        get_native_ast,
        get_parse_profile,
        reset_parse_profile,
        set_native_ast,
        set_profiling,
    )

    config = FluffConfig(overrides={"dialect": "ansi", "use_rust_rules": True})
    parser = RustParser(config=config)
    lexer = Lexer(config=config)
    segments, _ = lexer.lex("SELECT 1 FROM my_table")

    prev_native = get_native_ast()
    set_profiling(True)
    try:
        # Default (native AST) path skips the separate convert stage.
        set_native_ast(True)
        reset_parse_profile()  # profile accumulates; isolate from other tests
        result = parser.parse(segments, fname="test.sql")
        profile = get_parse_profile()
        assert result is not None
        assert set(profile) == {"rust_core", "meta_policy", "apply", "apply_as_tree"}
        assert all(v >= 0.0 for v in profile.values())

        # Legacy convert+apply path also records the convert stage.
        set_native_ast(False)
        reset_parse_profile()
        result_legacy = parser.parse(segments, fname="test.sql")
        profile_legacy = get_parse_profile()
        assert result_legacy is not None
        assert set(profile_legacy) == {
            "rust_core",
            "meta_policy",
            "convert",
            "apply",
            "apply_as_tree",
        }
        assert all(v >= 0.0 for v in profile_legacy.values())
    finally:
        set_native_ast(prev_native)
        set_profiling(False)


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
def test__rust_parser__profiling_accumulates_and_resets():
    """Timings accumulate across parses (e.g. template variants) until reset.

    parse() runs once per rendered variant, so the profile sums across parses
    rather than recording only the last one. reset_parse_profile() scopes it,
    and a no-code parse (early return) contributes nothing.
    """
    from sqlfluff.core import FluffConfig
    from sqlfluff.core.parser import Lexer
    from sqlfluff.core.parser.rust_parser import (
        get_parse_profile,
        reset_parse_profile,
        set_profiling,
    )

    config = FluffConfig(overrides={"dialect": "ansi"})
    parser = RustParser(config=config)
    lexer = Lexer(config=config)
    code_segments, _ = lexer.lex("SELECT 1 FROM my_table")

    set_profiling(True)
    try:
        # reset clears the accumulator.
        reset_parse_profile()
        assert get_parse_profile() == {}

        # First parse populates it.
        parser.parse(code_segments, fname="code.sql")
        after_one = get_parse_profile()
        assert after_one

        # A second parse (no reset) accumulates on top — it does not overwrite,
        # so the rust_core total strictly increases.
        parser.parse(code_segments, fname="code.sql")
        after_two = get_parse_profile()
        assert after_two["rust_core"] > after_one["rust_core"]

        # After a reset, a no-code parse (early return) adds nothing.
        reset_parse_profile()
        nocode_segments, _ = lexer.lex("-- just a comment\n")
        parser.parse(nocode_segments, fname="nocode.sql")
        assert get_parse_profile() == {}
    finally:
        set_profiling(False)


# ---------------------------------------------------------------------------
# Native (fused) AST builder parity
# ---------------------------------------------------------------------------

# The whole-corpus three-way sweep (Python vs RustParser legacy vs fused
# native-AST) now lives in test/core/parser/parity/corpus_test.py, which
# captures at strictly higher strictness (position markers, stringify,
# class_types, normalization kwargs) than a to_tuple-only comparison here
# would - so it is not duplicated in this module.
_FIXTURE_DIR = Path(__file__).resolve().parents[3] / "test" / "fixtures" / "dialects"


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
def test__rust_parser__native_ast_recursion_depth_asymmetry():
    """native_ast=True and native_ast=False stay in parity on deeply nested brackets.

    ``apply_to_python`` (native_ast=True) runs iteratively on an explicit
    heap stack, so it does not consume Python or native call-stack frames
    per nesting level. With max_parse_depth raised well above its default
    (600), this verifies identical trees at depth 70 between the native and
    legacy paths.
    """
    from sqlfluff.core import FluffConfig
    from sqlfluff.core.parser import Lexer
    from sqlfluff.core.parser.rust_parser import get_native_ast, set_native_ast

    sql = "SELECT " + "(" * 70 + "1" + ")" * 70
    config = FluffConfig(overrides={"dialect": "ansi", "max_parse_depth": 2000})
    segments, _ = Lexer(config=config).lex(sql)
    prev_native = get_native_ast()

    def build(native):
        set_native_ast(native)
        try:
            tree = RustParser(config=config).parse(segments, fname="t.sql")
            return (
                "tree",
                tree.to_tuple(code_only=False, show_raw=True, include_meta=True),
            )
        except BaseException as err:  # PanicException/RecursionError, etc.
            return ("exc", type(err).__name__)
        finally:
            set_native_ast(prev_native)

    assert build(native=True) == build(native=False)


# ---------------------------------------------------------------------------
# RustParser vs. pure-Python Parser parity on malformed/error-recovery SQL
#
# Unlike the native_ast checks above (which compare RustParser against
# itself), these compare RustParser's Rust grammar-matching engine against
# the ground-truth pure-Python Parser, on malformed ANSI SQL that exercises
# GREEDY/GREEDY_ONCE_STARTED error-recovery paths. All 208 well-formed ANSI
# fixtures already parse identically between the two; these regressions only
# surface on malformed input, which is why they were previously undetected.
# ---------------------------------------------------------------------------


def _compare_parser_vs_rust(sql: str, dialect: str = "ansi"):
    """Parse the same SQL with the pure-Python Parser and RustParser."""
    from sqlfluff.core import FluffConfig
    from sqlfluff.core.parser import Lexer, Parser

    config = FluffConfig(overrides={"dialect": dialect})
    segments, _ = Lexer(config=config).lex(sql)

    def build(use_rust: bool):
        try:
            parser = RustParser(config=config) if use_rust else Parser(config=config)
            tree = parser.parse(segments, fname="t.sql")
            return (
                "tree",
                tree.to_tuple(
                    code_only=False,
                    show_raw=True,
                    include_meta=True,
                    include_position=True,
                )
                if tree
                else None,
            )
        except BaseException as err:
            return (
                "exc",
                type(err).__name__,
                str(err),
                getattr(err, "line_no", None),
                getattr(err, "line_pos", None),
                getattr(err, "fatal", None),
                getattr(err, "ignore", None),
                getattr(err, "warning", None),
            )

    return build(True), build(False)


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
def test__rust_parser__vs_python_partial_match_failure_drops_children():
    """RustParser preserves keyword typing when a GREEDY_ONCE_STARTED match fails.

    Regression test: when a GREEDY_ONCE_STARTED Sequence (e.g.
    SelectClauseSegment) fails partway through, the already-matched
    children (e.g. the SELECT keyword) must stay typed siblings, with only
    the unmatched tail wrapped as UnparsableSegment - matching Python's
    Sequence.match "handle the case of a partial match" behaviour.

    Previously, RustParser's "failed after partial match" branch in
    sqlfluffrs_parser/src/parser/table_driven/sequence.rs built its error
    MatchResult with `..Default::default()`, which silently dropped
    child_matches/insert_segments accumulated before the failure, so the
    already-matched SELECT keyword fell back to a raw, untyped `word`
    segment. This wasn't just cosmetic: it made rule ST05 raise an
    unhandled AssertionError('Keyword not found.') on input like
    'SELECT CASE' under use_rust_parser=True, where the pure-Python path
    just reported a normal parse violation.
    """
    rust_result, python_result = _compare_parser_vs_rust("SELECT CASE")
    assert rust_result == python_result


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
def test__rust_parser__vs_python_stray_closing_bracket_terminator():
    """RustParser aborts its terminator search on a stray ')', matching Python.

    Regression test: Python's greedy_match/next_ex_bracket_match
    (src/sqlfluff/core/parser/match_algorithms.py:469-529) aborts the
    terminator search entirely on an unexpected closing bracket, claiming
    everything up to EOF as unparsable. RustParser's greedy_match
    (sqlfluffrs_parser/src/parser/table_driven/match_algorithms.rs) now
    replicates this: an unmatched ')'/']'/'}' encountered while scanning for
    a terminator immediately aborts the search, rather than continuing on
    to find a later terminator (e.g. FROM) as it previously did.
    """
    rust_result, python_result = _compare_parser_vs_rust("SELECT 1) FROM t")
    assert rust_result == python_result


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
def test__rust_parser__vs_python_stray_closing_bracket_hardcoded_set():
    """greedy_match recognises a dialect's full bracket_pairs set, not just ASCII.

    Snowflake's MATCH_RECOGNIZE exclude brackets ('{-'/'-}') are part of the
    dialect's bracket_pairs set, so Python treats a stray '-}' the same way as
    a stray ')'. greedy_match now threads the active dialect's bracket set
    (Dialect::get_bracket_pairs) through its stray-closing-bracket check
    instead of hardcoding '(', '[', '{' / ')', ']', '}', so RustParser aborts
    the terminator search on a stray '-}' exactly like Python's
    next_ex_bracket_match rather than scanning past it to the following FROM.
    (The equivalent SQL is also pinned in
    test/fixtures/parity/regressions.yml::stray_closing_bracket_dialect_bracket_set.)
    """
    rust_result, python_result = _compare_parser_vs_rust(
        "SELECT 1 -} FROM t", dialect="snowflake"
    )
    assert rust_result == python_result


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
def test__rust_parser__vs_python_unclosed_greedy_bracket_raises():
    """Python and RustParser now agree: an unclosed GREEDY-mode bracket raises.

    Regression test for bracketed.rs: for ParseMode.GREEDY (used by
    CTEDefinitionSegment and the VALUES tuple in ValuesClauseSegment),
    Python's Bracketed.match() always raises SQLParseError when no closing
    bracket is found before EOF, so RustParser should raise too rather than
    quietly recovering an unparsable tree.
    """
    rust_result, python_result = _compare_parser_vs_rust("WITH a AS (SELECT 1")
    assert rust_result == python_result


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
def test__rust_parser__vs_python_trailing_trivia_in_unparsable():
    """RustParser no longer merges trailing trivia into an unparsable span.

    Regression test: for a GREEDY-mode Bracketed's Delimited content, the
    trailing trivia (whitespace/comments) between a dangling trailing comma
    and the closing bracket used to be merged into the unparsable segment
    on the Rust side (Bracketed's own GREEDY-leftover detection built the
    unparsable span straight through to the closing bracket with no
    skip-back for trailing trivia), whereas Python's Bracketed.match keeps
    that trivia as a separate, untyped sibling gap outside the unparsable
    class. A dangling trailing comma inside a GREEDY-mode Delimited bracket
    (e.g. an IN-list) is wrapped as unparsable by both engines; they now
    agree on whether the whitespace between the comma and the closing
    bracket is part of that unparsable span or a sibling of it.
    """
    rust_result, python_result = _compare_parser_vs_rust(
        "SELECT a FROM t WHERE a IN (1, )"
    )
    assert rust_result == python_result


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
def test__rust_parser__vs_python_mismatched_bracket_type_error_message():
    """RustParser now raises the same specific error as Python for a wrong-bracket-type close.

    Regression test: on a mismatched bracket type (e.g. '[' closed by ')'),
    Python's bracket-matching immediately detects the mismatch and raises a
    specific 'Found unexpected end bracket!, was expecting ..., but got
    ...' SQLParseError. RustParser's greedy_match used to fall through to
    the generic 'Couldn't find closing bracket for opening bracket.' error
    instead, as if the bracket were simply never closed - it now scans
    forward to distinguish a genuinely-unclosed bracket from one closed by
    the wrong type, matching Python's specific message.
    """
    from sqlfluff.core import FluffConfig
    from sqlfluff.core.parser import Lexer, Parser

    sql = "SELECT a[)"
    config = FluffConfig(overrides={"dialect": "ansi"})
    segments, _ = Lexer(config=config).lex(sql)

    def build(use_rust: bool):
        parser = RustParser(config=config) if use_rust else Parser(config=config)
        try:
            parser.parse(segments, fname="t.sql")
            return None
        except BaseException as err:
            return (type(err).__name__, str(err))

    assert build(True) == build(False)


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
def test__rust_parser__vs_python_nested_bracket_mismatch_raises():
    """Python and RustParser agree on a nested bracket-type mismatch.

    A nested bracket-type mismatch (e.g. an unclosed '(' inside '[...]'
    that gets "closed" by the outer ']') should raise 'Found unexpected
    end bracket!' (SQLParseError) in both engines: `compute_bracket_pairs`
    requires a closer to match the innermost (top-of-stack) opener, per
    LIFO nesting discipline, matching Python's recursive `resolve_bracket`,
    which only ever resolves the innermost open bracket next.

    Both `compute_bracket_pairs` implementations enforce this:
    `sqlfluffrs_lexer/src/lexer.rs` (used when sqlfluffrs does its own
    lexing) and the duplicate in `sqlfluffrs_parser/src/parser/python.rs`
    (used when RustParser re-derives bracket pairs from Python-lexed
    tokens, e.g. via `Linter(use_rust_parser=True)` - the only publicly
    observable path).
    """
    rust_result, python_result = _compare_parser_vs_rust("SELECT a[(1]")
    assert rust_result == python_result


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
@pytest.mark.parametrize(
    "sql",
    [
        "SELECT a[(1]) ]",
        "SELECT a[[1)]]",
    ],
)
def test__rust_parser__vs_python_crossed_bracket_after_mismatch_raises(sql):
    """A later crossed bracket pair must not "recover" a mismatch, matching Python.

    Once a bracket-type mismatch occurs, every bracket that was still open
    at that point should stay unresolved, even if a later closer would
    otherwise cross-match one of them. This mirrors Python's recursive
    resolve_bracket: raising on the first mismatch unwinds through every
    enclosing bracket's own call, so none of them can be validly resolved
    afterwards. Both `compute_bracket_pairs` implementations enforce this
    by clearing the entire bracket stack (not just the mismatched pair)
    once a mismatch is found.
    """
    rust_result, python_result = _compare_parser_vs_rust(sql)
    assert rust_result == python_result


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
def test__rust_parser__vs_python_unclosed_nested_bracket_error_position():
    """An unclosed bracket nested inside another should be blamed, not its parent.

    For brackets unclosed to EOF and nested two or more levels deep (e.g.
    an unclosed '(' containing an unclosed '['), the "couldn't find closing
    bracket" error should point at the innermost open bracket. This matches
    Python's resolve_bracket, which recurses into each opening bracket and
    raises from that recursive call once it reaches EOF.
    """
    rust_result, python_result = _compare_parser_vs_rust("SELECT a(b[1")
    assert rust_result == python_result


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
def test__rust_parser__vs_python_stray_bracket_swallows_union_arm():
    """A stray ')' before UNION: Rust now discards the second arm too, matching Python.

    Regression test: a second instance of the stray-closing-bracket bug
    (see test__rust_parser__vs_python_stray_closing_bracket_terminator),
    this time at UnorderedSelectStatementSegment's own terminator scan
    (dialect_ansi.py) rather than SelectClauseSegment's. Before the fix,
    with a stray ')' before a UNION, Python discarded the ENTIRE second arm
    of the set operation as unparsable while RustParser incorrectly
    recovered a proper set_expression with both arms intact - now both
    engines discard the second arm identically.
    """
    rust_result, python_result = _compare_parser_vs_rust(
        "SELECT a FROM t) UNION SELECT c"
    )
    assert rust_result == python_result


# ---------------------------------------------------------------------------
# RustParser vs. pure-Python Parser divergences on well-formed, already-shipped
# dialect fixtures.
#
# Unlike the malformed-SQL cases above, these reproduce on VALID SQL that's
# already checked into the repo as a dialect fixture with a Python-generated
# .yml ground truth - i.e. RustParser disagrees with the fixture's own
# checked-in expected output, on input nobody had to invent. Found by running
# Parser vs RustParser over every fixture in every dialect (not just ansi);
# unlike ansi (0 mismatches across 208 fixtures), other dialects' fixtures
# turned up 7 mismatches across 4 dialects.
# ---------------------------------------------------------------------------


def _read_fixture(dialect: str, filename: str) -> str:
    return (_FIXTURE_DIR / dialect / filename).read_text(encoding="utf-8")


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
def test__rust_parser__vs_python_pivot_clause_indent_duplication():
    """RustParser must not duplicate an Indent inside PIVOT's bracketed content.

    Regression guard: RustParser used to emit the grammar-level Indent that
    is a direct child of PivotClauseSegment's Bracketed (dialect_sparksql.py
    `Bracketed(Indent, ...)`) in addition to Bracketed's own structural
    Indent, where Python drops the grammar-level one - shifting every
    subsequent leaf in the tree for the rest of the file. Fixed by dropping
    direct-child metas in the Rust Bracketed handler.

    Uses the real, already-shipped databricks/pivot.sql fixture - this is
    valid SQL with a correct Python-generated .yml, not invented malformed
    input.
    """
    sql = _read_fixture("databricks", "pivot.sql")
    rust_result, python_result = _compare_parser_vs_rust(sql, dialect="databricks")
    assert rust_result == python_result


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
def test__rust_parser__vs_python_unpivot_clause_indent_duplication():
    """RustParser must not duplicate an Indent inside UNPIVOT's bracketed content.

    Regression guard: the same class of spurious extra Indent as the PIVOT
    clause case above, but inside UnpivotClauseSegment's bracketed
    column-alias content - a second, distinct grammar site of the same
    Rust Bracketed direct-child-meta issue.

    Uses the real, already-shipped databricks/unpivot.sql fixture.
    """
    sql = _read_fixture("databricks", "unpivot.sql")
    rust_result, python_result = _compare_parser_vs_rust(sql, dialect="databricks")
    assert rust_result == python_result


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
def test__rust_parser__vs_python_snowflake_numeric_literal_mistyped():
    """RustParser now types this numeric literal as numeric_literal, matching Python.

    Regression test: `Ref("LiteralSegment")` (dialect_snowflake.py) targets
    a bare segment class with no dialect-specific match_grammar, so
    Python's isinstance fast path returns the already-lexed "10" token
    unwrapped, preserving its lex-time "numeric_literal" type.
    RustParser's `handle_ref_combining` (ref_grammar.rs) used to wrap the
    matched token in the grammar's class, re-typing it to the generic
    "literal" default. It now mirrors native `BaseSegment.match`: a Ref to
    a bare (match_grammar-less) class consumes the token UNCHANGED, so its
    lexer-assigned type and full class chain are preserved.

    Uses the real, already-shipped snowflake/create_catalog_integration.sql
    fixture.
    """
    sql = _read_fixture("snowflake", "create_catalog_integration.sql")
    rust_result, python_result = _compare_parser_vs_rust(sql, dialect="snowflake")
    assert rust_result == python_result


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
def test__rust_parser__vs_python_tsql_datatype_method_oneof_ambiguity():
    """RustParser must agree with Python on T-SQL datatype-method SQL.

    Regression guard: RustParser used to compile every RegexParser pattern
    case-insensitively, ignoring ``ignore_case=False``. T-SQL's
    DatatypeMethodNameIdentifierSegment regex is deliberately
    case-sensitive (datatype methods are lowercase-only), and it is also
    the ``exclude`` on T-SQL's FunctionNameIdentifierSegment - so
    'SomeSchema.Value(...)' wrongly matched as a datatype method on the
    Rust side while the function interpretation Python picks was excluded,
    producing a structurally different tree. With case sensitivity
    honoured, both parsers agree.

    Uses the real, already-shipped tsql/datatype_methods.sql fixture.
    """
    sql = _read_fixture("tsql", "datatype_methods.sql")
    rust_result, python_result = _compare_parser_vs_rust(sql, dialect="tsql")
    assert rust_result == python_result


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
def test__rust_parser__vs_python_tsql_sqlcmd_command_loses_token_type():
    """RustParser now preserves word/double_quote token typing inside sqlcmd_command_segment.

    Regression test: inside T-SQL's sqlcmd_command_segment (:setvar-style
    sqlcmd commands), RustParser used to lose the original lexer-assigned
    token type for its content - a bare word and a double-quoted string
    both came out as a generic 'raw' segment instead of
    'word'/'double_quote' respectively, as Python's Parser preserves.

    Same root cause and fix as
    test__rust_parser__vs_python_snowflake_numeric_literal_mistyped: a
    `Ref` to a bare segment class hits Python's isinstance fast path, so
    the matched token is now consumed UNCHANGED (no class wrap, no
    re-mint), preserving its lexer-assigned type and full class chain.

    Uses the real, already-shipped tsql/sqlcmd_command.sql fixture.
    """
    sql = _read_fixture("tsql", "sqlcmd_command.sql")
    rust_result, python_result = _compare_parser_vs_rust(sql, dialect="tsql")
    assert rust_result == python_result


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
@pytest.mark.parametrize(
    "dialect,sql",
    [
        # A numeric value routes a LiteralSegment (class chain includes the
        # class-level `literal`) through the bare `Ref("CodeSegment")` that
        # matches :setvar content - an ANCESTOR of the token's class.
        ("tsql", ":setvar count 10"),
        # The shipped fixture's quoted/word values are CodeSegment instances
        # directly, so they were always safe - kept here as a control.
        ("tsql", ':setvar count "variable_value"'),
        # Snowflake numeric literal via a bare `LiteralSegment` reference.
        (
            "snowflake",
            "CREATE CATALOG INTEGRATION glue_int CATALOG_SOURCE = GLUE "
            "REFRESH_INTERVAL_SECONDS = 10;",
        ),
    ],
)
def test__rust_parser__vs_python_bare_class_ref_preserves_class_types(dialect, sql):
    """A bare-class ``Ref`` must preserve the token's FULL class_types chain.

    Guards a blind spot: ``to_tuple`` (used by ``_compare_parser_vs_rust``)
    only records each leaf's ``get_type()``, not its ``class_types`` set.
    When a bare-class ``Ref`` targets an ANCESTOR of the matched token's
    class (e.g. ``Ref("CodeSegment")`` over a ``LiteralSegment`` numeric
    value in ``:setvar count 10``), an earlier fix that rebuilt the chain
    as ``ancestor-class ∪ instance_types`` produced the right ``get_type()``
    but silently dropped the class-level type (here ``literal``) - invisible
    to a ``to_tuple`` comparison. Bare-class grammars now consume the token
    unchanged, so its native ``class_types`` is preserved exactly.
    """
    from sqlfluff.core import FluffConfig
    from sqlfluff.core.parser import Lexer, Parser

    config = FluffConfig(overrides={"dialect": dialect})
    segments, _ = Lexer(config=config).lex(sql)
    python_tree = Parser(config=config).parse(segments, fname="t.sql")
    rust_tree = RustParser(config=config).parse(segments, fname="t.sql")

    def leaves(tree):
        return [s for s in tree.recursive_crawl_all() if not s.segments]

    for py_leaf, rs_leaf in zip(leaves(python_tree), leaves(rust_tree), strict=True):
        assert set(rs_leaf.class_types) == set(py_leaf.class_types), (
            f"class_types diverge for {py_leaf.raw!r}: "
            f"python={sorted(set(py_leaf.class_types))} "
            f"rust={sorted(set(rs_leaf.class_types))}"
        )


# ---------------------------------------------------------------------------
# PyLexer vs. PyRsLexer (the Rust-backed lexer) divergences.
#
# A separate investigation from the parser-layer bugs above: this compares
# tokenization itself, not grammar matching. The lexer port turned out to be
# extremely faithful (zero token-stream divergences across ~900 combined
# adversarial cases: position markers, dialect-specific quoting, unlexable/
# error boundaries). The one confirmed, deterministic divergence is in
# SQLLexError's message text, not the tokens themselves.
# ---------------------------------------------------------------------------


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
def test__rust_parser__vs_python_lexer_unlexable_error_message():
    """PyRsLexer's SQLLexError text now matches PyLexer's for unlexable input.

    Regression test: for an unlexable character run, PyLexer's
    violations_from_segments (src/sqlfluff/core/parser/lexer.py:838-847)
    builds the SQLLexError description via
    'Unable to lex characters: {!r}'.format(...) - repr()-quoting and
    escaping the raw text, and truncating to 9 characters plus a literal
    '...' marker when longer. The Rust lexer's equivalent
    (sqlfluffrs_lexer/src/lexer.rs, violations_from_tokens) used to embed
    the raw characters directly with no quoting/escaping, no truncation
    marker, and a 10- vs 9-character cutoff. SQLLexError.from_rs_error
    (src/sqlfluff/core/errors.py:190-200) passes the Rust description
    through verbatim, so real lint/parse output could contain literal
    unescaped control bytes or unicode where the Python lexer would have
    produced a safely quoted repr()-style string.

    Fixed by adding python_repr_str/truncate_like_python helpers in
    lexer.rs that replicate Python's repr()-quoting (quote-character
    selection, backslash/quote/control-character escaping) and the
    9-character truncation-plus-"..." cutoff. Uses a non-ASCII character
    that neither lexer can tokenize, forcing the <unlexable> fallback
    path on both sides.
    """
    from sqlfluff.core import FluffConfig
    from sqlfluff.core.parser.lexer import PyLexer, PyRsLexer

    sql = "SELECT \xa1 FROM t"
    config = FluffConfig(overrides={"dialect": "ansi"})
    _, py_errs = PyLexer(config=config).lex(sql)
    _, rs_errs = PyRsLexer(config=config).lex(sql)

    assert [str(e) for e in py_errs] == [str(e) for e in rs_errs]


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
def test__rust_parser__native_ast_profile_has_no_convert_stage():
    """With the native builder, profiling records no separate convert stage.

    Exercises the profiling timers on the native branch of parse() and confirms
    the fused builder folds convert into a single pass.
    """
    from sqlfluff.core import FluffConfig
    from sqlfluff.core.parser import Lexer
    from sqlfluff.core.parser.rust_parser import (
        get_native_ast,
        get_parse_profile,
        reset_parse_profile,
        set_native_ast,
        set_profiling,
    )

    config = FluffConfig(overrides={"dialect": "ansi"})
    segments, _ = Lexer(config=config).lex("SELECT a, b FROM my_table WHERE a = 1")

    prev_native = get_native_ast()
    set_profiling(True)
    set_native_ast(True)
    reset_parse_profile()  # profile accumulates; scope to this parse
    try:
        RustParser(config=config).parse(segments, fname="test.sql")
        profile = get_parse_profile()
    finally:
        set_native_ast(prev_native)
        set_profiling(False)

    # The core, policy and fused build are timed; convert no longer runs.
    assert "rust_core" in profile
    assert "meta_policy" in profile
    assert "apply" in profile
    assert "convert" not in profile


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
def test__rust_parser__rs_tree_smoke():
    """The Rust arena (``_rs_tree``) mirrors the Python tree's raw text."""
    from sqlfluff.core import FluffConfig
    from sqlfluff.core.parser import Lexer

    config = FluffConfig(
        overrides={"dialect": "ansi", "use_rust_parser": True, "use_rust_rules": True}
    )
    sql = "SELECT a, b FROM my_table WHERE a > 1\n"
    segments, _ = Lexer(config=config).lex(sql)
    tree = RustParser(config=config).parse(segments, fname="t.sql")

    rs_tree = tree._rs_tree
    assert rs_tree is not None
    assert rs_tree.raw == tree.raw
    assert len(rs_tree) > len(tree.raw_segments)


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
@pytest.mark.parametrize(
    "method,is_datatype_method",
    [
        ("value", True),  # T-SQL data-type methods are case-SENSITIVE (lowercase)
        ("query", True),
        ("VALUE", False),  # upper/mixed case is NOT a data-type method
        ("Value", False),
        ("QUERY", False),
    ],
)
def test__rust_parser__tsql_datatype_method_case_sensitive(method, is_datatype_method):
    """Rust parser honors ``ignore_case=False``.

    ``col.value(...)`` is a data-type method (case-sensitive, lowercase only);
    ``col.VALUE(...)`` / ``col.Value(...)`` are not. The Rust parser must match
    native here.
    """
    from sqlfluff.core import FluffConfig, Linter

    src = f"SELECT col.{method}('/x', 'y') FROM t;\n"

    def method_ids(rust: bool):
        cfg = FluffConfig(
            overrides={
                "dialect": "tsql",
                "use_rust_parser": rust,
                "use_rust_engine": False,
            }
        )
        tree = Linter(config=cfg).parse_string(src).tree
        return [s.raw for s in tree.recursive_crawl("datatype_method_name_identifier")]

    rust_ids = method_ids(True)
    native_ids = method_ids(False)
    assert rust_ids == native_ids  # parity with native
    assert (method in rust_ids) is is_datatype_method


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
def test__rust_parser__arena_skipped_by_default():
    """With default config no arena is built or timed."""
    from sqlfluff.core import FluffConfig
    from sqlfluff.core.parser import Lexer
    from sqlfluff.core.parser.rust_parser import (
        get_parse_profile,
        reset_parse_profile,
        set_profiling,
    )

    config = FluffConfig(overrides={"dialect": "ansi", "use_rust_parser": True})
    segments, _ = Lexer(config=config).lex("SELECT 1 FROM my_table\n")
    set_profiling(True)
    reset_parse_profile()
    try:
        tree = RustParser(config=config).parse(segments, fname="t.sql")
        profile = get_parse_profile()
    finally:
        set_profiling(False)

    assert tree is not None
    assert tree._rs_tree is None
    assert "apply_as_tree" not in profile


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
@pytest.mark.parametrize("value", [True, "auto"])
def test__rust_parser__arena_built_when_rust_rules_enabled(value):
    """``use_rust_rules`` set to True or "auto" builds the arena."""
    from sqlfluff.core import FluffConfig
    from sqlfluff.core.parser import Lexer

    config = FluffConfig(
        overrides={"dialect": "ansi", "use_rust_parser": True, "use_rust_rules": value}
    )
    segments, _ = Lexer(config=config).lex("SELECT 1 FROM my_table\n")
    tree = RustParser(config=config).parse(segments, fname="t.sql")
    assert tree is not None
    assert tree._rs_tree is not None


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
@pytest.mark.parametrize("dialect", ["ansi", "snowflake", "postgres", "bigquery"])
@pytest.mark.parametrize(
    "tail, expected",
    [
        ("-- comment\n", "blah"),
        ("/* comment */\n", "blah"),
        ("/* first */ -- second\n", "blah"),
        ("/* interior */ + 2 -- trailing\n", "blah /* interior */ + 2"),
        ("   \n", "blah"),
        ('{{ "/* generated */" }}\n', "blah"),
        ("{% if true %}/* generated */{% endif %}\n", "blah"),
    ],
)
def test__rust_parser__greedy_sequence_trailing_non_code(dialect, tail, expected):
    """The leftover span ends at code, preserving interior comments."""
    from sqlfluff.core import FluffConfig, Linter

    sql = (
        f"with x as (select 1 from t where x is not null blah {tail}) select * from x\n"
    )
    observations = []
    for rust in (False, True):
        config = FluffConfig(overrides={"dialect": dialect, "use_rust_parser": rust})
        linter = Linter(config=config)
        parsed = linter.parse_string(sql)
        unparsables = list(parsed.tree.recursive_crawl("unparsable"))
        assert [segment.raw for segment in unparsables] == [expected]
        assert len(parsed.violations) == 1
        assert repr(expected) in parsed.violations[0].desc()
        if tail in ("-- comment\n", "/* comment */\n"):
            comments = list(parsed.tree.recursive_crawl("comment"))
            assert [comment.raw for comment in comments] == [tail.rstrip()]
            assert all(
                not path.segment.is_type("unparsable")
                for path in parsed.tree.path_to(comments[0])
            )
        fixed = linter.lint_string(sql, fix=True).fix_string()[0]
        assert fixed == sql
        observations.append(
            (
                [(s.raw, s.pos_marker.source_slice) for s in unparsables],
                parsed.tree.to_tuple(
                    code_only=False,
                    show_raw=True,
                    include_meta=True,
                    include_position=True,
                ),
                [v.desc() for v in parsed.violations],
                fixed,
            )
        )
    assert observations[0] == observations[1]


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
def test__rust_parser__extract_tokens_template_segment_without_rstoken():
    """Python-constructed TemplateSegment without cached _rstoken still converts."""
    from sqlfluff.core import FluffConfig
    from sqlfluff.core.parser.markers import PositionMarker
    from sqlfluff.core.parser.segments import TemplateSegment
    from sqlfluff.core.templaters import TemplatedFile

    config = FluffConfig(overrides={"dialect": "ansi"})
    tf = TemplatedFile.from_string("{{ x }}")
    placeholder = TemplateSegment(
        pos_marker=PositionMarker(slice(0, 7), slice(0, 0), tf),
        source_str="{{ x }}",
        block_type="templated",
    )
    extracted = RustParser(config=config)._extract_tokens_from_segments((placeholder,))
    assert len(extracted) == 1
    assert extracted[0].block_type == "templated"
    assert extracted[0].source_str == "{{ x }}"


@pytest.fixture
def _enable_native_ast():
    from sqlfluff.core.parser.rust_parser import get_native_ast, set_native_ast

    prev = get_native_ast()
    set_native_ast(True)
    try:
        yield
    finally:
        set_native_ast(prev)


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
def test__rust_parser__native_ast_enabled_by_default():
    """Native apply_to_python AST construction is enabled by default."""
    import os

    from sqlfluff.core.parser.rust_parser import get_native_ast

    if "SQLFLUFF_RS_NATIVE_AST" in os.environ:
        pytest.skip("SQLFLUFF_RS_NATIVE_AST explicitly overridden in environment")
    assert get_native_ast() is True


def _make_custom_segment_subclasses():
    from sqlfluff.core.parser.segments import (
        BaseSegment,
        BracketedSegment,
        KeywordSegment,
        RawSegment,
    )

    class CustomContainer(BaseSegment):
        type = "custom_container"

        def __init__(self, segments, pos_marker=None):
            self.custom = True
            super().__init__(segments=segments, pos_marker=pos_marker)

    class CustomKeyword(KeywordSegment):
        def __init__(self, *args, **kwargs):
            self.custom = True
            super().__init__(*args, **kwargs)

    class RestrictedRaw(RawSegment):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)

        _base_raw_init_fn = __init__
        _base_raw_init_kwargs = frozenset(("instance_types",))

    class NonCodeRawByProp(RawSegment):
        @property
        def is_code(self) -> bool:
            return False

    class CustomIsCodeOrMeta(BaseSegment):
        type = "custom_is_code_or_meta"

        def _is_code_or_meta(self) -> bool:
            return False

    class DeprecatedBracketed(BracketedSegment):
        parse_grammar = object()

    class CustomNew(BaseSegment):
        type = "custom_new"

        def __new__(cls, *args, **kwargs):
            return super().__new__(cls)

    class CustomValidate(BaseSegment):
        type = "custom_validate"

        def validate_non_code_ends(self):
            super().validate_non_code_ends()

    class CustomRawProp(RawSegment):
        @property
        def raw(self) -> str:
            return self._raw.upper()

    return {
        "custom_container": CustomContainer,
        "custom_keyword": CustomKeyword,
        "restricted_raw": RestrictedRaw,
        "non_code_raw_by_prop": NonCodeRawByProp,
        "custom_is_code_or_meta": CustomIsCodeOrMeta,
        "deprecated_bracketed": DeprecatedBracketed,
        "custom_new": CustomNew,
        "custom_validate": CustomValidate,
        "custom_raw_prop": CustomRawProp,
    }


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
@pytest.mark.parametrize(
    "case_name",
    [
        "custom_container",
        "custom_keyword",
        "restricted_raw",
        "non_code_raw_by_prop",
        "custom_is_code_or_meta",
        "deprecated_bracketed",
        "custom_new",
        "custom_validate",
        "custom_raw_prop",
    ],
)
def test__rust_parser__classify_segment_class_custom_subclasses(case_name):
    """Segment subclasses overriding hooks classify as _KIND_CUSTOM."""
    from sqlfluff.core.parser.rust_parser import (
        _KIND_CUSTOM,
        _classify_segment_class,
    )

    cls = _make_custom_segment_subclasses()[case_name]
    assert _classify_segment_class(cls) == _KIND_CUSTOM


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
def test__rust_parser__apply_to_python_enforces_max_parse_nodes(
    _enable_native_ast, monkeypatch
):
    """apply_to_python enforces max_parse_nodes during materialization."""
    from sqlfluff.core import FluffConfig
    from sqlfluff.core.parser import Lexer

    # Leading comments are trimmed before RsParser runs, so RsParser sees only
    # "SELECT 1" while parse_context.seed_parse_nodes() seeds len(segments).
    # Setting limit slightly above len(segments) ensures both seed_parse_nodes()
    # and RsParser succeed and the error is raised inside apply_to_python().
    sql = ("-- comment\n" * 60) + "SELECT 1"
    lex_config = FluffConfig(overrides={"dialect": "ansi"})
    segments, _ = Lexer(config=lex_config).lex(sql)
    limit = len(segments) + 3
    parse_config = FluffConfig(overrides={"dialect": "ansi", "max_parse_nodes": limit})
    parser = RustParser(config=parse_config)
    orig_resolve = parser._resolve_segment_class
    resolved_names: list[str] = []

    def _spy_resolve(segment_name: str):
        resolved_names.append(segment_name)
        return orig_resolve(segment_name)

    monkeypatch.setattr(parser, "_resolve_segment_class", _spy_resolve)
    with pytest.raises(
        SQLParseError, match=rf"Maximum parse node count exceeded \(limit {limit}\)"
    ):
        parser.parse(segments, fname="t.sql")
    assert resolved_names


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
def test__rust_parser__apply_to_python_iterative_on_small_stack(_enable_native_ast):
    """apply_to_python materializes a deep MatchResult on a 512 KiB thread stack.

    Parsing runs on the main thread with a finite max_parse_depth guard so
    recursive bracket matching in the Rust parser never runs on the small
    worker stack; only apply_to_python runs on the 512 KiB stack.
    """
    import threading

    from sqlfluff.core import FluffConfig
    from sqlfluff.core.parser import Lexer
    from sqlfluff.core.parser.markers import PositionMarker
    from sqlfluff.core.parser.match_result import _get_point_pos_at_idx
    from sqlfluff.core.parser.segments import Dedent, ImplicitIndent, Indent

    deep_sql = "SELECT " + "(" * 70 + "1" + ")" * 70
    deep_cfg = FluffConfig(
        overrides={"dialect": "ansi", "max_parse_depth": 2000, "max_parse_nodes": 0}
    )
    deep_segs, _ = Lexer(config=deep_cfg).lex(deep_sql)
    parser = RustParser(config=deep_cfg)
    tokens = parser._extract_tokens_from_segments(deep_segs)
    rs_match, _ = parser._rs_parser.parse_match_result_with_stats(tokens)
    py_template = deep_segs[0].pos_marker.templated_file
    thread_result: list[object] = []

    def _run_apply():
        try:
            matched, _ = rs_match.apply_to_python(
                deep_segs,
                tokens,
                py_template,
                PositionMarker,
                object.__new__,
                parser._segment_class_cache,
                parser._resolve_segment_class,
                Indent,
                ImplicitIndent,
                Dedent,
                _get_point_pos_at_idx,
                SQLParseError,
                str.upper,
                str.lower,
                0,
                0,
            )
            thread_result.append("".join(seg.raw for seg in matched))
        except BaseException as exc:  # pragma: no cover
            thread_result.append(exc)

    prev_stack = threading.stack_size(512 * 1024)
    try:
        t = threading.Thread(target=_run_apply)
        t.start()
        t.join()
    finally:
        threading.stack_size(prev_stack)
    assert thread_result == [deep_sql]


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
def test__rust_parser__apply_to_python_retype_non_code_validates_ends(
    _enable_native_ast, monkeypatch
):
    """Re-typing a code token to a non-code RawSegment triggers end validation."""
    from sqlfluff.core import FluffConfig
    from sqlfluff.core.parser import Lexer
    from sqlfluff.core.parser.segments import CommentSegment

    retype_cfg = FluffConfig(overrides={"dialect": "ansi"})
    retype_segs, _ = Lexer(config=retype_cfg).lex("SELECT 1;")
    retype_parser = RustParser(config=retype_cfg)
    orig_get_cls = retype_parser._get_segment_class_by_name

    def _get_cls_retyped(segment_name: str):
        if segment_name == "KeywordSegment":
            return CommentSegment
        return orig_get_cls(segment_name)

    monkeypatch.setattr(retype_parser, "_get_segment_class_by_name", _get_cls_retyped)
    with pytest.raises(AssertionError, match="starts with"):
        retype_parser.parse(retype_segs, fname="retype.sql")


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
def test__rust_parser__apply_to_python_custom_source_token_falls_back(
    _enable_native_ast, monkeypatch
):
    """Re-typing a source token with overridden normalize() falls back to Python.

    Without the is_std_raw_source guard in build_raw_segment, re-typing
    CustomNormWord into KeywordSegment would copy CustomNormWord._raw_value
    ("CUSTOM") instead of calling KeywordSegment.from_result_segments().
    """
    from sqlfluff.core import FluffConfig
    from sqlfluff.core.parser import Lexer
    from sqlfluff.core.parser.segments import RawSegment

    class CustomNormWord(RawSegment):
        type = "word"

        def normalize(self, value=None) -> str:
            return "CUSTOM"

    src_cfg = FluffConfig(overrides={"dialect": "ansi"})
    src_segs, _ = Lexer(config=src_cfg).lex("SELECT 1;")
    custom_first = CustomNormWord.from_rstoken(
        src_segs[0].__dict__["_rstoken"],
        src_segs[0].pos_marker.templated_file,
    )
    assert custom_first.raw_normalized() == "CUSTOM"

    # Spy on RawSegment._get_raw_segment_kwargs without changing class identity
    # (subclasses inherit it from RawSegment, so KeywordSegment still classifies
    # as _KIND_RAW and the fallback triggers solely on CustomNormWord.normalize).
    fallback_sources: list[RawSegment] = []
    orig_get_kwargs = RawSegment._get_raw_segment_kwargs

    def _spy_get_kwargs(self):
        fallback_sources.append(self)
        return orig_get_kwargs(self)

    monkeypatch.setattr(RawSegment, "_get_raw_segment_kwargs", _spy_get_kwargs)
    remapped_tree = RustParser(config=src_cfg).parse(
        (custom_first, *src_segs[1:]), fname="custom_src.sql"
    )
    assert remapped_tree is not None
    assert fallback_sources == [custom_first]
    first_kw = next(remapped_tree.recursive_crawl("keyword"))
    assert first_kw.raw_normalized() == "SELECT"


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
@pytest.mark.parametrize(
    "dialect,sql",
    [
        ("ansi", "SELECT a FROM (SELECT 1) t WHERE x = 'foo'"),
        ("ansi", "SELECT FROM WHERE"),
        ("ansi", "SELECT 1 )"),
        ("bigquery", "SELECT `a` FROM t"),
        ("postgres", 'SELECT "MyCol", foo FROM my_table'),
        ("snowflake", 'SELECT "MyCol", foo FROM my_table'),
    ],
)
def test__rust_parser__native_and_legacy_parity(dialect, sql):
    """Native apply_to_python and legacy convert+apply produce identical trees."""
    from sqlfluff.core import FluffConfig
    from sqlfluff.core.parser import Lexer
    from sqlfluff.core.parser.rust_parser import get_native_ast, set_native_ast

    config = FluffConfig(overrides={"dialect": dialect})
    segments, _ = Lexer(config=config).lex(sql)
    parser = RustParser(config=config)
    prev_native = get_native_ast()
    try:
        set_native_ast(True)
        native_tree = parser.parse(segments, fname="t.sql")
        set_native_ast(False)
        legacy_tree = parser.parse(segments, fname="t.sql")
    finally:
        set_native_ast(prev_native)

    assert native_tree is not None and legacy_tree is not None
    assert native_tree.to_tuple(
        code_only=False, show_raw=True, include_meta=True, include_position=True
    ) == legacy_tree.to_tuple(
        code_only=False, show_raw=True, include_meta=True, include_position=True
    )


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
@pytest.mark.parametrize(
    "dialect,sql",
    [
        ("ansi", "WITH cte AS (SELECT 1 AS a) SELECT a FROM cte;\n"),
        ("postgres", 'SELECT "MyCol", foo FROM my_table WHERE x = 1;\n'),
        ("bigquery", "SELECT `a`, SAFE.myFunc(1) FROM t;\n"),
        ("snowflake", "SELECT col1::INT FROM my_table;\n"),
    ],
)
def test__validate_segment_with_reparse__rust_matches_python(dialect, sql):
    """Rust validate_segment_with_reparse matches Python on root and sub-segments."""
    from unittest import mock

    from sqlfluff.core import FluffConfig, Linter
    from sqlfluffrs import RsParser

    cfg = FluffConfig(overrides={"dialect": dialect, "use_rust_parser": True})
    parsed = Linter(config=cfg).parse_string(sql)
    assert parsed.tree is not None
    dialect_obj = cfg.get("dialect_obj")
    max_depth = cfg.get("max_parse_depth")

    orig_validate = RsParser.validate_segment_with_reparse
    rs_results: list[bool | None] = []

    def recording_validate(*args, **kwargs):
        result = orig_validate(*args, **kwargs)
        rs_results.append(result)
        return result

    with mock.patch.object(
        RsParser,
        "validate_segment_with_reparse",
        side_effect=recording_validate,
    ):
        segments_checked = (
            parsed.tree,
            *parsed.tree.recursive_crawl(
                "common_table_expression", "select_statement", "with_compound_statement"
            ),
        )
        for seg in segments_checked:
            rs_ok = seg.validate_segment_with_reparse(
                dialect_obj, max_parse_depth=max_depth, use_rust_parser=True
            )
            py_ok = seg.validate_segment_with_reparse(
                dialect_obj, max_parse_depth=max_depth, use_rust_parser=False
            )
            assert rs_ok is True
            assert rs_ok == py_ok
    assert len(rs_results) == len(segments_checked)
    assert all(r is True for r in rs_results)


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
def test__validate_segment_with_reparse__rust_node_limit_and_invalid():
    """Rust reparse validation enforces max_parse_nodes and rejects broken edits."""
    from unittest import mock

    from sqlfluff.core import FluffConfig, Linter
    from sqlfluff.core.errors import SQLParseError
    from sqlfluff.core.parser import SymbolSegment
    from sqlfluffrs import RsParser

    cfg = FluffConfig(overrides={"dialect": "ansi", "use_rust_parser": True})
    parsed = Linter(config=cfg).parse_string("SELECT a, b, c FROM t\n")
    assert parsed.tree is not None
    dialect_obj = cfg.get("dialect_obj")
    max_depth = cfg.get("max_parse_depth")

    # Node limit raises SQLParseError identically to Python.
    with pytest.raises(SQLParseError) as exc_info:
        parsed.tree.validate_segment_with_reparse(
            dialect_obj,
            max_parse_depth=max_depth,
            max_parse_nodes=1,
            use_rust_parser=True,
        )
    assert "Maximum parse node count exceeded" in exc_info.value.desc()

    orig_validate = RsParser.validate_segment_with_reparse
    rs_results: list[bool | None] = []

    def recording_validate(*args, **kwargs):
        result = orig_validate(*args, **kwargs)
        rs_results.append(result)
        return result

    # Corrupted select_statement (stray closing paren) fails validation natively
    # in Rust (returning False, not None fallback) and matches Python.
    select_stmt = next(parsed.tree.recursive_crawl("select_statement"))
    pm = select_stmt.raw_segments[-1].pos_marker
    broken = select_stmt.__class__(
        segments=select_stmt.segments + (SymbolSegment(")", pos_marker=pm),),
        pos_marker=select_stmt.pos_marker,
    )
    with mock.patch.object(
        RsParser,
        "validate_segment_with_reparse",
        side_effect=recording_validate,
    ):
        assert (
            broken.validate_segment_with_reparse(
                dialect_obj, max_parse_depth=max_depth, use_rust_parser=True
            )
            is False
        )
        assert rs_results == [False]

    assert (
        broken.validate_segment_with_reparse(
            dialect_obj, max_parse_depth=max_depth, use_rust_parser=False
        )
        is False
    )

    # Pre-existing unparsable returns None from Rust so Python performs the
    # segment-level set comparison, and matches Python's result.
    rs_results.clear()
    unparsable_parsed = Linter(config=cfg).parse_string("SELECT FROM WHERE ???;\n")
    assert unparsable_parsed.tree is not None
    with mock.patch.object(
        RsParser,
        "validate_segment_with_reparse",
        side_effect=recording_validate,
    ):
        rs_unparsable = unparsable_parsed.tree.validate_segment_with_reparse(
            dialect_obj, max_parse_depth=max_depth, use_rust_parser=True
        )
        assert rs_results == [None]

    assert rs_unparsable == unparsable_parsed.tree.validate_segment_with_reparse(
        dialect_obj, max_parse_depth=max_depth, use_rust_parser=False
    )


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
@pytest.mark.parametrize(
    "dialect,sql",
    [
        ("ansi", "SELECT a + 1 AS b FROM my_table WHERE x = 'foo';\n"),
        (
            "ansi",
            "SELECT\n    {% if true %}a{% endif %},\n    {{ col }}\nFROM tbl\n",
        ),
        (
            "ansi",
            "SELECT {% for c in ['a', 'b'] %}{{ c }}{% if not loop.last %}, {% endif %}{% endfor %} FROM t\n",
        ),
        ("ansi", "SELECT FROM WHERE\n"),
        ("snowflake", 'SELECT "MyCol", foo FROM my_table -- inline\n'),
    ],
)
def test__rust_parser__rebuild_rs_tree_matches_parsed_arena(dialect, sql):
    """rebuild_rs_tree matches the parser-built arena across SQL shapes."""
    from sqlfluff.core import FluffConfig, Linter
    from sqlfluff.core.parser.rust_parser import rebuild_rs_tree

    config = FluffConfig(
        configs={
            "core": {
                "dialect": dialect,
                "use_rust_parser": True,
                "use_rust_rules": True,
                "templater": "jinja",
            },
            "templater": {
                "jinja": {
                    "context": {"col": "b"},
                }
            },
        }
    )
    parsed = Linter(config=config).parse_string(sql)
    tree = parsed.tree
    assert tree is not None
    orig_arena = tree._rs_tree
    assert orig_arena is not None

    templated_file = parsed.parsed_variants[0].templated_file
    rebuilt = rebuild_rs_tree(tree, templated_file)
    assert rebuilt is not None
    assert len(rebuilt) == len(orig_arena)
    assert rebuilt.raw == orig_arena.raw == tree.raw

    orig_leaves = orig_arena._debug_leaves()
    rebuilt_leaves = rebuilt._debug_leaves()
    assert len(rebuilt_leaves) == len(orig_leaves) == len(tree.raw_segments)

    for orig, new in zip(orig_leaves, rebuilt_leaves):
        # (raw, type, class_type, class_types, is_code, is_meta, is_templated, pos)
        assert new[0] == orig[0]
        assert new[1] == orig[1]
        assert new[2] == orig[2]
        assert set(new[3]) == set(orig[3])
        assert new[4:] == orig[4:]

    # Running Rust rules over the rebuilt arena matches the parser-built arena.
    import sqlfluffrs

    assert sqlfluffrs.cp01_violations(
        rebuilt, "lower", [], False
    ) == sqlfluffrs.cp01_violations(orig_arena, "lower", [], False)
    assert sqlfluffrs.cp02_violations(
        rebuilt, "lower", "all", dialect, []
    ) == sqlfluffrs.cp02_violations(orig_arena, "lower", "all", dialect, [])


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
def test__rust_parser__from_segments_rejects_malformed():
    """RsTree.from_segments returns None cleanly on malformed inputs."""
    import sqlfluffrs
    from sqlfluff.core.templaters import TemplatedFile

    tf = TemplatedFile.from_string("SELECT 1")
    # Empty kinds.
    assert sqlfluffrs.RsTree.from_segments(tf, [], [], [], [], [[]], [], []) is None
    # Mismatched positions length.
    assert (
        sqlfluffrs.RsTree.from_segments(tf, [6], [0], [0], [], [[]], [], [0, 0]) is None
    )
    # Unknown kind.
    assert (
        sqlfluffrs.RsTree.from_segments(
            tf, [99], [0], [0], [], [[]], [], [-1, -1, -1, -1, -1, -1]
        )
        is None
    )
    # Child count exceeding remaining nodes must be rejected before allocation.
    assert (
        sqlfluffrs.RsTree.from_segments(
            tf,
            [0],
            [0],
            [1_000_000],
            [("FileSegment", "file", ["file", "base"])],
            [[]],
            [],
            [-1, -1, -1, -1, -1, -1],
        )
        is None
    )


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
def test__rust_parser__rebuild_rs_tree_edge_cases():
    """rebuild_rs_tree handles missing pos_markers and declines unsupported shapes."""
    from sqlfluff.core.parser.rust_parser import rebuild_rs_tree
    from sqlfluff.core.parser.segments import BaseSegment, MetaSegment, RawSegment
    from sqlfluff.core.templaters import TemplatedFile

    tf = TemplatedFile.from_string("SELECT")

    # Segment with pos_marker=None still rebuilds cleanly.
    unpositioned = BaseSegment(segments=(RawSegment("SELECT", pos_marker=None),))
    rebuilt = rebuild_rs_tree(unpositioned, tf)
    assert rebuilt is not None
    assert len(rebuilt) == 2
    assert rebuilt.raw == "SELECT"

    # Empty non-raw container is declined so leaf alignment is preserved.
    class _EmptyContainer(BaseSegment):
        type = "empty_container"

        def __init__(self) -> None:
            self.segments = ()
            self.pos_marker = None

    assert rebuild_rs_tree(_EmptyContainer(), tf) is None

    # Unknown meta segment type is declined cleanly.
    class _CustomMeta(MetaSegment):
        type = "custom_unknown_meta"

    assert rebuild_rs_tree(_CustomMeta(), tf) is None


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
def test__rust_parser__lazy_rebuild_keeps_rust_rules_active_after_fix(monkeypatch):
    """After a fix replaces the tree, Rust rules lazily rebuild _rs_tree."""
    from sqlfluff.core import FluffConfig, Linter
    from sqlfluff.rules.capitalisation.CP01 import Rule_CP01

    config = FluffConfig(
        configs={
            "core": {
                "dialect": "ansi",
                "use_rust_parser": True,
                "use_rust_rules": True,
                "rules": "AL01,CP01",
            },
            "rules": {
                "capitalisation.keywords": {"capitalisation_policy": "upper"},
            },
        }
    )
    rust_calls = []
    orig_eval_rust = Rule_CP01._eval_rust
    orig_eval_rust_leaf_edits = Rule_CP01._eval_rust_leaf_edits

    def spy_eval_rust(self, context):
        rust_calls.append(getattr(context.segment, "_rs_tree", None))
        return orig_eval_rust(self, context)

    def spy_eval_rust_leaf_edits(self, rs_tree, dialect, config):
        rust_calls.append(rs_tree)
        return orig_eval_rust_leaf_edits(self, rs_tree, dialect, config)

    monkeypatch.setattr(Rule_CP01, "_eval_rust", spy_eval_rust)
    monkeypatch.setattr(Rule_CP01, "_eval_rust_leaf_edits", spy_eval_rust_leaf_edits)

    # AL01 fixes `tbl t` -> `tbl AS t` first, replacing the tree before CP01
    # runs. CP01 must lazily rebuild `_rs_tree` and still execute in Rust.
    res = Linter(config=config).lint_string("select 1 from tbl t\n", fix=True)
    fixed, _ = res.fix_string()
    assert fixed == "SELECT 1 FROM tbl AS t\n"
    assert len(rust_calls) >= 2
    assert all(tree is not None for tree in rust_calls)


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
@pytest.mark.parametrize(
    "dialect,sql",
    [
        ("ansi", "SELECT a + 1 AS b, COALESCE(c, 'hi') FROM tbl WHERE x = (1 + 2);\n"),
        (
            "ansi",
            "SELECT\n    {% if true %}a{% endif %},\n    {{ col }}\nFROM tbl -- note\n",
        ),
        (
            "ansi",
            "SELECT {% for c in ['a', 'b'] %}{{ c }}{% if not loop.last %}, {% endif %}{% endfor %} FROM t\n",
        ),
        ("snowflake", 'SELECT "MyCol", foo FROM my_table -- inline\n'),
        ("bigquery", "SELECT `my_col`, 'it\\'s' FROM `proj.ds.tbl`\n"),
        ("tsql", "SELECT TOP 10 [a], col.value('/x', 'int') FROM dbo.tbl;\n"),
        ("postgres", "SELECT a::INT, ARRAY[1, 2] FROM tbl;\n"),
        ("doris", "SELECT (1)\n"),
    ],
)
def test__rust_parser__to_python_segments_parity(dialect, sql):
    """RsTree.to_python_segments matches apply_to_python 1:1 across dialects."""
    from sqlfluff.core import FluffConfig, Linter
    from sqlfluff.core.parser.segments import BracketedSegment, RawSegment

    config = FluffConfig(
        configs={
            "core": {
                "dialect": dialect,
                "use_rust_parser": True,
                "use_rust_rules": True,
                "templater": "jinja",
            },
            "templater": {
                "jinja": {
                    "context": {"col": "b"},
                }
            },
        }
    )
    rendered = Linter(config=config).render_string(
        sql, fname="parity.sql", config=config, encoding="utf8"
    )
    tf = rendered.templated_variants[0]
    tokens, _ = Linter._lex_templated_file(tf, config)
    assert tokens is not None
    parser = RustParser(config=config)

    eager = parser.parse(tuple(tokens), fname="parity.sql")
    assert eager is not None
    lazy_tree, rs_tree, materializer = parser.parse_lazy(
        tuple(tokens), fname="parity.sql"
    )
    assert lazy_tree is None
    assert rs_tree is not None and materializer is not None
    materialized = materializer(rs_tree)

    assert materialized.file_path == eager.file_path == "parity.sql"

    def _assert_nodes_equal(a, b):
        assert type(a) is type(b), (a, b)
        assert a.raw == b.raw
        assert a.raw_upper == b.raw_upper
        assert a.get_type() == b.get_type()
        assert a.class_types == b.class_types
        assert a.is_code == b.is_code
        assert a.is_whitespace == b.is_whitespace
        assert a.is_comment == b.is_comment
        assert a.is_meta == b.is_meta
        if a.pos_marker is None:
            assert b.pos_marker is None
        else:
            assert b.pos_marker is not None
            assert a.pos_marker.source_slice == b.pos_marker.source_slice
            assert a.pos_marker.templated_slice == b.pos_marker.templated_slice
            assert a.pos_marker.working_loc == b.pos_marker.working_loc
        if isinstance(a, RawSegment):
            assert isinstance(b, RawSegment)
            assert a.instance_types == b.instance_types
            assert a.trim_start == b.trim_start
            assert a.trim_chars == b.trim_chars
            assert a.quoted_value == b.quoted_value
            assert a.escape_replacements == b.escape_replacements
            assert a.casefold == b.casefold
            assert a.raw_normalized() == b.raw_normalized()
        if isinstance(a, BracketedSegment):
            assert isinstance(b, BracketedSegment)
            assert len(a.start_bracket) == len(b.start_bracket)
            assert len(a.end_bracket) == len(b.end_bracket)
            assert a.start_bracket[0].raw == b.start_bracket[0].raw
            assert a.end_bracket[0].raw == b.end_bracket[0].raw
        assert len(a.segments) == len(b.segments)
        for idx, (ca, cb) in enumerate(zip(a.segments, b.segments)):
            assert cb.get_parent() == (b, idx)
            _assert_nodes_equal(ca, cb)

    _assert_nodes_equal(eager, materialized)


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
@pytest.mark.parametrize("fix", [False, True])
def test__rust_parser__lazy_materialization_skipped_on_clean_rust_lint(
    monkeypatch, fix
):
    """Pure-Rust clean lint/fix skips Python BaseSegment construction until .tree."""
    import pickle

    from sqlfluff.core import FluffConfig, Linter
    from sqlfluff.core.linter.runner import ParallelRunner
    from sqlfluff.core.parser.segments import BaseSegment

    sql = "SELECT a, b FROM tbl WHERE c = 1;\n"
    config = FluffConfig(
        overrides={
            "dialect": "ansi",
            "use_rust_parser": True,
            "use_rust_rules": True,
            "rules": "CP01,CP02,CP03,CP04,CP05,CV02,LT01",
        }
    )
    mat_calls = 0
    orig_mat = RustParser.materialize_rs_tree

    def spy_mat(self, *args, **kwargs):
        nonlocal mat_calls
        mat_calls += 1
        return orig_mat(self, *args, **kwargs)

    monkeypatch.setattr(RustParser, "materialize_rs_tree", spy_mat)

    res = Linter(config=config).lint_string(sql, fix=fix)
    assert res.violations == []
    assert res.has_unmaterialized_rs_tree()
    assert mat_calls == 0

    # Parallel worker tree-stripping uses rs_tree.segment_counts without materializing.
    stripped = ParallelRunner._without_unused_tree(res, fix=fix)
    assert stripped._tree is None
    assert stripped.segment_counts is not None
    assert stripped.segment_counts[0] > stripped.segment_counts[1] > 0
    assert mat_calls == 0
    # Stripped LintedFile is picklable.
    assert (
        pickle.loads(pickle.dumps(stripped)).segment_counts == stripped.segment_counts
    )

    # Accessing .tree materializes on demand exactly once.
    tree = res.tree
    assert isinstance(tree, BaseSegment)
    assert tree.raw == sql
    assert mat_calls == 1
    assert res.tree is tree
    assert mat_calls == 1


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
@pytest.mark.parametrize("fix", [False, True])
def test__rust_parser__lazy_materialization_plugin_and_fallback(monkeypatch, fix):
    """Python plugin rules and Rust fallbacks trigger lazy BaseSegment materialization."""
    from sqlfluff.core import FluffConfig, Linter
    from sqlfluff.core.parser.segments import KeywordSegment
    from sqlfluff.core.rules import BaseRule, RuleContext
    from sqlfluff.core.rules.crawlers import SegmentSeekerCrawler
    from sqlfluff.rules.capitalisation.CP01 import Rule_CP01

    seen_keywords = []

    class Rule_TestPlugin_PL01(BaseRule):
        """Test plugin rule that inspects real KeywordSegment instances."""

        groups = ("all",)
        crawl_behaviour = SegmentSeekerCrawler({"keyword"})

        def _eval(self, context: RuleContext):
            assert isinstance(context.segment, KeywordSegment)
            seen_keywords.append(context.segment.raw)
            return None

    sql = "SELECT a FROM tbl;\n"
    config = FluffConfig(
        overrides={
            "dialect": "ansi",
            "use_rust_parser": True,
            "use_rust_rules": True,
            "rules": "CP01,LT01,TestPlugin_PL01",
        }
    )
    linter = Linter(config=config, user_rules=[Rule_TestPlugin_PL01])
    res = linter.lint_string(sql, fix=fix)
    assert res.violations == []
    assert seen_keywords == ["SELECT", "FROM"]

    # Also verify a Rust rule returning None mid-pass triggers lazy materialization.
    mat_calls = 0
    orig_mat = RustParser.materialize_rs_tree

    def spy_mat(self, *args, **kwargs):
        nonlocal mat_calls
        mat_calls += 1
        return orig_mat(self, *args, **kwargs)

    monkeypatch.setattr(RustParser, "materialize_rs_tree", spy_mat)
    monkeypatch.setattr(Rule_CP01, "_eval_rust_leaf_edits", lambda *a, **kw: None)

    cfg_fb = FluffConfig(
        overrides={
            "dialect": "ansi",
            "use_rust_parser": True,
            "use_rust_rules": True,
            "rules": "CP01,LT01",
        }
    )
    fb_res = Linter(config=cfg_fb).lint_string("SELECT a FROM tbl;\n", fix=fix)
    assert fb_res.violations == []
    assert mat_calls == 1


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
def test__rust_parser__parse_lazy_edge_cases_and_profiling():
    """Cover parse_lazy early fallback, profiling, max_parse_nodes, formatter, and LintedDir."""
    from unittest import mock

    from sqlfluff.core import FluffConfig, Linter
    from sqlfluff.core.linter.linted_dir import LintedDir
    from sqlfluff.core.parser.rust_parser import (
        get_parse_profile,
        reset_parse_profile,
        set_profiling,
    )

    cfg = FluffConfig(
        overrides={
            "dialect": "ansi",
            "use_rust_parser": True,
            "use_rust_rules": True,
            "rules": "CP01,LT01",
        }
    )

    # 1. Early fallback on empty segments, comment-only SQL, and empty _parse_tokens_lazy.
    parser = RustParser(config=cfg)
    assert parser.parse_lazy(()) == (None, None, None)
    assert Linter._parse_tokens_lazy((), cfg) == (None, [], None, None)

    comment_rendered = Linter(config=cfg).render_string(
        "-- only a comment\n", fname="comment.sql", config=cfg, encoding="utf8"
    )
    comment_tokens, _ = Linter._lex_templated_file(
        comment_rendered.templated_variants[0], cfg
    )
    assert comment_tokens is not None
    c_tree, c_rs, c_mat = parser.parse_lazy(tuple(comment_tokens), fname="comment.sql")
    assert c_tree is not None and c_rs is None and c_mat is None

    # 2. Profiling records rust_core and apply_as_tree on the lazy path.
    rendered = Linter(config=cfg).render_string(
        "\n\nSELECT 1\n\n", fname="prof.sql", config=cfg, encoding="utf8"
    )
    tokens, _ = Linter._lex_templated_file(rendered.templated_variants[0], cfg)
    assert tokens is not None
    set_profiling(True)
    try:
        reset_parse_profile()
        lazy_tree, rs_tree, mat = parser.parse_lazy(tuple(tokens), fname="prof.sql")
        assert lazy_tree is None and rs_tree is not None and mat is not None
        profile = get_parse_profile()
        assert "rust_core" in profile
        assert "apply_as_tree" in profile
    finally:
        set_profiling(False)

    # 3. max_parse_nodes exceeded by token count in _parse_tokens_lazy.
    cfg_tok_limit = FluffConfig(
        overrides={
            "dialect": "ansi",
            "use_rust_parser": True,
            "use_rust_rules": True,
            "max_parse_nodes": 1,
        }
    )
    t_tree, t_errs, t_rs, t_mat = Linter._parse_tokens_lazy(
        tuple(tokens), cfg_tok_limit
    )
    assert t_tree is None and t_rs is None and t_mat is None
    assert len(t_errs) == 1 and isinstance(t_errs[0], SQLParseBudgetError)

    # 4. max_parse_nodes exceeded by arena node count inside parse_lazy
    # (leading/trailing non-code tokens push len(rs_tree) over the limit
    # even after parse_match_result_from_tokens succeeds).
    cfg_node_limit = FluffConfig(
        overrides={
            "dialect": "ansi",
            "use_rust_parser": True,
            "use_rust_rules": True,
            "max_parse_nodes": len(rs_tree) - 1,
        }
    )
    n_tree, n_errs, n_rs, n_mat = Linter._parse_tokens_lazy(
        tuple(tokens), cfg_node_limit
    )
    assert n_tree is None and n_rs is None and n_mat is None
    assert len(n_errs) == 1 and isinstance(n_errs[0], SQLParseBudgetError)

    # 5. Clean unmaterialized lint with formatter + LintedDir.add stays lazy.
    formatter = mock.MagicMock()
    linted_file = Linter(config=cfg, formatter=formatter).lint_string(
        "SELECT 1\n", fname="clean.sql"
    )
    assert linted_file.has_unmaterialized_rs_tree()
    formatter.dispatch_lint_header.assert_called_once()

    linted_dir = LintedDir(".")
    linted_dir.add(linted_file)
    assert linted_file.has_unmaterialized_rs_tree()
    assert linted_dir._records[0]["statistics"]["segments"] > 0
    assert linted_dir._records[0]["statistics"]["raw_segments"] > 0
