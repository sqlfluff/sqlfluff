"""Tests for unmaterialized Rust lint & fix on templated SQL."""

import pytest

from sqlfluff.core import FluffConfig, Linter
from sqlfluff.core.parser.rust_parser import _HAS_RUST_PARSER, RustParser

pytestmark = pytest.mark.skipif(
    not _HAS_RUST_PARSER, reason="Rust parser not available"
)

PURE_RUST_RULES = "CP01,CP02,CP03,CP04,CP05,CV02,LT01,LT02,LT05"
# Rust rules that currently handle templated SQL natively (LT02 declines on
# templated segments in `reindent.rs` and runs via hybrid fallback).
PURE_RUST_TEMPLATED_RULES = "CP01,CP02,CP03,CP04,CP05,CV02,LT01,LT05"


def _make_config(
    *,
    use_rust_rules: bool,
    use_rust_parser: bool = True,
    rules: str | None = None,
    dialect: str = "ansi",
    extra_cfg: str = "",
) -> FluffConfig:
    lines = [
        "[sqlfluff]",
        f"dialect = {dialect}",
        f"use_rust_parser = {use_rust_parser}",
        f"use_rust_rules = {use_rust_rules}",
    ]
    if rules is not None:
        lines.append(f"rules = {rules}")
    if extra_cfg:
        lines.append(extra_cfg)
    return FluffConfig.from_string("\n".join(lines) + "\n")


def _assert_parity(
    sql: str,
    *,
    rules: str | None,
    fix: bool,
    dialect: str = "ansi",
    extra_cfg: str = "",
    expect_unmaterialized: bool = False,
    warn_unused_ignores: bool = False,
):
    cfg_rs = _make_config(
        use_rust_rules=True,
        use_rust_parser=True,
        rules=rules,
        dialect=dialect,
        extra_cfg=extra_cfg,
    )
    cfg_py = _make_config(
        use_rust_rules=False,
        use_rust_parser=True,
        rules=rules,
        dialect=dialect,
        extra_cfg=extra_cfg,
    )
    rs_res = Linter(config=cfg_rs).lint_string(sql, fix=fix)
    py_res = Linter(config=cfg_py).lint_string(sql, fix=fix)

    if expect_unmaterialized:
        assert rs_res.has_unmaterialized_rs_tree(), (
            "Expected pure-Rust run to stay unmaterialized"
        )

    rs_viols = rs_res.get_violations(
        filter_warning=not warn_unused_ignores,
        warn_unused_ignores=warn_unused_ignores,
    )
    py_viols = py_res.get_violations(
        filter_warning=not warn_unused_ignores,
        warn_unused_ignores=warn_unused_ignores,
    )
    assert [v.to_dict() for v in rs_viols] == [v.to_dict() for v in py_viols]
    assert [v.source_signature() for v in rs_viols] == [
        v.source_signature() for v in py_viols
    ]
    assert [v.fixable for v in rs_viols] == [v.fixable for v in py_viols]

    if fix:
        assert rs_res.fix_string() == py_res.fix_string()
        if expect_unmaterialized:
            assert rs_res.has_unmaterialized_rs_tree()

    return rs_res, py_res


@pytest.mark.parametrize("fix", [False, True])
@pytest.mark.parametrize(
    "sql,extra_cfg,rules,expect_unmat",
    [
        # Jinja variables + set + dirty casing/spacing/coalesce/long-lines (unmaterialized).
        (
            "{% set tbl = 'users' %}\n"
            "{% set col = 'email' %}\n"
            "with cte as (select  ifnull(a,  0) as a_col, {{ col }} from {{ tbl }} "
            "where flag=true and x=1 and y=2)\n"
            "select a_col  ,  {{ col }} from cte\n",
            "max_line_length = 60",
            PURE_RUST_TEMPLATED_RULES,
            True,
        ),
        # Same Jinja query with LT02 included (hybrid fallback for LT02, exact parity).
        (
            "{% set tbl = 'users' %}\n"
            "{% set col = 'email' %}\n"
            "with cte as (select  ifnull(a,  0) as a_col, {{ col }} from {{ tbl }} "
            "where flag=true and x=1 and y=2)\n"
            "select a_col  ,  {{ col }} from cte\n",
            "max_line_length = 60",
            PURE_RUST_RULES,
            False,
        ),
        # Jinja if/else + for loop with dirty formatting.
        (
            "select\n"
            "{% for c in ['a', 'b'] %}\n"
            "  {{ c }}  ,\n"
            "{% endfor %}\n"
            "  coalesce(x,  1) as z\n"
            "from tbl\n"
            "{% if true %}\n"
            "where x=1\n"
            "{% endif %}\n",
            "",
            PURE_RUST_TEMPLATED_RULES,
            True,
        ),
        # Jinja empty placeholder (issue #6261).
        (
            "select  {{ '' }} a  ,  b from tbl\n",
            "",
            PURE_RUST_TEMPLATED_RULES,
            True,
        ),
        # Templated keyword with ignore_templated_areas = True vs False.
        (
            "SELECT 1 FROM tbl;\n{{ 'select' }}  a  from  tbl2;\n",
            "ignore_templated_areas = True",
            PURE_RUST_TEMPLATED_RULES,
            True,
        ),
        (
            "SELECT 1 FROM tbl;\n{{ 'select' }}  a  from  tbl2;\n",
            "ignore_templated_areas = False",
            PURE_RUST_TEMPLATED_RULES,
            True,
        ),
        # Jinja + noqa together staying completely unmaterialized!
        (
            "{% set col = 'x' %}\n"
            "SELECT 1 FROM t0;\n"
            "select  {{ col }}  ,  a from tbl; -- noqa: CP01\n",
            "",
            PURE_RUST_TEMPLATED_RULES,
            True,
        ),
        # Templated skipped-source placeholder containing -- noqa.
        (
            "SELECT a FROM t0;\n"
            "{% if false %}\n"
            "-- noqa: disable=CP01\n"
            "{% endif %}\n"
            "select b from t1;\n",
            "",
            PURE_RUST_TEMPLATED_RULES,
            True,
        ),
        # Placeholder templater (colon style) dirty lint & fix staying unmaterialized.
        (
            "select  a  ,  b from tbl where id = :user_id and name = :name\n",
            "templater = placeholder\n"
            "[sqlfluff:templater:placeholder]\n"
            "param_style = colon\n"
            "user_id = 42\n"
            "name = 'alice'\n",
            PURE_RUST_TEMPLATED_RULES,
            True,
        ),
        # Templated arena-rule fix (LT01 / CV02 inside Jinja expression):
        # fixes touching templated code are discarded as unfixable.
        (
            "SELECT {{ 'ifnull(a, 0)' }} FROM tbl\n",
            "ignore_templated_areas = False",
            PURE_RUST_TEMPLATED_RULES,
            True,
        ),
        (
            "SELECT a{{ '+' }}b FROM tbl\n",
            "ignore_templated_areas = False",
            PURE_RUST_TEMPLATED_RULES,
            True,
        ),
        # Partly templated identifier triggers CP02 SourceFix fallback cleanly
        # with exact Python parity.
        (
            "{% set env = 'prod' %}\nselect a  ,  b from {{ env }}_MY_TBL\n",
            "",
            PURE_RUST_TEMPLATED_RULES,
            False,
        ),
    ],
)
def test_unmaterialized_templated_dirty_lint_and_fix_parity(
    monkeypatch, fix, sql, extra_cfg, rules, expect_unmat
):
    """Templated dirty lint & fix stay unmaterialized with exact Python parity."""
    mat_calls = 0
    orig_mat = RustParser.materialize_rs_tree

    def spy_mat(self, *args, **kwargs):
        nonlocal mat_calls
        mat_calls += 1
        return orig_mat(self, *args, **kwargs)

    monkeypatch.setattr(RustParser, "materialize_rs_tree", spy_mat)

    _assert_parity(
        sql,
        rules=rules,
        fix=fix,
        extra_cfg=extra_cfg,
        expect_unmaterialized=expect_unmat,
        warn_unused_ignores=True,
    )
    if expect_unmat:
        assert mat_calls == 0


def test_arena_fixes_unsafe_for_template_edge_cases():
    """Cover create_before, zero-width source replace, and cross-block fixes."""
    from sqlfluff.core.errors import _ArenaAnchor, _ArenaLintFix
    from sqlfluff.core.parser import PositionMarker
    from sqlfluff.core.rules.fix import arena_fixes_unsafe_for_template

    cfg = _make_config(use_rust_rules=True, rules="LT01")
    parsed = Linter(config=cfg).parse_string("SELECT {{ 'a' }} FROM tbl\n", config=cfg)
    tf = parsed.root_variant().templated_file
    assert tf is not None

    # Zero-width source slice replace is treated as safe (returns empty slices).
    zero_src_pm = PositionMarker(slice(7, 7), slice(7, 8), tf, 1, 8)
    zero_fix = _ArenaLintFix("replace", _ArenaAnchor(zero_src_pm, "a"), ("A",))
    assert not arena_fixes_unsafe_for_template([zero_fix], tf)

    # create_before on a literal token is safe.
    from_pm = PositionMarker(slice(17, 21), slice(9, 13), tf, 1, 18)
    assert not arena_fixes_unsafe_for_template(
        [_ArenaLintFix("create_before", _ArenaAnchor(from_pm, "FROM"), (" ",))], tf
    )
    # create_before inside a multi-char templated expression is unsafe.
    parsed_multi = Linter(config=cfg).parse_string(
        "SELECT {{ 'ab' }} FROM tbl\n", config=cfg
    )
    tf_multi = parsed_multi.root_variant().templated_file
    assert tf_multi is not None
    inner_tpl_pm = PositionMarker(slice(7, 17), slice(8, 9), tf_multi, 1, 8)
    assert arena_fixes_unsafe_for_template(
        [_ArenaLintFix("create_before", _ArenaAnchor(inner_tpl_pm, "b"), (" ",))],
        tf_multi,
    )

    # Multiple literal fixes spanning different template blocks are unsafe.
    parsed_blocks = Linter(config=cfg).parse_string(
        "SELECT a {% if true %}FROM tbl{% endif %}\n", config=cfg
    )
    tf_blocks = parsed_blocks.root_variant().templated_file
    assert tf_blocks is not None and parsed_blocks.tree is not None
    raw_segs = parsed_blocks.tree.raw_segments
    seg_a = next(s for s in raw_segs if s.raw == "a")
    seg_tbl = next(s for s in raw_segs if s.raw == "tbl")
    assert seg_a.pos_marker is not None and seg_tbl.pos_marker is not None
    fix_a = _ArenaLintFix("replace", _ArenaAnchor(seg_a.pos_marker, "a"), ("A",))
    fix_tbl = _ArenaLintFix(
        "replace", _ArenaAnchor(seg_tbl.pos_marker, "tbl"), ("TBL",)
    )
    assert not arena_fixes_unsafe_for_template([fix_a], tf_blocks)
    assert not arena_fixes_unsafe_for_template([fix_tbl], tf_blocks)
    assert arena_fixes_unsafe_for_template([fix_a, fix_tbl], tf_blocks)
