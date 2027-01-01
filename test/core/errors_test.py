"""Tests pickling and unpickling of errors."""

import copy
import pickle

import pytest

from sqlfluff.core import FluffConfig, Linter
from sqlfluff.core.errors import (
    SQLBaseError,
    SQLLexError,
    SQLLintError,
    SQLParseBudgetError,
    SQLParseError,
    _SQLRuleError,
)
from sqlfluff.core.parser import (
    Lexer,
    PositionMarker,
    RawSegment,
    WhitespaceSegment,
)
from sqlfluff.core.parser.context import ParseContext
from sqlfluff.core.parser.rust_parser import _HAS_RUST_PARSER
from sqlfluff.core.rules import BaseRule, LintFix
from sqlfluff.core.templaters import TemplatedFile
from sqlfluff.core.templaters.base import RawFileSlice, TemplatedFileSlice


class Rule_T078(BaseRule):
    """A dummy rule."""

    groups = ("all",)

    def _eval(self, context):
        pass


@pytest.mark.parametrize("error_class", [SQLParseError, SQLLintError])
@pytest.mark.parametrize("slice_type", ["literal", "templated"])
@pytest.mark.parametrize("source_slice", [slice(2, 7), slice(2, 2)])
def test__error_source_positions(error_class, slice_type, source_slice):
    """Serialize source coordinates regardless of whether a span is literal."""
    source = "a\nbc\ndef"
    template = TemplatedFile(
        source,
        fname="<string>",
        sliced_file=[TemplatedFileSlice(slice_type, slice(0, 8), slice(0, 8))],
        raw_sliced=[RawFileSlice(source, slice_type, 0)],
    )
    segment = RawSegment(
        source[source_slice], PositionMarker(source_slice, source_slice, template)
    )
    kwargs = {"rule": Rule_T078} if error_class is SQLLintError else {}
    result = error_class("Foo", segment=segment, **kwargs).to_dict()
    expected = {
        "start_line_no": 2,
        "start_line_pos": 1,
        "start_file_pos": 2,
        "end_line_no": 3 if source_slice.stop == 7 else 2,
        "end_line_pos": 3 if source_slice.stop == 7 else 1,
        "end_file_pos": source_slice.stop,
    }
    assert {key: result[key] for key in expected} == expected


@pytest.mark.parametrize(
    "sql,end_file_pos",
    [("SELECT foo", 10), ("SELECT {{ 'foo' }}", 18)],
)
def test__lint_error_source_positions_with_fix(sql, end_file_pos):
    """A single insertion fix must not replace the diagnostic's source span."""
    parsed = Linter(dialect="ansi").parse_string(sql)
    assert parsed.tree
    segment = next(parsed.tree.recursive_crawl("column_reference"))
    fix = LintFix.create_before(segment, [WhitespaceSegment()])
    result = SQLLintError("Foo", segment=segment, rule=Rule_T078, fixes=[fix]).to_dict()
    expected = {
        "start_line_no": 1,
        "start_line_pos": 8,
        "start_file_pos": 7,
        "end_line_no": 1,
        "end_line_pos": end_file_pos + 1,
        "end_file_pos": end_file_pos,
    }
    assert {key: result[key] for key in expected} == expected
    assert result["fixes"] == [
        {
            "type": "create_before",
            "edit": " ",
            "start_line_no": 1,
            "start_line_pos": 8,
            "start_file_pos": 7,
            "end_line_no": 1,
            "end_line_pos": 8,
            "end_file_pos": 7,
        }
    ]


def test__parse_error_without_segment_positions():
    """Errors without a source segment retain their supplied start position."""
    result = SQLParseError("Foo", line_no=2, line_pos=3).to_dict()
    assert result["start_line_no"] == 2
    assert result["start_line_pos"] == 3
    assert "start_file_pos" not in result
    assert "end_line_no" not in result
    assert "end_line_pos" not in result
    assert "end_file_pos" not in result


def test__parse_error_from_rs_parse_error_empty_segments():
    """An RsParseError with no segments does not raise IndexError."""

    class FakeRsParseError(Exception):
        pos = 0

    result = SQLParseError.from_rs_parse_error(FakeRsParseError("Bad SQL"), ())
    assert result.description == "Bad SQL"
    assert result.segment is None


@pytest.mark.parametrize("pos", [-1, 1])
def test__parse_error_from_rs_parse_error_out_of_range_pos(pos):
    """Out-of-range RsParseError positions leave the segment unset."""
    template = TemplatedFile.from_string("SELECT")
    segment = RawSegment("SELECT", PositionMarker(slice(0, 6), slice(0, 6), template))

    class FakeRsParseError(Exception):
        pass

    error = FakeRsParseError("Bad SQL")
    error.pos = pos
    result = SQLParseError.from_rs_parse_error(error, (segment,))
    assert result.description == "Bad SQL"
    assert result.segment is None


def assert_pickle_robust(err: SQLBaseError):
    """Test that the class remains the same through copying and pickling."""
    # First try copying (and make sure they still compare equal)
    err_copy = copy.copy(err)
    assert err_copy == err
    # Then try picking (and make sure they also still compare equal)
    pickled = pickle.dumps(err)
    pickle_copy = pickle.loads(pickled)
    assert pickle_copy == err


@pytest.mark.parametrize(
    "ignore",
    [True, False],
)
def test__lex_error_pickle(ignore):
    """Test lexing error pickling."""
    template = TemplatedFile.from_string("foobar")
    err = SQLLexError("Foo", pos=PositionMarker(slice(0, 6), slice(0, 6), template))
    # Set ignore to true if configured.
    # NOTE: This not copying was one of the reasons for this test.
    err.ignore = ignore
    assert_pickle_robust(err)


@pytest.mark.parametrize(
    "ignore",
    [True, False],
)
def test__parse_error_pickle(ignore):
    """Test parse error pickling."""
    template = TemplatedFile.from_string("foobar")
    segment = RawSegment("foobar", PositionMarker(slice(0, 6), slice(0, 6), template))
    err = SQLParseError("Foo", segment=segment)
    # Set ignore to true if configured.
    # NOTE: This not copying was one of the reasons for this test.
    err.ignore = ignore
    assert_pickle_robust(err)


@pytest.mark.parametrize(
    "ignore",
    [True, False],
)
@pytest.mark.parametrize("error_class", [SQLLintError, _SQLRuleError])
@pytest.mark.parametrize(
    "defer_to_fix",
    [True, False],
)
def test__lint_error_pickle(ignore, error_class, defer_to_fix):
    """Test lint error pickling."""
    template = TemplatedFile.from_string("foobar")
    segment = RawSegment("foobar", PositionMarker(slice(0, 6), slice(0, 6), template))
    err = error_class("Foo", segment=segment, rule=Rule_T078, defer_to_fix=defer_to_fix)
    # Set ignore to true if configured.
    # NOTE: This not copying was one of the reasons for this test.
    err.ignore = ignore
    assert_pickle_robust(err)


def test__parse_budget_error_not_ignored_by_parsing():
    """SQLParseBudgetError is a SQLParseError subclass not hidden by ignore=parsing."""
    err = SQLParseBudgetError("Maximum parse node count exceeded (limit 10).")
    assert isinstance(err, SQLParseError)
    assert err._identifier == "parse_budget"
    err.ignore_if_in(["parsing"])
    assert err.ignore is False
    assert_pickle_robust(err)


def test__parse_budget_limits_raise_budget_error():
    """ParseContext node and depth limits raise SQLParseBudgetError."""
    ctx_nodes = ParseContext(dialect=None, max_parse_depth=0, max_parse_nodes=2)
    with pytest.raises(SQLParseBudgetError):
        ctx_nodes.increment_parse_nodes(3)

    ctx_depth = ParseContext(dialect=None, max_parse_depth=1, max_parse_nodes=0)
    with ctx_depth.deeper_match(name="outer"):
        with pytest.raises(SQLParseBudgetError):
            with ctx_depth.deeper_match(name="inner"):
                pass


def test__linter_surfaces_parse_budget_error_with_ignore_parsing():
    """Linter surfaces SQLParseBudgetError even when ignore=parsing is configured."""
    cfg = FluffConfig(
        overrides={"dialect": "ansi", "ignore": "parsing", "max_parse_nodes": 5}
    )
    linter = Linter(config=cfg)
    sql = "SELECT " + ", ".join(str(i) for i in range(40)) + " FROM tbl"
    result = linter.lint_string(sql)
    budget_errors = [v for v in result.violations if isinstance(v, SQLParseBudgetError)]
    assert budget_errors
    assert all(not v.ignore for v in budget_errors)

    # Depth budget exhaustion also surfaces SQLParseBudgetError under ignore=parsing
    cfg_depth = FluffConfig(
        overrides={"dialect": "ansi", "ignore": "parsing", "max_parse_depth": 2}
    )
    res_depth = Linter(config=cfg_depth).lint_string("SELECT (((1)))")
    depth_errors = [
        v for v in res_depth.violations if isinstance(v, SQLParseBudgetError)
    ]
    assert depth_errors
    assert all(not v.ignore for v in depth_errors)

    # Normal syntax errors still respect ignore=parsing
    cfg_norm = FluffConfig(overrides={"dialect": "ansi", "ignore": "parsing"})
    linter_norm = Linter(config=cfg_norm)
    res_norm = linter_norm.lint_string("SELECT FROM WHERE")
    norm_parse_errors = [
        v
        for v in res_norm.violations
        if isinstance(v, SQLParseError) and not isinstance(v, SQLParseBudgetError)
    ]
    assert norm_parse_errors
    assert all(v.ignore for v in norm_parse_errors)


def test__parse_budget_error_ignored_by_parse_budget():
    """The parse_budget ignore category hides SQLParseBudgetError."""
    err = SQLParseBudgetError("Maximum parse node count exceeded (limit 10).")
    err.ignore_if_in(["parse_budget"])
    assert err.ignore is True


@pytest.mark.parametrize(
    "use_rust_parser,use_rust_rules",
    [
        (False, False),
        pytest.param(
            True,
            False,
            marks=pytest.mark.skipif(not _HAS_RUST_PARSER, reason="No Rust parser"),
        ),
        pytest.param(
            True,
            True,
            marks=pytest.mark.skipif(not _HAS_RUST_PARSER, reason="No Rust parser"),
        ),
    ],
)
@pytest.mark.parametrize("ignore,hidden", [("parsing", False), ("parse_budget", True)])
def test__linter_parse_budget_error_from_parser(
    use_rust_parser, use_rust_rules, ignore, hidden
):
    """The node limit works past the token count check, in each parser."""
    sql = "SELECT a, b, c FROM tbl\n"
    max_parse_nodes = 25
    config = FluffConfig(
        overrides={
            "dialect": "ansi",
            "ignore": ignore,
            "max_parse_nodes": max_parse_nodes,
            "use_rust_parser": use_rust_parser,
            "use_rust_rules": use_rust_rules,
        }
    )
    # Few enough tokens to get past the check which runs before parsing.
    tokens, _ = Lexer(config=config).lex(sql)
    assert len(tokens) < max_parse_nodes

    violations = Linter(config=config).lint_string(sql).violations
    budget_errors = [v for v in violations if isinstance(v, SQLParseBudgetError)]
    assert len(budget_errors) == 1
    assert budget_errors[0].ignore is hidden


def test__parse_budget_error__python_parser_keeps_type_and_position():
    """The linter keeps the error class when it adds a missing position."""
    config = FluffConfig(
        overrides={
            "dialect": "ansi",
            "use_rust_parser": False,
            "max_parse_depth": 5,
            "ignore": "parsing",
        }
    )
    violations = Linter(config=config).lint_string("SELECT 1\n").violations
    budget_errors = [v for v in violations if isinstance(v, SQLParseBudgetError)]
    assert len(budget_errors) == 1
    assert budget_errors[0].segment is not None
    assert not budget_errors[0].ignore


class _SevenArgLintError(SQLLintError):
    """A subclass which keeps the seven argument __init__ of older versions."""

    def __init__(
        self,
        description,
        segment,
        rule,
        fixes=None,
        ignore=False,
        fatal=False,
        warning=None,
    ):
        super().__init__(description, segment, rule, fixes, ignore, fatal, warning)


def test__lint_error_pickle_seven_arg_subclass():
    """Test that a subclass with the older __init__ still unpickles."""
    template = TemplatedFile.from_string("foobar")
    segment = RawSegment("foobar", PositionMarker(slice(0, 6), slice(0, 6), template))
    err = _SevenArgLintError("Foo", segment=segment, rule=Rule_T078)
    assert_pickle_robust(err)


def test__lint_error_strip_for_ipc():
    """strip_for_ipc() preserves metadata/to_dict() while dropping heavy AST objects."""
    from sqlfluff.core.errors import (
        _SerializedAnchor,
        _SerializedLintFix,
        _SerializedRule,
    )

    cfg = FluffConfig(overrides={"dialect": "ansi", "rules": "CP01"})
    result = Linter(config=cfg).lint_string("SELECT a from b\n")
    lint_errors = [v for v in result.violations if isinstance(v, SQLLintError)]
    assert len(lint_errors) == 1
    orig = lint_errors[0]

    stripped = orig.strip_for_ipc()
    assert isinstance(stripped.segment, _SerializedAnchor)
    assert isinstance(stripped.rule, _SerializedRule)
    assert isinstance(stripped.fixes[0], _SerializedLintFix)
    assert stripped.segment != orig.segment
    assert stripped.rule != orig.rule
    assert stripped.fixes[0] != orig.fixes[0]
    assert stripped.to_dict() == orig.to_dict()
    assert stripped.rule_code() == orig.rule_code()
    assert stripped.rule_name() == orig.rule_name()
    assert stripped.check_tuple() == orig.check_tuple()
    assert stripped.fixable == orig.fixable
    assert stripped.source_signature()[:2] == orig.source_signature()[:2]
    assert "LintFix" in repr(stripped.fixes[0])
    # Idempotent and pickle-safe.
    assert stripped.strip_for_ipc() == stripped
    assert_pickle_robust(stripped)
    # Significantly smaller than the full segment + LintFix + BaseRule pickle.
    assert len(pickle.dumps(stripped)) < len(pickle.dumps(orig))

    # Seven-arg subclasses without defer_to_fix in __init__ also strip cleanly.
    template = TemplatedFile.from_string("foobar")
    segment = RawSegment("foobar", PositionMarker(slice(0, 6), slice(0, 6), template))
    legacy_err = _SevenArgLintError("Foo", segment=segment, rule=Rule_T078)
    stripped_legacy = legacy_err.strip_for_ipc()
    assert isinstance(stripped_legacy, _SevenArgLintError)
    assert stripped_legacy.defer_to_fix is False
    assert_pickle_robust(stripped_legacy)
