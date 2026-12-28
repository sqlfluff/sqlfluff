"""Dispatch tests for Rust-native CP02 via `core.use_rust_rules`.

These exercise the real linter path: with `use_rust_rules=True`, CP02's
`_eval_rust` runs the detection in Rust over the arena and the linter applies
the resulting fixes. The tests assert (a) the fixed SQL and violations are
identical to the stock Python path, and (b) the Rust path is actually engaged
when enabled (and not when disabled or when falling back for regex/templated
identifiers).
"""

from unittest import mock

import pytest

from sqlfluff.core import FluffConfig, Linter

try:
    import sqlfluffrs
    from sqlfluff.core.parser.rust_parser import _HAS_RUST_PARSER
except ImportError:  # pragma: no cover
    _HAS_RUST_PARSER = False


def _linter(
    policy,
    use_rust_rules,
    unquoted_identifiers_policy="all",
    ignore_words=None,
    dialect="ansi",
):
    lines = [
        "[sqlfluff]",
        f"dialect={dialect}",
        "rules=CP02",
        "use_rust_parser=True",
        f"use_rust_rules={use_rust_rules}",
        "[sqlfluff:rules:capitalisation.identifiers]",
        f"extended_capitalisation_policy={policy}",
        f"unquoted_identifiers_policy={unquoted_identifiers_policy}",
    ]
    if ignore_words:
        lines.append(f"ignore_words={ignore_words}")
    return Linter(config=FluffConfig.from_string("\n".join(lines) + "\n"))


def _fixed(
    policy,
    use_rust_rules,
    sql,
    unquoted_identifiers_policy="all",
    ignore_words=None,
    dialect="ansi",
):
    res = _linter(
        policy,
        use_rust_rules,
        unquoted_identifiers_policy=unquoted_identifiers_policy,
        ignore_words=ignore_words,
        dialect=dialect,
    ).lint_string(sql, fix=True)
    return res.fix_string()[0]


_SAMPLES = [
    "SELECT a, B AS C FROM FOO AS BAR",
    'SELECT col_1 + Col_2 AS COL_3, "COL_4" AS Col_5 FROM Foo AS BAR',
    "SELECT AppleFritter, Apple123fritter, Apple123Fritter FROM t",
    "WITH MyCte AS (SELECT 1 AS innerCol) SELECT innerCol AS outCol FROM MyCte AS tblAlias",
    "SELECT col_a AS ColAlias FROM (SELECT 1 AS DerivedCol) DerivedTbl",
    "CREATE TABLE MyTbl (ColOne INT, col_two VARCHAR(10));",
    "SELECT _a, b FROM foo",
]


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
@pytest.mark.parametrize(
    "policy", ["consistent", "upper", "lower", "capitalise", "pascal", "camel", "snake"]
)
@pytest.mark.parametrize("sql", _SAMPLES)
def test__cp02_dispatch__fix_parity(policy, sql):
    """Fixing through the linter is identical with use_rust_rules on vs off."""
    assert _fixed(policy, "True", sql) == _fixed(policy, "False", sql)


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
@pytest.mark.parametrize(
    "policy", ["consistent", "upper", "lower", "capitalise", "pascal", "camel", "snake"]
)
def test__cp02_dispatch__non_ascii_fix_parity(policy):
    """Both paths change the case of ASCII letters only."""
    sql = "SELECT _1, москва, größe, LÄNGE, Ärger, LäNGE, ärger_Wert FROM Maße"
    assert _fixed(policy, "True", sql, dialect="postgres") == _fixed(
        policy, "False", sql, dialect="postgres"
    )


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
@pytest.mark.parametrize(
    "unquoted_policy", ["all", "none", "aliases", "column_aliases", "table_aliases"]
)
@pytest.mark.parametrize("policy", ["consistent", "upper", "lower"])
def test__cp02_dispatch__unquoted_identifiers_policy_parity(unquoted_policy, policy):
    """Every unquoted_identifiers_policy mode matches Python, incl. derived tables."""
    sql = (
        "WITH MyCte AS (SELECT 1 AS cte_col)\n"
        "SELECT UPPER_COL AS low_alias, PascalCol AS MixedAlias\n"
        "FROM (SELECT inner_col AS InnerAlias FROM MyCte AS InnerTbl) OuterTbl\n"
    )

    def run(use_rust_rules):
        res = _linter(
            policy, use_rust_rules, unquoted_identifiers_policy=unquoted_policy
        ).lint_string(sql, fix=True)
        return [v.to_dict() for v in res.get_violations()], res.fix_string()[0]

    assert run("True") == run("False")


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
@pytest.mark.parametrize(
    "policy", ["consistent", "upper", "lower", "capitalise", "pascal", "camel", "snake"]
)
def test__cp02_dispatch__violation_parity(policy):
    """Violations, descriptions included, match with use_rust_rules on vs off."""

    def violations(use_rust_rules):
        res = _linter(policy, use_rust_rules).lint_string(
            "SELECT MyCol, other_col FROM MyTable;"
        )
        return [v.to_dict() for v in res.get_violations()]

    assert violations("True") == violations("False")


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
def test__cp02_dispatch__ignore_words_parity():
    """ignore_words is honoured identically on the Rust path."""
    sql = "SELECT a, b, c FROM foo;"
    assert _fixed("upper", "True", sql, ignore_words="b,foo") == _fixed(
        "upper", "False", sql, ignore_words="b,foo"
    )


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
def test__cp02_dispatch__engages_rust_only_when_enabled():
    """The Rust detection is called when enabled, and not when disabled."""
    sql = "SELECT a, B FROM foo;"

    with mock.patch(
        "sqlfluffrs.cp02_violations", wraps=sqlfluffrs.cp02_violations
    ) as spy:
        _linter("consistent", "True").lint_string(sql, fix=True)
    assert spy.called, "expected the Rust detection to run when use_rust_rules=True"

    with mock.patch(
        "sqlfluffrs.cp02_violations", wraps=sqlfluffrs.cp02_violations
    ) as spy:
        _linter("consistent", "False").lint_string(sql, fix=True)
    assert not spy.called, "Rust detection must not run when use_rust_rules=False"


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
def test__cp02_dispatch__policy_none_short_circuits():
    """unquoted_identifiers_policy=none skips Rust FFI and returns no violations."""
    with mock.patch(
        "sqlfluffrs.cp02_violations", wraps=sqlfluffrs.cp02_violations
    ) as spy:
        res = _linter("upper", "True", unquoted_identifiers_policy="none").lint_string(
            "SELECT a, B FROM foo;", fix=True
        )
    assert not spy.called
    assert not res.get_violations()


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
def test__cp02_dispatch__regex_ignore_falls_back_to_python():
    """ignore_words_regex isn't implemented natively -> Python fallback, no call."""
    cfg = FluffConfig.from_string(
        "[sqlfluff]\ndialect=ansi\nrules=CP02\nuse_rust_parser=True\n"
        "use_rust_rules=True\n"
        "[sqlfluff:rules:capitalisation.identifiers]\n"
        "extended_capitalisation_policy=upper\nignore_words_regex=^x\n"
    )
    with mock.patch(
        "sqlfluffrs.cp02_violations", wraps=sqlfluffrs.cp02_violations
    ) as spy:
        Linter(config=cfg).lint_string("SELECT x_col, y_col FROM foo;", fix=True)
    assert not spy.called, "regex word-ignore should fall back to the Python rule"


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
def test__cp02_dispatch__not_hijacked_by_cp01_rust_path():
    """CP02's own _eval_rust must engage, not CP01's inherited one."""
    with (
        mock.patch(
            "sqlfluffrs.cp01_violations", wraps=sqlfluffrs.cp01_violations
        ) as cp01_spy,
        mock.patch(
            "sqlfluffrs.cp02_violations", wraps=sqlfluffrs.cp02_violations
        ) as cp02_spy,
    ):
        _linter("consistent", "True").lint_string("SELECT a, B FROM foo;", fix=True)
    assert cp02_spy.called
    assert not cp01_spy.called


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
@pytest.mark.parametrize(
    "sql,policy,ignore_templated",
    [
        ("SELECT a FROM {{ env_type }}_MY_DB.my_schema.my_table", "lower", True),
        ("SELECT a FROM {{ env_type }}_MY_DB.my_schema.my_table", "lower", False),
        ("SELECT my_col FROM {{ env_type }}_MY_DB", "consistent", True),
        ("SELECT a FROM {{ env_type }}_MyDb", "snake", True),
        ("SELECT a FROM {{ db_name }}", "lower", False),
    ],
)
def test__cp02_dispatch__templated_identifier_falls_back_at_parity(
    sql, policy, ignore_templated
):
    """Partly and fully templated identifiers maintain exact parity with Python."""

    def run(use_rust_rules):
        cfg = FluffConfig.from_string(
            "[sqlfluff]\ndialect=ansi\nrules=CP02\nuse_rust_parser=True\n"
            f"use_rust_rules={use_rust_rules}\n"
            f"ignore_templated_areas={ignore_templated}\n"
            "[sqlfluff:rules:capitalisation.identifiers]\n"
            f"extended_capitalisation_policy={policy}\n"
            "[sqlfluff:templater:jinja:context]\n"
            "env_type=DEV\n"
            "db_name=MY_DB\n"
        )
        res = Linter(config=cfg).lint_string(sql, fix=True)
        return [v.to_dict() for v in res.get_violations()], res.fix_string()[0]

    assert run("True") == run("False")


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
def test__cp02_dispatch__fully_templated_stays_in_rust_while_partly_falls_back():
    """Fully templated identifiers stay in Rust; partly templated ones fall back."""
    cfg = FluffConfig.from_string(
        "[sqlfluff]\ndialect=ansi\nrules=CP02\nuse_rust_parser=True\n"
        "use_rust_rules=True\n"
        "[sqlfluff:rules:capitalisation.identifiers]\n"
        "extended_capitalisation_policy=lower\n"
        "[sqlfluff:templater:jinja:context]\n"
        "env_type=DEV\n"
        "db_name=MY_DB\n"
    )
    from sqlfluff.rules.capitalisation.CP02 import Rule_CP02

    with mock.patch.object(
        Rule_CP02, "_eval", autospec=True, side_effect=Rule_CP02._eval
    ) as py_eval:
        res_full = Linter(config=cfg).lint_string(
            "SELECT MyCol FROM {{ db_name }};", fix=True
        )
    assert not py_eval.called, "fully templated identifier should not fall back"
    assert res_full.fix_string()[0] == "SELECT mycol FROM {{ db_name }};"

    with mock.patch.object(
        Rule_CP02, "_eval", autospec=True, side_effect=Rule_CP02._eval
    ) as py_eval:
        res_part = Linter(config=cfg).lint_string(
            "SELECT a FROM {{ env_type }}_MY_DB;", fix=True
        )
    assert py_eval.called, "partly templated identifier must fall back to Python"
    assert res_part.fix_string()[0] == "SELECT a FROM {{ env_type }}_my_db;"

    # Leading fully templated uppercase identifier must not pollute `consistent`,
    # and ignore_templated_areas=False still stays in Rust.
    cfg_consistent = FluffConfig.from_string(
        "[sqlfluff]\ndialect=ansi\nrules=CP02\nuse_rust_parser=True\n"
        "use_rust_rules=True\nignore_templated_areas=False\n"
        "[sqlfluff:rules:capitalisation.identifiers]\n"
        "extended_capitalisation_policy=consistent\n"
        "[sqlfluff:templater:jinja:context]\n"
        "db_name=MY_DB\n"
    )
    with mock.patch.object(
        Rule_CP02, "_eval", autospec=True, side_effect=Rule_CP02._eval
    ) as py_eval:
        res_cons = Linter(config=cfg_consistent).lint_string(
            "SELECT {{ db_name }}, my_col, UPPER_COL FROM t;", fix=True
        )
    assert not py_eval.called
    assert res_cons.fix_string()[0] == "SELECT {{ db_name }}, my_col, upper_col FROM t;"

    # Placeholder templater (fully templated :accountId) also stays in Rust.
    cfg_placeholder = FluffConfig.from_string(
        "[sqlfluff]\ndialect=ansi\ntemplater=placeholder\nrules=CP02\n"
        "use_rust_parser=True\nuse_rust_rules=True\n"
        "[sqlfluff:templater:placeholder]\nparam_style=colon\naccountId=MY_ID\n"
        "[sqlfluff:rules:capitalisation.identifiers]\n"
        "extended_capitalisation_policy=lower\n"
    )
    with mock.patch.object(
        Rule_CP02, "_eval", autospec=True, side_effect=Rule_CP02._eval
    ) as py_eval:
        res_ph = Linter(config=cfg_placeholder).lint_string(
            "SELECT MyCol FROM t WHERE x = :accountId;", fix=True
        )
    assert not py_eval.called
    assert res_ph.fix_string()[0] == "SELECT mycol FROM t WHERE x = :accountId;"


@pytest.mark.skipif(not _HAS_RUST_PARSER, reason="Rust parser not available")
@pytest.mark.parametrize(
    "dialect,sql,policy",
    [
        (
            "databricks",
            "SET spark.databricks.delta.properties.defaults.enableChangeDataFeed = true;\n",
            "lower",
        ),
        (
            "sparksql",
            "SHOW TBLPROPERTIES customer (created.BY.user)",
            "consistent",
        ),
        (
            "bigquery",
            "SELECT SAFE.myFunction(1) AS col1, OtherCol FROM MyTbl",
            "consistent",
        ),
    ],
)
def test__cp02_dispatch__dialect_specific_parity(dialect, sql, policy):
    """Dialect-specific rules (Databricks CDF, SparkSQL properties, BigQuery) match."""

    def run(use_rust_rules):
        res = _linter(policy, use_rust_rules, dialect=dialect).lint_string(
            sql, fix=True
        )
        return [v.to_dict() for v in res.get_violations()], res.fix_string()[0]

    assert run("True") == run("False")


@pytest.mark.parametrize("policy", ["consistent", "upper", "lower"])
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
                not _HAS_RUST_PARSER, reason="Rust parser not available"
            ),
        ),
    ],
)
def test__cp02_dispatch__clickhouse_identifiers_preserved(
    policy, use_rust_rules, use_rust_parser
):
    """Case-sensitive ClickHouse identifiers survive linting and repeated autofixes."""
    config = FluffConfig.from_string(
        "[sqlfluff]\ndialect=clickhouse\nrules=CP02\n"
        f"use_rust_parser={use_rust_parser}\nuse_rust_rules={use_rust_rules}\n"
        "[sqlfluff:rules:capitalisation.identifiers]\n"
        f"extended_capitalisation_policy={policy}\n"
    )
    linter = Linter(config=config)
    sql = (
        "SELECT accountContacts AS accountContacts, id\n"
        "FROM crm.activeCampaignContacts AS c;\n"
    )
    result = linter.lint_string(sql, fix=True)
    assert not result.violations
    fixed = result.fix_string()[0]
    assert fixed == sql
    relinted = linter.lint_string(fixed, fix=True)
    assert not relinted.violations
    assert relinted.fix_string()[0] == fixed
