"""Tests for the Rust LT02 (layout.indent) dispatch and Python parity."""

from unittest import mock

import pytest

from sqlfluff.core import FluffConfig, Linter
from sqlfluff.core.parser.rust_parser import _HAS_RUST_PARSER

if _HAS_RUST_PARSER:
    import sqlfluffrs


def _lint(sql: str, enabled: bool, extra_cfg: str = "", dialect: str = "ansi"):
    config = FluffConfig.from_string(
        f"[sqlfluff]\ndialect={dialect}\nrules=LT02\nuse_rust_parser=True\n"
        f"use_rust_rules={enabled}\n{extra_cfg}"
    )
    result = Linter(config=config).lint_string(sql, fix=True)
    return [v.to_dict() for v in result.get_violations()], result.fix_string()[0]


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
def test_lt02_rust_dispatch_and_fallback():
    """Rust runs only when enabled and a declined result falls back to Python."""
    sql = "SELECT\n  a,\n      b\nFROM foo\n"
    expected = _lint(sql, False)
    with mock.patch(
        "sqlfluffrs.reflow_reindent", wraps=sqlfluffrs.reflow_reindent
    ) as spy:
        assert _lint(sql, True) == expected
        assert spy.called
    with mock.patch("sqlfluffrs.reflow_reindent", return_value=None) as spy:
        assert _lint(sql, True) == expected
        assert spy.called
    with mock.patch("sqlfluffrs.reflow_reindent") as spy:
        assert _lint(sql, False) == expected
        assert not spy.called


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
@pytest.mark.parametrize(
    "sql,extra_cfg",
    [
        # Basic over/under indent & mixed tabs/spaces
        ("SELECT\n  \ta,\n     b\nFROM foo\n", ""),
        # Leading whitespace on first line
        ("    SELECT\n    a\nFROM foo\n", ""),
        # Leading newline on first line
        ("\nSELECT\n  a\nFROM foo\n", ""),
        # Tab indentation
        (
            "SELECT\n    a,\n        b\nFROM foo\n",
            "[sqlfluff:indentation]\nindent_unit=tab\ntab_space_size=4\n",
        ),
        # Untaken positive & negative indents
        ("SELECT a + (2 +\n1 + 1) FROM foo\n", ""),
        # Imbalanced indent across lines
        ("SELECT\n    a\nFROM (\n    SELECT b FROM c) AS d\n", ""),
        # Standalone comments & trailing comments
        (
            "SELECT\n-- comment 1\n    a,\n  -- comment 2\n    b\nFROM foo\n-- eof\n",
            "",
        ),
        # ignore_comment_lines
        (
            "SELECT\n  -- comment\n    a\nFROM foo\n",
            "[sqlfluff:indentation]\nignore_comment_lines=True\n",
        ),
        # Multiline block comments
        ("SELECT\n    /* a */\n      /* b */\n    c\nFROM foo\n", ""),
        # implicit_indents = allow
        (
            "SELECT a,\n    b\nFROM foo\n",
            "[sqlfluff:indentation]\nimplicit_indents=allow\n",
        ),
        # implicit_indents = require
        (
            "SELECT\n    a,\n    b\nFROM foo\n",
            "[sqlfluff:indentation]\nimplicit_indents=require\n",
        ),
        # leading:align-following comma compensation
        (
            "SELECT\n    a\n    , b\nFROM foo\n",
            "[sqlfluff:layout:type:comma]\nline_position=leading:align-following\n",
        ),
        # skip_indentation_in
        (
            "SELECT\n  a\nFROM foo\n",
            "[sqlfluff:indentation]\nskip_indentation_in=select_clause\n",
        ),
    ],
)
def test_lt02_rust_parity(sql, extra_cfg):
    """Rust LT02 matches Python on violations, descriptions, and fixed SQL."""
    expected = _lint(sql, False, extra_cfg)
    native = sqlfluffrs.reflow_reindent
    calls = []

    def checked_reindent(*args):
        res = native(*args)
        calls.append(res)
        return res

    with mock.patch("sqlfluffrs.reflow_reindent", side_effect=checked_reindent):
        actual = _lint(sql, True, extra_cfg)
    assert actual == expected
    assert calls and all(res is not None for res in calls)


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
def test_lt02_rust_templated_falls_back_cleanly():
    """Templated SQL declines cleanly in Rust and matches Python via fallback."""
    sql = "SELECT\n{% if true %}\n  a,\n{% endif %}\n  b\nFROM foo\n"
    expected = _lint(sql, False)
    calls = []
    native = sqlfluffrs.reflow_reindent

    def checked_reindent(*args):
        res = native(*args)
        calls.append(res)
        return res

    with mock.patch("sqlfluffrs.reflow_reindent", side_effect=checked_reindent):
        actual = _lint(sql, True)
    assert actual == expected
    assert calls and all(res is None for res in calls)


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
@pytest.mark.parametrize("fix", [False, True])
def test_lt02_rust_skips_materialization_on_clean_file(monkeypatch, fix):
    """Clean plain-SQL LT02 lint/fix runs purely on the unmaterialized arena."""
    from sqlfluff.core.parser.rust_parser import RustParser

    mat_calls = 0
    orig_mat = RustParser.materialize_rs_tree

    def spy_mat(self, *args, **kwargs):
        nonlocal mat_calls
        mat_calls += 1
        return orig_mat(self, *args, **kwargs)

    monkeypatch.setattr(RustParser, "materialize_rs_tree", spy_mat)

    sql = "SELECT\n    a,\n    b\nFROM foo\n"
    config = FluffConfig.from_string(
        "[sqlfluff]\ndialect=ansi\nrules=LT02\n"
        "use_rust_parser=True\nuse_rust_rules=True\n"
    )
    with mock.patch(
        "sqlfluffrs.reflow_reindent", wraps=sqlfluffrs.reflow_reindent
    ) as spy:
        res = Linter(config=config).lint_string(sql, fix=fix)

    assert spy.called
    assert res.violations == []
    assert res.has_unmaterialized_rs_tree()
    assert mat_calls == 0
