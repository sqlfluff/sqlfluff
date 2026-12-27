"""Tests pickling and unpickling of errors."""

import copy
import pickle

import pytest

from sqlfluff.core import Linter
from sqlfluff.core.errors import (
    SQLBaseError,
    SQLLexError,
    SQLLintError,
    SQLParseError,
    _SQLRuleError,
)
from sqlfluff.core.parser import PositionMarker, RawSegment, WhitespaceSegment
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


class _FakeRsParseError(Exception):
    """Minimal stand-in for RsParseError carrying a pos attribute."""

    def __init__(self, message: str, pos=0):
        super().__init__(message)
        self.pos = pos


@pytest.mark.parametrize(
    "pos,expected_idx",
    [
        (0, 0),
        (1, 1),
        (None, 0),
    ],
)
def test__from_rs_parse_error_in_bounds(pos, expected_idx):
    """In-bounds and None positions resolve to the matching segment."""
    template = TemplatedFile.from_string("ab")
    segments = (
        RawSegment("a", PositionMarker(slice(0, 1), slice(0, 1), template)),
        RawSegment("b", PositionMarker(slice(1, 2), slice(1, 2), template)),
    )
    err = SQLParseError.from_rs_parse_error(_FakeRsParseError("boom", pos), segments)
    assert err.description == "boom"
    assert err.segment is segments[expected_idx]


def test__from_rs_parse_error_missing_pos():
    """Missing pos attribute defaults to the first segment when available."""
    template = TemplatedFile.from_string("a")
    seg = RawSegment("a", PositionMarker(slice(0, 1), slice(0, 1), template))
    err = SQLParseError.from_rs_parse_error(Exception("boom"), (seg,))
    assert err.description == "boom"
    assert err.segment is seg


@pytest.mark.parametrize(
    "num_segments,pos",
    [
        (0, 0),
        (0, None),
        (2, 2),
        (2, 99),
        (2, -1),
        (2, -5),
    ],
)
def test__from_rs_parse_error_out_of_bounds(num_segments, pos):
    """Empty segments, overflow, and negative positions yield segment=None."""
    template = TemplatedFile.from_string("ab")
    segments = tuple(
        RawSegment(
            "ab"[i],
            PositionMarker(slice(i, i + 1), slice(i, i + 1), template),
        )
        for i in range(num_segments)
    )
    err = SQLParseError.from_rs_parse_error(_FakeRsParseError("boom", pos), segments)
    assert err.description == "boom"
    assert err.segment is None
    assert "start_file_pos" not in err.to_dict()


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
