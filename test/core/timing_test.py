"""Tests for TimingSummary."""

import pytest

from sqlfluff.core.timing import TimingSummary


def test__timing_summary_empty():
    """An empty TimingSummary produces an empty summary dict."""
    ts = TimingSummary()
    assert ts.summary() == {}


def test__timing_summary_collects_steps_across_dicts():
    """Auto-discovered steps include unseen keys from later timing dicts."""
    ts = TimingSummary()
    ts.add({"parse": 0.1})
    ts.add({"parse": 0.2, "lint": 0.3})
    ts.add({"fix": 0.4, "lint": 0.1})

    result = ts.summary()
    assert list(result.keys()) == ["parse", "lint", "fix"]
    assert result["parse"]["cnt"] == 2
    assert result["parse"]["sum"] == pytest.approx(0.3)
    assert result["parse"]["min"] == pytest.approx(0.1)
    assert result["parse"]["max"] == pytest.approx(0.2)
    assert result["parse"]["avg"] == pytest.approx(0.15)
    assert result["lint"]["cnt"] == 2
    assert result["lint"]["sum"] == pytest.approx(0.4)
    assert result["lint"]["min"] == pytest.approx(0.1)
    assert result["lint"]["max"] == pytest.approx(0.3)
    assert result["lint"]["avg"] == pytest.approx(0.2)
    assert result["fix"] == {
        "cnt": 1,
        "sum": 0.4,
        "min": 0.4,
        "max": 0.4,
        "avg": 0.4,
    }


def test__timing_summary_preserves_explicit_empty_steps():
    """An explicit empty steps list is not overwritten by added dicts."""
    ts = TimingSummary(steps=[])
    ts.add({"parse": 0.1})
    assert ts.steps == []
    assert ts.summary() == {}


def test__timing_summary_preserves_explicit_steps():
    """An explicit steps list ignores keys outside that list."""
    ts = TimingSummary(steps=["parse"])
    ts.add({"parse": 0.1, "lint": 0.2})
    assert ts.steps == ["parse"]
    assert list(ts.summary().keys()) == ["parse"]


def test__timing_summary_leading_empty_dict():
    """A leading empty timing dict does not prevent later step discovery."""
    ts = TimingSummary()
    ts.add({})
    ts.add({"lint": 0.2})
    assert ts.steps == ["lint"]
    assert ts.summary()["lint"]["cnt"] == 1
