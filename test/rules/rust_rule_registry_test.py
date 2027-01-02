"""Tests for Step 4: Rust Rule Registry & Batch Runner (`RsRuleBatch`)."""

from unittest import mock

import pytest

from sqlfluff.core import FluffConfig, Linter
from sqlfluff.core.parser.rust_parser import _HAS_RUST_PARSER, RustParser
from sqlfluff.core.rules import BaseRule, LintFix, LintResult, RuleContext
from sqlfluff.core.rules.crawlers import SegmentSeekerCrawler
from sqlfluff.rules.capitalisation.CP01 import Rule_CP01
from sqlfluff.utils.reflow.config import ReflowConfig

if _HAS_RUST_PARSER:
    import sqlfluffrs

pytestmark = pytest.mark.skipif(
    not _HAS_RUST_PARSER, reason="Rust parser not available"
)

PURE_RUST_RULES = "CP01,CP02,CP03,CP04,CP05,CV02,LT01,LT02,LT05"
PURE_RUST_TEMPLATED_RULES = "CP01,CP02,CP03,CP04,CP05,CV02,LT01,LT05"


def _make_config(
    *,
    use_rust_rules: bool,
    rules: str | None = None,
    dialect: str = "ansi",
    extra_cfg: str = "",
) -> FluffConfig:
    lines = [
        "[sqlfluff]",
        f"dialect = {dialect}",
        "use_rust_parser = True",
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
    user_rules: list[type[BaseRule]] | None = None,
):
    cfg_rs = _make_config(
        use_rust_rules=True, rules=rules, dialect=dialect, extra_cfg=extra_cfg
    )
    cfg_py = _make_config(
        use_rust_rules=False, rules=rules, dialect=dialect, extra_cfg=extra_cfg
    )
    rs_res = Linter(config=cfg_rs, user_rules=user_rules).lint_string(sql, fix=fix)
    py_res = Linter(config=cfg_py, user_rules=user_rules).lint_string(sql, fix=fix)

    if expect_unmaterialized:
        assert rs_res.has_unmaterialized_rs_tree()

    rs_viols = rs_res.get_violations(warn_unused_ignores=warn_unused_ignores)
    py_viols = py_res.get_violations(warn_unused_ignores=warn_unused_ignores)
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


# ---------------------------------------------------------------------------
# 1. Direct PyO3 RsRuleSpec / RsRuleBatch / eval_rust_rule_batch contracts
# ---------------------------------------------------------------------------


def test_direct_rs_rule_batch_api_and_stop_on_non_empty():
    """Verify RsRuleSpec, RsRuleBatch, stop_on_non_empty, and start_idx."""
    cfg = _make_config(use_rust_rules=True, rules=PURE_RUST_RULES)
    reflow_cfg = ReflowConfig.from_fluff_config(cfg).get_rust_config()
    specs = [
        sqlfluffrs.RsRuleSpec.cp01("upper"),
        sqlfluffrs.RsRuleSpec.cp02("lower", "all", "ansi"),
        sqlfluffrs.RsRuleSpec.cv02(),
        sqlfluffrs.RsRuleSpec.lt01(reflow_cfg),
        sqlfluffrs.RsRuleSpec.lt02(reflow_cfg),
        sqlfluffrs.RsRuleSpec.lt05(False, False, False, reflow_cfg),
    ]
    assert [s.code for s in specs] == ["CP01", "CP02", "CV02", "LT01", "LT02", "LT05"]
    assert [s.needs_reflow for s in specs] == [False, False, False, True, True, True]

    batch = sqlfluffrs.RsRuleBatch(specs)
    assert len(batch) == 6
    assert batch.codes == ["CP01", "CP02", "CV02", "LT01", "LT02", "LT05"]

    parsed = Linter(config=cfg).parse_string(
        "SELECT  ifnull(BadCol, 0) FROM tbl\n", config=cfg
    )
    rs_tree = parsed.root_variant()._rs_tree
    assert rs_tree is not None

    # Full lint pass evaluates all 6 rules in 1 FFI call.
    full = sqlfluffrs.eval_rust_rule_batch(rs_tree, batch, 0, False)
    assert [slot for slot, _, _, _ in full] == [0, 1, 2, 3, 4, 5]
    # CP01 is clean, CP02/CV02/LT01 have findings.
    assert full[0][1] == 1 and full[0][2] == []
    assert full[1][1] == 1 and len(full[1][2]) == 1
    assert full[2][1] == 2 and len(full[2][2]) == 1
    assert full[3][1] == 2 and len(full[3][2]) >= 1

    # stop_on_non_empty stops right after CP02 (slot 1).
    stopped = sqlfluffrs.eval_rust_rule_batch(rs_tree, batch, 0, True)
    assert [slot for slot, _, _, _ in stopped] == [0, 1]

    # Resuming at slot 2 stops right after CV02 (slot 2).
    resumed = sqlfluffrs.eval_rust_rule_batch(rs_tree, batch, 2, True)
    assert [slot for slot, _, _, _ in resumed] == [2]


def test_direct_batch_lt05_handles_ignore_url_comment_lines_natively():
    """LT05 evaluates ignore_url_comment_lines natively in Rust (kind_tag=2)."""
    cfg = _make_config(
        use_rust_rules=True,
        rules="LT05",
        extra_cfg="max_line_length = 25\n",
    )
    reflow_cfg = ReflowConfig.from_fluff_config(cfg).get_rust_config()
    batch = sqlfluffrs.RsRuleBatch(
        [sqlfluffrs.RsRuleSpec.lt05(False, False, True, reflow_cfg)]
    )
    parsed = Linter(config=cfg).parse_string(
        "-- https://example.com/very/long/url/path\nSELECT 1\n", config=cfg
    )
    rs_tree = parsed.root_variant()._rs_tree
    assert rs_tree is not None

    out = sqlfluffrs.eval_rust_rule_batch(rs_tree, batch, 0, False)
    assert len(out) == 1
    slot, kind_tag, payload, elapsed = out[0]
    assert slot == 0
    assert kind_tag == 2
    assert payload == []
    assert elapsed >= 0.0


# ---------------------------------------------------------------------------
# 2. Single-FFI batch execution & zero-materialization guarantees
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT\n    COALESCE(col_a, 0) AS a,\n    col_b\nFROM tbl\n",
        (
            "select  ifnull(Col_A,  0) as a_col, cast(b as varchar(10)) "
            "from tbl where flag=true and x is not null\n"
        ),
    ],
)
def test_pure_rust_runs_in_single_ffi_call_without_materialization(monkeypatch, sql):
    """9-rule clean and dirty lint execute in 1 FFI call with 0 materialization."""
    mat_calls = 0
    orig_mat = RustParser.materialize_rs_tree

    def spy_mat(self, *args, **kwargs):
        nonlocal mat_calls
        mat_calls += 1
        return orig_mat(self, *args, **kwargs)

    monkeypatch.setattr(RustParser, "materialize_rs_tree", spy_mat)

    with mock.patch(
        "sqlfluffrs.eval_rust_rule_batch", wraps=sqlfluffrs.eval_rust_rule_batch
    ) as batch_spy:
        rs_res, _ = _assert_parity(
            sql,
            rules=PURE_RUST_RULES,
            fix=False,
            expect_unmaterialized=True,
        )

    assert mat_calls == 0
    assert batch_spy.call_count == 1
    # Verify rule_timings populated in exact rule order.
    expected_codes = PURE_RUST_RULES.split(",")
    recorded_codes = [code for code, _, _ in rs_res.timings.rule_timings]
    assert recorded_codes == expected_codes
    assert all(t >= 0.0 for _, _, t in rs_res.timings.rule_timings)


def test_hybrid_81_rule_lint_pre_evaluates_all_9_rust_rules_in_one_ffi_call():
    """81-rule hybrid fix=False runs all 9 Rust rules in 1 FFI call sharing 1 ReflowSequence."""
    sql = (
        "select  ifnull(Col_A,  0) as a_col, cast(b as varchar(10)) "
        "from tbl where flag=true and x is not null\n"
    )
    with mock.patch(
        "sqlfluffrs.eval_rust_rule_batch", wraps=sqlfluffrs.eval_rust_rule_batch
    ) as batch_spy:
        rs_res, _ = _assert_parity(
            sql,
            rules=None,
            fix=False,
            expect_unmaterialized=False,
        )

    assert batch_spy.call_count == 1
    batch_arg = batch_spy.call_args.args[1]
    assert batch_arg.codes == PURE_RUST_RULES.split(",")
    # Verify all 9 Rust rules appear in rule_timings in exact pack order.
    timing_codes = [code for code, _, _ in rs_res.timings.rule_timings]
    rust_positions = [timing_codes.index(c) for c in PURE_RUST_RULES.split(",")]
    assert rust_positions == sorted(rust_positions)


def test_batch_cache_reuses_rs_rule_batch_across_files_and_invalidates_on_inline_config():
    """RsRuleBatch is built once across files and invalidated by inline config directives."""
    cfg = _make_config(
        use_rust_rules=True,
        rules=PURE_RUST_RULES,
        extra_cfg=(
            "[sqlfluff:rules:capitalisation.keywords]\nignore_words = foo,bar\n"
        ),
    )
    linter = Linter(config=cfg)
    files = [f"SELECT col_{i} FROM tbl_{i}\n" for i in range(6)]

    with mock.patch("sqlfluffrs.RsRuleBatch", wraps=sqlfluffrs.RsRuleBatch) as ctor_spy:
        for sql in files:
            res = linter.lint_string(sql, fix=False)
            assert res.violations == []
        # All 6 unmodified files share the exact same cached RsRuleBatch!
        assert ctor_spy.call_count == 1

        # An inline config directive mutates config -> bumps _cache_token ->
        # compiles a fresh RsRuleBatch with the overridden max_line_length.
        inline_sql = (
            "-- sqlfluff:max_line_length:20\nSELECT very_long_column_name FROM tbl\n"
        )
        res_inline = linter.lint_string(inline_sql, fix=False)
        assert ctor_spy.call_count == 2
        assert any(v.rule_code() == "LT05" for v in res_inline.get_violations())


# ---------------------------------------------------------------------------
# 3. Full parity across dirty, noqa, templated, dialects, regex, and plugins
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("fix", [False, True])
@pytest.mark.parametrize(
    "sql,rules,dialect,extra_cfg,expect_unmat",
    [
        # Dirty 9-rule plain SQL.
        (
            "select  ifnull(Col_A,0) as Alias_A, nvl(Other_B,  true) as b_col, "
            "cast(Val_C as varchar(100)) + count(distinct X_D) as c_col\n"
            "from   my_Table as T_1\n"
            "where  T_1.flag=false  and  T_1.status is not null\n",
            PURE_RUST_RULES,
            "ansi",
            "max_line_length = 55",
            True,
        ),
        # Noqa inline + disable/enable range.
        (
            "SELECT a FROM t0;\n"
            "-- noqa: disable=CP01\n"
            "select  ifnull(a,  0) as b from t1;\n"
            "-- noqa: enable=CP01\n"
            "select  c  ,  d from t2; -- noqa: LT01\n",
            PURE_RUST_RULES,
            "ansi",
            "",
            True,
        ),
        # Templated Jinja query with all templated-capable Rust rules.
        (
            "{% set tbl = 'users' %}\n"
            "select  ifnull(a,  0) as x  ,  b from {{ tbl }} where flag=true\n",
            PURE_RUST_TEMPLATED_RULES,
            "ansi",
            "max_line_length = 50",
            True,
        ),
        # ClickHouse skips CP02/CP03/CP05 while still running CP01/CP04/CV02/LT*.
        (
            "select  ifnull(MyCol,  0) as AliasCol, cast(x as String) "
            "from MyTable where flag=true\n",
            PURE_RUST_RULES,
            "clickhouse",
            "",
            True,
        ),
        # ignore_words_regex excludes CP01 from RsRuleBatch while batching the rest.
        (
            "select  ifnull(Col_A,  0) as b_col from tbl where flag=true\n",
            PURE_RUST_RULES,
            "ansi",
            "[sqlfluff:rules:capitalisation.keywords]\nignore_words_regex = ^sel\n",
            False,
        ),
        # LT05 ignore_url_comment_lines runs natively in Rust on commented SQL.
        (
            "-- https://example.com/very/long/url/exceeding/the/line/length/limit\n"
            "select  a  ,  b from tbl\n",
            PURE_RUST_RULES,
            "ansi",
            "max_line_length = 30\n"
            "[sqlfluff:rules:layout.long_lines]\nignore_url_comment_lines = True\n",
            True,
        ),
        # Full 81-rule hybrid dirty SQL.
        (
            "with\n"
            "  cte_0 as (select a_0  ,  Col_B, ifnull(a_0, Col_B) as c_0 "
            "from tbl_0 where x_0=1 and flag=true)\n"
            "select a_0 , c_0 from cte_0\n",
            None,
            "ansi",
            "max_line_length = 60",
            False,
        ),
    ],
)
def test_registry_parity_matrix(fix, sql, rules, dialect, extra_cfg, expect_unmat):
    """Exact parity between Rust batch registry and pure Python across scenarios."""
    _assert_parity(
        sql,
        rules=rules,
        fix=fix,
        dialect=dialect,
        extra_cfg=extra_cfg,
        expect_unmaterialized=expect_unmat,
        warn_unused_ignores=True,
    )


def test_registry_custom_plugin_and_cp01_subclass_interoperability():
    """Custom plugin rules and Rule_CP01 subclasses run cleanly alongside RsRuleBatch."""

    class Rule_ZZ01(BaseRule):
        """Custom plugin rule renaming old_col to new_col."""

        groups = ("all",)
        crawl_behaviour = SegmentSeekerCrawler({"naked_identifier"})
        is_fix_compatible = True

        def _eval(self, context: RuleContext):
            if context.segment.raw == "old_col":
                return LintResult(
                    anchor=context.segment,
                    fixes=[
                        LintFix.replace(
                            context.segment,
                            [context.segment.edit("new_col")],
                        )
                    ],
                    description="Rename old_col to new_col.",
                )
            return None

    class Rule_ZZ02(Rule_CP01):
        """Custom CP01 subclass that must not be hijacked by built-in CP01 spec."""

        name = "capitalisation.custom_plugin"
        groups = ("all",)

    sql = "select  ifnull(old_col,  0) as a_col from tbl where flag=true\n"
    extra_cfg = (
        "[sqlfluff:rules:capitalisation.custom_plugin]\n"
        "capitalisation_policy = upper\n"
        "ignore_words = None\n"
        "ignore_words_regex = None\n"
    )
    for fix in (False, True):
        _assert_parity(
            sql,
            rules=f"{PURE_RUST_RULES},ZZ01,ZZ02",
            fix=fix,
            extra_cfg=extra_cfg,
            user_rules=[Rule_ZZ01, Rule_ZZ02],
        )


def test_registry_edge_cases_and_cache_coverage(monkeypatch):
    """Cover batch cache eviction, RulePack pickling, exception fallback, and regex guards."""
    import pickle

    from sqlfluff.core.linter.linter import (
        _MAX_BATCH_CACHE_ENTRIES_PER_RULEPACK,
        _get_rust_lint_batch_plan,
        _rulepack_batch_cache,
    )

    # 1. Batch cache eviction + RulePack.__getstate__ stripping.
    base_cfg = _make_config(use_rust_rules=True, rules="CP01,LT01")
    pack = Linter(config=base_cfg).get_rulepack()
    for i in range(_MAX_BATCH_CACHE_ENTRIES_PER_RULEPACK + 2):
        cfg_i = base_cfg.copy()
        cfg_i.set_value(["core", "max_line_length"], 80 + i)
        plan = _get_rust_lint_batch_plan(pack, cfg_i)
        assert plan.batch is not None
    assert len(_rulepack_batch_cache(pack)) <= _MAX_BATCH_CACHE_ENTRIES_PER_RULEPACK
    restored_pack = pickle.loads(pickle.dumps(pack))
    assert "_rust_batch_cache" not in restored_pack.__dict__

    # 2. eval_rust_rule_batch raising falls back cleanly on both unmaterialized & hybrid.
    def _boom(*args, **kwargs):
        raise RuntimeError("injected batch error")

    with monkeypatch.context() as mp:
        mp.setattr(sqlfluffrs, "eval_rust_rule_batch", _boom)
        res_unmat = Linter(
            config=_make_config(use_rust_rules=True, rules="CP01,LT01")
        ).lint_string("SELECT  1 from tbl\n", fix=False)
        assert {v.rule_code() for v in res_unmat.get_violations()} == {"CP01", "LT01"}
        res_hybrid = Linter(
            config=_make_config(use_rust_rules=True, rules="CP01,LT01,ST01")
        ).lint_string("SELECT  1 from tbl\n", fix=False)
        assert {v.rule_code() for v in res_hybrid.get_violations()} == {"CP01", "LT01"}

    # 3. LT02 declining inside _lint_unmaterialized (templated SQL) falls back cleanly.
    res_tmpl = Linter(
        config=_make_config(use_rust_rules=True, rules="CP01,LT02")
    ).lint_string("{% set x = 1 %}\nSELECT {{ x }} from tbl\n", fix=False)
    assert any(v.rule_code() == "CP01" for v in res_tmpl.get_violations())

    # 4. ignore_words_regex disables Rust batch spec for CP02-CP05.
    regex_cfg = (
        "[sqlfluff:rules:capitalisation.identifiers]\nignore_words_regex = ^foo\n"
        "[sqlfluff:rules:capitalisation.functions]\nignore_words_regex = ^bar\n"
        "[sqlfluff:rules:capitalisation.literals]\nignore_words_regex = ^true\n"
        "[sqlfluff:rules:capitalisation.types]\nignore_words_regex = ^int\n"
    )
    _assert_parity(
        "select foo_col, bar(true), cast(1 as int) from tbl\n",
        rules="CP02,CP03,CP04,CP05",
        fix=False,
        extra_cfg=regex_cfg,
        expect_unmaterialized=False,
    )

    # 5. Monkeypatching individual Rust entry points disables batch specs for CP03-CP05.
    cfg_cp345 = _make_config(use_rust_rules=True, rules="CP03,CP04,CP05")
    dialect = cfg_cp345.get("dialect_obj")
    rules_345 = Linter(config=cfg_cp345).get_rulepack().rules
    with monkeypatch.context() as mp:
        for fn_name in ("cp03_violations", "cp04_violations", "cp05_violations"):
            mp.setattr(sqlfluffrs, fn_name, lambda *a, **k: [])
        for rule in rules_345:
            assert rule._rust_rule_spec(dialect, cfg_cp345) is None

    # 6. CP02 with unquoted_identifiers_policy=none skips Rust batch construction.
    cfg_cp02_none = _make_config(
        use_rust_rules=True,
        rules="CP02",
        extra_cfg=(
            "[sqlfluff:rules:capitalisation.identifiers]\n"
            "unquoted_identifiers_policy = none\n"
        ),
    )
    cp02_rule = Linter(config=cfg_cp02_none).get_rulepack().rules[0]
    assert (
        cp02_rule._rust_rule_spec(cfg_cp02_none.get("dialect_obj"), cfg_cp02_none)
        is None
    )
    _assert_parity(
        "SELECT BadCol FROM tbl\n",
        rules="CP02",
        fix=False,
        extra_cfg=(
            "[sqlfluff:rules:capitalisation.identifiers]\n"
            "unquoted_identifiers_policy = none\n"
        ),
        expect_unmaterialized=True,
    )

    # 7. RsRuleBatch rejects specs carrying conflicting RsReflowConfig values.
    cfg_a = _make_config(
        use_rust_rules=True, rules="LT01", extra_cfg="max_line_length = 80\n"
    )
    cfg_b = _make_config(
        use_rust_rules=True, rules="LT05", extra_cfg="max_line_length = 40\n"
    )
    rc_a = ReflowConfig.from_fluff_config(cfg_a).get_rust_config()
    rc_b = ReflowConfig.from_fluff_config(cfg_b).get_rust_config()
    with pytest.raises(ValueError, match="same RsReflowConfig"):
        sqlfluffrs.RsRuleBatch(
            [
                sqlfluffrs.RsRuleSpec.lt01(rc_a),
                sqlfluffrs.RsRuleSpec.lt05(False, False, False, rc_b),
            ]
        )
