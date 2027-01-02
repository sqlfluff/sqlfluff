"""Tests for timing summaries."""

import pytest

from sqlfluff.core.timing import TimingSummary


def test__timing_summary_discovers_steps():
    """Summarize each step in first-seen order across files."""
    timing = TimingSummary()
    assert timing.summary() == {}

    timing.add({"parse": 1.0})
    timing.add({"parse": 3.0, "lint": 2.0})

    summary = timing.summary()
    assert list(summary) == ["parse", "lint"]
    assert summary == {
        "parse": {"cnt": 2, "sum": 4.0, "min": 1.0, "max": 3.0, "avg": 2.0},
        "lint": {"cnt": 1, "sum": 2.0, "min": 2.0, "max": 2.0, "avg": 2.0},
    }


@pytest.mark.parametrize("steps", [[], ["lint"]])
def test__timing_summary_explicit_steps(steps):
    """Only summarize the requested steps, even when none are requested."""
    timing = TimingSummary(steps=steps.copy())
    timing.add({"parse": 1.0, "lint": 2.0})

    assert list(timing.summary()) == steps
