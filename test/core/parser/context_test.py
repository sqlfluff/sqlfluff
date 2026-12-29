"""Tests for ParseContext and deeper_match context management."""

import pytest

from sqlfluff.core.errors import SQLParseBudgetError
from sqlfluff.core.parser import KeywordSegment, Ref, StringParser
from sqlfluff.core.parser.context import ParseContext


def _make_ctx(max_parse_depth: int = 0) -> ParseContext:
    return ParseContext(dialect=None, max_parse_depth=max_parse_depth)  # type: ignore[arg-type]


def test__parse_context__unentered_deeper_match_has_no_side_effects():
    """Creating deeper_match without entering must not mutate context or raise."""
    ctx = _make_ctx(max_parse_depth=1)
    t1 = StringParser("foo", KeywordSegment)

    with ctx.deeper_match(name="Level1", push_terminators=[t1]):
        # Creating a context manager that would exceed max_parse_depth and mutate
        # terminators/progress must be lazy until __enter__.
        cm = ctx.deeper_match(
            name="Unentered",
            clear_terminators=True,
            push_terminators=[StringParser("bar", KeywordSegment)],
            track_progress=False,
        )
        assert ctx.match_depth == 1
        assert ctx.match_segment == "Level1"
        assert ctx._match_stack == ["File"]
        assert ctx.terminators == (t1,)
        assert ctx.track_progress is True

        # Entering it now triggers the max_parse_depth error.
        with pytest.raises(SQLParseBudgetError, match="Maximum parse depth exceeded"):
            with cm:
                pytest.fail("Should not enter context past max_parse_depth")

        # State of the active Level1 frame remains intact after failed entry.
        assert ctx.match_depth == 1
        assert ctx.match_segment == "Level1"
        assert ctx._match_stack == ["File"]
        assert ctx.terminators == (t1,)
        assert ctx.track_progress is True

    assert ctx.match_depth == 0
    assert ctx.match_segment == "File"
    assert ctx._match_stack == []
    assert ctx.terminators == ()
    assert ctx.track_progress is True


def test__parse_context__nested_deeper_match():
    """Nested deeper_match tracks depth, segment name, and stack cleanly."""
    ctx = _make_ctx()
    assert ctx.match_depth == 0
    assert ctx.match_segment == "File"
    assert ctx._match_stack == []

    with ctx.deeper_match(name="Outer") as outer:
        assert outer is ctx
        assert ctx.match_depth == 1
        assert ctx.match_segment == "Outer"
        assert ctx._match_stack == ["File"]

        with ctx.deeper_match(name="Inner") as inner:
            assert inner is ctx
            assert ctx.match_depth == 2
            assert ctx.match_segment == "Inner"
            assert ctx._match_stack == ["File", "Outer"]

        assert ctx.match_depth == 1
        assert ctx.match_segment == "Outer"
        assert ctx._match_stack == ["File"]

    assert ctx.match_depth == 0
    assert ctx.match_segment == "File"
    assert ctx._match_stack == []


def test__parse_context__push_terminators_dedupe_and_restore():
    """push_terminators preserves order, deduplicates by equality, and restores."""
    ctx = _make_ctx()
    t1 = Ref("Alpha")
    t1_eq = Ref("Alpha")
    t2 = Ref("Beta")
    t3 = Ref("Gamma")
    assert t1 is not t1_eq
    assert t1 == t1_eq

    with ctx.deeper_match(name="L1", push_terminators=[t1]):
        assert ctx.terminators == (t1,)
        saved_l1 = ctx.terminators

        # Pushing an equal single terminator is a no-op.
        with ctx.deeper_match(name="L2_dup_single", push_terminators=[t1_eq]):
            assert ctx.terminators is saved_l1

        # Pushing multiple terminators with duplicates preserves first-seen order.
        with ctx.deeper_match(name="L2_multi", push_terminators=[t2, t1_eq, t2, t3]):
            assert ctx.terminators == (t1, t2, t3)
            saved_l2 = ctx.terminators

            # Pushing multiple terminators all already present is a no-op.
            with ctx.deeper_match(name="L3_all_dup", push_terminators=[t1_eq, t3]):
                assert ctx.terminators is saved_l2

        assert ctx.terminators is saved_l1

    assert ctx.terminators == ()


def test__parse_context__clear_terminators():
    """clear_terminators stashes inherited terminators and restores on exit."""
    ctx = _make_ctx()
    t1 = Ref("Alpha")
    t2 = Ref("Beta")
    t3 = Ref("Gamma")

    # Clearing when already empty with no push_terminators stays empty.
    with ctx.deeper_match(name="ClearEmpty", clear_terminators=True):
        assert ctx.terminators == ()

    # Clearing when already empty with push_terminators deduplicates.
    with ctx.deeper_match(
        name="ClearEmptyPush", clear_terminators=True, push_terminators=[t1, t1, t2]
    ):
        assert ctx.terminators == (t1, t2)
    assert ctx.terminators == ()

    with ctx.deeper_match(name="Outer", push_terminators=[t1, t2]):
        outer_terms = ctx.terminators
        assert outer_terms == (t1, t2)

        # Clear without replacement.
        with ctx.deeper_match(name="ClearOnly", clear_terminators=True):
            assert ctx.terminators == ()
        assert ctx.terminators is outer_terms

        # Clear with replacement.
        with ctx.deeper_match(
            name="ClearAndPush", clear_terminators=True, push_terminators=[t3]
        ):
            assert ctx.terminators == (t3,)
        assert ctx.terminators is outer_terms

    assert ctx.terminators == ()


def test__parse_context__track_progress():
    """track_progress disables cleanly, nests properly, and rejects False->True."""
    ctx = _make_ctx()
    assert ctx.track_progress is True

    with ctx.deeper_match(name="KeepTrue", track_progress=True):
        assert ctx.track_progress is True

        with ctx.deeper_match(name="Pause1", track_progress=False):
            assert ctx.track_progress is False

            with ctx.deeper_match(name="Pause2", track_progress=False):
                assert ctx.track_progress is False
            assert ctx.track_progress is False

            with pytest.raises(
                AssertionError, match="Cannot set tracking from False to True"
            ):
                with ctx.deeper_match(name="InvalidResume", track_progress=True):
                    pytest.fail("Should not allow track_progress False -> True")

            # Failed entry must not corrupt context state.
            assert ctx.match_depth == 2
            assert ctx.match_segment == "Pause1"
            assert ctx._match_stack == ["File", "KeepTrue"]
            assert ctx.track_progress is False

        assert ctx.track_progress is True

    assert ctx.track_progress is True


def test__parse_context__exception_unwinding():
    """Exceptions inside deeper_match unwind all mutated context state."""
    ctx = _make_ctx()
    t1 = Ref("Alpha")
    t2 = Ref("Beta")

    with ctx.deeper_match(name="Outer", push_terminators=[t1]):
        outer_terms = ctx.terminators
        with pytest.raises(RuntimeError, match="boom"):
            with ctx.deeper_match(
                name="Inner",
                clear_terminators=True,
                push_terminators=[t2],
                track_progress=False,
            ):
                assert ctx.match_depth == 2
                assert ctx.match_segment == "Inner"
                assert ctx.terminators == (t2,)
                assert ctx.track_progress is False
                raise RuntimeError("boom")

        assert ctx.match_depth == 1
        assert ctx.match_segment == "Outer"
        assert ctx._match_stack == ["File"]
        assert ctx.terminators is outer_terms
        assert ctx.track_progress is True

    assert ctx.match_depth == 0
    assert ctx.match_segment == "File"
    assert ctx._match_stack == []
    assert ctx.terminators == ()
    assert ctx.track_progress is True


def test__parse_context__max_parse_depth_limit():
    """max_parse_depth allows exact limit and raises SQLParseBudgetError above it."""
    ctx = _make_ctx(max_parse_depth=2)
    with ctx.deeper_match(name="D1"):
        with ctx.deeper_match(name="D2"):
            assert ctx.match_depth == 2
            with pytest.raises(
                SQLParseBudgetError, match=r"Maximum parse depth exceeded \(limit 2\)"
            ):
                with ctx.deeper_match(name="D3"):
                    pytest.fail("Should not exceed max_parse_depth")
            assert ctx.match_depth == 2
            assert ctx.match_segment == "D2"
            assert ctx._match_stack == ["File", "D1"]
    assert ctx.match_depth == 0
    assert ctx.match_segment == "File"
    assert ctx._match_stack == []


def test__parse_context__reentered_deeper_match_resets_saved_state():
    """Re-entering a deeper_match instance does not restore stale state."""
    ctx = _make_ctx()
    t1 = Ref("Alpha")
    t2 = Ref("Beta")
    cm = ctx.deeper_match(name="Reusable", push_terminators=[t1], track_progress=False)

    with cm:
        assert ctx.terminators == (t1,)
        assert ctx.track_progress is False
    assert ctx.terminators == ()
    assert ctx.track_progress is True

    # Re-enter when t1 is already present (terminator update is a no-op).
    # Exiting must preserve (t1, t2) instead of restoring the earlier ().
    with ctx.deeper_match(name="Outer", push_terminators=[t1, t2]):
        outer_terms = ctx.terminators
        with cm:
            assert ctx.terminators is outer_terms
            assert ctx.track_progress is False
        assert ctx.terminators is outer_terms
        assert ctx.track_progress is True

    assert ctx.terminators == ()
    assert ctx.track_progress is True


def test__parse_context__active_reentry_rejected():
    """Re-entering an active deeper_match instance raises without corrupting state."""
    ctx = _make_ctx()
    t1 = Ref("Alpha")
    t2 = Ref("Beta")

    with ctx.deeper_match(name="Outer", push_terminators=[t1]):
        cm = ctx.deeper_match(name="Inner", push_terminators=[t2], track_progress=False)
        with cm:
            assert ctx.match_depth == 2
            assert ctx.match_segment == "Inner"
            assert ctx.terminators == (t1, t2)
            assert ctx.track_progress is False

            with pytest.raises(RuntimeError, match="not re-entrant"):
                with cm:
                    pytest.fail("Should not allow active re-entry")

            # Active frame state must remain intact after rejected re-entry.
            assert ctx.match_depth == 2
            assert ctx.match_segment == "Inner"
            assert ctx._match_stack == ["File", "Outer"]
            assert ctx.terminators == (t1, t2)
            assert ctx.track_progress is False

        assert ctx.match_depth == 1
        assert ctx.match_segment == "Outer"
        assert ctx._match_stack == ["File"]
        assert ctx.terminators == (t1,)
        assert ctx.track_progress is True
