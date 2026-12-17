"""Tests the combination of LT04 and LT05.

LT04: comma position
LT05: no long lines
"""

import pytest

import sqlfluff
from sqlfluff.core import FluffConfig


@pytest.mark.parametrize(
    "alias,expected",
    [
        # With the moved comma the line is exactly 80 characters, so it fits.
        (
            "col_totals",
            "SELECT\n"
            "    a\n"
            "    , first_long_column_name + second_long_column_name + third_one"
            " AS col_totals\n"
            "    , b\n"
            "FROM t\n",
        ),
        # With the moved comma the line is 81 characters, so it is too long.
        (
            "total_price",
            "SELECT\n"
            "    a\n"
            "    , first_long_column_name\n"
            "    + second_long_column_name\n"
            "    + third_one AS total_price\n"
            "    , b\n"
            "FROM t\n",
        ),
    ],
)
def test__rules__std_LT04_LT05_leading_comma_long_line(alias, expected):
    """Verify one fix run finds a line which LT04 made too long.

    LT04 replaces the newline before the target with a space. LT05 should
    measure that space, not the newline which is still in the source file.
    """
    sql = (
        "SELECT\n"
        "    a,\n"
        "    first_long_column_name + second_long_column_name + third_one"
        f" AS {alias},\n"
        "    b\n"
        "FROM t\n"
    )
    config = FluffConfig(
        configs={
            "core": {"dialect": "ansi", "rules": "LT04,LT05"},
            "layout": {"type": {"comma": {"line_position": "leading"}}},
        }
    )
    result = sqlfluff.fix(sql, config=config)
    assert result == expected
    assert sqlfluff.lint(result, config=config) == []
    assert sqlfluff.fix(result, config=config) == expected


def test__rules__std_LT04_LT05_leading_comma_long_line_default_rules():
    """Verify one fix run is also enough with the default rules.

    ST06 also moves the calculated column to the end here.
    """
    sql = (
        "SELECT\n"
        "    a,\n"
        "    first_long_column_name + second_long_column_name + third_one"
        " AS total_price,\n"
        "    b\n"
        "FROM t\n"
    )
    expected = (
        "SELECT\n"
        "    a\n"
        "    , b\n"
        "    , first_long_column_name\n"
        "    + second_long_column_name\n"
        "    + third_one AS total_price\n"
        "FROM t\n"
    )
    config = FluffConfig(
        configs={
            "core": {"dialect": "ansi"},
            "layout": {"type": {"comma": {"line_position": "leading"}}},
        }
    )
    result = sqlfluff.fix(sql, config=config)
    assert result == expected
    assert sqlfluff.lint(result, config=config) == []
    assert sqlfluff.fix(result, config=config) == expected
