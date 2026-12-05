"""Tests for the OneOf, AnyOf & AnySetOf grammars.

NOTE: All of these tests depend somewhat on the KeywordSegment working as planned.
"""

import pytest

from sqlfluff.core.parser import (
    KeywordSegment,
    ParseMode,
    RawSegment,
    RegexParser,
    StringParser,
)
from sqlfluff.core.parser.context import ParseContext
from sqlfluff.core.parser.grammar import OneOf, Ref, Sequence
from sqlfluff.core.parser.grammar.anyof import AnyNumberOf, AnySetOf
from sqlfluff.core.parser.match_result import MatchResult


class Example1Segment(RawSegment):
    """A minimal example segment for testing."""

    type = "example1"


class Example2Segment(RawSegment):
    """Another minimal example segment for testing."""

    type = "example2"


def test__parser__grammar__oneof__copy():
    """Test grammar copying."""
    bs = StringParser("bar", KeywordSegment)
    fs = StringParser("foo", KeywordSegment)
    g1 = OneOf(fs, bs)
    # Check copy
    g2 = g1.copy()
    assert g1 == g2
    assert g1 is not g2
    # Check copy insert (start)
    g3 = g1.copy(insert=[bs], at=0)
    assert g3 == OneOf(bs, fs, bs)
    # Check copy insert (mid)
    g4 = g1.copy(insert=[bs], at=1)
    assert g4 == OneOf(fs, bs, bs)
    # Check copy insert (end)
    g5 = g1.copy(insert=[bs], at=-1)
    assert g5 == OneOf(fs, bs, bs)


def test__parser__grammar__copy_links_each_element_to_its_original():
    """Test that a copy, and each grammar inside it, link to what they copy.

    An inserted element was written for the copy, so it links to nothing.
    Parsers aren't grammars: copy() shares them, so they need no link.
    """
    fs = StringParser("foo", KeywordSegment)
    inner = Sequence(Ref.keyword("BAR"))
    original = OneOf(fs, inner)
    added = Ref.keyword("BAZ")
    copied = original.copy(insert=[added])
    copied_fs, copied_inner, copied_added = copied._elements

    assert original._copied_from is None
    assert copied._copied_from is original
    assert copied_inner is not inner
    assert copied_inner._copied_from is inner
    assert copied_inner._elements[0]._copied_from is inner._elements[0]
    assert copied_fs is fs
    assert copied_added is added
    assert added._copied_from is None
    # The link isn't part of equality.
    assert copied.copy() == copied


@pytest.mark.parametrize("allow_gaps", [True, False])
def test__parser__grammar_oneof(test_segments, allow_gaps):
    """Test the OneOf grammar.

    NOTE: Should behave the same regardless of allow_gaps.
    """
    bs = StringParser("bar", KeywordSegment)
    fs = StringParser("foo", KeywordSegment)
    g = OneOf(fs, bs, allow_gaps=allow_gaps)
    ctx = ParseContext(dialect=None, max_parse_depth=0)
    # Check directly
    assert g.match(test_segments, 0, parse_context=ctx) == MatchResult(
        matched_slice=slice(0, 1),
        matched_class=KeywordSegment,
        segment_kwargs={"instance_types": ("keyword",)},
    )
    # Check with a bit of whitespace
    assert not g.match(test_segments, 1, parse_context=ctx)


def test__parser__grammar_oneof_templated(test_segments):
    """Test the OneOf grammar.

    NB: Should behave the same regardless of code_only.
    """
    bs = StringParser("bar", KeywordSegment)
    fs = StringParser("foo", KeywordSegment)
    g = OneOf(fs, bs)
    ctx = ParseContext(dialect=None, max_parse_depth=0)
    # This shouldn't match, but it *ALSO* shouldn't raise an exception.
    # https://github.com/sqlfluff/sqlfluff/issues/780
    assert not g.match(test_segments, 5, parse_context=ctx)


def test__parser__grammar_oneof_exclude(test_segments):
    """Test the OneOf grammar exclude option."""
    bs = StringParser("bar", KeywordSegment)
    fs = StringParser("foo", KeywordSegment)
    g = OneOf(bs, exclude=Sequence(bs, fs))
    ctx = ParseContext(dialect=None, max_parse_depth=0)
    # Just against the first alone
    assert g.match(test_segments[:1], 0, parse_context=ctx)
    # Now with the bit to exclude included
    assert not g.match(test_segments, 0, parse_context=ctx)


def test__parser__grammar_oneof_take_longest_match(test_segments):
    """Test that the OneOf grammar takes the longest match."""
    fooRegex = RegexParser(r"fo{2}", KeywordSegment)
    baar = StringParser("baar", KeywordSegment)
    foo = StringParser("foo", KeywordSegment)
    fooBaar = Sequence(
        foo,
        baar,
    )

    ctx = ParseContext(dialect=None, max_parse_depth=0)
    assert fooRegex.match(test_segments, 2, parse_context=ctx).matched_slice == slice(
        2, 3
    )
    # Even if fooRegex comes first, fooBaar
    # is a longer match and should be taken
    assert OneOf(fooRegex, fooBaar).match(
        test_segments, 2, parse_context=ctx
    ).matched_slice == slice(2, 4)


def test__parser__grammar_oneof_take_first(test_segments):
    """Test that the OneOf grammar takes first match in case they are of same length."""
    foo1 = StringParser("foo", Example1Segment)
    foo2 = StringParser("foo", Example2Segment)
    ctx = ParseContext(dialect=None, max_parse_depth=0)

    # Both segments would match "foo"
    # so we test that order matters
    g1 = OneOf(foo1, foo2)
    result1 = g1.match(test_segments, 2, ctx)  # 2 is the index of "foo"
    # in g1, the Example1Segment is first.
    assert result1.matched_class is Example1Segment

    g2 = OneOf(foo2, foo1)
    result2 = g2.match(test_segments, 2, ctx)  # 2 is the index of "foo"
    # in g2, the Example2Segment is first.
    assert result2.matched_class is Example2Segment


@pytest.mark.parametrize(
    "mode,options,terminators,input_slice,kwargs,output_tuple",
    [
        # #####
        # Strict matches
        # #####
        # 1. Match once
        (ParseMode.STRICT, ["a"], [], slice(None, None), {}, (("keyword", "a"),)),
        # 2. Match none
        (ParseMode.STRICT, ["b"], [], slice(None, None), {}, ()),
        # 3. Match twice
        (
            ParseMode.STRICT,
            ["b", "a"],
            [],
            slice(None, None),
            {},
            (
                ("keyword", "a"),
                ("whitespace", " "),
                ("keyword", "b"),
            ),
        ),
        # 4. Limited match
        (
            ParseMode.STRICT,
            ["b", "a"],
            [],
            slice(None, None),
            {"max_times": 1},
            (("keyword", "a"),),
        ),
        # #####
        # Greedy matches
        # #####
        # 1. Terminated match
        (
            ParseMode.GREEDY,
            ["b", "a"],
            ["b"],
            slice(None, None),
            {},
            (("keyword", "a"),),
        ),
        # 2. Terminated, but not matching the first element.
        (
            ParseMode.GREEDY,
            ["b"],
            ["b"],
            slice(None, None),
            {},
            (("unparsable", (("raw", "a"),)),),
        ),
        # 3. Terminated, but only a partial match.
        (
            ParseMode.GREEDY,
            ["a"],
            ["c"],
            slice(None, None),
            {},
            (
                ("keyword", "a"),
                ("whitespace", " "),
                ("unparsable", (("raw", "b"),)),
            ),
        ),
        # Test exhaustion before hitting min_times.
        # This is tricky to otherwise get coverage for because it's a
        # fairly unusual occurrence, but nonetheless a path in the logic
        # which needs coverage. It would normally only occur if a relatively
        # high value is set for min_times.
        (
            ParseMode.STRICT,
            ["d"],
            [],
            slice(5, None),
            {"min_times": 3},
            (),
        ),
    ],
)
def test__parser__grammar_anyof_modes(
    mode,
    options,
    terminators,
    input_slice,
    kwargs,
    output_tuple,
    structural_parse_mode_test,
):
    """Test the AnyNumberOf grammar with various parse modes.

    In particular here we're testing the treatment of unparsable
    sections.
    """
    structural_parse_mode_test(
        ["a", " ", "b", " ", "c", "d", " ", "d"],
        AnyNumberOf,
        options,
        terminators,
        kwargs,
        mode,
        input_slice,
        output_tuple,
    )


def test__parser__grammar_anysetof(generate_test_segments):
    """Test the AnySetOf grammar."""
    token_list = ["bar", "  \t ", "foo", "  \t ", "bar"]
    segments = generate_test_segments(token_list)

    bar = StringParser("bar", KeywordSegment)
    foo = StringParser("foo", KeywordSegment)
    g = AnySetOf(foo, bar)
    ctx = ParseContext(dialect=None, max_parse_depth=0)

    # Check it doesn't match if the start is whitespace.
    assert not g.match(segments, 1, ctx)

    # Check structure if we start with a match.
    result = g.match(segments, 0, ctx)
    assert result == MatchResult(
        matched_slice=slice(0, 3),
        child_matches=(
            MatchResult(
                slice(0, 1),
                KeywordSegment,
                segment_kwargs={"instance_types": ("keyword",)},
            ),
            MatchResult(
                slice(2, 3),
                KeywordSegment,
                segment_kwargs={"instance_types": ("keyword",)},
            ),
            # NOTE: The second "bar" isn't included because this
            # is any *set* of and we've already have "bar" once.
        ),
    )
