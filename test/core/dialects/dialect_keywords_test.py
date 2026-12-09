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

    ZZ_RESERVED_1 and ZZ_RESERVED_2 are reserved, ZZ_UNRESERVED_1 and ZZ_UNRESERVED_2
    unreserved. The tests rely on these, not on the status of any word ansi lists, so
    changing ansi's keywords can't break them. ZZ_EXCLUDED_RESERVED (reserved) and
    ZZ_DROPPED and ZZ_EXCLUDED (unreserved) are there for descendants to exclude:
    excluding a word only makes its <Word>KeywordSegment a Nothing() when an ancestor
    has it, and the audit proves the other case can't throw at runtime.
    """
    parent = load_raw_dialect("ansi").copy_as("dialect_keywords_parent")
    parent.extend_keywords(
        reserved=["ZZ_RESERVED_1", "ZZ_RESERVED_2", "ZZ_EXCLUDED_RESERVED"],
        unreserved=["ZZ_UNRESERVED_1", "ZZ_UNRESERVED_2", "ZZ_DROPPED", "ZZ_EXCLUDED"],
    )
    return parent


def _child() -> Dialect:
    """A new dialect copied from _parent(), with its keywords."""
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


# The keyword statuses, named as KeywordResolution names them.
_STATUSES = ("reserved", "unreserved", "excluded")


def _words_with(dialect: Dialect, status: str) -> set[str]:
    """The dialect's words with one status, from its resolution."""
    return set(getattr(dialect.keywords, status))


def _status(dialect: Dialect, word: str) -> list[str]:
    """The statuses word has, in a fixed order: one, if any."""
    return [status for status in _STATUSES if word in _words_with(dialect, status)]


def test_extending_keeps_inherited_reserved_words() -> None:
    """Test that extend_keywords() adds to the parent's reserved list."""
    parent = _parent()
    child = parent.copy_as("dialect_keywords_test")
    _declare(child, "none", reserved=("ZZ_CHILD_ADDS",))

    assert child.keywords.reserved == parent.keywords.reserved | {"ZZ_CHILD_ADDS"}
    assert child.keywords.unreserved == parent.keywords.unreserved


def test_a_complete_reserved_list_demotes_unlisted_inherited_reserved_words() -> None:
    """Test that replace_reserved=True keeps only the list, demoting the rest."""
    child = _child()
    _declare(child, "reserved", reserved=("ZZ_RESERVED_1", "ZZ_CHILD_ADDS"))

    assert child.keywords.reserved == {"ZZ_RESERVED_1", "ZZ_CHILD_ADDS"}
    assert _status(child, "ZZ_RESERVED_2") == ["unreserved"]


def test_what_you_list_is_what_you_get() -> None:
    """Test that a listed word leaves the status it inherited, in every mode."""
    for mode in ("none", "reserved", "all"):
        child = _child()
        _declare(
            child, mode, reserved=("ZZ_UNRESERVED_1",), unreserved=("ZZ_RESERVED_1",)
        )

        assert _status(child, "ZZ_RESERVED_1") == ["unreserved"], mode
        assert _status(child, "ZZ_UNRESERVED_1") == ["reserved"], mode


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
    with pytest.raises(ValueError, match=rf"ZZ_IN_TWO_LISTS \({first} and {second}\)"):
        lists: dict[str, Any] = {
            first: ("ZZ_IN_TWO_LISTS",),
            second: ("ZZ_IN_TWO_LISTS",),
        }
        _declare(child, **lists)


@pytest.mark.parametrize("mode", ["none", "reserved"])
def test_a_word_listed_only_as_excluded_is_just_a_name(mode: str) -> None:
    """Test that exclude alone takes away an inherited keyword status.

    This is postgres's "not-keyword": a word unreserved in its parent but not
    a PostgreSQL keyword, which RF04 must not flag (#4269). ZZ_UNRESERVED_1 is that
    word; ZZ_RESERVED_1 stands in for an inherited reserved word, which
    extend_keywords() would otherwise keep.
    """
    child = _child()
    _declare(child, mode, exclude=("ZZ_UNRESERVED_1", "ZZ_RESERVED_1"))

    assert _status(child, "ZZ_UNRESERVED_1") == ["excluded"]
    assert _status(child, "ZZ_RESERVED_1") == ["excluded"]


def test_listing_a_keyword_switches_inherited_grammar_back_on() -> None:
    """Test that a child listing a parent's excluded word implements it."""
    parent = _child()
    _declare(parent, exclude=("ZZ_EXCLUDED", "ZZ_EXCLUDED_RESERVED"))
    child = parent.copy_as("dialect_keywords_grandchild")
    _declare(child, reserved=("ZZ_EXCLUDED_RESERVED",), unreserved=("ZZ_EXCLUDED",))

    assert _status(child, "ZZ_EXCLUDED") == ["unreserved"]
    assert _status(child, "ZZ_EXCLUDED_RESERVED") == ["reserved"]


@pytest.mark.parametrize("mode", ["none", "reserved"])
def test_no_inherited_word_is_dropped(mode: str) -> None:
    """Test that every word the parent knows still has a status afterwards."""
    parent = _parent()
    known = parent.keywords.words
    child = parent.copy_as("dialect_keywords_test")
    _declare(
        child,
        mode,
        reserved=("ZZ_UNRESERVED_1",),
        unreserved=("ZZ_RESERVED_1",),
        exclude=("ZZ_RESERVED_2",),
    )
    after = child.keywords.words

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

    The parent's ZZ_RESERVED and ZZ_UNRESERVED aren't listed, so they're excluded.
    Listed words get what they're listed as, and the parent's excluded ZZ_EXCLUDED stays
    so.
    """
    parent = _child()
    _declare(
        parent,
        reserved=("ZZ_RESERVED", "ZZ_RESERVED_KEPT"),
        unreserved=("ZZ_UNRESERVED", "ZZ_UNRESERVED_KEPT"),
        exclude=("ZZ_EXCLUDED",),
    )
    child = parent.copy_as("dialect_keywords_grandchild")
    _declare(
        child,
        "all",
        reserved=("ZZ_RESERVED_KEPT",),
        unreserved=("ZZ_UNRESERVED_KEPT",),
    )

    assert _status(child, "ZZ_RESERVED") == ["excluded"]
    assert _status(child, "ZZ_UNRESERVED") == ["excluded"]
    assert _status(child, "ZZ_RESERVED_KEPT") == ["reserved"]
    assert _status(child, "ZZ_UNRESERVED_KEPT") == ["unreserved"]
    assert _status(child, "ZZ_EXCLUDED") == ["excluded"]
    assert _status(child, "ZZ_RESERVED_1") == ["excluded"]


def test_a_declaration_records_its_own_lists() -> None:
    """Test that a dialect's spec holds what it declared and nothing inherited."""
    child = _child()
    _declare(
        child,
        reserved=("ZZ_ADDED_RESERVED",),
        unreserved=("ZZ_ADDED_UNRESERVED",),
        exclude=("ZZ_EXCLUDED",),
    )

    spec = child._keyword_spec
    assert spec is not None
    assert spec.reserved == {"ZZ_ADDED_RESERVED"}
    assert spec.unreserved == {"ZZ_ADDED_UNRESERVED"}
    assert spec.exclude_parent_keywords == {"ZZ_EXCLUDED"}


def test_a_spec_survives_expand_but_not_inheritance() -> None:
    """Test that a spec belongs to one dialect.

    A child's spec records the child's decisions; copying the parent's would
    make the child look as if it had declared them.
    """
    child = _child()
    _declare(child, unreserved=("ZZ_CHILD_ADDS",))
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
    assert spec.reserved == ansi.keywords.reserved
    assert spec.unreserved == ansi.keywords.unreserved
    assert ansi.keywords.excluded == set()


@pytest.mark.parametrize("label", ["reserved_keywords", "unreserved_keywords"])
def test_keywords_are_not_sets(label: str) -> None:
    """Test that asking sets() for keywords raises, saying where they are.

    Keywords live in the dialect's KeywordResolution. Without this, sets()
    would quietly hand back a new empty set, and a reader would see no
    keywords at all.
    """
    with pytest.raises(ValueError, match=r"keywords\.") as raised:
        _child().sets(label)

    assert "set_keywords() or extend_keywords()" in str(raised.value)


def test_a_dialect_declares_its_keywords_once() -> None:
    """Test that a second declaration is refused.

    It would take the first one's results as inherited, and the record would
    lose the first one's words.
    """
    child = _child()
    _declare(child, unreserved=("ZZ_CHILD_ADDS",))

    with pytest.raises(ValueError, match="already declared its keywords"):
        _declare(child, unreserved=("ZZ_SECOND_DECLARATION",))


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
    _declare(child, exclude=("ZZ_NO_ANCESTOR",))
    expanded = child.expand()

    assert _status(child, "ZZ_NO_ANCESTOR") == []
    with pytest.raises(RuntimeError, match="ZZ_NO_ANCESTOR"):
        expanded.ref("Zz_no_ancestorKeywordSegment")


def test_excluded_keyword_resolves_to_nothing() -> None:
    """Test that an excluded keyword resolves and never matches.

    A keyword with no status at all still fails to resolve, so a typo in a
    grammar is still caught.
    """
    child = _child()
    _declare(child, exclude=("ZZ_DROPPED",))
    expanded = child.expand()

    assert isinstance(expanded.ref("Zz_droppedKeywordSegment"), Nothing)
    select = expanded.ref("SelectKeywordSegment")
    assert isinstance(select, StringParser)
    assert select.raw_class is KeywordSegment
    with pytest.raises(RuntimeError, match="ZZ_TYPO"):
        expanded.ref("Zz_typoKeywordSegment")


# A small vocabulary, so that random calls collide often: made-up words, and
# _parent()'s words that start reserved (ZZ_RESERVED_1, ZZ_RESERVED_2) and unreserved
# (ZZ_UNRESERVED_1, ZZ_UNRESERVED_2).
_VOCABULARY = (
    "ZZ_RANDOM_0",
    "ZZ_RANDOM_1",
    "ZZ_RANDOM_2",
    "ZZ_RANDOM_3",
    "ZZ_RANDOM_4",
    "ZZ_RESERVED_1",
    "ZZ_RESERVED_2",
    "ZZ_UNRESERVED_1",
    "ZZ_UNRESERVED_2",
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


def test_a_parent_change_never_takes_a_word_from_a_child() -> None:
    """Test, over random parents and children, the promise the function makes.

    However a parent sets its keywords, a child declaring its own keeps
    every word the parent has with some status, and its statuses
    stay valid: one status per word.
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

        assert parent.keywords.words <= child.keywords.words, context
        for first, second in (
            ("reserved", "unreserved"),
            ("reserved", "excluded"),
            ("unreserved", "excluded"),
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
    child.sets("future_reserved_keywords").add("ZZ_FUTURE_RESERVED")
    expanded = child.expand()

    with pytest.raises(RuntimeError, match="ZZ_FUTURE_RESERVED"):
        expanded.ref("Zz_future_reservedKeywordSegment")
    assert "ZZ_FUTURE_RESERVED" in expanded.sets("future_reserved_keywords")
