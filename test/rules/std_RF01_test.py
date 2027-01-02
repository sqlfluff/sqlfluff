"""Tests for RF01 execution-context implicit references."""

import pytest

from sqlfluff.core import FluffConfig, Linter
from sqlfluff.rules.references.RF01 import Rule_RF01


@pytest.mark.parametrize(
    "dialect,sql,dbt_references,other_references",
    [
        (
            "bigquery",
            """SELECT t.id, item
            FROM events AS t
            CROSS JOIN UNNEST(t.items) AS item
            WHERE DATE(t.created_at) >= DATE(_dbt_max_partition)
                AND DATE(t.created_at) >= DATE(_DBT_MAX_PARTITION)
                AND DATE(t.created_at) >= DATE(_Dbt_Max_Partition)""",
            [],
            ["_dbt_max_partition", "_DBT_MAX_PARTITION", "_Dbt_Max_Partition"],
        ),
        (
            "bigquery",
            """WITH recent AS (
                SELECT t.id FROM events AS t
                WHERE DATE(t.created_at) >= DATE(_dbt_max_partition)
            )
            SELECT r.id FROM recent AS r
            WHERE r.id IN (
                SELECT e.id FROM events AS e
                WHERE DATE(e.created_at) >= DATE(_Dbt_Max_Partition)
                    AND e.id = missing.id
            )""",
            ["missing.id"],
            ["_dbt_max_partition", "_Dbt_Max_Partition", "missing.id"],
        ),
        (
            "bigquery",
            "SELECT DATE(_dbt_other_partition) FROM events",
            ["_dbt_other_partition"],
            ["_dbt_other_partition"],
        ),
        (
            "bigquery",
            "SELECT foo._dbt_max_partition FROM events",
            ["foo._dbt_max_partition"],
            ["foo._dbt_max_partition"],
        ),
        (
            # Resolving the variable mustn't make it available to later references.
            "bigquery",
            "SELECT _dbt_max_partition, foo._dbt_max_partition FROM events",
            ["foo._dbt_max_partition"],
            ["_dbt_max_partition", "foo._dbt_max_partition"],
        ),
        (
            "bigquery",
            "SELECT _dbt_max_partition.value FROM events",
            ["_dbt_max_partition.value"],
            ["_dbt_max_partition.value"],
        ),
        (
            "postgres",
            "SELECT _dbt_max_partition.value FROM events",
            ["_dbt_max_partition.value"],
            ["_dbt_max_partition.value"],
        ),
    ],
)
def test_rf01_dbt_bigquery_context(
    dialect: str,
    sql: str,
    dbt_references: list[str],
    other_references: list[str],
) -> None:
    """Only dbt BigQuery supplies the exact variable, without leaking state."""
    config = FluffConfig(
        configs={"rules": {"references.from": {"force_enable": True}}},
        overrides={"dialect": dialect, "templater": "raw", "rules": "RF01"},
    )
    linter = Linter(config=config)
    parsed = linter.parse_string(sql)
    assert not parsed.violations
    assert parsed.tree is not None
    assert not list(parsed.tree.recursive_crawl("unparsable"))
    rule = linter.get_rulepack(config=config).rules[0]
    assert rule.code == "RF01"

    # Reuse the same rule across contexts, without loading the dbt plugin.
    for templater in ("dbt", "raw", "jinja", "dbt"):
        config.set_value(["core", "templater"], templater)
        errors, _, _, _ = rule.crawl(
            parsed.tree,
            dialect=config.get("dialect_obj"),
            fix=False,
            templated_file=parsed.parsed_variants[0].templated_file,
            ignore_mask=None,
            fname="<string>",
            config=config,
        )
        references = dbt_references if templater == "dbt" else other_references
        assert [error.rule_code() for error in errors] == ["RF01"] * len(references)
        assert [error.description for error in errors] == [
            f"Reference {reference!r} refers to table/view "
            "not found in the FROM clause or found in ancestor statement."
            for reference in references
        ]


@pytest.mark.parametrize("reference_count", [1, 20])
def test_rf01_expands_each_alias_once_per_query(
    monkeypatch: pytest.MonkeyPatch, reference_count: int
) -> None:
    """The work to list a query's tables doesn't grow with its references."""
    expanded: list[str] = []
    original = Rule_RF01._alias_info_as_tuples

    def spy(self, alias_info, dialect, *, canonical=False):
        expanded.append(alias_info.ref_str)
        return original(self, alias_info, dialect, canonical=canonical)

    monkeypatch.setattr(Rule_RF01, "_alias_info_as_tuples", spy)
    columns = ", ".join(f"a.c{i}, b.c{i}" for i in range(reference_count))
    config = FluffConfig(overrides={"dialect": "ansi", "rules": "RF01"})
    result = Linter(config=config).lint_string(
        f"SELECT {columns} FROM foo AS a CROSS JOIN bar AS b\n"
    )
    assert not result.violations
    assert expanded == ["a", "b"]


@pytest.mark.parametrize(
    "sql,unresolved",
    [
        # The second SELECT adds `b` after `a.id` has already been resolved.
        ("SELECT a.id FROM foo AS a UNION ALL SELECT b.id FROM bar AS b", []),
        # As above, where names only match once they've been casefolded.
        ("SELECT A.id FROM foo AS a UNION ALL SELECT B.id FROM bar AS b", []),
        # A name which is missing from both SELECTs is still reported.
        ("SELECT a.id FROM foo AS a UNION ALL SELECT c.id FROM bar AS b", ["c.id"]),
    ],
)
def test_rf01_set_operator_adds_tables(sql: str, unresolved: list[str]) -> None:
    """Tables from later SELECTs in a set operator are available to them."""
    config = FluffConfig(overrides={"dialect": "ansi", "rules": "RF01"})
    # In a FROM subquery, the SELECTs in a set operator belong to the same query.
    result = Linter(config=config).lint_string(f"SELECT x.id FROM ({sql}) AS x\n")
    assert [v.desc() for v in result.violations] == [
        f"Reference {reference!r} refers to table/view "
        "not found in the FROM clause or found in ancestor statement."
        for reference in unresolved
    ]
