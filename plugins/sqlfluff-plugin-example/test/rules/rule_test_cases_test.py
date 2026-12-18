"""Runs the rule test cases."""

import os
import re
import textwrap

import pytest

from sqlfluff import lint
from sqlfluff.utils.testing.rules import (
    RuleTestCase,
    load_test_cases,
)
from sqlfluff_plugin_example.rules import Rule_Example_L001

ids, test_cases = load_test_cases(
    test_cases_path=os.path.join(
        os.path.abspath(os.path.dirname(__file__)), "test_cases", "*.yml"
    )
)


@pytest.mark.parametrize("test_case", test_cases, ids=ids)
def test__rule_test_case(test_case: RuleTestCase):
    """Evaluate the parameterized yaml test cases.

    NOTE: The test cases are loaded using `load_test_cases` above
    and then passed to this test case one by one. This allows fairly
    detailed rule testing, but defined only in the yaml files without
    any python overhead required.

    For examples of what features are available for parametrized rule
    testing, take a look at some of the test cases defined for the bundled
    SQLFluff core rules.
    """
    test_case.evaluate()


def test__docstring_examples():
    """Verify the docstring anti-pattern fails and best practice passes."""
    doc = Rule_Example_L001.__doc__ or ""
    anti_match = re.search(
        r"\*\*Anti-pattern\*\*.*?\.\. code-block:: sql\n\n((?:[ \t]+[^\n]*\n?)+)",
        doc,
        re.DOTALL,
    )
    best_match = re.search(
        r"\*\*Best practice\*\*.*?\.\. code-block:: sql\n\n((?:[ \t]+[^\n]*\n?)+)",
        doc,
        re.DOTALL,
    )
    assert anti_match is not None
    assert best_match is not None

    anti_sql = textwrap.dedent(anti_match.group(1)).strip() + "\n"
    best_sql = textwrap.dedent(best_match.group(1)).strip() + "\n"

    anti_violations = lint(anti_sql, dialect="ansi", rules=["Example_L001"])
    best_violations = lint(best_sql, dialect="ansi", rules=["Example_L001"])

    assert [v["code"] for v in anti_violations] == ["Example_L001"]
    assert best_violations == []
