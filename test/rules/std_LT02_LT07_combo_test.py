"""Test that LT07 controls CTE closing bracket line breaks independently of LT02."""

import pytest

from sqlfluff.core import FluffConfig, Linter


@pytest.mark.parametrize("rules", ["LT02", "LT07", "LT02,LT07"])
@pytest.mark.parametrize(
    "body,closer",
    [
        ('    SELECT 1\n    {{ "" }}', ")"),
        ('    SELECT {{ "1" }}', '{{ ")" }}'),
        ("    SELECT 1", "{{ '),' }}\nd AS (SELECT 2)"),
    ],
)
def test_cte_template_closing_bracket(rules, body, closer):
    """LT07 separates a source tag and the following literal or templated closer."""
    sql = f"WITH c AS (\n{body}{closer}\n\nSELECT * FROM c;\n"
    linter = Linter(
        config=FluffConfig(
            overrides={"dialect": "ansi", "templater": "jinja", "rules": rules}
        )
    )
    assert [v.rule_code() for v in linter.lint_string(sql).get_violations()] == (
        ["LT07"] if "LT07" in rules else []
    )
    expected = f"WITH c AS (\n{body}\n{closer}\n\nSELECT * FROM c;\n"
    fixed, _ = linter.lint_string(sql, fix=True).fix_string()
    assert fixed == (expected if "LT07" in rules else sql)
    assert not linter.parse_string(fixed).violations
    assert not linter.lint_string(fixed).get_violations()
    assert linter.lint_string(fixed, fix=True).fix_string() == (fixed, False)


@pytest.mark.parametrize("closer", [")", "{{ ')' }}"])
def test_cte_repeated_closer(closer):
    """Keep ordinary fixes when each iteration renders a CTE closing bracket."""
    sql = (
        "WITH {% for name in ['a', 'b'] %}{{ name }} AS (\n"
        "    SELECT 1" + closer + "{% if not loop.last %},\n"
        "{% endif %}{% endfor %}\n\nSELECT * FROM b;\n"
    )
    linter = Linter(dialect="ansi", rules=["LT02", "LT07"])
    fixed, _ = linter.lint_string(sql, fix=True).fix_string()
    assert fixed == sql.replace("1" + closer, "1\n" + closer)
    assert not linter.lint_string(fixed).get_violations()
    assert linter.lint_string(fixed, fix=True).fix_string() == (fixed, False)


@pytest.mark.parametrize("closer", [")", "{{ ')' }}"])
@pytest.mark.parametrize(
    "gap",
    ["{% if loop.first %}\n    {% endif %}", "{% if loop.last %}\n    {% endif %}", ""],
    ids=["multiline-first", "multiline-last", "both-single-line"],
)
def test_cte_repeated_closer_with_single_line_cte(gap, closer):
    """A newline before a shared query closer is safe in either CTE."""
    sql = (
        "WITH {% for name in ['a', 'b'] %}{{ name }} AS ("
        + gap
        + "SELECT {{ loop.index }} AS v"
        + closer
        + "{% if not loop.last %},\n{% endif %}{% endfor %}\n\n"
        "SELECT a.v, b.v FROM a CROSS JOIN b;\n"
    )
    linter = Linter(dialect="ansi", rules=["LT07"])
    assert [v.rule_code() for v in linter.lint_string(sql).get_violations()] == (
        ["LT07"] if gap else []
    )
    fixed, changed = linter.lint_string(sql, fix=True).fix_string()
    assert changed == bool(gap)
    assert fixed == (sql.replace("AS v" + closer, "AS v\n" + closer) if gap else sql)
    assert not linter.lint_string(fixed).get_violations()
    assert linter.lint_string(fixed, fix=True).fix_string() == (fixed, False)


@pytest.mark.parametrize("names", ["['a', 'b']", "['b', 'a']"])
@pytest.mark.parametrize("gap", ["", "\n{#- trim #}"])
def test_cte_repeated_literal_after_sql_text(gap, names):
    """Keep a shared source bracket when another iteration renders string data."""
    sql = (
        "WITH {% for name in " + names + " %}{{ name }} AS (\n"
        "    SELECT {% if name == 'a' %}1 + {% else %}'{% endif %}42"
        + gap
        + "){% if name == 'b' %}'\n    ){% endif %}{% if not loop.last %},\n"
        "{% endif %}{% endfor %}\n\nSELECT * FROM b;\n"
    )
    linter = Linter(dialect="ansi", rules=["LT07"])
    assert not linter.parse_string(sql).violations
    assert not linter.lint_string(sql).get_violations()
    assert linter.lint_string(sql, fix=True).fix_string() == (sql, False)


def test_cte_closer_reused_as_quoted_value():
    """A bracket shared by two CTEs can be quoted string data in the second."""
    sql = (
        "WITH {% for name in ['a','b'] %}{{ name }} AS (\n"
        "    SELECT {% if loop.first %}1{% else %}'{% endif %}{{ ')' }}"
        "{% if not loop.first %}'\n    ){% endif %}{% if not loop.last %},\n"
        "{% endif %}{% endfor %}\n\nSELECT * FROM b;\n"
    )
    linter = Linter(dialect="ansi", rules=["LT02", "LT07"])
    assert not linter.parse_string(sql).violations
    assert not linter.lint_string(sql).get_violations()
    assert linter.lint_string(sql, fix=True).fix_string() == (sql, False)


def test_cte_closer_repeated_across_statements():
    """A single source edit can safely move both statements' closing brackets."""
    sql = (
        "{% for name in ['a', 'b'] %}WITH {{ name }} AS (\n"
        "    SELECT 1{{ ')' }}\nSELECT * FROM {{ name }};\n{% endfor %}"
    )
    linter = Linter(dialect="ansi", rules=["LT07"])
    fixed, _ = linter.lint_string(sql, fix=True).fix_string()
    assert fixed == sql.replace("1{{", "1\n{{")
    assert not linter.lint_string(fixed).get_violations()
    assert linter.lint_string(fixed, fix=True).fix_string() == (fixed, False)


def test_cte_literal_closer_reused_inside_string():
    """A loop can render the same literal as a CTE bracket and as SQL string data."""
    sql = (
        "WITH c AS (\n"
        """    SELECT {% for p in ["1", " SELECT 'begin"] %}{{ p }}"""
        "\n    {{ '' }}){% endfor %}';\n"
    )
    linter = Linter(dialect="ansi", rules=["LT07"])
    assert not linter.parse_string(sql).violations
    assert not linter.lint_string(sql).get_violations()
    assert linter.lint_string(sql, fix=True).fix_string() == (sql, False)


@pytest.mark.parametrize("ignore_templated_areas", [True, False])
@pytest.mark.parametrize(
    "body",
    [
        'SELECT {{ "1)" }}\n\nSELECT * FROM c;',
        (
            """SELECT {% for p in [")", "end'"] %}"""
            """{{ "'x'" if loop.first else " SELECT 'begin" }}{{ p }}{% endfor %};"""
        ),
    ],
    ids=["bracket-inside-expression", "expression-reused-inside-string"],
)
def test_cte_bracket_without_unique_source_boundary(body, ignore_templated_areas):
    """Moving the tag would change generated SQL beyond the closing bracket."""
    sql = f"WITH c AS (\n    {body}\n"
    linter = Linter(
        config=FluffConfig(
            overrides={
                "dialect": "ansi",
                "rules": "LT07",
                "ignore_templated_areas": ignore_templated_areas,
            }
        )
    )
    assert not linter.parse_string(sql).violations
    violations = linter.lint_string(sql).get_violations()
    assert [v.rule_code() for v in violations] == (
        [] if ignore_templated_areas else ["LT07"]
    )
    assert all(not v.fixes for v in violations)
    assert linter.lint_string(sql, fix=True).fix_string() == (sql, False)


@pytest.mark.parametrize("rules", ["LT07", "LT02,LT07"])
@pytest.mark.parametrize("whitespace", ["\n", "\n    "])
@pytest.mark.parametrize(
    "tag",
    [
        "{#- note #}",
        "{{- '' }}",
        "{%- if true %}{% endif %}",
        "{#- note #}{{ '' }}",
        "{#- note -#}",
    ],
)
def test_cte_template_after_consumed_newline(rules, whitespace, tag):
    """A consumed newline before a tag does not separate its closing bracket."""
    sql = f"WITH c AS (\n    SELECT 1{whitespace}{tag})\n\nSELECT * FROM c"
    expected_whitespace = "\n    " if "LT02" in rules else whitespace
    expected_sql = (
        f"WITH c AS (\n    SELECT 1{expected_whitespace}{tag}\n)\n\nSELECT * FROM c"
    )
    linter = Linter(
        config=FluffConfig(
            overrides={"dialect": "ansi", "templater": "jinja", "rules": rules}
        )
    )
    assert linter.lint_string(sql).get_violations(rules="LT07")
    fixed_sql, _ = linter.lint_string(sql, fix=True).fix_string()
    assert fixed_sql == expected_sql
    assert not linter.parse_string(fixed_sql).violations
    assert not linter.lint_string(fixed_sql).get_violations()
    second_sql, changed_again = linter.lint_string(fixed_sql, fix=True).fix_string()
    assert second_sql == fixed_sql
    assert not changed_again


@pytest.mark.parametrize("rules", ["LT07", "LT02,LT07"])
@pytest.mark.parametrize(
    "whitespace,aligned_whitespace",
    [("\n", "\n"), ("\n    ", "\n"), ("\n\n    ", "\n\n")],
)
@pytest.mark.parametrize(
    "tag", ["{# note -#}", "{% if true %}{% endif -%}", "{{ '' -}}"]
)
def test_cte_consumed_closing_newline_is_not_duplicated(
    rules, whitespace, aligned_whitespace, tag
):
    """Preserve closing source newlines consumed after a Jinja tag."""
    sql = f"WITH c AS (\n    SELECT 1{tag}{whitespace})\n\nSELECT * FROM c"
    expected_whitespace = aligned_whitespace if "LT02" in rules else whitespace
    expected_sql = (
        f"WITH c AS (\n    SELECT 1{tag}{expected_whitespace})\n\nSELECT * FROM c"
    )
    linter = Linter(
        config=FluffConfig(
            overrides={"dialect": "ansi", "templater": "jinja", "rules": rules}
        )
    )
    linted = linter.lint_string(sql, fix=True)
    assert not linted.get_violations(rules="LT07")
    fixed_sql, _ = linted.fix_string()
    assert fixed_sql == expected_sql
    assert not linter.lint_string(fixed_sql).get_violations()
    second_sql, changed_again = linter.lint_string(fixed_sql, fix=True).fix_string()
    assert second_sql == fixed_sql
    assert not changed_again


@pytest.mark.parametrize("rules", ["LT02", "LT07", "LT02,LT07"])
def test_cte_consumed_newline_rule_ownership(rules):
    """LT07 handles source newlines consumed by Jinja whitespace control."""
    sql = "WITH c AS (\n    {#- note #}SELECT 1)\n\nSELECT * FROM c"
    linter = Linter(
        config=FluffConfig(
            overrides={"dialect": "ansi", "templater": "jinja", "rules": rules}
        )
    )
    linted = linter.lint_string(sql, fix=True)
    assert [violation.rule_code() for violation in linted.get_violations()] == (
        ["LT07"] if "LT07" in rules else []
    )
    expected_sql = sql.replace("SELECT 1)", "SELECT 1\n)") if "LT07" in rules else sql
    fixed_sql, _ = linted.fix_string()
    assert fixed_sql == expected_sql
    assert not linter.lint_string(fixed_sql).get_violations()
    assert linter.lint_string(fixed_sql, fix=True).fix_string()[0] == fixed_sql


@pytest.mark.parametrize("dialect", ["ansi", "bigquery", "postgres", "duckdb"])
@pytest.mark.parametrize("exclude_lt07", [True, False])
@pytest.mark.parametrize("indent", [2, 4])
def test_cte_closing_bracket_rule_ownership(dialect, exclude_lt07, indent):
    """Excluding LT07 preserves inline brackets; enabling it fixes them once."""
    sql = f"WITH zoo AS (\n{' ' * indent}SELECT a FROM foo)\n\nSELECT * FROM zoo\n"
    config = FluffConfig(
        overrides={
            "dialect": dialect,
            "exclude_rules": "layout.cte_bracket" if exclude_lt07 else "",
        }
    )
    linter = Linter(config=config)
    linted = linter.lint_string(sql, fix=True)
    expected_codes = [] if indent == 4 else ["LT02"]
    if not exclude_lt07:
        expected_codes.append("LT07")
    assert sorted(violation.rule_code() for violation in linted.get_violations()) == (
        expected_codes
    )
    fixed_sql, _ = linted.fix_string()
    expected_sql = "WITH zoo AS (\n    SELECT a FROM foo)\n\nSELECT * FROM zoo\n"
    if not exclude_lt07:
        expected_sql = expected_sql.replace("foo)", "foo\n)")
    assert fixed_sql == expected_sql
    assert not linter.lint_string(fixed_sql).get_violations()
    assert linter.lint_string(fixed_sql, fix=True).fix_string()[0] == fixed_sql


@pytest.mark.parametrize("dialect", ["ansi", "bigquery", "postgres", "duckdb"])
@pytest.mark.parametrize("rules", ["LT07", "LT02,LT07", "all"])
@pytest.mark.parametrize("indent", [2, 4])
def test_many_cte_closing_brackets_fixed(dialect, rules, indent):
    """Fix all CTE brackets without exhausting the default fix-loop limit."""
    queries = ["SELECT a FROM foo"] + [f"SELECT a FROM cte_{idx}" for idx in range(11)]
    ctes = ",\n".join(
        f"cte_{idx} AS (\n{' ' * indent}{query})" for idx, query in enumerate(queries)
    )
    sql = f"WITH {ctes}\n\nSELECT * FROM cte_11\n"
    linter = Linter(config=FluffConfig(overrides={"dialect": dialect, "rules": rules}))
    linted = linter.lint_string(sql, fix=True)
    expected_indent = indent if rules == "LT07" else 4
    expected_ctes = (",\n\n" if rules == "all" else ",\n").join(
        f"cte_{idx} AS (\n{' ' * expected_indent}{query}\n)"
        for idx, query in enumerate(queries)
    )
    expected_sql = f"WITH {expected_ctes}\n\nSELECT * FROM cte_11\n"
    fixed_sql, _ = linted.fix_string()
    assert fixed_sql == expected_sql
    assert len(linted.get_violations(rules="LT07")) == 12
    assert not linter.lint_string(fixed_sql).get_violations()
    assert linter.lint_string(fixed_sql, fix=True).fix_string()[0] == fixed_sql


@pytest.mark.parametrize("exclude_lt07", [True, False])
@pytest.mark.parametrize("nested_cte", [True, False])
@pytest.mark.parametrize("indent", [6, 8])
def test_pipe_cte_closing_bracket_rule_ownership(exclude_lt07, nested_cte, indent):
    """LT02 retains pipe CTE brackets, including around an ordinary nested CTE."""
    body = "WITH u AS (\n            SELECT 2)\n\n" if nested_cte else ""
    query = "SELECT * FROM u" if nested_cte else "SELECT 2"
    sql = (
        "SELECT 1\n|> WITH\n    t AS (\n"
        + ("        " + body if body else "")
        + " " * indent
        + query
        + ")\n|> SELECT * FROM t\n"
    )
    linter = Linter(
        config=FluffConfig(
            overrides={
                "dialect": "bigquery",
                "rules": "LT02,LT07",
                "exclude_rules": "LT07" if exclude_lt07 else "",
            }
        )
    )
    linted = linter.lint_string(sql, fix=True)
    codes = {violation.rule_code() for violation in linted.get_violations()}
    assert "LT02" in codes
    assert ("LT07" in codes) == (nested_cte and not exclude_lt07)
    expected_body = "        " + body if body else ""
    if nested_cte and not exclude_lt07:
        expected_body = expected_body.replace("SELECT 2)", "SELECT 2\n        )")
    expected_sql = (
        "SELECT 1\n|> WITH\n    t AS (\n"
        + expected_body
        + "        "
        + query
        + "\n    )\n|> SELECT * FROM t\n"
    )
    fixed_sql, _ = linted.fix_string()
    assert fixed_sql == expected_sql
    assert not linter.lint_string(fixed_sql).get_violations()
    assert linter.lint_string(fixed_sql, fix=True).fix_string()[0] == fixed_sql
