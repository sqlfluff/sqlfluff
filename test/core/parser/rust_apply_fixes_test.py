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
        monkeypatch.setattr(
            rust_parser, "apply_arena_fixes_rust", lambda *args, **kwargs: None
        )
    rule_cfg = extra_core.pop("rule_cfg", "")
    overrides = {
        "dialect": "ansi",
        "rules": rules,
        "use_rust_parser": True,
        "use_rust_rules": True,
        **extra_core,
    }
    if rule_cfg:
        cfg_lines = ["[sqlfluff]"] + [f"{k} = {v}" for k, v in overrides.items()]
        cfg = FluffConfig.from_string("\n".join(cfg_lines) + "\n" + rule_cfg + "\n")
    else:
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
        # CP01 with ignore_words_regex (declines the arena leaf-edit path while
        # keeping _rs_tree enabled) to exercise EditAnchor in apply_fixes_rust.
        (
            "SELECT a, b from tbl WHERE c = 1 -- noqa: LT01\n",
            "CP01",
            {
                "rule_cfg": (
                    "[sqlfluff:rules:capitalisation.keywords]\n"
                    "ignore_words_regex = ^nevermatch$"
                )
            },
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
            {"max_line_length": 60},
            True,
        ),
        # An expression which spans a loop, and whose start CV11 removes. This
        # only checks parity: CV11 alone leaves an extra cast in the file here.
        (
            "SELECT\n    a::INT AS b,\n    {% for x in [1, 2] %}\n"
            "    CAST(c AS INT) +\n    {% endfor %}\n    1 AS d\nFROM tbl\n",
            "CV11,LT01,LT02",
            {"dialect": "postgres"},
            True,
        ),
        # New-leaf fixes: AM05 (insert INNER KeywordSegment), RF06 (unquote
        # IdentifierSegment), RF03 (insert table qualifier + '.' SymbolSegment).
        (
            'SELECT "a" FROM tbl JOIN tbl2 ON tbl.id = tbl2.id\n',
            "AM05,RF06",
            {},
            True,
        ),
        (
            "SELECT tbl.a, b FROM tbl\n",
            "RF03",
            {},
            True,
        ),
        # Root-level non-code edits (FileSegment has arena class "Root"):
        # LT15 deletes leading blank lines; LT02 removes leading line-1 spaces.
        (
            "\n\n\nSELECT 1;\n",
            "LT15",
            {},
            True,
        ),
        (
            "   SELECT 1;\n",
            "LT02",
            {},
            True,
        ),
        # Container-anchored fixes: AL05 (container delete), ST06 & ST09
        # (container subtree swap via CopyNode), LT08 & LT09 (leaf insert
        # anchored on containers).
        (
            "SELECT a FROM tbl AS t\n",
            "AL05",
            {},
            True,
        ),
        (
            "SELECT a + 1, b FROM tbl\n",
            "ST06",
            {},
            True,
        ),
        (
            "SELECT a FROM t1 JOIN t2 ON t2.id = t1.id\n",
            "ST09",
            {},
            True,
        ),
        (
            "WITH cte AS (SELECT 1) SELECT * FROM cte\n",
            "LT08",
            {},
            True,
        ),
        (
            "SELECT a, b FROM tbl\n",
            "LT09",
            {},
            True,
        ),
        # Ancestor fix shifts SelectStatementSegment's working_loc in the same
        # pass that replaces a child newline with newline + indent: forward
        # sibling working_loc must include the ancestor shift (parity with
        # 019_trailing_comma_to_leading).
        (
            "WITH first_cte AS\n(SELECT\n    id\n    , one\n    FROM first)\n"
            "SELECT id, one FROM first_cte\n",
            "LT01,LT02,LT04",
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
    orig_arena = rust_parser.apply_arena_fixes_rust

    def spy(*args, **kwargs):
        nonlocal calls
        res = orig(*args, **kwargs)
        if res is not None:
            calls += 1
        return res

    def spy_arena(*args, **kwargs):
        nonlocal calls
        res = orig_arena(*args, **kwargs)
        if res is not None:
            calls += 1
        return res

    monkeypatch.setattr(rust_parser, "apply_fixes_rust", spy)
    monkeypatch.setattr(rust_parser, "apply_arena_fixes_rust", spy_arena)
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
        assert rs_tree.raw == rs_tree_raw


@pytest.mark.parametrize(
    "sql,expected",
    [
        (
            "SELECT\n  a::INT AS b,\n  CAST(c AS INT) + {{ 1 }} AS d\nFROM tbl\n",
            "SELECT\n    a::INT AS b,\n    c::INT + {{ 1 }} AS d\nFROM tbl\n",
        ),
        (
            "SELECT\n    a::INT AS b,\n    {% for x in [1, 2] %}\n"
            "    CAST(c AS INT) AS d{{ x }},\n    {% endfor %}\n    e\nFROM tbl\n",
            "SELECT\n    a::INT AS b,\n    {% for x in [1, 2] %}\n"
            "        c::INT AS d{{ x }},\n    {% endfor %}\n    e\nFROM tbl\n",
        ),
    ],
)
def test__rust_apply_fixes__indent_before_segment_with_changed_start(
    monkeypatch, sql, expected
):
    """A new indent doesn't delete the code after it, in Rust or in Python.

    CV11 (applied in Python) removes the start of the segment after the indent,
    then LT02 (applied in Rust) changes that indent.
    """
    calls = 0
    orig = rust_parser.apply_fixes_rust
    orig_arena = rust_parser.apply_arena_fixes_rust

    def spy(*args, **kwargs):
        nonlocal calls
        res = orig(*args, **kwargs)
        if res is not None:
            calls += 1
        return res

    def spy_arena(*args, **kwargs):
        nonlocal calls
        res = orig_arena(*args, **kwargs)
        if res is not None:
            calls += 1
        return res

    monkeypatch.setattr(rust_parser, "apply_fixes_rust", spy)
    monkeypatch.setattr(rust_parser, "apply_arena_fixes_rust", spy_arena)
    rules = "CV11,LT01,LT02"
    rs_fixed, _, rs_leaves, rs_tree = _run_fix(
        monkeypatch, sql, rules, use_rust_apply=True, dialect="postgres"
    )
    py_fixed, _, py_leaves, _ = _run_fix(
        monkeypatch, sql, rules, use_rust_apply=False, dialect="postgres"
    )

    assert calls > 0
    assert rs_fixed == expected
    assert py_fixed == expected
    assert rs_leaves == py_leaves
    assert rs_tree is not None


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
    """When Rust fix application succeeds with a no-op, Linter must not re-run Python."""
    py_apply_calls = 0
    rust_apply_calls = 0
    rust_arena_calls = 0
    orig_py_apply = linter_mod.apply_fixes

    def spy_py_apply(*args, **kwargs):
        nonlocal py_apply_calls
        py_apply_calls += 1
        return orig_py_apply(*args, **kwargs)

    def noop_rust_apply(tree, anchor_info, templated_file, config):
        nonlocal rust_apply_calls
        rust_apply_calls += 1
        return tree.raw, lambda: tree

    def noop_rust_arena_apply(
        rs_tree, raw_fixes, adjust_anchors, templated_file, config
    ):
        nonlocal rust_arena_calls
        rust_arena_calls += 1
        return rs_tree, rs_tree.raw

    monkeypatch.setattr(linter_mod, "apply_fixes", spy_py_apply)
    monkeypatch.setattr(rust_parser, "apply_fixes_rust", noop_rust_apply)
    monkeypatch.setattr(rust_parser, "apply_arena_fixes_rust", noop_rust_arena_apply)

    # Unmaterialized pure-Rust path: hits apply_arena_fixes_rust no-op guard.
    cfg_unmat = FluffConfig(
        overrides={
            "dialect": "ansi",
            "rules": "LT01",
            "use_rust_parser": True,
            "use_rust_rules": True,
        }
    )
    linted_unmat = Linter(config=cfg_unmat).lint_string("SELECT  1\n", fix=True)
    assert linted_unmat.fix_string()[0] == "SELECT  1\n"
    assert linted_unmat.has_unmaterialized_rs_tree()
    assert rust_arena_calls > 0
    assert py_apply_calls == 0

    # Hybrid path (Python rule AL01 alongside Rust LT01): LT01 stays on the
    # arena session and hits apply_arena_fixes_rust's no-op guard.
    prev_arena_calls = rust_arena_calls
    cfg_hybrid = FluffConfig(
        overrides={
            "dialect": "ansi",
            "rules": "LT01,AL01",
            "use_rust_parser": True,
            "use_rust_rules": True,
        }
    )
    linted_hybrid = Linter(config=cfg_hybrid).lint_string("SELECT  1\n", fix=True)
    assert linted_hybrid.fix_string()[0] == "SELECT  1\n"
    assert rust_arena_calls > prev_arena_calls
    assert py_apply_calls == 0

    # Materialized Python-rule path (AL01 emitting a fix): hits apply_fixes_rust
    # no-op guard without falling back to Python apply_fixes.
    cfg_mat = FluffConfig(
        overrides={
            "dialect": "ansi",
            "rules": "AL01",
            "use_rust_parser": True,
            "use_rust_rules": True,
        }
    )
    linted_mat = Linter(config=cfg_mat).lint_string("SELECT a FROM tbl t\n", fix=True)
    assert linted_mat.fix_string()[0] == "SELECT a FROM tbl t\n"
    assert rust_apply_calls > 0
    assert py_apply_calls == 0


def test__rust_fix_plan__exposes_wire_constants():
    """RsFixPlan exposes the shared wire constants used by rust_parser.py."""
    from sqlfluffrs import RsFixPlan

    assert RsFixPlan.EDIT_TYPE_DELETE == 0
    assert RsFixPlan.EDIT_TYPE_REPLACE == 1
    assert RsFixPlan.EDIT_TYPE_CREATE_BEFORE == 2
    assert RsFixPlan.EDIT_TYPE_CREATE_AFTER == 3
    assert RsFixPlan.LEAF_SPEC_NEW_LEAF == 4
    assert RsFixPlan.PLAN_OP_REUSE_SUBTREE == 0
    assert RsFixPlan.PLAN_OP_COPY_LEAF == 6
    assert RsFixPlan.PLAN_OP_NEW_LEAF == 7


def test__rust_parser__validates_root_grammar():
    """Root validation uses the dialect root grammar, not a segment lookup."""
    from sqlfluff.core.parser.helpers import trim_non_code_segments
    from sqlfluffrs import RsParser

    cfg = FluffConfig(
        overrides={"dialect": "ansi", "use_rust_parser": True, "use_rust_rules": True}
    )
    parsed = Linter(config=cfg).parse_string("SELECT 1\n")
    assert parsed.tree is not None
    raw_content = tuple(s for s in parsed.tree.raw_segments if not s.is_meta)
    _, trimmed, _ = trim_non_code_segments(raw_content)

    assert RsParser.validate_segment_with_reparse("ansi", "Root", trimmed) is True
    assert (
        RsParser.validate_segment_with_reparse("ansi", "FileSegment", trimmed) is True
    )


def test__rust_apply_fixes__edge_cases(monkeypatch):
    """Defensive fallbacks and RsParseError handling in apply_fixes_rust."""
    from types import SimpleNamespace

    from sqlfluff.core.errors import SQLParseError
    from sqlfluff.core.rules.base import LintFix
    from sqlfluffrs import RsParseError, RsParser

    cfg = FluffConfig(
        overrides={"dialect": "ansi", "use_rust_parser": True, "use_rust_rules": True}
    )
    parsed = Linter(config=cfg).parse_string("SELECT a FROM tbl\n")
    tree = parsed.tree
    assert (
        tree is not None and tree._rs_tree is not None and tree.pos_marker is not None
    )
    tf = tree.pos_marker.templated_file

    # Non-RawSegment same-class segments pass _can_edit_anchor.
    assert rust_parser._can_edit_anchor(tree, tree) is True

    # Missing templated_file / disabled rust parser / missing _rs_tree -> None.
    assert rust_parser.apply_fixes_rust(tree, {}, None, cfg) is None

    # Empty anchor_info -> no wire_fixes -> None.
    assert rust_parser.apply_fixes_rust(tree, {}, tf, cfg) is None

    # Mismatched _rs_tree node count -> None.
    other = Linter(config=cfg).parse_string("SELECT 1\n")
    assert other.tree is not None and other.tree._rs_tree is not None
    bad_tree = tree.copy()
    bad_tree._rs_tree = other.tree._rs_tree
    assert rust_parser.apply_fixes_rust(bad_tree, {}, tf, cfg) is None

    # Unknown anchor UUID -> None.
    leaf = tree.raw_segments[0]
    info_bad_type = SimpleNamespace(
        fixes=[
            SimpleNamespace(
                is_just_source_edit=lambda: False, edit_type="unknown", edit=[]
            )
        ]
    )
    assert rust_parser.apply_fixes_rust(tree, {-1: info_bad_type}, tf, cfg) is None

    # Unknown edit_type -> None.
    assert (
        rust_parser.apply_fixes_rust(tree, {leaf.uuid: info_bad_type}, tf, cfg) is None
    )

    # Non-delete fix with empty edit list -> None.
    info_empty_edit = SimpleNamespace(
        fixes=[
            SimpleNamespace(
                is_just_source_edit=lambda: False, edit_type="replace", edit=[]
            )
        ]
    )
    assert (
        rust_parser.apply_fixes_rust(tree, {leaf.uuid: info_empty_edit}, tf, cfg)
        is None
    )

    # NewLeaf edge cases: unsupported RawSegment kwargs, casefold variants
    # (str.upper, str.lower, custom callable), and MetaSegment fallback.
    from sqlfluff.core.parser.segments import Indent, RawSegment

    info_quoted = SimpleNamespace(
        fixes=[LintFix.replace(leaf, [RawSegment("FROM", quoted_value=("x", 1))])]
    )
    assert rust_parser.apply_fixes_rust(tree, {leaf.uuid: info_quoted}, tf, cfg) is None

    info_custom_cf = SimpleNamespace(
        fixes=[LintFix.replace(leaf, [RawSegment("FROM", casefold=lambda s: s)])]
    )
    assert (
        rust_parser.apply_fixes_rust(tree, {leaf.uuid: info_custom_cf}, tf, cfg) is None
    )

    info_meta = SimpleNamespace(fixes=[LintFix.replace(leaf, [Indent()])])
    assert rust_parser.apply_fixes_rust(tree, {leaf.uuid: info_meta}, tf, cfg) is None

    # Modified / brand-new container AST falls back to Python, even when a
    # modified child keeps the same uuid and raw text (different grandchild).
    info_container = SimpleNamespace(
        fixes=[LintFix.replace(leaf, [tree.copy(segments=(leaf, leaf))])]
    )
    assert (
        rust_parser.apply_fixes_rust(tree, {leaf.uuid: info_container}, tf, cfg) is None
    )
    stmt = tree.segments[0]
    select_stmt = stmt.segments[0]
    select_clause = select_stmt.segments[0]
    fresh_kw = select_clause.segments[0].edit(select_clause.segments[0].raw)
    modified_clause = select_clause.copy(
        segments=(fresh_kw, *select_clause.segments[1:])
    )
    info_same_uuid_child = SimpleNamespace(
        fixes=[
            LintFix.replace(
                select_stmt,
                [
                    select_stmt.copy(
                        segments=(modified_clause, *select_stmt.segments[1:])
                    )
                ],
            )
        ]
    )
    assert (
        rust_parser.apply_fixes_rust(
            tree, {select_stmt.uuid: info_same_uuid_child}, tf, cfg
        )
        is None
    )
    assert rust_parser._is_unmodified_copy(stmt, stmt) is True

    # Edit segment carrying source_fixes falls back to Python.
    from sqlfluff.core.parser.segments import SourceFix

    info_source_fix = SimpleNamespace(
        fixes=[
            LintFix.replace(
                leaf,
                [
                    RawSegment(
                        "FROM",
                        source_fixes=[SourceFix("FROM", slice(0, 4), slice(0, 4))],
                    )
                ],
            )
        ]
    )
    assert (
        rust_parser.apply_fixes_rust(tree, {leaf.uuid: info_source_fix}, tf, cfg)
        is None
    )

    for cf in (str.upper, str.lower):
        info_cf = SimpleNamespace(
            fixes=[LintFix.replace(leaf, [RawSegment("FROM", casefold=cf)])]
        )
        # Exercise the supported casefold variants. The result isn't asserted:
        # a bare RawSegment replacing a keyword may legitimately fall back
        # (return None) once validation rejects the resulting tree.
        rust_parser.apply_fixes_rust(tree, {leaf.uuid: info_cf}, tf, cfg)

    # RsParseError handling: parse-limit raises SQLParseError, other falls back.
    valid_info = SimpleNamespace(fixes=[LintFix.delete(leaf)])

    def raise_other(*args, **kwargs):
        raise RsParseError("some other parse error")

    monkeypatch.setattr(RsParser, "apply_leaf_fixes", staticmethod(raise_other))
    assert rust_parser.apply_fixes_rust(tree, {leaf.uuid: valid_info}, tf, cfg) is None

    def raise_limit(*args, **kwargs):
        raise RsParseError("Maximum parse node count exceeded (10)")

    monkeypatch.setattr(RsParser, "apply_leaf_fixes", staticmethod(raise_limit))
    with pytest.raises(SQLParseError, match="Maximum parse node count exceeded"):
        rust_parser.apply_fixes_rust(tree, {leaf.uuid: valid_info}, tf, cfg)


def test__rust_rule_chain__batches_cp01_cp02_cp03_cp04_cp05_into_single_flush(
    monkeypatch,
):
    """Pure-Rust CP01-05 stays unmaterialized; mixed Python+Rust flushes once."""
    import sqlfluff.core.linter.linter as linter_mod

    sql = (
        "SELECT COALESCE(a, 0) as X, cast(b as INT) as y, "
        "cast(c as varchar(10)) as z\n"
        "from tbl\n"
        "where flag = TRUE and b is not null\n"
    )
    apply_fixes_calls = 0
    leaf_flush_calls = 0
    orig_apply = rust_parser.apply_fixes_rust
    orig_flush = linter_mod._apply_leaf_text_edits

    def spy_apply(*args, **kwargs):
        nonlocal apply_fixes_calls
        apply_fixes_calls += 1
        return orig_apply(*args, **kwargs)

    def spy_flush(*args, **kwargs):
        nonlocal leaf_flush_calls
        leaf_flush_calls += 1
        return orig_flush(*args, **kwargs)

    monkeypatch.setattr(rust_parser, "apply_fixes_rust", spy_apply)
    monkeypatch.setattr(linter_mod, "_apply_leaf_text_edits", spy_flush)

    cfg_rs = FluffConfig(
        overrides={
            "dialect": "ansi",
            "rules": "CP01,CP02,CP03,CP04,CP05",
            "use_rust_parser": True,
            "use_rust_rules": True,
        }
    )
    cfg_py = FluffConfig(
        overrides={
            "dialect": "ansi",
            "rules": "CP01,CP02,CP03,CP04,CP05",
            "use_rust_parser": True,
            "use_rust_rules": False,
        }
    )
    rs_res = Linter(config=cfg_rs).lint_string(sql, fix=True)
    py_res = Linter(config=cfg_py).lint_string(sql, fix=True)

    # Pure-Rust path stays completely unmaterialized (zero BaseSegment flush).
    assert rs_res.has_unmaterialized_rs_tree()
    assert leaf_flush_calls == 0
    assert apply_fixes_calls == 0
    assert rs_res.fix_string()[0] == py_res.fix_string()[0]
    assert rs_res.has_unmaterialized_rs_tree()
    assert [v.to_dict() for v in rs_res.violations] == [
        v.to_dict() for v in py_res.violations
    ]
    assert rs_res.tree is not None and rs_res.tree._rs_tree is not None
    assert rs_res.tree._rs_tree.raw == rs_res.fix_string()[0]

    # When a Python rule (AL01) is also in the rule pack, the materialized
    # _RustArenaSession chains CP01-CP05 and flushes once without apply_fixes_rust.
    cfg_mixed = FluffConfig(
        overrides={
            "dialect": "ansi",
            "rules": "CP01,CP02,CP03,CP04,CP05,AL01",
            "use_rust_parser": True,
            "use_rust_rules": True,
        }
    )
    mixed_res = Linter(config=cfg_mixed).lint_string(sql, fix=True)
    assert leaf_flush_calls == 1
    assert apply_fixes_calls == 0
    assert mixed_res.fix_string()[0] == py_res.fix_string()[0]

    # Verify RsLeafEditBatch.finish() seals the batch against further mutation.
    started = rs_res.tree._rs_tree.start_leaf_edit_batch([(0, "select")])
    assert started is not None
    batch, _ = started
    finished_tree = batch.finish()
    assert finished_tree.raw.startswith("select")
    with pytest.raises(RuntimeError, match="already been finished"):
        _ = batch.tree
    with pytest.raises(RuntimeError, match="already been finished"):
        batch.apply([(0, "SELECT")])
    with pytest.raises(RuntimeError, match="already been finished"):
        batch.rollback()
    with pytest.raises(RuntimeError, match="already been finished"):
        batch.finish()


def test__rust_rule_chain__edge_cases(monkeypatch):
    """Cover _eval_rust lint-only paths, None fallbacks, and loop guards."""
    import sqlfluffrs
    from sqlfluff.rules.capitalisation.CP01 import Rule_CP01

    sql = (
        "SELECT COALESCE(a, 0) as x, cast(b as INT) as y, "
        "cast(c as varchar(10)) as z\n"
        "from tbl\n"
        "where flag = TRUE and b is not null\n"
    )

    # Lint-only (fix=False) exercises _eval_rust on CP01-CP05.
    cfg_lint = FluffConfig(
        overrides={
            "dialect": "ansi",
            "rules": "CP01,CP02,CP03,CP04,CP05",
            "use_rust_parser": True,
            "use_rust_rules": True,
        }
    )
    lint_res = Linter(config=cfg_lint).lint_string(sql, fix=False)
    assert len(lint_res.violations) > 0

    # ignore_words_regex forces _eval_rust_leaf_edits -> None fallback in both
    # lint-only and fix (_RustArenaSession) paths. Use patterns
    # that match real tokens in `sql` so the assertion verifies the ignored
    # tokens stay untouched and match Python-only execution.
    regex_cfg_body = (
        "[sqlfluff]\n"
        "dialect = ansi\n"
        "rules = CP01,CP03,CP04,CP05\n"
        "use_rust_parser = True\n"
        "use_rust_rules = {use_rust_rules}\n"
        "[sqlfluff:rules:capitalisation.keywords]\n"
        "ignore_words_regex = ^from$\n"
        "[sqlfluff:rules:capitalisation.functions]\n"
        "ignore_words_regex = ^cast$\n"
        "[sqlfluff:rules:capitalisation.literals]\n"
        "ignore_words_regex = ^null$\n"
        "[sqlfluff:rules:capitalisation.types]\n"
        "ignore_words_regex = ^varchar$\n"
    )
    cfg_regex_rs = FluffConfig.from_string(regex_cfg_body.format(use_rust_rules=True))
    cfg_regex_py = FluffConfig.from_string(regex_cfg_body.format(use_rust_rules=False))
    regex_rs_lint = Linter(config=cfg_regex_rs).lint_string(sql, fix=False)
    regex_py_lint = Linter(config=cfg_regex_py).lint_string(sql, fix=False)
    assert regex_rs_lint.violations
    assert [
        (v.rule_code(), v.line_no, v.line_pos) for v in regex_rs_lint.violations
    ] == [(v.rule_code(), v.line_no, v.line_pos) for v in regex_py_lint.violations]
    regex_rs_fixed = (
        Linter(config=cfg_regex_rs).lint_string(sql, fix=True).fix_string()[0]
    )
    regex_py_fixed = (
        Linter(config=cfg_regex_py).lint_string(sql, fix=True).fix_string()[0]
    )
    assert regex_rs_fixed == regex_py_fixed
    assert "from tbl" in regex_rs_fixed
    assert "cast(b" in regex_rs_fixed
    assert "NOT null" in regex_rs_fixed
    assert "varchar(10)" in regex_rs_fixed

    # Missing/unrebuildable Rust arena hits active_rs_tree is None fallback.
    cfg_cp01_rs = FluffConfig(
        overrides={
            "dialect": "ansi",
            "rules": "CP01",
            "use_rust_parser": True,
            "use_rust_rules": True,
        }
    )
    with monkeypatch.context() as mp:
        mp.setattr(Rule_CP01, "_get_or_rebuild_rust_tree", lambda *args, **kwargs: None)
        assert (
            Linter(config=cfg_cp01_rs)
            .lint_string("SELECT a from tbl\n", fix=True)
            .fix_string()[0]
            == "SELECT a FROM tbl\n"
        )

    # Length-changing leaf edit declined by RsLeafEditBatch and then by
    # apply_arena_fixes_rust falls back cleanly to crawl() on _RustArenaSession.
    cfg_cp01_mat = FluffConfig(
        overrides={
            "dialect": "ansi",
            "rules": "CP01,AL01",
            "use_rust_parser": True,
            "use_rust_rules": True,
        }
    )
    with monkeypatch.context() as mp:
        mp.setattr(
            Rule_CP01,
            "_eval_rust_leaf_edits",
            lambda self, rs_tree, dialect, config: [(0, "LONGER_KEYWORD", "bad")],
        )
        mp.setattr(rust_parser, "apply_arena_fixes_rust", lambda *a, **k: None)
        mp.setattr(Rule_CP01, "_eval_rust", lambda self, ctx: None)
        assert (
            Linter(config=cfg_cp01_mat)
            .lint_string("SELECT a from tbl\n", fix=True)
            .fix_string()[0]
            == "SELECT a FROM tbl\n"
        )

    # Adjacent edited sibling leaves in the same container exercise the
    # forward-sibling skip in _apply_leaf_text_edits (`from` + ` ` in from_clause).
    from sqlfluff.core.linter.linter import _apply_leaf_text_edits

    parsed_adj = Linter(
        config=FluffConfig(overrides={"dialect": "ansi", "use_rust_parser": True})
    ).parse_string("select a from tbl\n")
    assert parsed_adj.tree is not None
    from_clause = next(parsed_adj.tree.recursive_crawl("from_clause"))
    from_kw, from_ws = from_clause.segments[0], from_clause.segments[1]
    rebuilt_adj = _apply_leaf_text_edits(
        parsed_adj.tree,
        {from_kw.uuid: "FROM", from_ws.uuid: "\t"},
    )
    assert rebuilt_adj.raw == "select a FROM\ttbl\n"

    # violations_fn returning None falls back to Python via _eval_rust_capitalisation.
    with monkeypatch.context() as mp:
        mp.setattr(sqlfluffrs, "cp02_violations", lambda *args, **kwargs: None)
        cfg_cp02 = FluffConfig(
            overrides={
                "dialect": "ansi",
                "rules": "CP02",
                "use_rust_parser": True,
                "use_rust_rules": True,
            }
        )
        py_cfg_cp02 = FluffConfig(
            overrides={
                "dialect": "ansi",
                "rules": "CP02",
                "use_rust_parser": True,
                "use_rust_rules": False,
            }
        )
        fb_violations = (
            Linter(config=cfg_cp02)
            .lint_string("SELECT a, B FROM tbl\n", fix=False)
            .violations
        )
        py_violations = (
            Linter(config=py_cfg_cp02)
            .lint_string("SELECT a, B FROM tbl\n", fix=False)
            .violations
        )
        assert len(fb_violations) > 0
        assert [(v.rule_code(), v.line_no, v.line_pos) for v in fb_violations] == [
            (v.rule_code(), v.line_no, v.line_pos) for v in py_violations
        ]

    # No-op Rust leaf edit hits the unchanged-raw guard in Linter.
    cfg_cp01 = FluffConfig(
        overrides={
            "dialect": "ansi",
            "rules": "CP01",
            "use_rust_parser": True,
            "use_rust_rules": True,
        }
    )
    noop_calls = 0

    def noop_edits(self, rs_tree, dialect, config):
        nonlocal noop_calls
        noop_calls += 1
        return [(0, "SELECT", "noop")]

    with monkeypatch.context() as mp:
        mp.setattr(Rule_CP01, "_eval_rust_leaf_edits", noop_edits)
        noop_res = Linter(config=cfg_cp01).lint_string("SELECT 1\n", fix=True)
        assert noop_calls >= 1
        assert noop_res.fix_string()[0] == "SELECT 1\n"

    # Oscillating Rust leaf edit hits the previous_versions loop guard in Linter.
    calls = 0

    def oscillate(self, rs_tree, dialect, config):
        nonlocal calls
        calls += 1
        target = "select" if calls % 2 == 1 else "SELECT"
        return [(0, target, "oscillate")]

    with monkeypatch.context() as mp:
        mp.setattr(Rule_CP01, "_eval_rust_leaf_edits", oscillate)
        osc_res = Linter(config=cfg_cp01).lint_string("SELECT 1\n", fix=True)
        assert osc_res.fix_string()[0] == "select 1\n"
        assert calls >= 2


@pytest.mark.parametrize("fix", [False, True])
@pytest.mark.parametrize(
    "sql,rules,extra_cfg",
    [
        # Dirty SQL exercising CP01-CP05, CV02, and LT01 together.
        (
            "select  ifnull(Col_A,0) as Alias_A, nvl(Other_B,  true) as b_col, "
            "cast(Val_C as varchar(100)) + count(distinct X_D) as c_col\n"
            "  -- regular comment without ignore directive\n"
            "from   my_Table as T_1\n"
            "where  T_1.flag=false  and  T_1.status is not null\n",
            "CP01,CP02,CP03,CP04,CP05,CV02,LT01",
            {},
        ),
        # Length-changing snake_case capitalisation in CP02 stays unmaterialized.
        (
            "SELECT camelCaseCol, anotherColName FROM myTable\n",
            "CP02",
            {"rules": "CP02"},
        ),
        # Multi-rule spacing + keyword + coalesce edits with inline comment.
        (
            "select a,b   from tbl\nwhere a=1 and\nb = 2  -- inline note\n  order by a\n",
            "CP01,CV02,LT01",
            {},
        ),
    ],
)
def test__unmaterialized_dirty_lint_and_fix_parity(
    monkeypatch, fix, sql, rules, extra_cfg
):
    """Dirty pure-Rust lint & fix stay unmaterialized with exact Python parity."""
    import pickle

    from sqlfluff.core.linter.runner import ParallelRunner
    from sqlfluff.core.parser.rust_parser import RustParser

    cfg_str_lines = [
        "[sqlfluff]",
        "dialect = ansi",
        f"rules = {rules}",
        "use_rust_parser = True",
    ]
    if "max_line_length" in extra_cfg:
        cfg_str_lines.append(f"max_line_length = {extra_cfg['max_line_length']}")
    extra_sections: list[str] = []
    if rules == "CP02":
        extra_sections.extend(
            [
                "[sqlfluff:rules:capitalisation.identifiers]",
                "extended_capitalisation_policy = snake",
            ]
        )

    cfg_rs = FluffConfig.from_string(
        "\n".join(cfg_str_lines + ["use_rust_rules = True"] + extra_sections) + "\n"
    )
    cfg_py = FluffConfig.from_string(
        "\n".join(cfg_str_lines + ["use_rust_rules = False"] + extra_sections) + "\n"
    )

    mat_calls = 0
    orig_mat = RustParser.materialize_rs_tree

    def spy_mat(self, *args, **kwargs):
        nonlocal mat_calls
        mat_calls += 1
        return orig_mat(self, *args, **kwargs)

    monkeypatch.setattr(RustParser, "materialize_rs_tree", spy_mat)

    rs_res = Linter(config=cfg_rs).lint_string(sql, fix=fix)
    py_res = Linter(config=cfg_py).lint_string(sql, fix=fix)

    # Stayed completely unmaterialized during lint / fix!
    assert rs_res.has_unmaterialized_rs_tree()
    assert mat_calls == 0

    # Violations (including serialized fixes, positions, descriptions, signatures,
    # and anchor raw text) match stock Python bit-for-bit.
    rs_viols = rs_res.get_violations()
    py_viols = py_res.get_violations()
    assert len(rs_viols) > 0
    assert [v.to_dict() for v in rs_viols] == [v.to_dict() for v in py_viols]
    assert [v.source_signature() for v in rs_viols] == [
        v.source_signature() for v in py_viols
    ]
    assert [v.fixable for v in rs_viols] == [v.fixable for v in py_viols]
    assert [v.segment.raw for v in rs_viols] == [v.segment.raw for v in py_viols]

    # Unmaterialized fix_string() produces identical fixed SQL without materializing.
    if fix:
        rs_fixed, rs_changed = rs_res.fix_string()
        py_fixed, py_changed = py_res.fix_string()
        assert rs_changed is True
        assert (rs_fixed, rs_changed) == (py_fixed, py_changed)
        assert rs_res.has_unmaterialized_rs_tree()
        assert mat_calls == 0

    # Parallel worker tree-stripping + pickling preserves violations & segment counts
    # without materializing .tree.
    stripped = ParallelRunner._without_unused_tree(rs_res, fix=fix)
    assert stripped._tree is None
    assert mat_calls == 0
    unpickled = pickle.loads(pickle.dumps(stripped))
    assert [v.to_dict() for v in unpickled.get_violations()] == [
        v.to_dict() for v in py_viols
    ]
    if fix:
        assert unpickled.source_patches == rs_res.source_patches
        assert unpickled.fix_string() == (py_fixed, py_changed)

    # Lazy .tree access materializes once and matches Python's final tree leaves.
    tree = rs_res.tree
    assert tree is not None and py_res.tree is not None
    assert mat_calls == 1
    assert tree.raw == py_res.tree.raw
    assert [
        (
            s.raw,
            s.pos_marker.source_slice if s.pos_marker else None,
            s.pos_marker.working_loc if s.pos_marker else None,
        )
        for s in tree.raw_segments
    ] == [
        (
            s.raw,
            s.pos_marker.source_slice if s.pos_marker else None,
            s.pos_marker.working_loc if s.pos_marker else None,
        )
        for s in py_res.tree.raw_segments
    ]


def test__unmaterialized_dirty_fix__runaway_limit_and_noqa_fallback(monkeypatch):
    """Runaway loop rolls back cleanly and noqa directives fall back as expected."""
    from sqlfluff.rules.capitalisation.CP01 import Rule_CP01

    # 1. Runaway limit rollback on unmaterialized fix loop.
    cfg_limit = FluffConfig(
        overrides={
            "dialect": "ansi",
            "rules": "CP01",
            "use_rust_parser": True,
            "use_rust_rules": True,
            "runaway_limit": 2,
        }
    )
    step = 0

    def endless_edits(self, rs_tree, dialect, config):
        nonlocal step
        step += 1
        # Produce distinct same-length strings so previous_versions never triggers first.
        vals = ["sELECT", "seLECT", "selECT", "seleCT"]
        return [(0, vals[step % len(vals)], "endless")]

    with monkeypatch.context() as mp:
        mp.setattr(Rule_CP01, "_eval_rust_leaf_edits", endless_edits)
        res = Linter(config=cfg_limit).lint_string("SELECT 1\n", fix=True)
        assert res.has_unmaterialized_rs_tree()
        assert res.fix_string() == ("SELECT 1\n", False)
        assert res.violations and all(not v.fixable for v in res.violations)

    # 2. Actual noqa comment falls back and suppresses the violation identically.
    cfg_noqa_rs = FluffConfig(
        overrides={
            "dialect": "ansi",
            "rules": "CP01",
            "use_rust_parser": True,
            "use_rust_rules": True,
        }
    )
    cfg_noqa_py = FluffConfig(
        overrides={
            "dialect": "ansi",
            "rules": "CP01",
            "use_rust_parser": True,
            "use_rust_rules": False,
        }
    )
    noqa_sql = "select a from tbl -- noqa: CP01\n"
    rs_noqa = Linter(config=cfg_noqa_rs).lint_string(noqa_sql, fix=False)
    py_noqa = Linter(config=cfg_noqa_py).lint_string(noqa_sql, fix=False)
    assert [v.to_dict() for v in rs_noqa.get_violations()] == [
        v.to_dict() for v in py_noqa.get_violations()
    ]
    assert rs_noqa.get_violations() == []


def test__rs_tree_generate_source_patches_parity():
    """generate_source_patches_from_rs_tree matches Python on plain & templated SQL."""
    from sqlfluff.core.linter.patch import (
        generate_source_patches,
        generate_source_patches_from_rs_tree,
    )

    samples = [
        ("select  a,b from tbl\n", "CP01,LT01"),
        ("SELECT a , b FROM tbl\n", "LT01"),
        ("{% set col = 'a' %}SELECT {{ col }} , b FROM tbl\n", "LT01"),
        ("select  {{ col }} a,b from tbl\n", "CP01,LT01"),
        ("{% if true %}\nselect  a,b from tbl\n{% endif %}\n", "CP01,LT01"),
        ("SELECT 'é' AS a,  'ü' AS b FROM tbl\n", "LT01"),
    ]
    for sql, rules in samples:
        cfg = FluffConfig(
            overrides={
                "dialect": "ansi",
                "rules": rules,
                "use_rust_parser": True,
                "use_rust_rules": True,
            }
        )
        res = Linter(config=cfg).lint_string(sql, fix=True)
        assert res.tree is not None and res.templated_file is not None
        assert res.tree._rs_tree is not None
        py_patches = generate_source_patches(res.tree, res.templated_file)
        rs_patches = generate_source_patches_from_rs_tree(
            res.tree._rs_tree, res.templated_file
        )
        assert rs_patches == py_patches


def test__rs_tree_has_noqa_comment_and_last_fixes_signature(monkeypatch):
    """has_noqa_comment ignores string literals; last_fixes_sig keys on cur_raw."""
    from sqlfluff.rules.layout.LT01 import Rule_LT01

    cfg = FluffConfig(
        overrides={
            "dialect": "ansi",
            "rules": "CP01",
            "use_rust_parser": True,
            "use_rust_rules": True,
        }
    )
    linter = Linter(config=cfg)

    # Plain SQL with no comments -> False.
    p_plain = linter.parse_string("SELECT 1\n")
    assert p_plain.root_variant()._rs_tree.has_noqa_comment is False

    # SQL with a normal comment and 'noqa' inside a string literal -> False
    # (stays unmaterialized!).
    sql_str_lit = "SELECT 'noqa: CP01' -- regular comment\nfrom tbl\n"
    res_str_lit = linter.lint_string(sql_str_lit, fix=False)
    assert res_str_lit.has_unmaterialized_rs_tree()
    assert res_str_lit._rs_tree.has_noqa_comment is False
    assert len(res_str_lit.get_violations()) > 0

    # Lowercase and uppercase noqa inside actual comments -> True.
    for comment_sql in (
        "select 1 -- noqa: CP01\n",
        "select 1 /* NOQA: disable=all */\n",
    ):
        p = linter.parse_string(comment_sql)
        assert p.root_variant()._rs_tree.has_noqa_comment is True

    # Two consecutive passes emitting the EXACT SAME (edit_type, leaf_idx, edits)
    # on a changed file (deleting consecutive leading newlines one by one at
    # leaf_idx=0) must NOT falsely hit the last_fixes_sig early-stop guard.
    pass_count = 0

    def delete_one_newline_per_pass(self, rs_tree, dialect, config):
        nonlocal pass_count
        pass_count += 1
        if rs_tree.raw.startswith("\n\n"):
            return [(0, "drop blank line", [("delete", 0, [])], False)]
        return []

    cfg_lt01 = FluffConfig(
        overrides={
            "dialect": "ansi",
            "rules": "LT01",
            "use_rust_parser": True,
            "use_rust_rules": True,
        }
    )
    with monkeypatch.context() as mp:
        mp.setattr(Rule_LT01, "_eval_rust_arena", delete_one_newline_per_pass)
        res = Linter(config=cfg_lt01).lint_string("\n\n\nSELECT 1\n", fix=True)
        assert res.has_unmaterialized_rs_tree()
        assert res.fix_string()[0] == "\nSELECT 1\n"
        assert pass_count >= 3


def test__arena_error_standins():
    """Exercise _ArenaAnchor, _ArenaEdit, and _ArenaLintFix helpers."""
    import pickle

    from sqlfluff.core.errors import _ArenaAnchor, _ArenaEdit, _ArenaLintFix
    from sqlfluff.core.parser.markers import PositionMarker
    from sqlfluff.core.templaters.base import TemplatedFile

    tf = TemplatedFile.from_string("SELECT a FROM tbl\n")
    pm1 = PositionMarker(slice(0, 6), slice(0, 6), tf, 1, 1)
    pm2 = PositionMarker(slice(7, 8), slice(7, 8), tf, 1, 8)

    a1 = _ArenaAnchor(pm1, raw="SELECT")
    a1_same = _ArenaAnchor(pm1, raw="SELECT")
    a2 = _ArenaAnchor(pm2, raw="a")
    assert a1 == a1_same
    assert a1 != a2
    assert (a1 == "SELECT") is False

    edit = _ArenaEdit("select")
    assert edit.raw == "select"
    assert pickle.loads(pickle.dumps(edit)).raw == "select"

    fix_del = _ArenaLintFix("delete", a1, None)
    assert fix_del.edit is None
    assert "delete" in repr(fix_del)
    assert fix_del.to_dict()["type"] == "delete"

    fix_rep = _ArenaLintFix("replace", a1, ("select",))
    rep_edits = fix_rep.edit
    assert rep_edits is not None and [e.raw for e in rep_edits] == ["select"]
    assert "'select'" in repr(fix_rep)

    fix_before = _ArenaLintFix("create_before", a2, (" ",))
    d_before = fix_before.to_dict()
    assert d_before["type"] == "create_before"
    assert d_before["end_line_no"] == d_before["start_line_no"]
    assert d_before["end_line_pos"] == d_before["start_line_pos"]
    assert d_before["end_file_pos"] == d_before["start_file_pos"]

    fix_after = _ArenaLintFix("create_after", a2, (" ",))
    d_after = fix_after.to_dict()
    assert d_after["type"] == "create_after"
    assert d_after["start_line_no"] == d_after["end_line_no"]
    assert d_after["start_line_pos"] == d_after["end_line_pos"]
    assert d_after["start_file_pos"] == d_after["end_file_pos"]

    assert fix_rep == _ArenaLintFix("replace", a1_same, ("select",))
    assert fix_rep != fix_del
    assert (fix_rep == "not-a-fix") is False
    assert pickle.loads(pickle.dumps(fix_rep)) == fix_rep


def test__unmaterialized_fix_string_without_precomputed_patches():
    """LintedFile.fix_string() generates patches from _rs_tree when source_patches is None."""
    cfg = FluffConfig(
        overrides={
            "dialect": "ansi",
            "rules": "CP01,LT01",
            "use_rust_parser": True,
            "use_rust_rules": True,
        }
    )
    res = Linter(config=cfg).lint_string("SELECT  a , b from tbl\n", fix=True)
    assert res.has_unmaterialized_rs_tree()
    res.source_patches = None
    assert res.fix_string() == ("SELECT a, b FROM tbl\n", True)
    assert res.has_unmaterialized_rs_tree()


def test__eval_rust_reflow_all_edit_kinds():
    """eval_rust_reflow handles existing, edit_target, whitespace, and newline edits."""
    from sqlfluff.core.rules.context import RuleContext
    from sqlfluff.utils.reflow.helpers import eval_rust_reflow

    cfg = FluffConfig(
        overrides={"dialect": "ansi", "use_rust_parser": True, "use_rust_rules": True}
    )
    parsed = Linter(config=cfg).parse_string("SELECT a FROM tbl\n")
    assert parsed.tree is not None

    ctx = RuleContext(
        dialect=cfg.get("dialect_obj"),
        fix=True,
        templated_file=parsed.root_variant().templated_file,
        path=None,
        config=cfg,
        segment=parsed.tree,
    )

    def fake_rust_fn(_rs_tree, _reflow_cfg):
        return [
            (
                0,
                "synthetic reflow",
                [
                    (
                        "replace",
                        0,
                        [
                            ("existing", 0),
                            ("edit_target", "select"),
                            ("whitespace", " "),
                            ("newline", ""),
                        ],
                    )
                ],
                False,
            )
        ]

    results = eval_rust_reflow(ctx, fake_rust_fn)
    assert results is not None and len(results) == 1
    assert len(results[0].fixes) == 1
    edit_segs = results[0].fixes[0].edit
    assert edit_segs is not None
    assert [s.raw for s in edit_segs] == ["SELECT", "select", " ", "\n"]


def test__arena_new_leaf_meta_and_apply_arena_fixes_edge_cases(monkeypatch):
    """Cover ArenaNewLeafMeta validation/casefolds and apply_arena_fixes_rust guards."""
    from typing import Any

    from sqlfluff.core.parser.rust_parser import (
        ArenaNewLeafMeta,
        _dialect_fix_metadata,
        apply_arena_fixes_rust,
    )
    from sqlfluff.core.parser.segments import BaseSegment, KeywordSegment, RawSegment
    from sqlfluff.core.parser.segments.raw import SourceFix
    from sqlfluffrs import RsParser

    # _dialect_fix_metadata when root_cls lacks match_grammar.
    class _NoGrammarRoot(BaseSegment):
        type = "no_grammar_root"
        can_start_end_non_code = True

    class _DummyDialect:
        _library: dict[str, Any] = {}

        def get_root_segment(self):
            return _NoGrammarRoot

    loose, no_mg = _dialect_fix_metadata(_DummyDialect())  # type: ignore[arg-type]
    assert "Root" in loose and "Root" in no_mg

    # ArenaNewLeafMeta casefold variants.
    assert (
        ArenaNewLeafMeta.from_raw_segment(KeywordSegment("COALESCE")).casefold_code == 0
    )
    assert (
        ArenaNewLeafMeta.from_raw_segment(
            RawSegment("abc", casefold=str.upper)
        ).casefold_code
        == 1
    )
    assert (
        ArenaNewLeafMeta.from_raw_segment(
            RawSegment("ABC", casefold=str.lower)
        ).casefold_code
        == 2
    )

    # ArenaNewLeafMeta rejects unsupported metadata (matching apply_fixes_rust).
    class _MetaRaw(RawSegment):
        type = "meta_raw"
        is_meta = True

    for bad_seg in (
        _MetaRaw("x"),
        RawSegment("x", source_fixes=[SourceFix("y", slice(0, 1), slice(0, 1))]),
        RawSegment("'x'", quoted_value=("'", 0)),
        RawSegment("x", escape_replacements=[("'", "''")]),
        RawSegment("x", trim_start=("'",)),
        RawSegment("x", trim_chars=("'",)),
    ):
        with pytest.raises(ValueError, match="Unsupported RawSegment metadata"):
            ArenaNewLeafMeta.from_raw_segment(bad_seg)

    cfg = FluffConfig(
        overrides={"dialect": "ansi", "use_rust_parser": True, "use_rust_rules": True}
    )
    parsed = Linter(config=cfg).parse_string("SELECT a FROM tbl\n")
    rs_tree = parsed.root_variant()._rs_tree
    tf = parsed.root_variant().templated_file
    assert rs_tree is not None and tf is not None

    # Early guard returns None.
    assert apply_arena_fixes_rust(None, [("delete", 0, [])], False, tf, cfg) is None
    assert apply_arena_fixes_rust(rs_tree, [], False, tf, cfg) is None
    # Unknown edit_type.
    assert apply_arena_fixes_rust(rs_tree, [("bogus", 0, [])], False, tf, cfg) is None
    # Non-delete with empty edits.
    assert apply_arena_fixes_rust(rs_tree, [("replace", 0, [])], False, tf, cfg) is None
    # Invalid new_leaf payload.
    assert (
        apply_arena_fixes_rust(
            rs_tree, [("replace", 0, [("new_leaf", "not-meta")])], False, tf, cfg
        )
        is None
    )
    # Unknown edit_kind.
    assert (
        apply_arena_fixes_rust(
            rs_tree, [("replace", 0, [("unknown_kind", "x")])], False, tf, cfg
        )
        is None
    )
    # Valid newline + existing leaf specs succeed on the arena.
    applied = apply_arena_fixes_rust(
        rs_tree,
        [("replace", 1, [("newline", ""), ("existing", 1)])],
        False,
        tf,
        cfg,
    )
    assert applied is not None
    assert applied[1] == "SELECT\n a FROM tbl\n"

    # Unexpected exception from RsParser.apply_arena_fixes triggers fallback (None).
    with monkeypatch.context() as mp:
        mp.setattr(
            RsParser,
            "apply_arena_fixes",
            lambda *args, **kwargs: (_ for _ in ()).throw(RuntimeError("boom")),
        )
        assert (
            apply_arena_fixes_rust(
                rs_tree, [("replace", 1, [("whitespace", "  ")])], False, tf, cfg
            )
            is None
        )


def test__unmaterialized_linter_edge_cases(monkeypatch):
    """Cover edge-case branches in _RustArenaSession and unmaterialized lint/fix."""
    from sqlfluff.core.linter.linter import _RustArenaSession
    from sqlfluff.rules.capitalisation.CP01 import Rule_CP01
    from sqlfluff.rules.capitalisation.CP02 import Rule_CP02
    from sqlfluff.rules.layout.LT01 import Rule_LT01

    # 1. _RustArenaSession: active_rs_tree is None, plus materialized noop & oscillate.
    cfg_mat = FluffConfig(
        overrides={
            "dialect": "ansi",
            "rules": "CP01,ST01",
            "use_rust_parser": True,
            "use_rust_rules": True,
        }
    )
    parsed = Linter(config=cfg_mat).parse_string("SELECT 1\n")
    assert parsed.tree is not None
    tf = parsed.root_variant().templated_file
    session = _RustArenaSession(cfg_mat, tf, None)
    cp01 = Linter(config=cfg_mat).get_rulepack().rules[0]
    with monkeypatch.context() as mp:
        mp.setattr(cp01, "_get_or_rebuild_rust_tree", lambda *a, **k: None)
        assert (
            session.try_run_rule(
                cp01,
                parsed.tree,
                True,
                None,
                True,
                set(),
                [],
                lambda code: None,
            )
            is None
        )

    with monkeypatch.context() as mp:
        mp.setattr(
            Rule_CP01,
            "_eval_rust_leaf_edits",
            lambda self, rs_tree, dialect, config: [(0, "SELECT", "noop")],
        )
        assert (
            Linter(config=cfg_mat).lint_string("SELECT 1\n", fix=True).fix_string()[0]
            == "SELECT 1\n"
        )

    osc_calls = 0

    def mat_oscillate(self, rs_tree, dialect, config):
        nonlocal osc_calls
        osc_calls += 1
        return [(0, "select" if osc_calls % 2 == 1 else "SELECT", "osc")]

    with monkeypatch.context() as mp:
        mp.setattr(Rule_CP01, "_eval_rust_leaf_edits", mat_oscillate)
        assert (
            Linter(config=cfg_mat).lint_string("SELECT 1\n", fix=True).fix_string()[0]
            == "select 1\n"
        )

    # Trigger _RustArenaSession rollback when _leaf_batch is already active from an
    # earlier rule on the same pass (CP01 opens batch, CP02 emits a no-op edit).
    cfg_mat_rollback = FluffConfig(
        overrides={
            "dialect": "ansi",
            "rules": "CP01,CP02,ST01",
            "use_rust_parser": True,
            "use_rust_rules": True,
        }
    )
    with monkeypatch.context() as mp:
        mp.setattr(
            Rule_CP02,
            "_eval_rust_leaf_edits",
            lambda self, rs_tree, dialect, config: [(0, "SELECT", "noop")],
        )
        assert (
            Linter(config=cfg_mat_rollback)
            .lint_string("SELECT a from tbl\n", fix=True)
            .fix_string()[0]
            == "SELECT a FROM tbl\n"
        )

    # 2. _materialize_arena_errors with existing/newline edits and out-of-bounds anchor.
    cfg_lt01 = FluffConfig(
        overrides={
            "dialect": "ansi",
            "rules": "LT01",
            "use_rust_parser": True,
            "use_rust_rules": True,
        }
    )
    lt01_rule = Linter(config=cfg_lt01).get_rulepack().rules[0]
    rs_tree = parsed.root_variant()._rs_tree
    assert rs_tree is not None and tf is not None
    errs = Linter._materialize_arena_errors(
        rs_tree,
        tf,
        [
            (
                lt01_rule,
                False,
                [
                    (
                        0,
                        "synthetic",
                        [("replace", 0, [("existing", 0), ("newline", "")])],
                        False,
                    )
                ],
            )
        ],
    )
    assert errs is not None and len(errs) == 1
    assert (
        Linter._materialize_arena_errors(
            rs_tree,
            tf,
            [(lt01_rule, True, [(99999, "X", "oob")])],
        )
        is None
    )

    # 3. _materialize_arena_errors returning None falls back cleanly in all 3 callers.
    cfg_cp01 = FluffConfig(
        overrides={
            "dialect": "ansi",
            "rules": "CP01",
            "use_rust_parser": True,
            "use_rust_rules": True,
        }
    )
    with monkeypatch.context() as mp:
        mp.setattr(
            Linter, "_materialize_arena_errors", staticmethod(lambda *a, **k: None)
        )
        assert (
            len(
                Linter(config=cfg_cp01)
                .lint_string("SELECT a from tbl\n", fix=False)
                .violations
            )
            == 1
        )
        assert (
            Linter(config=cfg_cp01)
            .lint_string("SELECT a from tbl\n", fix=True)
            .fix_string()[0]
            == "SELECT a FROM tbl\n"
        )
        assert (
            Linter(config=cfg_lt01).lint_string("SELECT  1\n", fix=True).fix_string()[0]
            == "SELECT 1\n"
        )

    # 4. Exceptions in _eval_rust_leaf_edits and _eval_rust_arena during fix fall back.
    with monkeypatch.context() as mp:
        mp.setattr(
            Rule_CP01,
            "_eval_rust_leaf_edits",
            lambda *a, **k: (_ for _ in ()).throw(RuntimeError("leaf boom")),
        )
        res = Linter(config=cfg_cp01).lint_string("SELECT a from tbl\n", fix=True)
        assert res.violations

    with monkeypatch.context() as mp:
        mp.setattr(
            Rule_LT01,
            "_eval_rust_arena",
            lambda *a, **k: (_ for _ in ()).throw(RuntimeError("arena boom")),
        )
        res = Linter(config=cfg_lt01).lint_string("SELECT  1\n", fix=True)
        assert res.violations

    # 5. Active leaf_batch flushed when subsequent leaf-edit rule changes length (CP01 + CP02 snake).
    cfg_cp01_cp02 = FluffConfig.from_string(
        "[sqlfluff]\n"
        "dialect = ansi\n"
        "rules = CP01,CP02\n"
        "use_rust_parser = True\n"
        "use_rust_rules = True\n"
        "[sqlfluff:rules:capitalisation.identifiers]\n"
        "extended_capitalisation_policy = snake\n"
    )
    res_flush = Linter(config=cfg_cp01_cp02).lint_string(
        "SELECT camelCaseCol from myTable\n", fix=True
    )
    assert res_flush.has_unmaterialized_rs_tree()
    assert res_flush.fix_string()[0] == "SELECT camel_case_col FROM my_table\n"

    # 6. Non-fix-compatible rule skipped on pass 2, progress bar updated, formatter dispatched.
    header_calls: list[tuple[str, list[str]]] = []
    progress_descs: list[str] = []

    class _DummyFormatter:
        def dispatch_lint_header(self, fname, rules):
            header_calls.append((fname, rules))

        def __getattr__(self, _name):
            return lambda *a, **k: None

    class _DummyProgress:
        def set_description(self, desc):
            progress_descs.append(desc)

    with monkeypatch.context() as mp:
        mp.setattr(Rule_LT01, "is_fix_compatible", False)
        mp.setattr(
            Linter,
            "_make_rule_progress_bar",
            staticmethod(lambda rules: (_DummyProgress(), rules)),
        )
        cfg_combo = FluffConfig(
            overrides={
                "dialect": "ansi",
                "rules": "CP01,LT01",
                "use_rust_parser": True,
                "use_rust_rules": True,
            }
        )
        res_fmt = Linter(
            config=cfg_combo,
            formatter=_DummyFormatter(),  # type: ignore[arg-type]
        ).lint_string("SELECT a from tbl\n", fix=True)
        assert res_fmt.fix_string()[0] == "SELECT a FROM tbl\n"
        assert progress_descs and header_calls

    # 7. Runaway loop limit with formatter attached.
    header_calls.clear()
    step = 0

    def endless(self, rs_tree, dialect, config):
        nonlocal step
        step += 1
        vals = ["sELECT", "seLECT", "selECT", "seleCT"]
        return [(0, vals[step % len(vals)], "endless")]

    cfg_lim = FluffConfig(
        overrides={
            "dialect": "ansi",
            "rules": "CP01",
            "use_rust_parser": True,
            "use_rust_rules": True,
            "runaway_limit": 2,
        }
    )
    with monkeypatch.context() as mp:
        mp.setattr(Rule_CP01, "_eval_rust_leaf_edits", endless)
        res_lim = Linter(
            config=cfg_lim,
            formatter=_DummyFormatter(),  # type: ignore[arg-type]
        ).lint_string("SELECT 1\n", fix=True)
        assert res_lim.fix_string() == ("SELECT 1\n", False)
        assert header_calls

    # 8. Arena rule oscillation triggers _warn_unfixable; repeated identical no-op hits last_fixes_sig.
    arena_osc = 0

    def arena_oscillate(self, rs_tree, dialect, config):
        nonlocal arena_osc
        arena_osc += 1
        ws = "  " if arena_osc % 2 == 1 else " "
        return [(2, "osc", [("replace", 2, [("whitespace", ws)])], False)]

    with monkeypatch.context() as mp:
        mp.setattr(Rule_LT01, "_eval_rust_arena", arena_oscillate)
        res_osc = Linter(config=cfg_lt01).lint_string("SELECT 1\n", fix=True)
        assert res_osc.fix_string()[0] == "SELECT  1\n"

    with monkeypatch.context() as mp:
        mp.setattr(Rule_LT01, "lint_phase", "post")
        mp.setattr(
            Rule_LT01,
            "_eval_rust_arena",
            lambda self, rs_tree, dialect, config: [
                (2, "noop", [("replace", 2, [("whitespace", " ")])], False)
            ],
        )
        res_same_sig = Linter(config=cfg_lt01).lint_string("SELECT 1\n", fix=True)
        assert res_same_sig.fix_string()[0] == "SELECT 1\n"

    # 9. Templated file with 'noqa' in template comment stays unmaterialized.
    res_tmpl_noqa = Linter(config=cfg_cp01).lint_string(
        "{# noqa: CP01 #}\nSELECT 1\n", fix=False
    )
    assert res_tmpl_noqa.has_unmaterialized_rs_tree()
    assert res_tmpl_noqa.get_violations() == []
