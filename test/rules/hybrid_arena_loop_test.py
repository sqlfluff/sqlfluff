"""Tests for hybrid arena-first execution (_RustArenaSession) in _lint_fix_parsed."""

import pytest

from sqlfluff.core import FluffConfig, Linter
from sqlfluff.core.linter import linter as linter_mod
from sqlfluff.core.parser import rust_parser
from sqlfluff.core.parser.rust_parser import _HAS_RUST_PARSER, RustParser
from sqlfluff.core.rules import BaseRule, LintFix, LintResult, RuleContext
from sqlfluff.core.rules.crawlers import SegmentSeekerCrawler

pytestmark = pytest.mark.skipif(
    not _HAS_RUST_PARSER, reason="Rust parser not available"
)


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
    warn_unused_ignores: bool = False,
    user_rules: list[type[BaseRule]] | None = None,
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
    rs_res = Linter(config=cfg_rs, user_rules=user_rules).lint_string(sql, fix=fix)
    py_res = Linter(config=cfg_py, user_rules=user_rules).lint_string(sql, fix=fix)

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

    return rs_res, py_res


@pytest.mark.parametrize("fix", [False, True])
@pytest.mark.parametrize(
    "sql,extra_cfg",
    [
        # Plain dirty SQL with full 81-rule default ruleset.
        (
            "with\n"
            "  cte_0 as (select a_0  ,  b_0, ifnull(a_0, b_0) as c_0 "
            "from tbl_0 where x_0=1 and y_0=2 and z_0=3),\n"
            "  cte_1 as (select a_1  ,  b_1, nvl(a_1, b_1) as c_1 "
            "from tbl_1 where x_1=1 and y_1=2 and z_1=3)\n"
            "select a_1 , b_1 from cte_1\n",
            "",
        ),
        # Full 81-rule default ruleset with noqa directives.
        (
            "with\n"
            "  -- noqa: disable=CP01\n"
            "  cte_0 as (select a_0  ,  b_0 from tbl_0 where x_0=1),\n"
            "  -- noqa: enable=CP01\n"
            "  cte_1 as (select a_1  ,  b_1 from tbl_1 where x_1=1) -- noqa: LT05\n"
            "select a_1 , b_1 from cte_1\n",
            "max_line_length = 45",
        ),
        # Full 81-rule default ruleset with Jinja templates.
        (
            "{% set tbl = 'base_tbl' %}\n"
            "with\n"
            "  cte_0 as (select a_0  ,  b_0, ifnull(a_0, 0) as c_0 "
            "from {{ tbl }} where x_0=1)\n"
            "select a_0 , c_0 from cte_0\n",
            "",
        ),
        # Hybrid CP02 snake_case (length-changing leaf edit) + Python rule AL01.
        (
            "select camelCaseCol, otherCol from myTable t\n",
            "rules = AL01,CP01,CP02\n"
            "[sqlfluff:rules:capitalisation.identifiers]\n"
            "extended_capitalisation_policy = snake",
        ),
    ],
)
def test_hybrid_81_rule_parity(fix, sql, extra_cfg):
    """Hybrid arena-first execution matches pure Python across all 81 rules."""
    _assert_parity(
        sql,
        rules=None,
        fix=fix,
        extra_cfg=extra_cfg,
        warn_unused_ignores=True,
    )


def test_hybrid_chains_consecutive_rust_rules_into_single_flush(monkeypatch):
    """Consecutive LT01->LT02 chain on arena and flush once before Python rule."""
    sql = "select  a  ,  b\nfrom tbl\nwhere  x=1\n  and y=2\n"

    mat_calls = 0
    apply_fixes_rust_calls = 0
    apply_arena_calls = 0
    orig_mat = RustParser.materialize_rs_tree
    orig_apply_fixes = rust_parser.apply_fixes_rust
    orig_apply_arena = rust_parser.apply_arena_fixes_rust

    def spy_mat(self, *args, **kwargs):
        nonlocal mat_calls
        mat_calls += 1
        return orig_mat(self, *args, **kwargs)

    def spy_apply_fixes(*args, **kwargs):
        nonlocal apply_fixes_rust_calls
        apply_fixes_rust_calls += 1
        return orig_apply_fixes(*args, **kwargs)

    def spy_apply_arena(*args, **kwargs):
        nonlocal apply_arena_calls
        apply_arena_calls += 1
        return orig_apply_arena(*args, **kwargs)

    monkeypatch.setattr(RustParser, "materialize_rs_tree", spy_mat)
    monkeypatch.setattr(rust_parser, "apply_fixes_rust", spy_apply_fixes)
    monkeypatch.setattr(rust_parser, "apply_arena_fixes_rust", spy_apply_arena)

    cfg_rs = _make_config(use_rust_rules=True, rules="LT01,LT02,LT03")
    cfg_py = _make_config(use_rust_rules=False, rules="LT01,LT02,LT03")
    py_res = Linter(config=cfg_py).lint_string(sql, fix=True)

    mat_calls = 0
    apply_fixes_rust_calls = 0
    apply_arena_calls = 0
    rs_res = Linter(config=cfg_rs).lint_string(sql, fix=True)

    assert rs_res.fix_string() == py_res.fix_string()
    assert [v.to_dict() for v in rs_res.get_violations()] == [
        v.to_dict() for v in py_res.get_violations()
    ]
    # LT01 and LT02 both ran via apply_arena_fixes_rust, NOT apply_fixes_rust!
    assert apply_arena_calls >= 2
    assert apply_fixes_rust_calls == 0
    # 1 initial parse materialization + 1 flush after LT01+LT02 before LT03
    # (instead of materializing after BOTH LT01 and LT02).
    assert mat_calls == 2


def test_hybrid_custom_python_plugin_rule_order_and_noqa_batching(monkeypatch):
    """Custom Python plugin rule + Rust rules with noqa preserve order & batching."""

    class Rule_ZZ01(BaseRule):
        """Custom plugin rule replacing foo_col with bar_col."""

        groups = ("all",)
        crawl_behaviour = SegmentSeekerCrawler({"naked_identifier"})
        is_fix_compatible = True

        def _eval(self, context: RuleContext):
            if context.segment.raw == "foo_col":
                return LintResult(
                    anchor=context.segment,
                    fixes=[
                        LintFix.replace(
                            context.segment,
                            [context.segment.edit("bar_col")],
                        )
                    ],
                    description="Rename foo_col to bar_col.",
                )
            return None

    sql = (
        "SELECT a FROM t0;\n"
        "select  foo_col  ,  b  from tbl; -- noqa: LT01\n"
        "select  c  ,  d from tbl2;\n"
    )
    leaf_flushes = 0
    orig_leaf_flush = linter_mod._apply_leaf_text_edits

    def spy_leaf_flush(*args, **kwargs):
        nonlocal leaf_flushes
        leaf_flushes += 1
        return orig_leaf_flush(*args, **kwargs)

    monkeypatch.setattr(linter_mod, "_apply_leaf_text_edits", spy_leaf_flush)

    rs_res, py_res = _assert_parity(
        sql,
        rules="CP01,CP02,LT01,ZZ01",
        fix=True,
        user_rules=[Rule_ZZ01],
        warn_unused_ignores=True,
    )
    fixed = rs_res.fix_string()[0]
    assert "SELECT  bar_col  ,  b  FROM tbl; -- noqa: LT01\n" in fixed
    assert "SELECT c, d FROM tbl2;\n" in fixed
    # CP01->LT01 stayed on the arena and flushed once via materialize_rs_tree
    # before ZZ01 (no intermediate leaf flush needed).
    assert leaf_flushes == 0

    # Pure leaf-edit Rust rules + custom plugin rule WITH noqa still use the
    # fast _apply_leaf_text_edits flush.
    _assert_parity(
        sql,
        rules="CP01,CP02,ZZ01",
        fix=True,
        user_rules=[Rule_ZZ01],
        warn_unused_ignores=True,
    )
    assert leaf_flushes >= 1


def test_hybrid_rebuilt_arena_has_full_metadata_false_preserves_kwargs(monkeypatch):
    """Rebuilt arena (has_full_metadata=False) safely declines arena materialization."""
    from sqlfluff.rules.convention.CV02 import Rule_CV02

    sql = 'SELECT "Quoted_Col"  ,  IFNULL(b, 0) from tbl -- note\n'
    cfg = _make_config(use_rust_rules=True, rules="CP01,CV02,LT01,AL01")
    linter = Linter(config=cfg)
    parsed = linter.parse_string(sql, config=cfg)
    tree = parsed.tree
    assert tree is not None and tree._rs_tree is not None
    assert tree._rs_tree.has_full_metadata is True

    rebuilt = rust_parser.rebuild_rs_tree(tree, parsed.root_variant().templated_file)
    assert rebuilt is not None
    assert rebuilt.has_full_metadata is False

    cv02_eval_rust_calls = 0
    orig_cv02_eval_rust = Rule_CV02._eval_rust

    def spy_cv02_eval_rust(self, context):
        nonlocal cv02_eval_rust_calls
        cv02_eval_rust_calls += 1
        return orig_cv02_eval_rust(self, context)

    monkeypatch.setattr(Rule_CV02, "_eval_rust", spy_cv02_eval_rust)

    # Attach the lossy rebuilt arena and run hybrid lint_fix_parsed: must NOT
    # lose quoted_value or trim_start on the resulting tree, and CV02 falls
    # back cleanly through _eval_rust() on the rebuilt arena.
    tree._rs_tree = rebuilt
    rule_pack = linter.get_rulepack(config=cfg)
    fixed_tree, _, _, _ = Linter.lint_fix_parsed(
        tree,
        config=cfg,
        rule_pack=rule_pack,
        fix=True,
        templated_file=parsed.root_variant().templated_file,
    )
    assert cv02_eval_rust_calls >= 1
    assert fixed_tree.raw == 'SELECT "Quoted_Col", COALESCE(b, 0) FROM tbl -- note\n'
    quoted = next(s for s in fixed_tree.raw_segments if s.raw == '"Quoted_Col"')
    assert quoted.quoted_value is not None
    comment = next(s for s in fixed_tree.raw_segments if s.is_type("inline_comment"))
    assert comment.trim_start == ("--", "#")


def test_hybrid_runaway_limit_rollback(monkeypatch):
    """Hybrid loop honors runaway_limit and rolls back without corrupting SQL."""
    from sqlfluff.rules.capitalisation.CP01 import Rule_CP01

    step = 0

    def endless_edits(self, rs_tree, dialect, config):
        nonlocal step
        step += 1
        vals = ["sELECT", "seLECT", "selECT", "seleCT"]
        return [(0, vals[step % len(vals)], "endless")]

    cfg = _make_config(
        use_rust_rules=True,
        rules="AL01,CP01",
        extra_cfg="runaway_limit = 2",
    )
    with monkeypatch.context() as mp:
        mp.setattr(Rule_CP01, "_eval_rust_leaf_edits", endless_edits)
        res = Linter(config=cfg).lint_string("SELECT 1\n", fix=True)
        assert res.fix_string() == ("SELECT 1\n", False)
        assert res.violations and all(not v.fixable for v in res.violations)


def test_hybrid_arena_session_edge_cases(monkeypatch):
    """Cover oscillation, repeated no-op sig, templated leaf discard, OOB, and arena+leaf flush."""
    from sqlfluff.rules.capitalisation.CP01 import Rule_CP01
    from sqlfluff.rules.layout.LT01 import Rule_LT01

    cfg_lt01_al01 = _make_config(use_rust_rules=True, rules="LT01,AL01")

    # 1. Oscillating arena rule triggers warn_unfixable in _apply_arena_raw_fixes.
    osc = 0

    def arena_oscillate(self, rs_tree, dialect, config):
        nonlocal osc
        osc += 1
        ws = "  " if osc % 2 == 1 else " "
        return [(2, "osc", [("replace", 2, [("whitespace", ws)])], False)]

    with monkeypatch.context() as mp:
        mp.setattr(Rule_LT01, "_eval_rust_arena", arena_oscillate)
        res = Linter(config=cfg_lt01_al01).lint_string("SELECT 1\n", fix=True)
        assert res.fix_string()[0] == "SELECT  1\n"

    # 2. Repeated identical arena no-op hits _last_arena_fixes_sig guard.
    with monkeypatch.context() as mp:
        mp.setattr(Rule_LT01, "lint_phase", "post")
        mp.setattr(
            Rule_LT01,
            "_eval_rust_arena",
            lambda self, rs_tree, dialect, config: [
                (2, "noop", [("replace", 2, [("whitespace", " ")])], False)
            ],
        )
        res = Linter(config=cfg_lt01_al01).lint_string("SELECT 1\n", fix=True)
        assert res.fix_string()[0] == "SELECT 1\n"

    # 3. Out-of-bounds leaf & arena results fall back cleanly for fix=False and fix=True.
    cfg_cp01_al01 = _make_config(use_rust_rules=True, rules="CP01,AL01")
    with monkeypatch.context() as mp:
        mp.setattr(
            Rule_CP01,
            "_eval_rust_leaf_edits",
            lambda self, rs_tree, dialect, config: [(9999, "X", "oob")],
        )
        mp.setattr(Rule_CP01, "_eval_rust", lambda self, ctx: None)
        res_lint = Linter(config=cfg_cp01_al01).lint_string("SELECT 1\n", fix=False)
        assert res_lint.get_violations() == []

    with monkeypatch.context() as mp:
        mp.setattr(
            Rule_LT01,
            "_eval_rust_arena",
            lambda self, rs_tree, dialect, config: [
                (9999, "oob", [("delete", 9999, [])], False)
            ],
        )
        for fix in (False, True):
            res = Linter(config=cfg_lt01_al01).lint_string("SELECT  1\n", fix=fix)
            if fix:
                assert res.fix_string()[0] == "SELECT 1\n"

    # 4. Template-unsafe leaf & arena edits in hybrid mode discard fixes while
    # keeping first-pass violations.
    _assert_parity(
        "SELECT 1 FROM tbl;\n{{ 'select' }} {{ 'ifnull(a, 0)' }} FROM tbl2;\n",
        rules="CP01,CV02,AL01",
        fix=True,
        extra_cfg="ignore_templated_areas = False",
    )

    # 5. Arena edit (LT01) followed by leaf-edit batch (CP01) flushes via
    # _leaf_batch.finish() + materialize_rs_tree in "arena" mode.
    cp01_calls = 0

    def cp01_on_second_pass(self, rs_tree, dialect, config):
        nonlocal cp01_calls
        cp01_calls += 1
        if cp01_calls == 2:
            return [(0, "select", "test")]
        return []

    cfg_combo = _make_config(use_rust_rules=True, rules="AA01,CP01,LT01")

    class Rule_AA01(BaseRule):
        """Read-only Python rule so pass 2+ skips it and keeps arena dirty."""

        groups = ("all",)
        crawl_behaviour = SegmentSeekerCrawler({"select_statement"})
        is_fix_compatible = False

        def _eval(self, context: RuleContext):
            return None

    with monkeypatch.context() as mp:
        mp.setattr(Rule_CP01, "_eval_rust_leaf_edits", cp01_on_second_pass)
        res = Linter(config=cfg_combo, user_rules=[Rule_AA01]).lint_string(
            "SELECT  1\n", fix=True
        )
        assert res.fix_string()[0] == "select 1\n"
