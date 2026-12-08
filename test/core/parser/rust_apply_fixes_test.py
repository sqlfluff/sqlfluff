"""Parity tests for Rust arena-native fix application (`apply_fixes_rust`)."""

import pytest

from sqlfluff.core import FluffConfig, Linter
from sqlfluff.core.linter import linter as linter_mod
from sqlfluff.core.parser import rust_parser
from sqlfluff.core.parser.rust_parser import _HAS_RUST_PARSER

pytestmark = pytest.mark.skipif(
    not _HAS_RUST_PARSER, reason="Rust parser not available"
)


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
    return (
        linted.fix_string()[0],
        linted.tree.raw,
        leaves,
        linted.tree._rs_tree,
    )


@pytest.mark.parametrize(
    "sql,rules,extra,expect_rs_tree",
    [
        (
            "select a,b   from tbl\nwhere a=1 and\nb = 2  -- note\n  order by a\n",
            "LT01,LT02,LT05,LT14",
            {"max_line_length": 20},
            True,
        ),
        (
            "SELECT a, b from tbl WHERE c = 1\n",
            "CP01",
            {},
            True,
        ),
        (
            "select  a +  b   as  c\nfrom   tbl\nwhere  a=1  and  b=2\n",
            "CP01,LT01,LT02",
            {},
            True,
        ),
        # BracketedSegment (no match_grammar) — must stay on the Rust fast path.
        (
            "select ( a +  b ) from tbl where ( c = 1 )\n",
            "CP01,LT01",
            {},
            True,
        ),
        # Nested subqueries & comment relocation / indentation.
        (
            "select a from (select  b,c from t where d=1) sub\n",
            "CP01,LT01,LT02",
            {},
            True,
        ),
        # Jinja templated SQL with an empty-rendering placeholder (issue #6261).
        (
            "select  {{ '' }} a,b from tbl\n",
            "CP01,LT01",
            {},
            True,
        ),
        # Jinja block tags with indentation and spacing fixes.
        (
            "{% if true %}\nselect  a,b from tbl\n{% endif %}\n",
            "CP01,LT01,LT02",
            {},
            False,
        ),
        # Jinja for-loop with line-length wrapping (matches CV03_test_conditional_fail_templated_no_fix).
        (
            "SELECT {% for col in ['a', 'b', 'c'] %}{{col}}, {% endfor %} FROM tbl\n",
            "CV03,LT01,LT02,LT05,LT14",
            {},
            True,
        ),
    ],
)
def test__rust_apply_fixes__matches_python_parity(
    monkeypatch, sql, rules, extra, expect_rs_tree
):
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
    rs_fixed, rs_tree_raw, rs_leaves, rs_tree = _run_fix(
        monkeypatch, sql, rules, use_rust_apply=True, **extra
    )
    py_fixed, py_tree_raw, py_leaves, _ = _run_fix(
        monkeypatch, sql, rules, use_rust_apply=False, **extra
    )

    assert calls > 0
    assert rs_fixed == py_fixed
    assert rs_tree_raw == py_tree_raw
    assert rs_fixed != sql
    assert rs_leaves == py_leaves
    if expect_rs_tree:
        assert rs_tree is not None
    if rs_tree is not None:
        assert rs_tree.root.raw == rs_tree_raw


@pytest.mark.parametrize("fix_even_unparsable", [False, True])
def test__rust_apply_fixes__unparsable_fallback_parity(
    monkeypatch, fix_even_unparsable
):
    """Unparsable regions fall back cleanly and match Python's fix policy."""
    sql = "select  a from tbl where ===\n"
    rs_fixed, _, rs_leaves, _ = _run_fix(
        monkeypatch,
        sql,
        "CP01,LT01",
        use_rust_apply=True,
        fix_even_unparsable=fix_even_unparsable,
    )
    py_fixed, _, py_leaves, _ = _run_fix(
        monkeypatch,
        sql,
        "CP01,LT01",
        use_rust_apply=False,
        fix_even_unparsable=fix_even_unparsable,
    )
    assert rs_fixed == py_fixed
    assert rs_leaves == py_leaves


def test__rust_apply_fixes__noop_does_not_fall_back_to_python(monkeypatch):
    """When apply_fixes_rust succeeds with a no-op, Linter must not re-run Python."""
    py_apply_calls = 0
    rust_apply_calls = 0
    orig_py_apply = linter_mod.apply_fixes

    def spy_py_apply(*args, **kwargs):
        nonlocal py_apply_calls
        py_apply_calls += 1
        return orig_py_apply(*args, **kwargs)

    def noop_rust_apply(tree, anchor_info, templated_file, config):
        nonlocal rust_apply_calls
        rust_apply_calls += 1
        return tree.raw, lambda: tree

    monkeypatch.setattr(linter_mod, "apply_fixes", spy_py_apply)
    monkeypatch.setattr(rust_parser, "apply_fixes_rust", noop_rust_apply)

    cfg = FluffConfig(
        overrides={
            "dialect": "ansi",
            "rules": "CP01",
            "use_rust_parser": True,
            "use_rust_rules": True,
        }
    )
    linted = Linter(config=cfg).lint_string("SELECT a from tbl\n", fix=True)
    assert linted.fix_string()[0] == "SELECT a from tbl\n"
    assert rust_apply_calls > 0
    assert py_apply_calls == 0


def test__rust_fix_plan__exposes_wire_constants():
    """RsFixPlan exposes the shared wire constants used by rust_parser.py."""
    from sqlfluffrs import RsFixPlan

    assert RsFixPlan.EDIT_TYPE_DELETE == 0
    assert RsFixPlan.EDIT_TYPE_REPLACE == 1
    assert RsFixPlan.EDIT_TYPE_CREATE_BEFORE == 2
    assert RsFixPlan.EDIT_TYPE_CREATE_AFTER == 3
    assert RsFixPlan.PLAN_OP_REUSE_SUBTREE == 0
    assert RsFixPlan.PLAN_OP_COPY_LEAF == 6
