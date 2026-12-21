"""Tests for the MatchResult class.

NOTE: This is all experimental for now.
"""

import pytest

from sqlfluff.core.parser.context import ParseContext
from sqlfluff.core.parser.match_result import MatchResult
from sqlfluff.core.parser.segments import BaseSegment, Dedent, Indent


class ExampleSegment(BaseSegment):
    """A minimal example segment for testing."""

    type = "example"


def _recursive_assert_pos(segment):
    assert segment.pos_marker
    for seg in segment.segments:
        _recursive_assert_pos(seg)


@pytest.mark.parametrize(
    "segment_seed,match_result,match_len,serialised_result",
    [
        (
            ["a", "b", "c", "d", "e"],
            MatchResult(
                matched_slice=slice(1, 4),
                insert_segments=((3, Indent),),
                child_matches=(
                    MatchResult(
                        matched_slice=slice(2, 3),
                        matched_class=ExampleSegment,
                        insert_segments=((2, Indent),),
                    ),
                ),
            ),
            3,
            (
                ("raw", "b"),
                ("example", (("indent", ""), ("raw", "c"))),
                ("indent", ""),
                ("raw", "d"),
            ),
        ),
        (
            ["a", "b", "c", "d", "e"],
            MatchResult(
                matched_slice=slice(1, 4),
                insert_segments=((2, Dedent),),
            ),
            3,
            (
                ("raw", "b"),
                ("dedent", ""),
                ("raw", "c"),
                ("raw", "d"),
            ),
        ),
        (
            ["a"],
            MatchResult(
                # An example with only inserts.
                matched_slice=slice(0, 0),
                insert_segments=((0, Dedent),),
            ),
            0,
            (("dedent", ""),),
        ),
    ],
)
def test__parser__matchresult2_apply(
    segment_seed, match_result, match_len, serialised_result, generate_test_segments
):
    """Test MatchResult.apply().

    This includes testing instantiating the MatchResult and
    whether setting some attributes and not others works as
    expected.
    """
    input_segments = generate_test_segments(segment_seed)

    # Test the length attribute.
    # NOTE: It's not the number of segments we'll return, but the span
    # of the match in the original sequence.
    assert len(match_result) == match_len

    out_segments = match_result.apply(input_segments)
    serialised = tuple(
        seg.to_tuple(show_raw=True, include_meta=True) for seg in out_segments
    )
    assert serialised == serialised_result

    # Test that _every_ segment (including metas) has a position marker already.
    for seg in out_segments:
        _recursive_assert_pos(seg)


def test__parser__matchresult2_apply_zero_length_with_context(
    generate_test_segments,
):
    """Test parse-node accounting when applying a zero-length match.

    Meta inserts on a zero-length match are counted against the
    parse-node limit when a ParseContext is provided (unlike in the
    main trigger loop, where metas are deliberately not counted).
    """
    input_segments = generate_test_segments(["a"])
    match_result = MatchResult(
        matched_slice=slice(0, 0),
        insert_segments=((0, Dedent),),
    )
    ctx = ParseContext(dialect=None, max_parse_depth=0)
    assert ctx.current_parse_nodes == 0

    out_segments = match_result.apply(input_segments, parse_context=ctx)

    assert ctx.current_parse_nodes == 1
    serialised = tuple(
        seg.to_tuple(show_raw=True, include_meta=True) for seg in out_segments
    )
    assert serialised == (("dedent", ""),)


def test__parser__matchresult_empty_at_cache_and_leaf_apply(generate_test_segments):
    """Test MatchResult.empty_at caching and leaf MatchResult.apply fast path."""
    m0 = MatchResult.empty_at(0)
    m0_again = MatchResult.empty_at(0)
    m1 = MatchResult.empty_at(1)
    assert m0 is m0_again
    assert m0 != m1
    assert not m0
    assert len(m0) == 0
    assert m0.matched_slice == slice(0, 0)

    input_segments = generate_test_segments(["a", "b"])
    assert m0.apply(input_segments) == ()

    # Leaf match with no inserts or child_matches (unwrapped and wrapped).
    raw_leaf = MatchResult(matched_slice=slice(0, 1))
    assert raw_leaf.apply(input_segments) == (input_segments[0],)

    ctx = ParseContext(dialect=None, max_parse_depth=0)
    wrapped_leaf = MatchResult(
        matched_slice=slice(0, 2),
        matched_class=ExampleSegment,
    )
    out = wrapped_leaf.apply(input_segments, parse_context=ctx)
    assert ctx.current_parse_nodes == 1
    assert len(out) == 1
    assert isinstance(out[0], ExampleSegment)
    assert out[0].raw == "ab"


def test__parser__matchresult_leaf_apply_with_list_segments(generate_test_segments):
    """Test leaf MatchResult.apply() always returns a tuple even for list input."""
    input_segments = list(generate_test_segments(["a", "b"]))

    raw_leaf = MatchResult(matched_slice=slice(0, 2))
    raw_out = raw_leaf.apply(input_segments)
    assert isinstance(raw_out, tuple)
    assert raw_out == tuple(input_segments)

    wrapped_leaf = MatchResult(
        matched_slice=slice(0, 2),
        matched_class=ExampleSegment,
    )
    wrapped_out = wrapped_leaf.apply(input_segments)
    assert isinstance(wrapped_out, tuple)
    assert len(wrapped_out) == 1
    assert isinstance(wrapped_out[0], ExampleSegment)
    assert isinstance(wrapped_out[0].segments, tuple)
    assert wrapped_out[0].raw == "ab"
