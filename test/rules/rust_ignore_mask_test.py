"""Tests for Rust/Arena IgnoreMask (noqa) without BaseSegment materialization."""

import pytest

from sqlfluff.core import FluffConfig, Linter
from sqlfluff.core.errors import SQLParseError
from sqlfluff.core.parser import rust_parser
from sqlfluff.core.parser.rust_parser import _HAS_RUST_PARSER, RustParser
from sqlfluff.core.rules.noqa import IgnoreMask

pytestmark = pytest.mark.skipif(
    not _HAS_RUST_PARSER, reason="Rust parser not available"
)

PURE_RUST_RULES = "CP01,CP02,CP03,CP04,CP05,CV02,LT01,LT02,LT05"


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
    "sql,dialect,extra_cfg,rules",
    [
        # Single-line bare noqa suppresses all rules & fixes on that line.
        (
            "select a  ,  b from tbl; -- noqa\nselect  c from t2;\n",
            "ansi",
            "",
            PURE_RUST_RULES,
        ),
        # Rule-specific single-line noqa: CP01 ignored, LT01 still fixed (and vice versa).
        (
            "SELECT a FROM t1;\nselect a  ,  b from tbl; -- noqa: CP01\n",
            "ansi",
            "",
            PURE_RUST_RULES,
        ),
        (
            "SELECT a FROM t1;\nselect a  ,  b from tbl; -- noqa: LT01\n",
            "ansi",
            "",
            PURE_RUST_RULES,
        ),
        # Disable/enable range for CP01 while LT01 still runs inside the range.
        (
            "SELECT a FROM t0;\n"
            "-- noqa: disable=CP01\n"
            "select a  ,  b from tbl;\n"
            "-- noqa: enable=CP01\n"
            "select c  ,  d from tbl2;\n",
            "ansi",
            "",
            PURE_RUST_RULES,
        ),
        # Block comment noqa (inline and disable/enable).
        (
            "SELECT a FROM t0;\n"
            "/* noqa: disable=all */\n"
            "select a  ,  b from tbl;\n"
            "/* noqa: enable=all */\n"
            "select c  ,  d from tbl2; /* noqa: LT01 */\n",
            "ansi",
            "",
            PURE_RUST_RULES,
        ),
        # Comment text preceding inline -- noqa.
        (
            "SELECT a FROM t0;\n"
            "select a  ,  b from tbl; -- some note -- noqa: CP01, LT01\n",
            "ansi",
            "",
            PURE_RUST_RULES,
        ),
        # Hash comment prefix in MySQL and // comment prefix in Snowflake.
        (
            "SELECT a FROM t0;\nselect a  ,  b from tbl; # noqa: CP01\n",
            "mysql",
            "",
            PURE_RUST_RULES,
        ),
        (
            "SELECT a FROM t0;\nselect a  ,  b from tbl; // noqa: CP01\n",
            "snowflake",
            "",
            PURE_RUST_RULES,
        ),
        # LT05 long-line noqa prevents wrapping that line while wrapping others.
        (
            "SELECT\n"
            "    very_long_column_name_one, very_long_column_name_two -- noqa: LT05\n"
            "FROM very_long_table_name_that_should_be_wrapped_here\n",
            "ansi",
            "max_line_length = 40",
            PURE_RUST_RULES,
        ),
        # disable_noqa = True ignores noqa comments completely.
        (
            "SELECT a FROM t0;\nselect a  ,  b from tbl; -- noqa: CP01\n",
            "ansi",
            "disable_noqa = True",
            PURE_RUST_RULES,
        ),
        # disable_noqa_except allows only specified rule.
        (
            "SELECT a FROM t0;\nselect a  ,  b from tbl; -- noqa: CP01, LT01\n",
            "ansi",
            "disable_noqa = True\ndisable_noqa_except = CP01",
            PURE_RUST_RULES,
        ),
        # Unused noqa directives with warn_unused_ignores.
        (
            "SELECT a FROM tbl; -- noqa: CP01\n"
            "-- noqa: disable=LT05\n"
            "SELECT b FROM tbl2;\n"
            "-- noqa: enable=LT05\n",
            "ansi",
            "",
            PURE_RUST_RULES,
        ),
        # Malformed noqa produces SQLParseError with _ArenaAnchor and stays unmaterialized.
        (
            "SELECT a FROM tbl -- noqa bad_syntax\n",
            "ansi",
            "",
            PURE_RUST_RULES,
        ),
        (
            "SELECT a FROM tbl -- noqa: disable\n",
            "ansi",
            "",
            PURE_RUST_RULES,
        ),
    ],
)
def test_unmaterialized_noqa_parity(monkeypatch, fix, sql, dialect, extra_cfg, rules):
    """Pure-Rust runs with noqa directives stay unmaterialized with exact parity."""
    mat_calls = 0
    orig_mat = RustParser.materialize_rs_tree

    def spy_mat(self, *args, **kwargs):
        nonlocal mat_calls
        mat_calls += 1
        return orig_mat(self, *args, **kwargs)

    monkeypatch.setattr(RustParser, "materialize_rs_tree", spy_mat)

    rs_res, py_res = _assert_parity(
        sql,
        rules=rules,
        fix=fix,
        dialect=dialect,
        extra_cfg=extra_cfg,
        expect_unmaterialized=True,
        warn_unused_ignores=True,
    )
    assert mat_calls == 0

    # Verify malformed noqa parse errors carry identical serialized positions.
    rs_parse_errs = [v for v in rs_res.violations if isinstance(v, SQLParseError)]
    py_parse_errs = [v for v in py_res.violations if isinstance(v, SQLParseError)]
    assert [v.to_dict() for v in rs_parse_errs] == [v.to_dict() for v in py_parse_errs]


def test_noqa_ignored_line_not_fixed_across_multiple_passes():
    """Verify pass-2+ fixes never modify lines suppressed by noqa."""
    sql = (
        "SELECT x FROM t0;\n"
        "select  a  ,  b  from  tbl; -- noqa: CP01\n"
        "select  c  from  tbl2;\n"
    )
    rs_res, py_res = _assert_parity(
        sql,
        rules=PURE_RUST_RULES,
        fix=True,
        expect_unmaterialized=True,
        warn_unused_ignores=True,
    )
    fixed, changed = rs_res.fix_string()
    assert changed is True
    assert "select a, b from tbl; -- noqa: CP01\n" in fixed
    assert "SELECT c FROM tbl2;\n" in fixed
    assert fixed == py_res.fix_string()[0]


def test_ignore_mask_from_rs_tree_direct_parity_and_metadata_guard():
    """IgnoreMask.from_rs_tree matches IgnoreMask.from_tree and guards rebuilt arenas."""
    sql = (
        "SELECT 1; -- noqa: CP01\n"
        "/* noqa: disable=LT01,LT02 */\n"
        "SELECT 2; -- noqa invalid\n"
        "-- noqa: enable=all\n"
    )
    cfg = _make_config(use_rust_rules=True, rules=PURE_RUST_RULES)
    linter = Linter(config=cfg)
    rule_pack = linter.get_rulepack(config=cfg)
    parsed = linter.parse_string(sql, config=cfg)
    variant = parsed.root_variant()
    assert variant is not None and variant._rs_tree is not None

    rs_mask, rs_errs = IgnoreMask.from_rs_tree(
        variant._rs_tree,
        variant.templated_file,
        rule_pack.reference_map,
        dialect=cfg.get("dialect_obj"),
    )
    assert variant._tree is None  # Did not materialize!

    py_mask, py_errs = IgnoreMask.from_tree(
        variant.tree,
        rule_pack.reference_map,
        dialect=cfg.get("dialect_obj"),
    )
    assert rs_mask._ignore_list == py_mask._ignore_list
    assert [e.to_dict() for e in rs_errs] == [e.to_dict() for e in py_errs]

    rebuilt = rust_parser.rebuild_rs_tree(variant.tree, variant.templated_file)
    assert rebuilt is not None
    assert rebuilt.has_full_metadata is False
    with pytest.raises(ValueError, match="full metadata"):
        IgnoreMask.from_rs_tree(
            rebuilt,
            variant.templated_file,
            rule_pack.reference_map,
            dialect=cfg.get("dialect_obj"),
        )


@pytest.mark.parametrize(
    "sql",
    [
        # Skipped-source placeholder with valid -- noqa directive on first line.
        "SELECT 1;\n{% if false %}-- noqa: disable=CP01\n{% endif %}\n",
        # Skipped-source placeholder with malformed -- noqa directive on first line.
        "SELECT 1;\n{% if false %}-- noqa bad_syntax\n{% endif %}\n",
        # Skipped-source placeholder starting with blank line.
        "SELECT 1;\n{% if false %}\n{% endif %}\n",
        # Skipped-source placeholder with non-comment text.
        "SELECT 1;\n{% if false %}SELECT 2{% endif %}\n",
    ],
)
def test_unmaterialized_noqa_placeholder_parity(monkeypatch, sql):
    """Templated placeholder noqa scanning matches IgnoreMask.from_tree without materializing."""
    mat_calls = 0
    orig_mat = RustParser.materialize_rs_tree

    def spy_mat(self, *args, **kwargs):
        nonlocal mat_calls
        mat_calls += 1
        return orig_mat(self, *args, **kwargs)

    monkeypatch.setattr(RustParser, "materialize_rs_tree", spy_mat)

    _assert_parity(
        sql,
        rules="CP01,CP02,CP03,CP04,CP05,CV02,LT01,LT05",
        fix=False,
        expect_unmaterialized=True,
        warn_unused_ignores=True,
    )
    assert mat_calls == 0


def test_arena_filter_helpers_and_fallback_coverage(monkeypatch):
    """Cover edge cases in _build_arena_anchors, _filter_arena_*, and fallbacks."""
    from sqlfluff.rules.capitalisation.CP01 import Rule_CP01
    from sqlfluff.rules.layout.LT01 import Rule_LT01

    cfg = _make_config(use_rust_rules=True, rules="CP01,LT01")
    linter = Linter(config=cfg)
    parsed = linter.parse_string("SELECT  1 -- noqa: LT05\n", config=cfg)
    variant = parsed.root_variant()
    assert variant is not None and variant._rs_tree is not None
    rs_tree = variant._rs_tree
    tf = variant.templated_file
    rule_pack = linter.get_rulepack(config=cfg)
    cp01, lt01 = rule_pack.rules

    # Empty inputs return empty collections cleanly.
    assert Linter._build_arena_anchors(rs_tree, tf, []) == {}
    assert Linter._materialize_arena_errors(rs_tree, tf, []) == []
    assert Linter._filter_arena_leaf_edits(rs_tree, tf, True, cp01, [], None, True) == (
        [],
        [],
    )
    assert Linter._filter_arena_results(rs_tree, tf, True, lt01, [], None, True) == (
        [],
        [],
    )

    # _filter_arena_results with edit_kind == "existing" and "newline".
    res_existing = Linter._filter_arena_results(
        rs_tree,
        tf,
        True,
        lt01,
        [(0, "synthetic", [("replace", 0, [("existing", 0), ("newline", "")])], False)],
        None,
        True,
    )
    assert res_existing is not None and len(res_existing[0]) == 1

    # Out-of-bounds leaf indices return None and trigger materialized fallback.
    assert (
        Linter._filter_arena_leaf_edits(
            rs_tree, tf, True, cp01, [(9999, "X", "oob")], None, True
        )
        is None
    )
    assert (
        Linter._filter_arena_results(
            rs_tree,
            tf,
            True,
            lt01,
            [(9999, "oob", [("delete", 9999, [])], False)],
            None,
            True,
        )
        is None
    )

    with monkeypatch.context() as mp:
        mp.setattr(
            Rule_CP01,
            "_eval_rust_leaf_edits",
            lambda self, t, d, c: [(9999, "X", "oob")],
        )
        for fix in (False, True):
            res = Linter(config=cfg).lint_string("SELECT 1 -- noqa: LT05\n", fix=fix)
            assert not res.has_unmaterialized_rs_tree()

    with monkeypatch.context() as mp:
        mp.setattr(
            Rule_LT01,
            "_eval_rust_arena",
            lambda self, t, d, c: [(9999, "oob", [("delete", 9999, [])], False)],
        )
        for fix in (False, True):
            res = Linter(config=cfg).lint_string("SELECT 1 -- noqa: LT05\n", fix=fix)
            assert not res.has_unmaterialized_rs_tree()
