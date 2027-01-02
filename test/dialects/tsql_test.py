"""Tests specific to the tsql dialect."""

import pytest

from sqlfluff.dialects.dialect_tsql import _optionally_quoted_name_in_set


def test_optionally_quoted_name_in_set_needs_a_name() -> None:
    """Test that an empty set of names is refused rather than matching nothing.

    An empty set, e.g. from a typo in a dialect.sets() label, would build
    parsers that silently match nothing.
    """
    with pytest.raises(ValueError, match="at least one name"):
        _optionally_quoted_name_in_set(bare_type="data_type_identifier")
