"""Tests for CV08 alongside other rules."""

from sqlfluff import fix


def test__rules__std_CV08_fix_with_all_rules() -> None:
    """The swapped join stays correct once the layout rules have run too."""
    sql = (
        "SELECT\n    foo.col1,\n    bar.col2\nFROM foo\n"
        "RIGHT JOIN bar\n    ON foo.bar_id = bar.id;\n"
    )

    assert fix(sql, dialect="ansi") == (
        "SELECT\n    foo.col1,\n    bar.col2\nFROM bar\n"
        "LEFT JOIN foo\n    ON bar.id = foo.bar_id;\n"
    )
