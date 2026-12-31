"""Tests for the RF06 rule helpers."""

from types import SimpleNamespace

import pytest

from sqlfluff.rules.references.RF06 import Rule_RF06


@pytest.mark.parametrize("parent_stack", [[], [object()]])
def test_oracle_using_index_keyword_requires_parent_context(parent_stack):
    """The USING INDEX keyword guard tolerates a short parent stack."""
    context = SimpleNamespace(
        dialect=SimpleNamespace(name="oracle"),
        parent_stack=parent_stack,
    )

    assert not Rule_RF06._is_oracle_using_index_keyword("LOCAL", context)
