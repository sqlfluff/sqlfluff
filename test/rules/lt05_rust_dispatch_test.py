"""Tests for the Rust LT05 (layout.long_lines) dispatch and Python parity."""

from unittest import mock

import pytest

from sqlfluff.core import FluffConfig, Linter
from sqlfluff.core.parser.rust_parser import _HAS_RUST_PARSER

if _HAS_RUST_PARSER:
    import sqlfluffrs


def _lint(sql: str, enabled: bool, extra_cfg: str = "", dialect: str = "ansi"):
    config = FluffConfig.from_string(
        f"[sqlfluff]\ndialect={dialect}\nrules=LT05\nuse_rust_parser=True\n"
        f"use_rust_rules={enabled}\n{extra_cfg}"
    )
    result = Linter(config=config).lint_string(sql, fix=True)
    return [v.to_dict() for v in result.get_violations()], result.fix_string()[0]


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
def test_lt05_rust_dispatch_and_fallback():
    """Rust runs only when enabled and a declined result falls back to Python."""
    sql = "SELECT 12345\n"
    cfg = "max_line_length=10\n"
    expected = _lint(sql, False, cfg)
    with mock.patch(
        "sqlfluffrs.reflow_break_long_lines",
        wraps=sqlfluffrs.reflow_break_long_lines,
    ) as spy:
        assert _lint(sql, True, cfg) == expected
        assert spy.called
    with mock.patch("sqlfluffrs.reflow_break_long_lines", return_value=None) as spy:
        assert _lint(sql, True, cfg) == expected
        assert spy.called
    with mock.patch("sqlfluffrs.reflow_break_long_lines") as spy:
        assert _lint(sql, False, cfg) == expected
        assert not spy.called


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
@pytest.mark.parametrize(
    "sql,extra_cfg,dialect",
    [
        # Basic indent split
        ("SELECT 12345\n", "max_line_length=10\n", "ansi"),
        # Disabled via max_line_length <= 0
        (
            "select my_really_really_really_really_really_long_var from tbl\n",
            "max_line_length=0\n",
            "ansi",
        ),
        (
            "select my_really_really_really_really_really_long_var from tbl\n",
            "max_line_length=-1\n",
            "ansi",
        ),
        # Leading whitespace & leading newline on first line
        ("    SELECT COUNT(*) FROM tbl\n", "max_line_length=20\n", "ansi"),
        ("\nSELECT 1 -- Some Comment\n", "max_line_length=18\n", "ansi"),
        # Trailing comments: before, after, no newline, too long, noqa
        ("SELECT 1 -- Some Comment\n", "max_line_length=18\n", "ansi"),
        (
            "SELECT 1 -- Some Comment\n",
            "max_line_length=18\n[sqlfluff:indentation]\ntrailing_comments=after\n",
            "ansi",
        ),
        ("SELECT 1 -- Some Comment", "max_line_length=18\n", "ansi"),
        (
            "SELECT COUNT(*) FROM tbl -- Some Comment\n",
            "max_line_length=18\n",
            "ansi",
        ),
        (
            "SELECT\n    col1\nFROM really_really_really_long_table_name -- noqa: L014\n",
            "max_line_length=40\n",
            "ansi",
        ),
        # Operator precedence
        (
            "select\n    a, b + c, long_name + long_name * long_name - long_name as foo, "
            "long_name AND long_name OR long_name OR long_name as bar\nfrom blah\n",
            "max_line_length=30\n",
            "ansi",
        ),
        # Inline statement breaking across clauses
        (
            "select distinct a + b from c join d using (e) where f = g and h = i order by j\n",
            "max_line_length=50\n",
            "ansi",
        ),
        # implicit_indents allow vs forbid
        (
            "SELECT a\nFROM foo\nWHERE a_really_long_field AND a_nother_really_long_field\n",
            "max_line_length=45\n[sqlfluff:indentation]\nimplicit_indents=allow\n",
            "ansi",
        ),
        (
            "SELECT a\nFROM foo\nWHERE a_really_long_field AND a_nother_really_long_field\n",
            "max_line_length=45\n[sqlfluff:indentation]\nimplicit_indents=forbid\n",
            "ansi",
        ),
        # list_wrapping = fill (trailing, leading, alone, nested)
        (
            "select a\nfrom tbl\ngroup by long_column_name1, long_column_name2, "
            "long_column_name3, long_column_name4\n",
            "max_line_length=41\n[sqlfluff:indentation]\nlist_wrapping=fill\n",
            "ansi",
        ),
        (
            "select a\nfrom tbl\ngroup by long_column_name1, long_column_name2, "
            "long_column_name3, long_column_name4\n",
            "max_line_length=45\n[sqlfluff:indentation]\nlist_wrapping=fill\n"
            "[sqlfluff:layout:type:comma]\nline_position=leading\n",
            "ansi",
        ),
        (
            "select a\nfrom tbl\ngroup by long_column_name1, long_column_name2, "
            "long_column_name3, long_column_name4\n",
            "max_line_length=40\n[sqlfluff:indentation]\nlist_wrapping=fill\n"
            "[sqlfluff:layout:type:comma]\nline_position=alone\n",
            "ansi",
        ),
        (
            "select a\nfrom tbl\ngroup by col_a, coalesce(first_argument_value, "
            "second_argument_value), col_b, col_c\n",
            "max_line_length=40\n[sqlfluff:indentation]\nlist_wrapping=fill\n",
            "ansi",
        ),
        # ignore_comment_lines
        (
            "SELECT 1\n-- Some long comment over 10 characters\n",
            "max_line_length=10\n[sqlfluff:rules:layout.long_lines]\nignore_comment_lines=True\n",
            "ansi",
        ),
        (
            "SELECT 1\n-- Some long comment over 10 characters\n",
            "max_line_length=10\n[sqlfluff:rules:layout.long_lines]\nignore_comment_lines=False\n",
            "ansi",
        ),
        # ignore_comment_clauses (ignored vs still too long before clause)
        (
            "CREATE TABLE foo_table (bar INTEGER) COMMENT = "
            "'very long comment line exceeding eighty characters by quite a lot indeed'\n",
            "[sqlfluff:rules:layout.long_lines]\nignore_comment_clauses=True\n",
            "snowflake",
        ),
        (
            "CREATE OR REPLACE TABLE mytable (\n"
            "    colaaaaaaaaaaaaaaaaaaaaaaaaaaabbbbbbbbbbbbbbbbbccccccccccccccc"
            "ddddddddddddddddeeeeeeeeeeeeeee2 BOOLEAN COMMENT 'very long comment'\n"
            ")\n",
            "[sqlfluff:rules:layout.long_lines]\nignore_comment_clauses=True\n",
            "ansi",
        ),
        # Unicode character lengths & multiline literals/comments
        (
            "SELECT 'éééééééééé' AS col_a, 'üüüüüüüüüü' AS col_b\n",
            "max_line_length=30\n",
            "ansi",
        ),
        (
            "SELECT 'first line\nsecond line' AS x\n",
            "max_line_length=25\n",
            "ansi",
        ),
        # Templated SQL: source length vs rendered length
        (
            "SELECT user_id\nFROM\n"
            "    `{{bi_ecommerce_orders}}` {{table_at_job_start}}\n",
            "[sqlfluff:templater:jinja:context]\n"
            "table_at_job_start=FOR SYSTEM_TIME AS OF CAST('2021-03-02T01:22:59+00:00' AS TIMESTAMP)\n"
            "bi_ecommerce_orders=bq-business-intelligence.user.ecommerce_orders\n",
            "bigquery",
        ),
        # Templated SQL: Jinja comment ignored / not ignored
        (
            "SELECT *\n{# ........................................................................... #}\nFROM tbl\n",
            "[sqlfluff:rules:layout.long_lines]\nignore_comment_lines=True\n",
            "ansi",
        ),
        (
            "SELECT *\n{# ........................................................................... #}\nFROM tbl\n",
            "[sqlfluff:rules:layout.long_lines]\nignore_comment_lines=False\n",
            "ansi",
        ),
        # Templated SQL: Jinja tag inside comment counted once
        (
            "select 1 -- note{# x #} this comment text is long enough to put the line over\n",
            "max_line_length=80\n",
            "ansi",
        ),
        # Templated SQL: unrendered skipped branch & macro body (defer_to_fix)
        (
            "SELECT a FROM t\n"
            "{% if flag %}WHERE b_column_with_a_long_name = 1"
            "{% else %}WHERE c_column_with_a_long_name = 2{% endif %}\n",
            "",
            "ansi",
        ),
        (
            "{% macro suffix() %}_orders_archive_table_for_reporting_purposes_only{% endmacro %}\n"
            "SELECT * FROM raw{{ suffix() }}\n",
            "",
            "ansi",
        ),
        # Templated SQL: trailing comment with Jinja tags (unfixable)
        (
            "select a, b, c from tbl  -- comment{% if true %} more{% endif %} "
            "text here that goes on and on and on\n",
            "",
            "ansi",
        ),
        # Templated SQL: macro with brackets (safe break guard)
        (
            "{% macro cast_tz(expr) %}({{ expr }})::TIMESTAMP AT TIME ZONE 'UTC'{% endmacro %}\n"
            "SELECT\n    datediff(\n        'minute',\n"
            "        {{ cast_tz(\"cast(source.order_entered_date || ' ' || source.order_entered_time as timestamp)\") }}\n"
            "    )\nFROM source\n",
            "",
            "ansi",
        ),
        # Templated SQL: list_wrapping = fill with Jinja macro & loop
        (
            "{% macro col(n) -%}long_column_name{{ n }}{%- endmacro %}\n"
            "select a\nfrom tbl\ngroup by {{ col(1) }}, {{ col(2) }}, {{ col(3) }}, "
            "{{ col(4) }}, {{ col(5) }}, {{ col(6) }}\n",
            "max_line_length=45\n[sqlfluff:indentation]\nlist_wrapping=fill\n",
            "ansi",
        ),
        (
            "select a\nfrom tbl\ngroup by\n"
            "    {% for c in ['col_a', 'col_b'] %}\n    {{ c }},\n    {% endfor %}\n"
            "    long_column_name1, long_column_name2, long_column_name3, long_column_name4\n",
            "max_line_length=45\n[sqlfluff:indentation]\nlist_wrapping=fill\n",
            "ansi",
        ),
    ],
)
def test_lt05_rust_parity(sql, extra_cfg, dialect):
    """Rust LT05 matches Python on violations, descriptions, and fixed SQL."""
    expected = _lint(sql, False, extra_cfg, dialect=dialect)
    native = sqlfluffrs.reflow_break_long_lines
    calls = []

    def checked_break_long_lines(*args):
        res = native(*args)
        calls.append(res)
        return res

    with mock.patch(
        "sqlfluffrs.reflow_break_long_lines", side_effect=checked_break_long_lines
    ):
        actual = _lint(sql, True, extra_cfg, dialect=dialect)
    assert actual == expected
    assert calls and all(res is not None for res in calls)


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
@pytest.mark.parametrize("fix", [False, True])
@pytest.mark.parametrize(
    "sql,extra_cfg,dialect",
    [
        ("SELECT\n    a,\n    b\nFROM foo\n", "", "ansi"),
        (
            "CREATE TABLE foo_table (bar INTEGER) COMMENT = "
            "'very long comment line exceeding eighty characters by quite a lot indeed'\n",
            "[sqlfluff:rules:layout.long_lines]\nignore_comment_clauses=True\n",
            "snowflake",
        ),
        (
            "SELECT\n    {{ a }},\n    b\nFROM foo\n",
            "[sqlfluff:templater:jinja:context]\na=1\n",
            "ansi",
        ),
    ],
)
def test_lt05_rust_skips_materialization_on_clean_file(
    monkeypatch, fix, sql, extra_cfg, dialect
):
    """Clean LT05 lint/fix runs purely on the unmaterialized arena."""
    from sqlfluff.core.parser.rust_parser import RustParser

    mat_calls = 0
    orig_mat = RustParser.materialize_rs_tree

    def spy_mat(self, *args, **kwargs):
        nonlocal mat_calls
        mat_calls += 1
        return orig_mat(self, *args, **kwargs)

    monkeypatch.setattr(RustParser, "materialize_rs_tree", spy_mat)

    config = FluffConfig.from_string(
        f"[sqlfluff]\ndialect={dialect}\nrules=LT05\n"
        f"use_rust_parser=True\nuse_rust_rules=True\n{extra_cfg}"
    )
    with mock.patch(
        "sqlfluffrs.reflow_break_long_lines",
        wraps=sqlfluffrs.reflow_break_long_lines,
    ) as spy:
        res = Linter(config=config).lint_string(sql, fix=fix)

    assert spy.called
    assert res.violations == []
    assert res.has_unmaterialized_rs_tree()
    assert mat_calls == 0


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
@pytest.mark.parametrize("fix", [False, True])
def test_lt05_rust_ignore_url_comment_lines_parity(monkeypatch, fix):
    """ignore_url_comment_lines=True (#9661) runs natively in Rust and matches Python."""
    from sqlfluff.core.parser.rust_parser import RustParser

    sql = (
        "-- https://example.com/very/long/url/that/exceeds/the/configured/"
        "maximum/line/length/limit\n"
        "SELECT a, b, c, d, e, f, g, h, i, j, k, l, m, n, o, p, q, r, s, t, u, v "
        "FROM my_long_table_name\n"
    )
    extra_cfg = "[sqlfluff:rules:layout.long_lines]\nignore_url_comment_lines=True\n"
    cfg_rs = FluffConfig.from_string(
        f"[sqlfluff]\ndialect=ansi\nrules=LT05\n"
        f"use_rust_parser=True\nuse_rust_rules=True\n{extra_cfg}"
    )
    cfg_py = FluffConfig.from_string(
        f"[sqlfluff]\ndialect=ansi\nrules=LT05\n"
        f"use_rust_parser=True\nuse_rust_rules=False\n{extra_cfg}"
    )
    mat_calls = 0
    orig_mat = RustParser.materialize_rs_tree

    def spy_mat(self, *args, **kwargs):
        nonlocal mat_calls
        mat_calls += 1
        return orig_mat(self, *args, **kwargs)

    monkeypatch.setattr(RustParser, "materialize_rs_tree", spy_mat)
    rs_res = Linter(config=cfg_rs).lint_string(sql, fix=fix)
    assert rs_res.has_unmaterialized_rs_tree()
    assert mat_calls == 0

    py_res = Linter(config=cfg_py).lint_string(sql, fix=fix)
    assert [v.to_dict() for v in rs_res.get_violations()] == [
        v.to_dict() for v in py_res.get_violations()
    ]
    if fix:
        assert rs_res.fix_string() == py_res.fix_string()
        assert mat_calls == 0


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
@pytest.mark.parametrize("fix", [False, True])
def test_lt05_unmaterialized_dirty_lint_and_fix_all_rust_rules(monkeypatch, fix):
    """Full 9-rule Rust stack (CP01-05, CV02, LT01, LT02, LT05) stays unmaterialized."""
    from sqlfluff.core.parser.rust_parser import RustParser

    sql = (
        "select  ifnull(Col_A,0) as Alias_A, nvl(Other_B,  true) as b_col, "
        "cast(Val_C as varchar(100)) + count(distinct X_D) as c_col\n"
        "  -- regular comment without ignore directive\n"
        "from   my_Table as T_1\n"
        "where  T_1.flag=false  and  T_1.status is not null\n"
    )
    cfg_base = (
        "[sqlfluff]\ndialect=ansi\nmax_line_length=60\n"
        "rules=CP01,CP02,CP03,CP04,CP05,CV02,LT01,LT02,LT05\n"
        "use_rust_parser=True\n"
    )
    cfg_rs = FluffConfig.from_string(cfg_base + "use_rust_rules=True\n")
    cfg_py = FluffConfig.from_string(cfg_base + "use_rust_rules=False\n")

    mat_calls = 0
    orig_mat = RustParser.materialize_rs_tree

    def spy_mat(self, *args, **kwargs):
        nonlocal mat_calls
        mat_calls += 1
        return orig_mat(self, *args, **kwargs)

    monkeypatch.setattr(RustParser, "materialize_rs_tree", spy_mat)

    rs_res = Linter(config=cfg_rs).lint_string(sql, fix=fix)
    py_res = Linter(config=cfg_py).lint_string(sql, fix=fix)

    assert rs_res.has_unmaterialized_rs_tree()
    assert mat_calls == 0
    assert [v.to_dict() for v in rs_res.get_violations()] == [
        v.to_dict() for v in py_res.get_violations()
    ]
    if fix:
        assert rs_res.fix_string() == py_res.fix_string()
        assert mat_calls == 0
