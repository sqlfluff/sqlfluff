"""Tests for the select statement analysis."""

import gc

import pytest

from sqlfluff.core import FluffConfig, Linter
from sqlfluff.utils.analysis import select
from sqlfluff.utils.analysis.select import get_select_statement_info


def _select_dialect(sql: str, dialect_name: str):
    cfg = FluffConfig(overrides={"dialect": dialect_name})
    parsed = Linter(config=cfg).parse_string(sql)
    assert not parsed.violations
    assert parsed.tree is not None
    return (
        parsed.tree,
        next(parsed.tree.recursive_crawl("select_statement")),
        cfg.get("dialect_obj"),
    )


def _select(sql: str):
    return _select_dialect(sql, "ansi")


def test_select_info_cached_per_segment(monkeypatch):
    """A second call reuses the analysis but hands back fresh lists."""
    tree, seg, dialect = _select("SELECT a.x FROM t AS a")
    calls = []
    analyze = select._get_select_statement_info
    monkeypatch.setattr(
        select,
        "_get_select_statement_info",
        lambda *args: calls.append(args) or analyze(*args),
    )
    first = get_select_statement_info(seg, dialect)
    second = get_select_statement_info(seg, dialect)
    assert len(calls) == 1
    assert first == second
    assert first.select_statement is seg
    assert first.reference_buffer is not second.reference_buffer
    first.reference_buffer.clear()
    assert get_select_statement_info(seg, dialect).reference_buffer


def test_select_info_early_exit():
    """With no table aliases, early exit gives None but a full call doesn't."""
    tree, seg, dialect = _select("SELECT 1")
    assert get_select_statement_info(seg, dialect) is None
    info = get_select_statement_info(seg, dialect, early_exit=False)
    assert info is not None and info.select_targets
    assert get_select_statement_info(seg, dialect) is None


def test_select_info_evicted_with_segment():
    """An entry goes when its segment does."""
    tree, seg, dialect = _select("SELECT a.x FROM t AS a")
    get_select_statement_info(seg, dialect)
    key = (id(seg), dialect.name)
    assert key in select._INFO_CACHE
    del tree, seg
    gc.collect()
    assert key not in select._INFO_CACHE


@pytest.mark.parametrize("dialect_name", ["snowflake", "duckdb", "trino"])
def test_lambda_argument_columns_lambda_function_dialects(monkeypatch, dialect_name):
    """Lambda-function dialects crawl only lambda_function, not every expression."""
    _, seg, dialect = _select_dialect("SELECT a + b, c * d FROM t", dialect_name)
    crawled_types: list[tuple[str, ...]] = []
    orig_crawl = seg.recursive_crawl

    def spy_crawl(*seg_type, **kwargs):
        crawled_types.append(seg_type)
        return orig_crawl(*seg_type, **kwargs)

    monkeypatch.setattr(seg, "recursive_crawl", spy_crawl)
    assert select._get_lambda_argument_columns(seg, dialect) == []
    assert crawled_types == [("lambda_function",)]

    # Single and nested lambda_function segments extract arguments in pre-order,
    # including when called directly on a lambda_function segment (allow_self).
    _, lam_seg, lam_dialect = _select_dialect(
        "SELECT TRANSFORM(arr, x -> TRANSFORM(x, y -> x + y)) FROM t",
        dialect_name,
    )
    cols = select._get_lambda_argument_columns(lam_seg, lam_dialect)
    assert [c.raw for c in cols] == ["x", "y"]
    first_lam = next(lam_seg.recursive_crawl("lambda_function"))
    assert [
        c.raw for c in select._get_lambda_argument_columns(first_lam, lam_dialect)
    ] == ["x", "y"]


def test_lambda_argument_columns_duckdb_json_arrow_not_lambda():
    """DuckDB JSON extraction with '->' is not treated as a lambda."""
    _, json_seg, json_dialect = _select_dialect(
        "SELECT payload -> 'k' FROM t",
        "duckdb",
    )
    assert select._get_lambda_argument_columns(json_seg, json_dialect) == []


def test_lambda_argument_columns_duckdb_lambda_keyword():
    """DuckDB's `LAMBDA` keyword declares arguments without an arrow."""
    _, seg, dialect = _select_dialect(
        "SELECT list_transform(a, LAMBDA x: list_filter(x, LAMBDA y: y > 1)) FROM t",
        "duckdb",
    )
    cols = select._get_lambda_argument_columns(seg, dialect)
    assert [c.raw for c in cols] == ["x", "y"]


@pytest.mark.parametrize("dialect_name", ["athena", "sparksql", "databricks"])
def test_lambda_argument_columns_expression_dialects(monkeypatch, dialect_name):
    """Expression-lambda dialects skip crawling when no binary_operator exists."""
    _, seg, dialect = _select_dialect("SELECT a, b FROM t", dialect_name)

    def fail_crawl(*args, **kwargs):
        raise AssertionError("Should not crawl when binary_operator is absent")

    monkeypatch.setattr(seg, "recursive_crawl", fail_crawl)
    assert select._get_lambda_argument_columns(seg, dialect) == []

    # Non-arrow binary operators run the crawl and return no lambda arguments.
    _, arith_seg, arith_dialect = _select_dialect(
        "SELECT a + b FROM t WHERE c = 1", dialect_name
    )
    assert select._get_lambda_argument_columns(arith_seg, arith_dialect) == []

    # Nested lambda expressions extract arguments in pre-order, including when
    # called directly on an expression segment (allow_self).
    _, lam_seg, lam_dialect = _select_dialect(
        "SELECT TRANSFORM(arr, (x, y) -> TRANSFORM(x, z -> y + z)) FROM t",
        dialect_name,
    )
    cols = select._get_lambda_argument_columns(lam_seg, lam_dialect)
    assert [c.raw for c in cols] == ["x", "y", "z"]
    lambda_expr = next(
        e
        for e in lam_seg.recursive_crawl("expression")
        if e.get_child("binary_operator")
    )
    assert [
        c.raw for c in select._get_lambda_argument_columns(lambda_expr, lam_dialect)
    ] == ["x", "y", "z"]


def test_lambda_argument_columns_no_dialect_or_unsupported():
    """None or non-lambda dialects return an empty list."""
    _, seg, ansi_dialect = _select("SELECT a FROM t")
    assert select._get_lambda_argument_columns(seg, None) == []
    assert select._get_lambda_argument_columns(seg, ansi_dialect) == []
