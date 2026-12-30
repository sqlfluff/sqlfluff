"""Dispatch tests for Rust-native CV02 via `core.use_rust_rules`.

These exercise the real linter path: with `use_rust_rules=True`, CV02's
`_eval_rust` runs the detection in Rust over the arena and the linter applies
the resulting fixes. The tests assert (a) the fixed SQL and violations are
identical to the stock Python path, and (b) the Rust path is actually engaged
when enabled (and not when disabled).
"""

from unittest import mock

import pytest

from sqlfluff.core import FluffConfig, Linter

try:
    import sqlfluffrs
    from sqlfluff.core.parser.rust_parser import _HAS_RUST_PARSER
    from sqlfluff.rules.convention.CV02 import _HAS_RUST_CV02
except ImportError:  # pragma: no cover
    _HAS_RUST_PARSER = False
    _HAS_RUST_CV02 = False

_HAS_RUST_CV02_DISPATCH = _HAS_RUST_PARSER and _HAS_RUST_CV02


def _linter(use_rust_rules, dialect="ansi"):
    lines = [
        "[sqlfluff]",
        f"dialect={dialect}",
        "rules=CV02",
        "use_rust_parser=True",
        f"use_rust_rules={use_rust_rules}",
    ]
    return Linter(config=FluffConfig.from_string("\n".join(lines) + "\n"))


def _run(use_rust_rules, sql, dialect="ansi"):
    res = _linter(use_rust_rules, dialect=dialect).lint_string(sql, fix=True)
    return [v.to_dict() for v in res.get_violations()], res.fix_string()[0]


_SAMPLES = [
    "SELECT ifnull(foo, 0) AS bar FROM baz;",
    "SELECT nvl(foo, 0) AS bar FROM baz;",
    "SELECT IfNull(NVL(foo, 0), 1) AS bar FROM baz;",
    "SELECT coalesce(foo, 0) AS bar FROM baz;",
    "SELECT myschema.nvl(foo, 0) AS bar FROM baz;",
]


@pytest.mark.skipif(
    not _HAS_RUST_CV02_DISPATCH, reason="Rust parser or cv02_violations not available"
)
@pytest.mark.parametrize("sql", _SAMPLES)
def test__cv02_dispatch__fix_and_violation_parity(sql):
    """Violations, descriptions, and fixes match with use_rust_rules on vs off."""
    with mock.patch(
        "sqlfluffrs.cv02_violations", wraps=sqlfluffrs.cv02_violations
    ) as spy:
        rust_res = _run("True", sql)
    assert spy.called, "expected the Rust detection to run when use_rust_rules=True"
    assert rust_res == _run("False", sql)


@pytest.mark.skipif(
    not _HAS_RUST_CV02_DISPATCH, reason="Rust parser or cv02_violations not available"
)
@pytest.mark.parametrize(
    "dialect,sql",
    [
        (
            "postgres",
            "CREATE FUNCTION ifnull(a int, b int) RETURNS int\n"
            "LANGUAGE sql AS $$ SELECT 1 $$;\n"
            "CREATE VIEW v AS SELECT ifnull(a, b) AS c FROM t;\n",
        ),
        (
            "snowflake",
            "CREATE FUNCTION nvl(a int, b int) RETURNS int AS 'a';\n"
            "SELECT nvl(a, b) FROM t;\n",
        ),
        (
            "bigquery",
            "SELECT IFNULL(a, 0), mydataset.ifnull(b, 1) FROM t;\n",
        ),
    ],
)
def test__cv02_dispatch__dialect_and_ddl_parity(dialect, sql):
    """DDL function definitions are ignored and calls are fixed identically."""
    with mock.patch(
        "sqlfluffrs.cv02_violations", wraps=sqlfluffrs.cv02_violations
    ) as spy:
        rust_res = _run("True", sql, dialect=dialect)
    assert spy.called, "expected the Rust detection to run when use_rust_rules=True"
    assert rust_res == _run("False", sql, dialect=dialect)


@pytest.mark.skipif(
    not _HAS_RUST_CV02_DISPATCH, reason="Rust parser or cv02_violations not available"
)
def test__cv02_dispatch__engages_rust_only_when_enabled():
    """The Rust detection is called when enabled, and not when disabled."""
    sql = "SELECT ifnull(foo, 0), nvl(bar, 1) FROM baz;"

    with mock.patch(
        "sqlfluffrs.cv02_violations", wraps=sqlfluffrs.cv02_violations
    ) as spy:
        _linter("True").lint_string(sql, fix=True)
    assert spy.called, "expected the Rust detection to run when use_rust_rules=True"

    with mock.patch(
        "sqlfluffrs.cv02_violations", wraps=sqlfluffrs.cv02_violations
    ) as spy:
        _linter("False").lint_string(sql, fix=True)
    assert not spy.called, "Rust detection must not run when use_rust_rules=False"


@pytest.mark.parametrize(
    "use_rust_parser,use_rust_rules",
    [
        (False, False),
        pytest.param(
            True,
            False,
            marks=pytest.mark.skipif(
                not _HAS_RUST_PARSER, reason="Rust parser not available"
            ),
        ),
        pytest.param(
            True,
            True,
            marks=pytest.mark.skipif(
                not _HAS_RUST_CV02_DISPATCH,
                reason="Rust parser or cv02_violations not available",
            ),
        ),
    ],
)
def test__cv02_dispatch__end_to_end(use_rust_parser, use_rust_rules):
    """All parser/rule mode combinations fix IFNULL/NVL identically."""
    cfg = FluffConfig.from_string(
        "[sqlfluff]\ndialect=ansi\nrules=CV02\n"
        f"use_rust_parser={use_rust_parser}\n"
        f"use_rust_rules={use_rust_rules}\n"
    )
    res = Linter(config=cfg).lint_string(
        "SELECT ifnull(a, nvl(b, 0)) FROM t;\n", fix=True
    )
    assert res.fix_string()[0] == "SELECT COALESCE(a, COALESCE(b, 0)) FROM t;\n"
    assert [v.description for v in res.get_violations()] == [
        "Use 'COALESCE' instead of 'IFNULL'.",
        "Use 'COALESCE' instead of 'NVL'.",
    ]


@pytest.mark.skipif(
    not _HAS_RUST_CV02_DISPATCH, reason="Rust parser or cv02_violations not available"
)
@pytest.mark.parametrize("fix", [False, True])
def test__cv02_dispatch__skips_materialization_on_clean_file(monkeypatch, fix):
    """Clean CV02 lint/fix runs purely on the unmaterialized arena."""
    from sqlfluff.core.parser.rust_parser import RustParser

    mat_calls = 0
    orig_mat = RustParser.materialize_rs_tree

    def spy_mat(self, *args, **kwargs):
        nonlocal mat_calls
        mat_calls += 1
        return orig_mat(self, *args, **kwargs)

    monkeypatch.setattr(RustParser, "materialize_rs_tree", spy_mat)

    sql = "SELECT coalesce(foo, 0) AS bar FROM baz;\n"
    with mock.patch(
        "sqlfluffrs.cv02_violations", wraps=sqlfluffrs.cv02_violations
    ) as spy:
        res = _linter("True").lint_string(sql, fix=fix)

    assert spy.called
    assert res.violations == []
    assert res.has_unmaterialized_rs_tree()
    assert mat_calls == 0

    # When Rust declines (returns None), CV02 falls back to materialized Python.
    with mock.patch("sqlfluffrs.cv02_violations", return_value=None):
        res_fallback = _linter("True").lint_string(
            "SELECT ifnull(foo, 0) AS bar FROM baz;\n", fix=fix
        )

    assert mat_calls == 1
    assert len(res_fallback.get_violations()) == 1
    if fix:
        assert (
            res_fallback.fix_string()[0] == "SELECT COALESCE(foo, 0) AS bar FROM baz;\n"
        )
