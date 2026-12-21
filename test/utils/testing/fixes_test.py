"""Tests for the checks that a fix keeps what the SQL says."""

import pytest
from _pytest.outcomes import Failed

from sqlfluff.core import FluffConfig, Linter
from sqlfluff.utils.testing import rules
from sqlfluff.utils.testing.fixes import _string_value, check_fix


def _config(dialect: str = "ansi") -> FluffConfig:
    return FluffConfig(overrides={"dialect": dialect})


@pytest.mark.parametrize(
    "before,after",
    [
        # No change.
        ("SELECT 1\n", "SELECT 1\n"),
        # A fix that changes the layout and case.
        ("select a,b -- note\nfrom t\n", "SELECT\n    a,\n    b -- note\nFROM t\n"),
        # A fix that removes a duplicated string.
        (
            "SELECT CASE WHEN a = 'x' THEN 'x' ELSE 'x' END\n",
            "SELECT 'x'\n",
        ),
        # There's nothing to compare a fix with if the SQL didn't parse.
        ("SELECT FROM FROM\n", "SELECT 1 FROM FROM\n"),
    ],
)
def test__check_fix__keeps(before, after):
    """Fixes which keep what the SQL says pass."""
    assert check_fix(before, after, _config()) == []


@pytest.mark.parametrize(
    "dialect,before,after,rule_groups,problem",
    [
        ("ansi", "SELECT 1\n", "SELECT FROM FROM\n", (), "doesn't parse"),
        (
            "ansi",
            "SELECT 1; SELECT 2;\n",
            "SELECT 1; -- SELECT 2;\n",
            (),
            "number of statements from 2 to 1",
        ),
        (
            "ansi",
            "SELECT 1 -- one\n",
            "SELECT 1 -- two\n",
            (),
            "removed '-- one'; added '-- two'",
        ),
        ("ansi", "SELECT 1 -- one\n", "SELECT 1\n", (), "removed '-- one'."),
        ("ansi", "SELECT 'a'\n", "SELECT 'b'\n", (), "strings: ':b'"),
        # Swapping strings changes what the query does.
        (
            "ansi",
            "SELECT * FROM t WHERE a = 'x' AND b = 'y'\n",
            "SELECT * FROM t WHERE a = 'y' AND b = 'x'\n",
            (),
            "moved strings: [':x', ':y'] became [':y', ':x']",
        ),
        # A string which isn't a quoted_literal segment.
        (
            "ansi",
            "SELECT DATE '2020-01-01'\n",
            "SELECT DATE '2021-01-01'\n",
            (),
            "strings: ':2021-01-01'",
        ),
        # In MySQL, '\'''' is two quotes, and '''' is one.
        ("mysql", "SELECT '\\''''\n", "SELECT ''''\n", (), 'strings: ":\'"'),
        # In MySQL, '''a''' is 'a' in doubled quotes, not a in three quotes.
        ("mysql", 'SELECT """a"""\n', "SELECT '''a'''\n", (), "strings: \":'a'\""),
        ("ansi", "SELECT a\n", "SELECT b\n", ("all", "layout"), "layout rule"),
        (
            "ansi",
            "SELECT a\n",
            "SELECT b\n",
            ("all", "capitalisation"),
            "capitalisation rule",
        ),
        (
            "ansi",
            'SELECT "a"\n',
            'SELECT "A"\n',
            ("all", "capitalisation"),
            "capitalisation rule",
        ),
        # Only the snake policy may change underscores.
        (
            "ansi",
            "SELECT my_col\n",
            "SELECT MYCOL\n",
            ("all", "capitalisation"),
            "capitalisation rule",
        ),
        # Nor may a capitalisation rule change the whitespace.
        (
            "ansi",
            "select a\n",
            "SELECT\n    a\n",
            ("all", "capitalisation"),
            "capitalisation rule",
        ),
        # In PostgreSQL, a backslash in '...' is just a backslash.
        ("postgres", "SELECT 'a\\\"b'\n", "SELECT 'a\"b'\n", (), "strings: ':a\"b'"),
        # So it is in a BigQuery raw string.
        ("bigquery", "SELECT r'a\\\"b'\n", "SELECT r'a\"b'\n", (), "strings: 'r:a\"b'"),
    ],
)
def test__check_fix__breaks(dialect, before, after, rule_groups, problem):
    """Fixes which change what the SQL says are reported."""
    problems = check_fix(before, after, _config(dialect), rule_groups)
    assert any(problem in found for found in problems), problems


@pytest.mark.parametrize(
    "dialect,before,after",
    [
        # Quotes, prefixes and escapes.
        ("bigquery", "SELECT 'it\\'s'\n", 'SELECT "it\'s"\n'),
        ("bigquery", "SELECT '''a'''\n", "SELECT 'a'\n"),
        ("bigquery", "SELECT 'a\\\\\\\\\\'b'\n", 'SELECT "a\\\\\\\\\'b"\n'),
        ("mysql", "SELECT 'it''s'\n", 'SELECT "it\'s"\n'),
        ("mysql", 'SELECT """a"""\n', "SELECT '\"a\"'\n"),
        ("postgres", "SELECT $$a''b$$\n", "SELECT $$a''b$$ AS c\n"),
    ],
)
def test__check_fix__same_strings(dialect, before, after):
    """Strings written differently with the same value pass."""
    assert check_fix(before, after, _config(dialect)) == []


def test__check_fix__capitalisation():
    """Capitalisation rules may change case, and underscores with snake."""
    assert (
        check_fix(
            "select testColumn1, 'a'\n",
            "SELECT test_column_1, 'a'\n",
            _config(),
            ("all", "capitalisation"),
            snake=True,
        )
        == []
    )


def test__check_fix__before_tree():
    """The parse tree of the SQL before the fix can be given."""
    config = _config()
    tree = Linter(config=config).parse_string("SELECT 'a'\n").tree
    assert check_fix("unused", "SELECT 'b'\n", config, before_tree=tree) == [
        "The fix changed or added strings: ':b'."
    ]


def test__check_fix__unknown_string():
    """Something which isn't a string in quotes is taken as it is."""
    assert _string_value("abc", triple_quoted=False) == "abc"


def test__assert_rule_fail_in_sql__fix_breaks(monkeypatch):
    """The rule tests fail when a fix breaks what the SQL says."""
    monkeypatch.setattr(
        rules, "check_fix", lambda *args, **kwargs: ["The fix broke it."]
    )
    with pytest.raises(Failed) as failed_test:
        rules.assert_rule_fail_in_sql("LT01", "SELECT a , b FROM t\n")
    failed_test.match("The fix broke it.")


def test__check_fix__strings_out_of_order():
    """Strings may move if they don't have to stay in order."""
    assert (
        check_fix(
            "SELECT * FROM (SELECT 'x' AS a) AS s WHERE b = 'y'\n",
            "WITH s AS (SELECT 'x' AS a) SELECT * FROM s WHERE b = 'y'\n",
            _config(),
            strings_in_order=False,
        )
        == []
    )
