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
    # The result must be stable and free of both violations.
    second = linter.lint_string(fixed_sql, fix=True)
    assert second.get_violations() == []
    assert second.fix_string()[0] == fixed_sql

    if max_line_length == 150:
        # Too long to indent: left as is.
        assert fixed_sql == sql
    else:
        # Fits exactly: indented as normal.
        assert f"\n    {LONG_LINE}\n" in fixed_sql
