"""Tests for set_keywords(), extend_keywords(), expand() and excluded keywords."""

import random
from typing import Any

import pytest

from sqlfluff.core.dialects import dialect_selector, load_raw_dialect
from sqlfluff.core.dialects.base import Dialect
from sqlfluff.core.parser import KeywordSegment, StringParser
from sqlfluff.core.parser.grammar.base import Nothing


def _parent() -> Dialect:
    """An ansi copy that adds keywords of known status for these tests to use.

    ZZRES1 and ZZRES2 are reserved, ZZUNRES1 and ZZUNRES2 unreserved. The tests
    rely on these, not on the status of any word ansi lists, so changing ansi's
    keywords can't break them. ZZRESOFF (reserved) and ZZGONE and ZZOFF
    (unreserved) are there for descendants to exclude: excluding a word only
    makes its <Word>KeywordSegment a Nothing() when an ancestor has it, and
    the audit proves the other case can't throw at runtime.
    """
    parent = load_raw_dialect("ansi").copy_as("dialect_keywords_parent")
    parent.extend_keywords(
        reserved=["ZZRES1", "ZZRES2", "ZZRESOFF"],
        unreserved=["ZZUNRES1", "ZZUNRES2", "ZZGONE", "ZZOFF"],
    )
    return parent


def _child() -> Dialect:
    """A new dialect copied from _parent(), with its keyword sets."""
    return _parent().copy_as("dialect_keywords_test")


def _declare(
    dialect: Dialect,
    complete: str = "none",
    reserved: tuple[str, ...] = (),
    unreserved: tuple[str, ...] = (),
    exclude: tuple[str, ...] = (),
) -> None:
    """Declare the dialect's keywords, with empty lists for those not given.

    complete says which lists are complete: "none" and "reserved" are
    extend_keywords(), the second with replace_reserved=True, and "all" is
    set_keywords().
    """
    if complete == "all":
        dialect.set_keywords(
            reserved=list(reserved),
            unreserved=list(unreserved),
            exclude=list(exclude),
        )
    else:
        dialect.extend_keywords(
            reserved=list(reserved),
            replace_reserved=complete == "reserved",
            unreserved=list(unreserved),
            exclude=list(exclude),
        )


# The keyword statuses, by the labels the tests use for them.
_STATUSES = ("reserved_keywords", "unreserved_keywords", "excluded_keywords")


def _words_with(dialect: Dialect, label: str) -> set[str]:
    """The dialect's words with one status.

    Excluded words aren't a set of the dialect's; they're in its resolution.
    """
    if label == "excluded_keywords":
        return set(dialect.keyword_resolution.excluded)
    return dialect.sets(label)


def _status(dialect: Dialect, word: str) -> list[str]:
    """The keyword sets holding word, in a fixed order."""
    return [label for label in _STATUSES if word in _words_with(dialect, label)]


def test_extending_keeps_inherited_reserved_words() -> None:
    """Test that extend_keywords() adds to the parent's reserved list."""
    parent = _parent()
    child = parent.copy_as("dialect_keywords_test")
    _declare(child, "none", reserved=("ZZNEW",))

    assert child.sets("reserved_keywords") == parent.sets("reserved_keywords") | {
        "ZZNEW"
    }
    assert child.sets("unreserved_keywords") == parent.sets("unreserved_keywords")


def test_a_complete_reserved_list_demotes_unlisted_inherited_reserved_words() -> None:
    """Test that replace_reserved=True keeps only the list, demoting the rest."""
    child = _child()
    _declare(child, "reserved", reserved=("ZZRES1", "ZZNEW"))

    assert child.sets("reserved_keywords") == {"ZZRES1", "ZZNEW"}
    assert _status(child, "ZZRES2") == ["unreserved_keywords"]


def test_what_you_list_is_what_you_get() -> None:
    """Test that a listed word leaves the status it inherited, in every mode."""
    for mode in ("none", "reserved", "all"):
        child = _child()
        _declare(child, mode, reserved=("ZZUNRES1",), unreserved=("ZZRES1",))

        assert _status(child, "ZZRES1") == ["unreserved_keywords"], mode
        assert _status(child, "ZZUNRES1") == ["reserved_keywords"], mode


@pytest.mark.parametrize(
    "first, second",
    [
        ("reserved", "unreserved"),
        ("reserved", "exclude"),
        ("unreserved", "exclude"),
    ],
)
def test_a_call_cant_list_a_word_twice(first: str, second: str) -> None:
    """Test that the call's own lists must not overlap where they exclude."""
    child = _child()
    with pytest.raises(ValueError, match=rf"ZZBOTH \({first} and {second}\)"):
        lists: dict[str, Any] = {first: ("ZZBOTH",), second: ("ZZBOTH",)}
        _declare(child, **lists)


@pytest.mark.parametrize("mode", ["none", "reserved"])
def test_a_word_listed_only_as_excluded_is_just_a_name(mode: str) -> None:
    """Test that exclude alone takes away an inherited keyword status.

    This is postgres's "not-keyword": a word unreserved in its parent but not
    a PostgreSQL keyword, which RF04 must not flag (#4269). ZZUNRES1 is that
    word; ZZRES1 stands in for an inherited reserved word, which
    extend_keywords() would otherwise keep.
    """
    child = _child()
    _declare(child, mode, exclude=("ZZUNRES1", "ZZRES1"))

    assert _status(child, "ZZUNRES1") == ["excluded_keywords"]
    assert _status(child, "ZZRES1") == ["excluded_keywords"]


def test_listing_a_keyword_switches_inherited_grammar_back_on() -> None:
    """Test that a child listing a parent's excluded word implements it."""
    parent = _child()
    _declare(parent, exclude=("ZZOFF", "ZZRESOFF"))
    child = parent.copy_as("dialect_keywords_grandchild")
    _declare(child, reserved=("ZZRESOFF",), unreserved=("ZZOFF",))

    assert _status(child, "ZZOFF") == ["unreserved_keywords"]
    assert _status(child, "ZZRESOFF") == ["reserved_keywords"]


def test_declaring_on_hand_edited_sets_is_refused() -> None:
    """Test that a word put in a keyword set by hand isn't silently lost.

    Declaring starts from what the parent's keywords resolve to, not from the
    sets, so a word a parent that never declared added by hand would vanish.
    The declaration refuses instead, and says where to declare it.
    """
    parent = _child()
    parent.sets("reserved_keywords").add("ZZBYHAND")
    child = parent.copy_as("dialect_keywords_grandchild")

    with pytest.raises(ValueError, match="ZZBYHAND added to reserved_keywords"):
        _declare(child)


@pytest.mark.parametrize("mode", ["none", "reserved"])
def test_no_inherited_word_is_dropped(mode: str) -> None:
    """Test that every word the parent knows still has a status afterwards."""
    parent = _parent()
    known = set().union(*(_words_with(parent, label) for label in _STATUSES))
    child = parent.copy_as("dialect_keywords_test")
    _declare(
        child,
        mode,
        reserved=("ZZUNRES1",),
        unreserved=("ZZRES1",),
        exclude=("ZZRES2",),
    )
    after = set().union(*(_words_with(child, label) for label in _STATUSES))

    assert known <= after


def test_keywords_set_from_multiline_string_reads_one_word_per_line() -> None:
    """Test that lines, not spaces, separate entries, and blanks are skipped."""
    words = Dialect.keywords_set_from_multiline_string(
        """
        select
        WITHIN GROUP

        End-Exec
        """
    )

    assert words == {"SELECT", "WITHIN GROUP", "END-EXEC"}


def test_keywords_set_from_multiline_string_refuses_a_repeated_word() -> None:
    """Test that a word listed twice is refused instead of merged away."""
    with pytest.raises(ValueError, match="listed more than once: SELECT"):
        Dialect.keywords_set_from_multiline_string("SELECT\nJOIN\nselect")


def test_declaring_refuses_strings_and_needs_both_lists() -> None:
    """Test the argument checks: lists not strings, reserved and unreserved named."""
    child = _child()
    with pytest.raises(TypeError, match="list of words, not a string"):
        child.extend_keywords(reserved="SELECT", unreserved=[])
    with pytest.raises(TypeError):
        child.set_keywords(reserved=[])  # type: ignore[call-arg]


def test_set_keywords_takes_the_lists_as_complete() -> None:
    """Test that inherited keywords set_keywords() doesn't list are excluded.

    The parent's ZZRES and ZZUN aren't listed, so they're excluded. Listed
    words get what they're listed as, and the parent's excluded ZZOFF stays
    so.
    """
    parent = _child()
    _declare(
        parent,
        reserved=("ZZRES", "ZZRESKEEP"),
        unreserved=("ZZUN", "ZZUNKEEP"),
        exclude=("ZZOFF",),
    )
    child = parent.copy_as("dialect_keywords_grandchild")
    _declare(
        child,
        "all",
        reserved=("ZZRESKEEP",),
        unreserved=("ZZUNKEEP",),
    )

    assert _status(child, "ZZRES") == ["excluded_keywords"]
    assert _status(child, "ZZUN") == ["excluded_keywords"]
    assert _status(child, "ZZRESKEEP") == ["reserved_keywords"]
    assert _status(child, "ZZUNKEEP") == ["unreserved_keywords"]
    assert _status(child, "ZZOFF") == ["excluded_keywords"]
    assert _status(child, "ZZRES1") == ["excluded_keywords"]


def test_error_docs_survive_expand_but_not_inheritance() -> None:
    """Test that keyword_reference_error_docs belongs to one dialect."""
    child = load_raw_dialect("ansi").copy_as(
        "dialect_keywords_test", keyword_reference_error_docs="See zz."
    )

    assert child.expand().keyword_reference_error_docs == "See zz."
    assert child.copy_as("zz_grandchild").keyword_reference_error_docs is None


def test_a_declaration_records_its_own_lists() -> None:
    """Test that a dialect's spec holds what it declared and nothing inherited."""
    child = _child()
    _declare(
        child,
        reserved=("ZZNEWRES",),
        unreserved=("ZZNEWUNRES",),
        exclude=("ZZOFF",),
    )

    spec = child._keyword_spec
    assert spec is not None
    assert spec.reserved == {"ZZNEWRES"}
    assert spec.unreserved == {"ZZNEWUNRES"}
    assert spec.exclude_parent_keywords == {"ZZOFF"}


def test_a_spec_survives_expand_but_not_inheritance() -> None:
    """Test that a spec belongs to one dialect.

    A child's spec records the child's decisions; copying the parent's would
    make the child look as if it had declared them.
    """
    child = _child()
    _declare(child, unreserved=("ZZNEW",))
    grandchild = child.copy_as("zz_grandchild")

    assert child.expand()._keyword_spec == child._keyword_spec
    assert grandchild._keyword_spec is None


def test_ansi_declares_its_keywords_like_any_dialect() -> None:
    """Test that ansi, which has no parent, declares its lists as complete.

    It starts from nothing, so its lists are all its keywords and it excludes
    nothing.
    """
    ansi = load_raw_dialect("ansi")
    spec = ansi._keyword_spec

    assert spec is not None
    assert spec.reserved == ansi.keyword_resolution.reserved
    assert spec.unreserved == ansi.keyword_resolution.unreserved
    assert ansi.keyword_resolution.excluded == set()


def test_a_dialect_declares_its_keywords_once() -> None:
    """Test that a second declaration is refused.

    It would take the first one's results as inherited, and the record would
    lose the first one's words.
    """
    child = _child()
    _declare(child, unreserved=("ZZNEW",))

    with pytest.raises(ValueError, match="already declared its keywords"):
        _declare(child, unreserved=("ZZOTHER",))


@pytest.mark.parametrize("name", ["ansi", "mysql", "mariadb", "tsql"])
def test_expand_keeps_the_dialects_identity(name: str) -> None:
    """Test that an expanded dialect is the same dialect, parent included.

    expand() copies the dialect with copy_as(), which on its own would make the
    copy look like a child of the original.
    """
    raw = load_raw_dialect(name)
    expanded = dialect_selector(name)

    assert expanded.inherits_from == raw.inherits_from
    assert expanded.formatted_name == raw.formatted_name
    assert expanded.docstring == raw.docstring


def test_excluding_a_word_no_ancestor_has_gives_it_no_status() -> None:
    """Test that excluding a word no ancestor has leaves it unknown.

    Only inherited grammar can need an excluded word, and none can need a word
    no ancestor has. So it gets no status and no Nothing(): grammar that names
    it fails to resolve, as for any misspelt keyword, instead of quietly never
    matching.
    """
    child = _child()
    _declare(child, exclude=("ZZNEVER",))
    expanded = child.expand()

    assert _status(child, "ZZNEVER") == []
    with pytest.raises(RuntimeError, match="ZZNEVER"):
        expanded.ref("ZzneverKeywordSegment")


def test_excluded_keyword_resolves_to_nothing() -> None:
    """Test that an excluded keyword resolves and never matches.

    A keyword with no status at all still fails to resolve, so a typo in a
    grammar is still caught.
    """
    child = _child()
    _declare(child, exclude=("ZZGONE",))
    expanded = child.expand()

    assert isinstance(expanded.ref("ZzgoneKeywordSegment"), Nothing)
    select = expanded.ref("SelectKeywordSegment")
    assert isinstance(select, StringParser)
    assert select.raw_class is KeywordSegment
    with pytest.raises(RuntimeError, match="ZZTYPO"):
        expanded.ref("ZztypoKeywordSegment")


def test_excluded_wins_over_every_other_status() -> None:
    """Test that an excluded word never matches, whatever else it is.

    expand() builds keyword parsers for reserved and unreserved words, so
    without the excluded check first the grammar that needs the word
    would silently stay on. Declaring never leaves such an overlap, so this
    puts excluded words back in the published sets by hand.
    """
    child = _child()
    _declare(child, exclude=("ZZRES1", "ZZUNRES1"))
    child.sets("reserved_keywords").add("ZZRES1")
    child.sets("unreserved_keywords").add("ZZUNRES1")
    expanded = child.expand()

    for word in ("Zzres1", "Zzunres1"):
        assert isinstance(expanded.ref(f"{word}KeywordSegment"), Nothing), word


# A small vocabulary, so that random calls collide often: made-up words, and
# _parent()'s words that start reserved (ZZRES1, ZZRES2) and unreserved
# (ZZUNRES1, ZZUNRES2).
_VOCABULARY = (
    "ZZW0",
    "ZZW1",
    "ZZW2",
    "ZZW3",
    "ZZW4",
    "ZZRES1",
    "ZZRES2",
    "ZZUNRES1",
    "ZZUNRES2",
)


def _random_call(rng: random.Random) -> dict[str, Any]:
    """Arguments for one valid _declare() call, chosen at random.

    Each word is in at most one list, so the call is one that must be
    accepted.
    """
    lists: dict[str, list[str]] = {
        "reserved": [],
        "unreserved": [],
        "exclude": [],
    }
    for word in _VOCABULARY:
        listed = rng.choice(["reserved", "unreserved", "exclude", None])
        if listed:
            lists[listed].append(word)
    return {**lists, "complete": rng.choice(["none", "reserved", "all"])}


def _present_words(dialect: Dialect) -> set[str]:
    """Every word with a present status in the dialect."""
    return set().union(*(_words_with(dialect, label) for label in _STATUSES))


def test_a_parent_change_never_takes_a_word_from_a_child() -> None:
    """Test, over random parents and children, the promise the function makes.

    However a parent sets its keywords, a child declaring its own keeps
    every word the parent has with some present status, and its sets
    stay valid: one present status per word.
    Seeded, so a failure repeats; the message has the trial's calls.
    """
    rng = random.Random(8906)
    for trial in range(2000):
        parent = _child()
        parent_call = _random_call(rng)
        _declare(parent, **parent_call)
        child = parent.copy_as("dialect_keywords_grandchild")
        child_call = _random_call(rng)
        _declare(child, **child_call)
        context = f"trial {trial}: parent {parent_call}, child {child_call}"

        assert _present_words(parent) <= _present_words(child), context
        for first, second in (
            ("reserved_keywords", "unreserved_keywords"),
            ("reserved_keywords", "excluded_keywords"),
            ("unreserved_keywords", "excluded_keywords"),
        ):
            assert not _words_with(child, first) & _words_with(child, second), context


def test_a_word_that_is_only_future_reserved_does_not_resolve() -> None:
    """Test that expand() gives a future reserved word no keyword parser.

    Future reserved words aren't necessarily keywords now; the vendor says
    they might be later. future_reserved_keywords is an ordinary word set some
    lint rules read. It has nothing to do with what parses now, so expand()
    doesn't touch it: grammar that uses a word only listed there fails to
    resolve.
    """
    child = _child()
    child.sets("future_reserved_keywords").add("ZZLATER")
    expanded = child.expand()

    with pytest.raises(RuntimeError, match="ZZLATER"):
        expanded.ref("ZzlaterKeywordSegment")
    assert "ZZLATER" in expanded.sets("future_reserved_keywords")
