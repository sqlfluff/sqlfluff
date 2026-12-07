"""Parity tests for Rust arena-native fix application (`apply_fixes_rust`)."""

import pytest

from sqlfluff.core import FluffConfig, Linter
from sqlfluff.core.parser import rust_parser

sqlfluffrs = pytest.importorskip("sqlfluffrs")


def _run_fix(monkeypatch, sql: str, rules: str, use_rust_apply: bool, **extra_core):
    if not use_rust_apply:
        monkeypatch.setattr(
            rust_parser, "apply_fixes_rust", lambda *args, **kwargs: None
        )
    overrides = {
        "dialect": "ansi",
        "rules": rules,
        "use_rust_parser": True,
        "use_rust_rules": True,
        **extra_core,
    }
    cfg = FluffConfig(overrides=overrides)
    linted = Linter(config=cfg).lint_string(sql, fix=True)
    assert linted.tree is not None
    leaves = [
        (
            seg.raw,
            seg.pos_marker.source_slice if seg.pos_marker else None,
            seg.pos_marker.working_loc if seg.pos_marker else None,
        )
        for seg in linted.tree.raw_segments
    ]
    return linted.fix_string()[0], leaves, getattr(linted.tree, "_rs_tree", None)


@pytest.mark.parametrize(
    "sql,rules,extra",
    [
        (
            "select a,b   from tbl\nwhere a=1 and\nb = 2  -- note\n  order by a\n",
            "LT01,LT02,LT05,LT14",
            {"max_line_length": 20},
        ),
        (
            "SELECT a, b from tbl WHERE c = 1\n",
            "CP01",
            {},
        ),
        (
            "select  a +  b   as  c\nfrom   tbl\nwhere  a=1  and  b=2\n",
            "CP01,LT01,LT02",
            {},
        ),
    ],
)
def test__rust_apply_fixes__matches_python_parity(monkeypatch, sql, rules, extra):
    """Rust arena fix application matches Python's fixed text and leaf positions."""
    calls = 0
    orig = rust_parser.apply_fixes_rust

    def spy(*args, **kwargs):
        nonlocal calls
        res = orig(*args, **kwargs)
        if res is not None:
            calls += 1
        return res

    monkeypatch.setattr(rust_parser, "apply_fixes_rust", spy)
    rs_fixed, rs_leaves, rs_tree = _run_fix(
        monkeypatch, sql, rules, use_rust_apply=True, **extra
    )
    py_fixed, py_leaves, _ = _run_fix(
        monkeypatch, sql, rules, use_rust_apply=False, **extra
    )

    assert calls > 0
    assert rs_fixed == py_fixed
    assert rs_fixed != sql
    assert rs_leaves == py_leaves
    assert rs_tree is not None
    assert rs_tree.root.raw == rs_fixed
