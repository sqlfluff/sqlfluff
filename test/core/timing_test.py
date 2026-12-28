"""Tests for timing summary utilities."""

import pytest

from sqlfluff.core.timing import TimingSummary


def test__timing__summary_empty():
    """Test TimingSummary with no timings or only empty dicts."""
    ts = TimingSummary()
    assert ts.steps is None
    assert ts.summary() == {}

    ts.add({})
    assert ts.steps == []
    assert ts.summary() == {}


def test__timing__summary_auto_steps_collects_later_keys():
    """Steps introduced in later timing dicts are included in the summary."""
    ts = TimingSummary()
    ts.add({"parse": 0.1})
    ts.add({"parse": 0.2, "lint": 0.3})

    assert ts.steps == ["parse", "lint"]
    summary = ts.summary()
    assert list(summary.keys()) == ["parse", "lint"]
    assert summary["parse"] == pytest.approx(
        {"cnt": 2, "sum": 0.3, "min": 0.1, "max": 0.2, "avg": 0.15}
    )
    assert summary["lint"] == pytest.approx(
        {"cnt": 1, "sum": 0.3, "min": 0.3, "max": 0.3, "avg": 0.3}
    )


def test__timing__summary_auto_steps_preserves_insertion_order():
    """Auto-discovered steps preserve first-seen insertion order across dicts."""
    ts = TimingSummary()
    ts.add({})
    ts.add({"templating": 0.1})
    ts.add({"lexing": 0.2, "parsing": 0.3})
    ts.add({"templating": 0.3, "linting": 0.4})

    assert ts.steps == ["templating", "lexing", "parsing", "linting"]
    summary = ts.summary()
    assert list(summary.keys()) == ["templating", "lexing", "parsing", "linting"]
    assert summary["templating"] == pytest.approx(
        {"cnt": 2, "sum": 0.4, "min": 0.1, "max": 0.3, "avg": 0.2}
    )
    assert summary["lexing"] == pytest.approx(
        {"cnt": 1, "sum": 0.2, "min": 0.2, "max": 0.2, "avg": 0.2}
    )
    assert summary["parsing"] == pytest.approx(
        {"cnt": 1, "sum": 0.3, "min": 0.3, "max": 0.3, "avg": 0.3}
    )
    assert summary["linting"] == pytest.approx(
        {"cnt": 1, "sum": 0.4, "min": 0.4, "max": 0.4, "avg": 0.4}
    )


def test__timing__summary_explicit_empty_steps():
    """Explicit steps=[] is preserved and produces an empty summary."""
    ts = TimingSummary(steps=[])
    ts.add({"parse": 0.1})
    ts.add({"parse": 0.2, "lint": 0.3})

    assert ts.steps == []
    assert ts.summary() == {}


def test__timing__summary_explicit_steps_filters_and_preserves_order():
    """Explicit steps restrict the summary and keep their configured order."""
    ts = TimingSummary(steps=["lint", "missing", "parse"])
    ts.add({"parse": 0.1})
    ts.add({"parse": 0.2, "lint": 0.3, "extra": 0.4})

    assert ts.steps == ["lint", "missing", "parse"]
    summary = ts.summary()
    assert list(summary.keys()) == ["lint", "parse"]
    assert summary["lint"] == pytest.approx(
        {"cnt": 1, "sum": 0.3, "min": 0.3, "max": 0.3, "avg": 0.3}
    )
    assert summary["parse"] == pytest.approx(
        {"cnt": 2, "sum": 0.3, "min": 0.1, "max": 0.2, "avg": 0.15}
    )


def test__timing__summary_explicit_steps_not_mutated_externally():
    """Mutating the caller's steps list does not affect the TimingSummary."""
    steps = ["parse"]
    ts = TimingSummary(steps=steps)
    steps.append("lint")
    ts.add({"parse": 0.1, "lint": 0.2})

    assert ts.steps == ["parse"]
    assert list(ts.summary().keys()) == ["parse"]


def test__timing__summary_zero_duration_included():
    """Steps with a recorded duration of 0.0 are included in the summary."""
    ts = TimingSummary()
    ts.add({"parse": 0.0})

    assert ts.summary() == {
        "parse": {"cnt": 1, "sum": 0.0, "min": 0.0, "max": 0.0, "avg": 0.0}
    }
