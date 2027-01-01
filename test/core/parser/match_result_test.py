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


def test__parser__matchresult_empty_at_and_equality():
    """Test MatchResult.empty_at, equality, repr, len, bool, and validation."""
    empty = MatchResult.empty_at(3)
    assert empty == MatchResult(slice(3, 3))
    assert empty != MatchResult.empty_at(4)
    assert empty != "not a MatchResult"
    assert len(empty) == 0
    assert not empty
    assert "matched_slice=slice(3, 3, None)" in repr(empty)

    # Zero-length match with inserts is truthy even though len is 0.
    insert_only = MatchResult(slice(2, 2), insert_segments=((2, Indent),))
    assert len(insert_only) == 0
    assert bool(insert_only) is True

    # Non-empty match comparisons.
    short = MatchResult(slice(1, 2))
    longer = MatchResult(slice(1, 4))
    assert len(short) == 1
    assert bool(short) is True
    assert longer.is_better_than(short)
    assert not short.is_better_than(longer)

    # Zero-length validation still rejects matched_class and child_matches.
    with pytest.raises(AssertionError, match="matched_class"):
        MatchResult(slice(1, 1), matched_class=ExampleSegment)
    with pytest.raises(AssertionError, match="child_matches"):
        MatchResult(slice(1, 1), child_matches=(short,))

    # Default segment_kwargs is an immutable empty mapping.
    assert empty.segment_kwargs == {}
    with pytest.raises(TypeError):
        empty.segment_kwargs["key"] = "value"  # type: ignore[index]
