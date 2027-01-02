"""Tests for templaters."""

import pytest

from sqlfluff.core import FluffConfig
from sqlfluff.core.templaters import PlaceholderTemplater


def test__templater_raw():
    """Test the templaters when nothing has to be replaced."""
    t = PlaceholderTemplater(override_context=dict(param_style="colon"))
    instr = "SELECT * FROM {{blah}} WHERE %(gnepr)s OR e~':'"
    outstr, _ = t.process(in_str=instr, fname="test")
    assert str(outstr) == instr


@pytest.mark.parametrize(
    "instr, param_style, expected_outstr, values",
    [
        (
            "SELECT * FROM f, o, o WHERE a < 10\n\n",
            "colon",
            "SELECT * FROM f, o, o WHERE a < 10\n\n",
            dict(
                unused=7777,
            ),
        ),
        (
            """
            SELECT user_mail, city_id
            FROM users_data
            WHERE userid = :user_id AND date > :start_date
            """,
            "colon",
            """
            SELECT user_mail, city_id
            FROM users_data
            WHERE userid = 42 AND date > '2021-10-01'
            """,
            dict(
                user_id="42",
                start_date="'2021-10-01'",
                city_ids="(1, 2, 3, 45)",
            ),
        ),
        (
            """
            SELECT user_mail, city_id
            FROM users_data
            WHERE userid = :user_id AND date > :start_date""",
            "colon",
            """
            SELECT user_mail, city_id
            FROM users_data
            WHERE userid = 42 AND date > '2021-10-01'""",
            dict(
                user_id="42",
                start_date="'2021-10-01'",
                city_ids="(1, 2, 3, 45)",
            ),
        ),
        (
            """
            SELECT user_mail, city_id
            FROM users_data
            WHERE (city_id) IN :city_ids
            AND date > '2020-10-01'
            """,
            "colon",
            """
            SELECT user_mail, city_id
            FROM users_data
            WHERE (city_id) IN (1, 2, 3, 45)
            AND date > '2020-10-01'
            """,
            dict(
                user_id="42",
                start_date="'2021-10-01'",
                city_ids="(1, 2, 3, 45)",
            ),
        ),
        (
            """
            SELECT user_mail, city_id, :"custom_column"
            FROM users_data
            WHERE userid = :user_id AND date > :'start_date'
            """,
            "colon_optional_quotes",
            """
            SELECT user_mail, city_id, "PascalCaseColumn"
            FROM users_data
            WHERE userid = 42 AND date > '2021-10-01'
            """,
            dict(
                user_id="42",
                custom_column="PascalCaseColumn",
                start_date="2021-10-01",
            ),
        ),
        (
            # A colon inside a word, a time literal or an array slice is not
            # a parameter. Only the standalone :user_id is replaced.
            """
            SELECT '2021-10-01 12:30:00'::timestamp, tags[1:3]
            FROM users_data
            WHERE userid = :user_id AND note = 'a\\:b'
            """,
            "colon_optional_quotes",
            """
            SELECT '2021-10-01 12:30:00'::timestamp, tags[1:3]
            FROM users_data
            WHERE userid = 42 AND note = 'a\\:b'
            """,
            dict(
                user_id="42",
            ),
        ),
        (
            """
            SELECT user_mail, city_id
            FROM users_data:table_suffix
            """,
            "colon_nospaces",
            """
            SELECT user_mail, city_id
            FROM users_data42
            """,
            dict(
                table_suffix="42",
            ),
        ),
        (
            # Postgres uses double-colons for type casts , see
            # https://www.postgresql.org/docs/current/sql-expressions.html#SQL-SYNTAX-TYPE-CASTS
            # This test ensures we don't confuse them with colon placeholders.
            """
            SELECT user_mail, city_id, joined::date
            FROM users_data:table_suffix
            """,
            "colon_nospaces",
            """
            SELECT user_mail, city_id, joined::date
            FROM users_data42
            """,
            dict(
                table_suffix="42",
            ),
        ),
        (
            # Test that colon params before PostgreSQL :: cast operator are
            # correctly recognized. The :colname in :colname::text should match
            # the full parameter name 'colname', not a truncated version.
            # See: https://github.com/sqlfluff/sqlfluff/issues/7570
            """
            SELECT user_mail, city_id
            FROM users_data
            WHERE userid = :user_id AND city = :city_name::text
            """,
            "colon",
            """
            SELECT user_mail, city_id
            FROM users_data
            WHERE userid = 42 AND city = 'London'::text
            """,
            dict(
                user_id="42",
                city_name="'London'",
            ),
        ),
        (
            """
            SELECT user_mail, city_id
            FROM users_data
            WHERE (city_id) IN ?
            AND date > ?
            """,
            "question_mark",
            """
            SELECT user_mail, city_id
            FROM users_data
            WHERE (city_id) IN (1, 2, 3, 45)
            AND date > '2020-10-01'
            """,
            {
                "1": "(1, 2, 3, 45)",
                "2": "'2020-10-01'",
            },
        ),
        (
            """
            SELECT user_mail, city_id
            FROM users_data
            WHERE (city_id) IN :1
            AND date > :45
            """,
            "numeric_colon",
            """
            SELECT user_mail, city_id
            FROM users_data
            WHERE (city_id) IN (1, 2, 3, 45)
            AND date > '2020-10-01'
            """,
            {
                "1": "(1, 2, 3, 45)",
                "45": "'2020-10-01'",
            },
        ),
        (
            """
            SELECT user_mail, city_id
            FROM users_data
            WHERE (city_id) IN %(city_id)s
            AND date > %(date)s
            AND someflag = %(someflag)s
            LIMIT %(limit)s
            """,
            "pyformat",
            """
            SELECT user_mail, city_id
            FROM users_data
            WHERE (city_id) IN (1, 2, 3, 45)
            AND date > '2020-10-01'
            AND someflag = False
            LIMIT 15
            """,
            dict(
                city_id="(1, 2, 3, 45)", date="'2020-10-01'", limit=15, someflag=False
            ),
        ),
        (
            """
            SELECT user_mail, city_id
            FROM users_data
            WHERE (city_id) IN $city_id
            AND date > $date
            OR date = ${date}
            """,
            "dollar",
            """
            SELECT user_mail, city_id
            FROM users_data
            WHERE (city_id) IN (1, 2, 3, 45)
            AND date > '2020-10-01'
            OR date = '2020-10-01'
            """,
            dict(
                city_id="(1, 2, 3, 45)",
                date="'2020-10-01'",
            ),
        ),
        (
            """
            SELECT user_mail, city_id
            FROM users_data
            WHERE userid = ${user_id} AND city = {{ city }}
            """,
            "databricks",
            """
            SELECT user_mail, city_id
            FROM users_data
            WHERE userid = 42 AND city = 'London'
            """,
            dict(
                user_id="42",
                city="'London'",
            ),
        ),
        (
            # Databricks widget names may be dotted and the braced form may
            # be empty. Unset parameters keep their name.
            "SELECT ${test.nrows}, $npartitions, ${} FROM t;",
            "databricks",
            "SELECT 100, npartitions, 1 FROM t;",
            {"test.nrows": "100"},
        ),
        (
            "SELECT * FROM sales.orders${suffix};",
            "databricks",
            "SELECT * FROM sales.orders_2026;",
            {"suffix": "_2026"},
        ),
        (
            "SELECT * FROM orders_${year}, orders${env.name};",
            "databricks",
            "SELECT * FROM orders_2026, orders_prod;",
            {"year": "2026", "env.name": "_prod"},
        ),
        (
            "SELECT orders$year, orders{{ year }}, $year, {{ year }};",
            "databricks",
            "SELECT orders$year, orders{{ year }}, 2026, 2026;",
            {"year": "2026"},
        ),
        (
            # Unset braced widget after a word character falls back to its name.
            "CREATE OR REFRESH MATERIALIZED VIEW orders${suffix} AS SELECT 1;",
            "databricks",
            "CREATE OR REFRESH MATERIALIZED VIEW orderssuffix AS SELECT 1;",
            {},
        ),
        (
            # Backslash-escaped Databricks placeholders remain literal,
            # including after word characters.
            r"SELECT \${a}, \{{ b }}, \$c FROM sales.orders\${suffix};",
            "databricks",
            r"SELECT \${a}, \{{ b }}, \$c FROM sales.orders\${suffix};",
            {"a": "1", "b": "2", "c": "3", "suffix": "_2026"},
        ),
        (
            """
            SELECT user_mail, city_id
            FROM users_data
            WHERE (city_id) IN $12
            AND date > $90
            """,
            "numeric_dollar",
            """
            SELECT user_mail, city_id
            FROM users_data
            WHERE (city_id) IN (1, 2, 3, 45)
            AND date > '2020-10-01'
            """,
            {
                "12": "(1, 2, 3, 45)",
                "90": "'2020-10-01'",
            },
        ),
        (
            """
            SELECT user_mail, city_id
            FROM users_data
            WHERE (city_id) IN ${12}
            AND date > ${90}
            """,
            "numeric_dollar",
            """
            SELECT user_mail, city_id
            FROM users_data
            WHERE (city_id) IN (1, 2, 3, 45)
            AND date > '2020-10-01'
            """,
            {
                "12": "(1, 2, 3, 45)",
                "90": "'2020-10-01'",
            },
        ),
        (
            """
            SELECT user_mail, city_id
            FROM users_data
            WHERE user_mail = '${12}'
            AND date > ${90}
            """,
            "numeric_dollar",
            """
            SELECT user_mail, city_id
            FROM users_data
            WHERE user_mail = 'test@example.com'
            AND date > '2020-10-01'
            """,
            {
                "12": "test@example.com",
                "90": "'2020-10-01'",
            },
        ),
        (
            """
            SELECT user_mail, city_id
            FROM users_data
            WHERE user_mail = '$12$'
            AND date > $90$
            """,
            "dollar_surround",
            """
            SELECT user_mail, city_id
            FROM users_data
            WHERE user_mail = 'test@example.com'
            AND date > '2020-10-01'
            """,
            {
                "12": "test@example.com",
                "90": "'2020-10-01'",
            },
        ),
        (
            """
            SELECT user_mail, city_id
            FROM users_data
            WHERE (city_id) IN %s
            AND date > %s
            """,
            "percent",
            """
            SELECT user_mail, city_id
            FROM users_data
            WHERE (city_id) IN (1, 2, 3, 45)
            AND date > '2020-10-01'
            """,
            {
                "1": "(1, 2, 3, 45)",
                "2": "'2020-10-01'",
            },
        ),
        (
            """
            USE DATABASE &{env}_MARKETING;
            USE SCHEMA &&EMEA;
            SELECT user_mail, city_id
            FROM users_data
            WHERE userid = &user_id AND date > &{start_date}
            """,
            "ampersand",
            """
            USE DATABASE PRD_MARKETING;
            USE SCHEMA &&EMEA;
            SELECT user_mail, city_id
            FROM users_data
            WHERE userid = 42 AND date > '2021-10-01'
            """,
            dict(
                env="PRD",
                user_id="42",
                start_date="'2021-10-01'",
            ),
        ),
        (
            "USE ${flyway:database}.test_schema;",
            "flyway_var",
            "USE test_db.test_schema;",
            {
                "flyway:database": "test_db",
            },
        ),
        (
            "SELECT metadata$filename, $1 FROM @stg_data_export_${env_name};",
            "flyway_var",
            "SELECT metadata$filename, $1 FROM @stg_data_export_staging;",
            {
                "env_name": "staging",
            },
        ),
        (
            "SELECT metadata$filename, $1 FROM @stg_data_export_${env_name};",
            "flyway_var",
            "SELECT metadata$filename, $1 FROM @stg_data_export_env_name;",
            {},
        ),
        (
            """
            SELECT ${col}, '${some-label}' AS label, $1, a:b
            FROM ${env:SCHEMA}.events_${hiveconf:suffix} ${where_clause}
            LIMIT ${system:row.limit}
            """,
            "spark",
            """
            SELECT user_id, 'daily' AS label, $1, a:b
            FROM prod.events_2026 WHERE city_id IN (1, 2)
            LIMIT 10
            """,
            {
                "col": "user_id",
                "some-label": "daily",
                "env:SCHEMA": "prod",
                "suffix": "2026",
                "where_clause": "WHERE city_id IN (1, 2)",
                "system:row.limit": "10",
            },
        ),
        (
            "SELECT ${x}, ${spark:x}, ${sparkconf:x}, ${hivevar:x}, ${hiveconf:x}, "
            "${env:x}, ${system:x}",
            "spark",
            "SELECT 1, 1, 1, 1, 1, 2, 3",
            {"x": "1", "env:x": "2", "system:x": "3"},
        ),
        (
            "SELECT ${spark.sql.shuffle.partitions}, ${hivevar:col}, ${}, ${a b} "
            "FROM tbl",
            "spark",
            "SELECT spark.sql.shuffle.partitions, col, ${}, ${a b} FROM tbl",
            {},
        ),
    ],
    ids=[
        "no_changes",
        "colon_simple_substitution",
        "colon_accept_block_at_end",
        "colon_tuple_substitution",
        "colon_quoted",
        "colon_quoted_embedded_colons_ignored",
        "colon_nospaces",
        "colon_nospaces_double_colon_ignored",
        "colon_double_colon_cast",
        "question_mark",
        "numeric_colon",
        "pyformat",
        "dollar",
        "databricks_widgets_and_dashboard",
        "databricks_unset_and_empty",
        "databricks_identifier_suffix",
        "databricks_adjacent_dotted_widget",
        "databricks_preserve_unbraced_boundaries",
        "databricks_unset_braced_after_word_char",
        "databricks_escaped_placeholders",
        "numeric_dollar",
        "numeric_dollar_with_braces",
        "numeric_dollar_with_braces_and_string",
        "dollar_surround",
        "percent",
        "ampersand",
        "flyway_var",
        "flyway_var",
        "params_not_specified",
        "spark",
        "spark_prefixes",
        "spark_unset_and_invalid",
    ],
)
def test__templater_param_style(instr, expected_outstr, param_style, values):
    """Test different param_style templating."""
    t = PlaceholderTemplater(override_context={**values, "param_style": param_style})
    outstr, _ = t.process(
        in_str=instr, fname="test", config=FluffConfig(overrides={"dialect": "ansi"})
    )
    assert str(outstr) == expected_outstr


def test__templater_flyway_single_character_names():
    """Flyway placeholders need only one word character before the closing brace."""
    t = PlaceholderTemplater(
        override_context={"param_style": "flyway_var", "x": 42, "flyway:user": "alice"}
    )
    outstr, _ = t.process(
        in_str="SELECT ${x}, ${y}, '${flyway:user}', '${}', '${:x}'",
        fname="test",
        config=FluffConfig(overrides={"dialect": "ansi"}),
    )
    assert str(outstr) == "SELECT 42, y, 'alice', '${}', '${:x}'"


@pytest.mark.parametrize(
    "param_style,instr,expected_outstr",
    [
        (
            "spark",
            "SELECT ${spark.app.id}, ${hiveconf:spark.app.id}, ${system:user.name}",
            "SELECT 42, 42, 'alice'",
        ),
        ("databricks", "SELECT ${spark.app.id}", "SELECT 42"),
        # Names which are only part of a dotted name, or go past one, are not set.
        (
            "spark",
            "SELECT ${spark.app}, ${spark.app.id.x}, ${spark.other}",
            "SELECT spark.app, spark.app.id.x, spark.other",
        ),
    ],
)
def test__templater_dotted_names_from_config(param_style, instr, expected_outstr):
    """Sample values for dotted names can be set in a config file."""
    config = FluffConfig.from_string(
        "[sqlfluff]\ndialect = sparksql\ntemplater = placeholder\n"
        "[sqlfluff:templater:placeholder]\n"
        f"param_style = {param_style}\n"
        "spark.app.id = 42\n"
        "system:user.name = 'alice'\n"
    )
    outstr, _ = PlaceholderTemplater().process(
        in_str=instr, fname="test", config=config
    )
    assert str(outstr) == expected_outstr


def test__templater_custom_regex():
    """Test custom regex templating."""
    t = PlaceholderTemplater(
        override_context=dict(param_regex="__(?P<param_name>[\\w_]+)__", my_name="john")
    )
    outstr, _ = t.process(
        in_str="SELECT bla FROM blob WHERE id = __my_name__",
        fname="test",
        config=FluffConfig(overrides={"dialect": "ansi"}),
    )
    assert str(outstr) == "SELECT bla FROM blob WHERE id = john"


@pytest.mark.parametrize(
    "context",
    [
        {},
        {"param_style": None},
        {"param_regex": None},
        {"param_style": None, "param_regex": None},
    ],
)
def test__templater_setup(context):
    """Test the exception raised when config is incomplete or ambiguous."""
    t = PlaceholderTemplater(override_context={"name": "'john'", **context})
    with pytest.raises(
        ValueError,
        match=(
            "No param_regex nor param_style was provided to the placeholder templater"
        ),
    ):
        t.process(in_str="SELECT 2+2", fname="test")

    t = PlaceholderTemplater(
        override_context=dict(param_style="bla", param_regex="bli")
    )
    with pytest.raises(
        ValueError,
        match=r"Either param_style or param_regex must be provided, not both",
    ):
        t.process(in_str="SELECT 2+2", fname="test")


@pytest.mark.parametrize("param_style", ["pperccent", ""])
def test__templater_styles(param_style):
    """Test the exception raised when parameter style is unknown."""
    t = PlaceholderTemplater(override_context=dict(param_style=param_style))
    with pytest.raises(ValueError, match=r"Unknown param_style"):
        t.process(in_str="SELECT 2+2", fname="test")


@pytest.mark.parametrize(
    "parent_settings,child_settings,sql",
    [
        (
            "param_style = colon_optional_quotes",
            "param_style = None\nparam_regex = __(?P<param_name>[\\w_]+)__",
            "SELECT __my_name__",
        ),
        (
            "param_regex = __(?P<param_name>[\\w_]+)__",
            "param_regex = None\nparam_style = colon_optional_quotes",
            "SELECT :my_name",
        ),
    ],
)
def test__templater_clear_inherited_style(
    tmp_path, monkeypatch, parent_settings, child_settings, sql
):
    """A nested config can clear a placeholder style or regex with None (#6691)."""
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".sqlfluff").write_text(
        "[sqlfluff]\ndialect = ansi\ntemplater = placeholder\n"
        "[sqlfluff:templater:placeholder]\nmy_name = 'john'\n"
        f"{parent_settings}\n",
        encoding="utf-8",
    )
    nested_path = tmp_path / "nested"
    nested_path.mkdir()
    (nested_path / ".sqlfluff").write_text(
        f"[sqlfluff:templater:placeholder]\n{child_settings}\n",
        encoding="utf-8",
    )
    config = FluffConfig.from_path(str(nested_path))
    outstr, violations = PlaceholderTemplater().process(
        in_str=sql, fname=str(nested_path / "query.sql"), config=config
    )
    assert str(outstr) == "SELECT 'john'"
    assert not violations


@pytest.mark.parametrize(
    "instr,param_style,expected_outstr,values",
    [
        (
            "SELECT * FROM tbl WHERE a = %(a)s AND b = %s AND c = :c;",
            "pyformat, percent, colon",
            "SELECT * FROM tbl WHERE a = 1 AND b = 2 AND c = 3;",
            {"a": 1, "1": 2, "c": 3},
        ),
        (
            "SELECT * FROM tbl WHERE a = %(a)s AND b = :b;",
            ["pyformat", "colon"],
            "SELECT * FROM tbl WHERE a = 1 AND b = 2;",
            {"a": 1, "b": 2},
        ),
        (
            # Leading/trailing whitespace and duplicate styles are handled cleanly.
            "SELECT * FROM tbl WHERE a = :a AND b = :b;",
            " colon , colon ",
            "SELECT * FROM tbl WHERE a = 1 AND b = 2;",
            {"a": 1, "b": 2},
        ),
        (
            # Named and positional styles share the 1-based positional counter
            # only for unnamed placeholders.
            "SELECT * FROM tbl WHERE a = :a AND b = ? AND c = %s;",
            "colon, question_mark, percent",
            "SELECT * FROM tbl WHERE a = 'x' AND b = 10 AND c = 20;",
            {"a": "'x'", "1": 10, "2": 20},
        ),
        (
            # Combining another style before colon_optional_quotes exercises
            # both the named backreference (?P=quotation) and quotation=None.
            """SELECT :"col" FROM :tbl WHERE a = %(a)s AND b = :'b';""",
            "pyformat, colon_optional_quotes",
            """SELECT "id" FROM users WHERE a = 1 AND b = 'val';""",
            {"col": "id", "tbl": "users", "a": 1, "b": "val"},
        ),
        (
            'SELECT :"col" FROM :tbl WHERE a = %(a)s;',
            "colon_optional_quotes, pyformat",
            'SELECT "id" FROM users WHERE a = 1;',
            {"col": "id", "tbl": "users", "a": 1},
        ),
        (
            # Styles are matched in the order listed (more specific first).
            "USE ${flyway:database}.$schema_name;",
            "flyway_var, dollar",
            "USE prod.public;",
            {"flyway:database": "prod", "schema_name": "public"},
        ),
    ],
)
def test__templater_multiple_param_styles(instr, param_style, expected_outstr, values):
    """Test specifying multiple param_style values."""
    t = PlaceholderTemplater(override_context={**values, "param_style": param_style})
    outstr, violations = t.process(
        in_str=instr, fname="test", config=FluffConfig(overrides={"dialect": "ansi"})
    )
    assert str(outstr) == expected_outstr
    assert not violations


@pytest.mark.parametrize(
    "param_style",
    [
        "colon, unknown_style",
        " , ",
        [],
        ["colon", "unknown_style"],
        ["colon", 123],
        123,
    ],
)
def test__templater_multiple_param_styles_invalid(param_style):
    """Invalid entries or empty lists in param_style raise ValueError."""
    t = PlaceholderTemplater(override_context={"param_style": param_style})
    with pytest.raises(ValueError, match=r"Unknown param_style"):
        t.process(in_str="SELECT 2+2", fname="test")


def test__templater_multiple_param_styles_from_ini_config():
    """Multiple comma-separated param_style values work from INI config."""
    config = FluffConfig.from_string(
        "[sqlfluff]\n"
        "dialect = ansi\n"
        "templater = placeholder\n"
        "[sqlfluff:templater:placeholder]\n"
        "param_style = pyformat, colon, question_mark\n"
        "a = 1\n"
        "b = 'two'\n"
        "1 = 3\n"
    )
    outstr, violations = PlaceholderTemplater().process(
        in_str="SELECT %(a)s, :b, ?;", fname="test.sql", config=config
    )
    assert str(outstr) == "SELECT 1, 'two', 3;"
    assert not violations


def test__templater_multiple_param_styles_from_pyproject_toml(tmp_path):
    """Multiple param_style values work as a TOML list in pyproject.toml."""
    (tmp_path / "pyproject.toml").write_text(
        "[tool.sqlfluff.core]\n"
        'dialect = "ansi"\n'
        'templater = "placeholder"\n'
        "[tool.sqlfluff.templater.placeholder]\n"
        'param_style = ["pyformat", "colon"]\n'
        "a = 1\n"
        "b = 2\n",
        encoding="utf-8",
    )
    config = FluffConfig.from_path(str(tmp_path))
    outstr, violations = PlaceholderTemplater().process(
        in_str="SELECT %(a)s, :b;", fname=str(tmp_path / "test.sql"), config=config
    )
    assert str(outstr) == "SELECT 1, 2;"
    assert not violations
