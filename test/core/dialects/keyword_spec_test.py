"""Tests for KeywordSpec and how a chain of keyword declarations resolves."""

import pytest

from sqlfluff.core.dialects.keyword_spec import (
    CompleteLists,
    KeywordResolution,
    KeywordSpec,
    resolve_step,
)


def _spec(
    reserved: tuple[str, ...] = (),
    unreserved: tuple[str, ...] = (),
    exclude: tuple[str, ...] = (),
    complete: CompleteLists = CompleteLists.NONE,
) -> KeywordSpec:
    """A spec, with empty lists for those not given."""
    return KeywordSpec(
        reserved=frozenset(reserved),
        unreserved=frozenset(unreserved),
        exclude_parent_keywords=frozenset(exclude),
        complete=complete,
    )


# A parent for resolve_step(): ZZ_RESERVED reserved, ZZ_UNRESERVED unreserved,
# ZZ_EXCLUDED excluded.
_PARENT = KeywordResolution(
    reserved=frozenset({"ZZ_RESERVED"}),
    unreserved=frozenset({"ZZ_UNRESERVED"}),
    excluded=frozenset({"ZZ_EXCLUDED"}),
)


def test_a_spec_refuses_a_word_in_two_lists() -> None:
    """Test that a spec can't make a word both a keyword and excluded."""
    with pytest.raises(ValueError, match=r"ZZ_IN_TWO_LISTS \(unreserved and exclude\)"):
        _spec(unreserved=("ZZ_IN_TWO_LISTS",), exclude=("ZZ_IN_TWO_LISTS",))


def test_a_spec_refuses_lower_case_words() -> None:
    """Test that a spec built directly can't hold words in another case."""
    with pytest.raises(ValueError, match="upper case, but these aren't: zzlow"):
        _spec(reserved=("zzlow",))


def test_a_resolution_refuses_overlapping_sets() -> None:
    """Test that a resolution can't make a word a keyword and excluded."""
    with pytest.raises(ValueError, match=r"ZZ_IN_TWO_LISTS \(reserved and excluded\)"):
        KeywordResolution(
            reserved=frozenset({"ZZ_IN_TWO_LISTS"}),
            unreserved=frozenset(),
            excluded=frozenset({"ZZ_IN_TWO_LISTS"}),
        )


@pytest.mark.parametrize("complete", list(CompleteLists))
def test_listed_words_get_what_they_are_listed_as(complete: CompleteLists) -> None:
    """Test that a spec's lists win, whatever it says is complete.

    ZZ_UNRESERVED moves to reserved, ZZ_RESERVED to unreserved, and listing the excluded
    ZZ_EXCLUDED as a keyword switches the grammar that needs it back on.
    """
    resolved = resolve_step(
        _PARENT,
        _spec(
            reserved=("ZZ_UNRESERVED",),
            unreserved=("ZZ_RESERVED", "ZZ_EXCLUDED"),
            complete=complete,
        ),
    )

    assert resolved.reserved == {"ZZ_UNRESERVED"}
    assert resolved.unreserved == {"ZZ_RESERVED", "ZZ_EXCLUDED"}
    assert resolved.excluded == set()


@pytest.mark.parametrize(
    "complete, reserved, unreserved, excluded",
    [
        (CompleteLists.NONE, {"ZZ_RESERVED"}, {"ZZ_UNRESERVED"}, {"ZZ_EXCLUDED"}),
        (
            CompleteLists.RESERVED,
            set(),
            {"ZZ_RESERVED", "ZZ_UNRESERVED"},
            {"ZZ_EXCLUDED"},
        ),
        (
            CompleteLists.ALL,
            set(),
            set(),
            {"ZZ_RESERVED", "ZZ_UNRESERVED", "ZZ_EXCLUDED"},
        ),
    ],
)
def test_what_happens_to_unlisted_inherited_words(
    complete: CompleteLists,
    reserved: set[str],
    unreserved: set[str],
    excluded: set[str],
) -> None:
    """Test each completeness claim on a spec that lists nothing."""
    resolved = resolve_step(_PARENT, _spec(complete=complete))

    assert resolved.reserved == reserved
    assert resolved.unreserved == unreserved
    assert resolved.excluded == excluded


def test_excluding_a_word_no_ancestor_has_excludes_nothing() -> None:
    """Test that an exclude only reaches words some ancestor has."""
    resolved = resolve_step(_PARENT, _spec(exclude=("ZZ_RESERVED", "ZZ_NO_ANCESTOR")))

    assert resolved.excluded == {"ZZ_EXCLUDED", "ZZ_RESERVED"}
    assert "ZZ_NO_ANCESTOR" not in resolved.words


def test_an_exclusion_carries_down_the_chain() -> None:
    """Test that a grandparent's exclusion holds until a descendant relists it."""
    grandparent = resolve_step(
        KeywordResolution(frozenset(), frozenset(), frozenset()),
        _spec(reserved=("ZZ_RESERVED",), unreserved=("ZZ_UNRESERVED",)),
    )
    parent = resolve_step(grandparent, _spec(exclude=("ZZ_UNRESERVED",)))
    child = resolve_step(parent, _spec(reserved=("ZZ_CHILD_ADDS",)))

    assert child.excluded == {"ZZ_UNRESERVED"}
    assert resolve_step(child, _spec(unreserved=("ZZ_UNRESERVED",))).excluded == set()
