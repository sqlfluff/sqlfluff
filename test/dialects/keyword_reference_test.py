"""The keyword audit, run for every dialect.

The audit itself is utils/keyword_audit.py; its docstring explains the
keyword statuses and what each check means. Its own tests are in
test/utils/keyword_audit_test.py.
"""

import pytest

from utils.keyword_audit import ALL_DIALECTS, failing_findings


@pytest.mark.parametrize("dialect_name", ALL_DIALECTS)
def test_keyword_audit_passes(dialect_name: str) -> None:
    """Test that the keyword audit finds no errors or warnings in the dialect."""
    failures = failing_findings(dialect_name)
    sections = [
        f"{finding.title} ({finding.number}) [{finding.level}]\n{finding.message}"
        for finding in failures
    ]

    assert not failures, "\n\n".join(sections)
