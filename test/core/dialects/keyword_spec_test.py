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


# A parent for resolve_step(): ZZRES reserved, ZZUN unreserved, ZZOFF excluded.
_PARENT = KeywordResolution(
    reserved=frozenset({"ZZRES"}),
    unreserved=frozenset({"ZZUN"}),
    excluded=frozenset({"ZZOFF"}),
)


def test_a_spec_refuses_a_word_in_two_lists() -> None:
    """Test that a spec can't make a word both a keyword and excluded."""
    with pytest.raises(ValueError, match=r"ZZBOTH \(unreserved and exclude\)"):
        _spec(unreserved=("ZZBOTH",), exclude=("ZZBOTH",))


def test_a_spec_refuses_lower_case_words() -> None:
    """Test that a spec built directly can't hold words in another case."""
    with pytest.raises(ValueError, match="upper case, but these aren't: zzlow"):
        _spec(reserved=("zzlow",))


def test_a_resolution_refuses_overlapping_sets() -> None:
    """Test that a resolution can't make a word a keyword and excluded."""
    with pytest.raises(ValueError, match=r"ZZBOTH \(reserved and excluded\)"):
        KeywordResolution(
            reserved=frozenset({"ZZBOTH"}),
            unreserved=frozenset(),
            excluded=frozenset({"ZZBOTH"}),
        )


@pytest.mark.parametrize("complete", list(CompleteLists))
def test_listed_words_get_what_they_are_listed_as(complete: CompleteLists) -> None:
    """Test that a spec's lists win, whatever it says is complete.

    ZZUN moves to reserved, ZZRES to unreserved, and listing the excluded
    ZZOFF as a keyword switches the grammar that needs it back on.
    """
    resolved = resolve_step(
        _PARENT,
        _spec(reserved=("ZZUN",), unreserved=("ZZRES", "ZZOFF"), complete=complete),
    )

    assert resolved.reserved == {"ZZUN"}
    assert resolved.unreserved == {"ZZRES", "ZZOFF"}
    assert resolved.excluded == set()


@pytest.mark.parametrize(
    "complete, reserved, unreserved, excluded",
    [
        (CompleteLists.NONE, {"ZZRES"}, {"ZZUN"}, {"ZZOFF"}),
        (CompleteLists.RESERVED, set(), {"ZZRES", "ZZUN"}, {"ZZOFF"}),
        (CompleteLists.ALL, set(), set(), {"ZZRES", "ZZUN", "ZZOFF"}),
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
    resolved = resolve_step(_PARENT, _spec(exclude=("ZZRES", "ZZNEVER")))

    assert resolved.excluded == {"ZZOFF", "ZZRES"}
    assert "ZZNEVER" not in resolved.words


def test_an_exclusion_carries_down_the_chain() -> None:
    """Test that a grandparent's exclusion holds until a descendant relists it."""
    grandparent = resolve_step(
        KeywordResolution(frozenset(), frozenset(), frozenset()),
        _spec(reserved=("ZZRES",), unreserved=("ZZUN",)),
    )
    parent = resolve_step(grandparent, _spec(exclude=("ZZUN",)))
    child = resolve_step(parent, _spec(reserved=("ZZNEW",)))

    assert child.excluded == {"ZZUN"}
    assert resolve_step(child, _spec(unreserved=("ZZUN",))).excluded == set()
