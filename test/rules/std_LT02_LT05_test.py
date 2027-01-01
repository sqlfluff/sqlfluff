"""Tests the interaction between LT02 and LT05 on block comments.

https://github.com/sqlfluff/sqlfluff/issues/9636
"""

import pytest

from sqlfluff.core import FluffConfig, Linter

LONG_LINE = "word " * 29 + "end"  # 148 chars: 4 spaces of indent would give 152.


@pytest.mark.parametrize("max_line_length", [150, 152])
def test_rules_std_LT02_LT05_block_comment(max_line_length: int) -> None:
    """Fixing LT02 must not introduce an unfixable LT05 in a block comment."""
    sql = f"WITH src AS (\n    /*\n{LONG_LINE}\n    */\n    SELECT 1 AS x\n)\n\nSELECT * FROM src\n"
    cfg = FluffConfig.from_string(f"""[sqlfluff]
dialect = ansi
rules = LT02, LT05
max_line_length = {max_line_length}
""")
    linter = Linter(config=cfg)

    first = linter.lint_string(sql, fix=True)
    fixed_sql = first.fix_string()[0]
    # The result must be stable, and never introduce an LT05.
    second = linter.lint_string(fixed_sql, fix=True)
    assert second.fix_string()[0] == fixed_sql
    remaining = [v.desc() for v in second.get_violations()]

    if max_line_length == 150:
        # Too long to indent: left as is, but still reported.
        assert fixed_sql == sql
        assert remaining == [
            "Expected indent of 4 spaces, but the line would then be too long."
        ]
    else:
        # Fits exactly: indented as normal.
        assert remaining == []
        assert f"\n    {LONG_LINE}\n" in fixed_sql


# Fits at column 0 (42 chars) but would be 46 chars once indented by 4.
FITS_NOW_LINE = "word " * 8 + "ok"


def test_rules_std_LT02_LT05_block_comment_after_skipped_line() -> None:
    """A short line after a skipped comment line is still indented."""
    sql = (
        "WITH src AS (\n    /*\n"
        f"{FITS_NOW_LINE}\n"
        "another short\n"
        "    */\n    SELECT 1 AS x\n)\n\nSELECT * FROM src\n"
    )
    cfg = FluffConfig.from_string("""[sqlfluff]
dialect = ansi
rules = LT02, LT05
max_line_length = 45
""")
    linter = Linter(config=cfg)

    first = linter.lint_string(sql, fix=True)
    fixed_sql = first.fix_string()[0]
    # The long line is left at column 0, the short line is indented.
    assert f"\n{FITS_NOW_LINE}\n    another short\n" in fixed_sql
    # A second fix pass must not change anything.
    second = linter.lint_string(fixed_sql, fix=True)
    assert second.fix_string()[0] == fixed_sql


def test_rules_std_LT02_LT05_block_comment_already_too_long() -> None:
    """A comment line already over max_line_length is still indented."""
    sql = f"WITH src AS (\n    /*\n{LONG_LINE}\n    */\n    SELECT 1 AS x\n)\n\nSELECT * FROM src\n"
    cfg = FluffConfig.from_string("""[sqlfluff]
dialect = ansi
rules = LT02, LT05
max_line_length = 100
""")
    fixed_sql = Linter(config=cfg).lint_string(sql, fix=True).fix_string()[0]
    assert f"\n    {LONG_LINE}\n" in fixed_sql
