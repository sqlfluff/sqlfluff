"""Tests for the Rust LT01 dispatch."""

from unittest import mock

import pytest

from sqlfluff.core import FluffConfig, Linter
from sqlfluff.core.parser.rust_parser import _HAS_RUST_PARSER

if _HAS_RUST_PARSER:
    import sqlfluffrs


def _lint(sql, enabled, layout=""):
    config = FluffConfig.from_string(
        "[sqlfluff]\ndialect=ansi\nrules=LT01\nuse_rust_parser=True\n"
        f"use_rust_rules={enabled}\n{layout}"
    )
    result = Linter(config=config).lint_string(sql, fix=True)
    return [v.to_dict() for v in result.get_violations()], result.fix_string()[0]


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
def test_lt01_rust_dispatch_and_fallback():
    """Rust runs only when enabled and a declined result falls back to Python."""
    sql = "select  a,b from t"
    expected = _lint(sql, False)
    with mock.patch(
        "sqlfluffrs.reflow_respace", wraps=sqlfluffrs.reflow_respace
    ) as spy:
        assert _lint(sql, True) == expected
        assert spy.called
    with mock.patch("sqlfluffrs.reflow_respace", return_value=None) as spy:
        assert _lint(sql, True) == expected
        assert spy.called
    with mock.patch("sqlfluffrs.reflow_respace") as spy:
        assert _lint(sql, False) == expected
        assert not spy.called


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
@pytest.mark.parametrize(
    "sql,layout",
    [
        ("select  a,b from t  \n", ""),
        (
            "select a as x,\n    long_name  as y\nfrom t\n",
            "[sqlfluff:layout:type:alias_expression]\n"
            "spacing_before=align\nalign_within=select_clause\n",
        ),
    ],
)
def test_lt01_rust_parity(sql, layout):
    """Compare violations, fixes and fixed SQL with native reflow."""
    assert _lint(sql, True, layout) == _lint(sql, False, layout)
