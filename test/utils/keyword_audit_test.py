"""Tests for the keyword audit in utils/keyword_audit.py."""

import gc
import re
import subprocess
import sys
import weakref
from pathlib import Path

import pytest

from sqlfluff.core.dialects import (
    dialect_selector,
    load_raw_dialect,
)
from sqlfluff.core.dialects.base import (
    KEYWORD_STATUS_SETS,
    Dialect,
)
from sqlfluff.core.parser import (
    BaseSegment,
    CodeSegment,
    KeywordSegment,
    MultiStringParser,
    RegexParser,
    StringParser,
    TypedParser,
)
from sqlfluff.core.parser.grammar.anyof import OneOf
from sqlfluff.core.parser.grammar.base import Nothing, Ref
from sqlfluff.core.parser.grammar.sequence import Sequence
from utils.keyword_audit import (
    ALL_DIALECTS,
    UNRELATED_WORD,
    Owner,
    _audit_findings,
    _audit_report,
    _audit_report_of,
    _coloured,
    _copied_from,
    _defining_module,
    _keyword_names_taken_by_classes,
    _keyword_names_taken_by_classes_message,
    _keyword_parsers_accepting_unimplemented,
    _keyword_parsers_accepting_unimplemented_message,
    _keywords_used,
    _keywords_without_a_parser,
    _keywords_without_a_parser_message,
    _misnamed_keyword_parsers,
    _misnamed_keyword_parsers_message,
    _missing_keywords_message,
    _missing_segments_message,
    _never_used_finding,
    _non_word_keywords,
    _non_word_keywords_message,
    _not_a_word,
    _Origin,
    _overlaps,
    _overlaps_message,
    _parse_args,
    _present_keywords,
    _registered,
    _report_dialect,
    _segments_by_dialect,
    _status_origins,
    _undeclared_present_keywords,
    _undeclared_tally,
    _undeclared_used_keywords,
    _unimplemented_in_own_grammar,
    _unimplemented_in_own_grammar_message,
    _unimplemented_with_own_segment,
    _unimplemented_with_own_segment_message,
    _unmatchable_keywords,
    _unmatchable_keywords_message,
    _unrelated_word_token,
    _unresolved_references,
    _unused_finding,
    _unused_unimplemented,
    _use_colour,
    _where_keywords_are_set,
    _with_descendants,
)


def _known_keywords(dialect: Dialect) -> set[str]:
    """Every word the dialect gives any status."""
    known: set[str] = set()
    for label in KEYWORD_STATUS_SETS:
        known.update(dialect.sets(label))
    return known


def test_where_keywords_are_set_names_the_keyword_file() -> None:
    """Test that a dialect with a keyword file gets both files named.

    postgres keeps its lists in dialect_postgres_keywords.py; zzchild, built
    in a test, has only a dialect file.
    """
    with_lists = _where_keywords_are_set("postgres")
    without = _where_keywords_are_set("zzchild")

    assert with_lists == (
        "postgres sets its keywords in src/sqlfluff/dialects/dialect_postgres.py, "
        "from the lists in src/sqlfluff/dialects/dialect_postgres_keywords.py."
    )
    assert without == (
        "zzchild sets its keywords in src/sqlfluff/dialects/dialect_zzchild.py."
    )


class _ZzclsSegment(KeywordSegment):
    """A segment class a test registers under ZZCLS's keyword segment name."""

    type = "zz_cls"


def test_misnamed_keyword_parsers_are_found() -> None:
    """Test the check finds a parser for another word, and allows extra forms.

    ZZJAR also matching its plural is fine; ZZORC matching only ZZORCFILE isn't.
    ZzclsKeywordSegment, a segment class, is left out.
    """
    dialect = load_raw_dialect("ansi").copy_as("zzmisnamed")
    dialect.add(
        ZzorcKeywordSegment=StringParser("ZZORCFILE", KeywordSegment),
        ZzjarKeywordSegment=MultiStringParser(["ZZJAR", "ZZJARS"], KeywordSegment),
        ZzclsKeywordSegment=_ZzclsSegment,
    )
    expanded = dialect.expand()
    found = _misnamed_keyword_parsers(expanded)
    message = _flat(_misnamed_keyword_parsers_message(expanded, found))

    assert found == {
        "ZZORC": (
            "ZZORCFILE, which refuses ZZORC, zzorc, Zzorc",
            "defined in src/sqlfluff/dialects/dialect_zzmisnamed.py",
        )
    }
    assert (
        "- ZZORC (no status): ZzorcKeywordSegment matches ZZORCFILE, which "
        "refuses ZZORC, zzorc, Zzorc, defined in" in message
    )


@pytest.mark.parametrize("dialect_name", ALL_DIALECTS)
def test_unrelated_word_lexes_as_one_word_token(dialect_name: str) -> None:
    """Test the probe word is one plain word token in every dialect.

    If a dialect's lexer made something else of it, the check for keyword
    parsers that take any word would test nothing.
    """
    token = _unrelated_word_token(dialect_selector(dialect_name))

    assert token.raw == UNRELATED_WORD


def test_every_kind_of_keyword_parser_is_checked_the_same_way() -> None:
    """Test each parser kind must take its word in any case, and nothing else.

    ZZOK ignores case and ZZINLINE does so with an inline flag, so both pass.
    ZZLVL takes the word in upper and lower case but not capitalised. ZZANY
    and ZZTYPED take any word, so they also take the unrelated word.
    ZZQUOTED matches quoted literals, so it never takes its word at all.
    """
    dialect = load_raw_dialect("ansi").copy_as("zzkinds")
    dialect.add(
        ZzokKeywordSegment=RegexParser("ZZOK", KeywordSegment),
        ZzinlineKeywordSegment=RegexParser(
            "(?i)zzinline", KeywordSegment, ignore_case=False
        ),
        ZzlvlKeywordSegment=RegexParser(
            "ZZLVL|zzlvl", KeywordSegment, ignore_case=False
        ),
        ZzanyKeywordSegment=RegexParser("[A-Z]+", KeywordSegment),
        ZztypedKeywordSegment=TypedParser("word", KeywordSegment),
        ZzquotedKeywordSegment=TypedParser("single_quote", KeywordSegment),
    )
    expanded = dialect.expand()
    found = _misnamed_keyword_parsers(expanded)
    message = _flat(_misnamed_keyword_parsers_message(expanded, found))

    unrelated = f"which also accepts the unrelated word {UNRELATED_WORD}"
    assert found == {
        "ZZLVL": (
            "the regex 'ZZLVL|zzlvl', which refuses Zzlvl",
            "defined in src/sqlfluff/dialects/dialect_zzkinds.py",
        ),
        "ZZANY": (
            f"the regex '[A-Z]+', {unrelated}",
            "defined in src/sqlfluff/dialects/dialect_zzkinds.py",
        ),
        "ZZTYPED": (
            f"any word token, {unrelated}",
            "defined in src/sqlfluff/dialects/dialect_zzkinds.py",
        ),
        "ZZQUOTED": (
            "any single_quote token, which refuses ZZQUOTED, zzquoted, Zzquoted",
            "defined in src/sqlfluff/dialects/dialect_zzkinds.py",
        ),
    }
    assert (
        "- ZZLVL (no status): ZzlvlKeywordSegment matches the regex "
        "'ZZLVL|zzlvl', which refuses Zzlvl, defined in" in message
    )


def test_keyword_names_taken_by_classes_are_found() -> None:
    """Test ZZCLS against a class registered under its name, used and only listed.

    Used without a status, the reference resolves to the class, so the
    missing keyword check doesn't fire; listed but unused, expand() still
    makes no parser for it. Both are found, at every status.
    """
    used = load_raw_dialect("ansi").copy_as("zzclsused")
    used.add(ZzclsKeywordSegment=_ZzclsSegment)
    _hooked(used, _ClassWordModifierSegment)
    used_found = _keyword_names_taken_by_classes(used.expand())
    statuses = {}
    for status in ("reserved", "unreserved", "unimplemented"):
        listed = load_raw_dialect("ansi").copy_as(f"zzcls{status}")
        listed.add(ZzclsKeywordSegment=_ZzclsSegment)
        lists: dict[str, list[str]] = {
            "reserved": [],
            "unreserved": [],
            "unimplemented": [],
        }
        lists[status] = ["ZZCLS"]
        _inherited(listed, "ZZCLS")
        listed.declare_keyword_sets(
            reserved=lists["reserved"],
            reserved_mode="add",
            unreserved=lists["unreserved"],
            unimplemented=lists["unimplemented"],
            future_reserved=[],
            future_reserved_mode="replace",
            unspecified_parent_keywords="unreserved",
        )
        listed_expanded = listed.expand()
        statuses[status] = _keyword_names_taken_by_classes(listed_expanded)
        assert not _unimplemented_with_own_segment(listed_expanded)
        listed_message = _flat(
            _keyword_names_taken_by_classes_message(listed_expanded, statuses[status])
        )
        assert f"- ZZCLS ({status}, no grammar uses it):" in listed_message
    message = _flat(_keyword_names_taken_by_classes_message(used.expand(), used_found))

    assert used_found == {
        "ZZCLS": (
            {("_ClassWordModifierSegment", "dialect_zzclsused")},
            "dialect_zzclsused",
        )
    }
    for status, found in statuses.items():
        expected: dict[str, tuple[set[Owner], str]] = {
            "ZZCLS": (set(), f"dialect_zzcls{status}")
        }
        assert found == expected, status
    assert (
        "- ZZCLS (no status, in zzclsused _ClassWordModifierSegment): "
        "ZzclsKeywordSegment is a class" in message
    )


def test_keyword_names_taken_by_classes_are_found_in_descendants() -> None:
    """Test that a collision declared in a parent is found in every descendant.

    The parent lists ZZCLS, whose name a class takes; the child and grandchild
    inherit both. The dialects are registered by name, so the lookup that
    names where the class was defined can follow them.
    """
    parent = load_raw_dialect("ansi").copy_as("zzclsparent")
    parent.add(ZzclsKeywordSegment=_ZzclsSegment)
    _declare(parent, unreserved=["ZZCLS"])
    child = parent.copy_as("zzclschild")
    grandchild = child.copy_as("zzclsgrandchild")

    with _registered(parent, child, grandchild):
        found = {
            dialect.name: _keyword_names_taken_by_classes(dialect.expand())
            for dialect in (parent, child, grandchild)
        }

    expected: dict[str, tuple[set[Owner], str]] = {
        "ZZCLS": (set(), "dialect_zzclsparent")
    }
    assert found == {
        "zzclsparent": expected,
        "zzclschild": expected,
        "zzclsgrandchild": expected,
    }


def test_dialect_built_in_a_test_is_not_kept_alive() -> None:
    """Test that naming where an element was defined doesn't keep a dialect alive.

    A dialect built in a test is its own raw form. If its cached lineage held
    it, the weakly keyed cache would keep it, and every dialect built in a
    test, for the whole run.
    """
    dialect = load_raw_dialect("ansi").copy_as("zzcollected")
    dialect.add(ZzNamedSegment=_ZzNamedSegment)
    assert _defining_module(dialect, "ZzNamedSegment") == "dialect_zzcollected"
    collected = weakref.ref(dialect)

    del dialect
    gc.collect()

    assert collected() is None


def test_keywords_without_a_parser_are_found() -> None:
    """Test Nothing() and a Sequence under unreserved words' names.

    ZZFOO and ZZSEQ are unreserved, so each needs a parser. ZZOFF is
    unimplemented, where Nothing() is what expand() would make anyway. Each
    kind gets its own advice: unimplemented fits a word switched off with
    Nothing(), not grammar sitting on a keyword's name.
    """
    dialect = load_raw_dialect("ansi").copy_as("zznoparser")
    dialect.add(
        ZzfooKeywordSegment=Nothing(),
        ZzseqKeywordSegment=Sequence("ZZFIRST", "ZZSECOND"),
        ZzoffKeywordSegment=Nothing(),
    )
    _declare(dialect, unreserved=["ZZFOO", "ZZSEQ"], unimplemented=["ZZOFF"])
    expanded = dialect.expand()
    found = _keywords_without_a_parser(expanded)
    message = _flat(_keywords_without_a_parser_message(expanded, found))

    assert found == {
        "ZZFOO": ("Nothing", "dialect_zznoparser"),
        "ZZSEQ": ("Sequence", "dialect_zznoparser"),
    }
    assert not _unimplemented_with_own_segment(expanded)
    assert (
        "- ZZFOO (unreserved): ZzfooKeywordSegment is a Nothing, defined in" in message
    )
    assert "declare it unimplemented as well" in message
    assert "give the grammar a name of its own" in message
    only_grammar = {"ZZSEQ": found["ZZSEQ"]}
    grammar_message = _flat(_keywords_without_a_parser_message(expanded, only_grammar))
    assert "unimplemented" not in grammar_message


class _InlineFormsSegment(BaseSegment):
    """A segment with inline parsers, a keyword one and a plain one."""

    type = "zz_hook"
    match_grammar = Sequence(
        MultiStringParser(["ZZA", "ZZB"], KeywordSegment),
        MultiStringParser(["ZZC"], CodeSegment),
    )


_InlineFormsSegment.__module__ = "sqlfluff.dialects.dialect_zzinline"


def test_keyword_parsers_accepting_unimplemented_are_found() -> None:
    """Test a named parser in a parent, an inline one, and what is left alone.

    The parent's ZzfmtKeywordSegment also accepts ZZFMTFILE. A child that
    declares ZZFMTFILE unimplemented is found, traced to the parent, and the
    parent itself isn't. ZZFMT itself is the own-segment check's case, and a
    parser making a CodeSegment (ZZC) is no keyword claim, so neither is
    reported here. The parent is registered by name, so the lookup that names
    where the parser was defined can follow it.
    """
    parent = load_raw_dialect("ansi").copy_as("zzfmtparent")
    parent.add(
        ZzfmtKeywordSegment=MultiStringParser(["ZZFMT", "ZZFMTFILE"], KeywordSegment)
    )
    _declare(parent, unreserved=["ZZFMT", "ZZFMTFILE"])
    child = parent.copy_as("zzfmtchild")
    _declare(child, unimplemented=["ZZFMTFILE"])
    own = parent.copy_as("zzfmtown")
    _declare(own, unimplemented=["ZZFMT"])
    with _registered(parent):
        child_expanded = child.expand()
        child_found = _keyword_parsers_accepting_unimplemented(child_expanded)
        child_message = _flat(
            _keyword_parsers_accepting_unimplemented_message(
                child_expanded, child_found
            )
        )
        parent_found = _keyword_parsers_accepting_unimplemented(parent.expand())
        own_expanded = own.expand()
        own_parsers = _keyword_parsers_accepting_unimplemented(own_expanded)
        own_segments = _unimplemented_with_own_segment(own_expanded)
    inline = load_raw_dialect("ansi").copy_as("zzinline")
    _hooked(inline, _InlineFormsSegment)
    _declare(_inherited(inline, "ZZB", "ZZC"), unimplemented=["ZZB", "ZZC"])
    inline_expanded = inline.expand()
    inline_found = _keyword_parsers_accepting_unimplemented(inline_expanded)
    message = _flat(
        _keyword_parsers_accepting_unimplemented_message(inline_expanded, inline_found)
    )

    assert child_found == {
        "ZZFMTFILE": {("ZzfmtKeywordSegment", "dialect_zzfmtparent")}
    }
    assert "override the parser or the grammar using it in zzfmtchild" in (
        child_message
    )
    assert "override the parser" not in message
    assert not parent_found
    assert not own_parsers
    assert own_segments
    assert inline_found == {"ZZB": {("_InlineFormsSegment", "dialect_zzinline")}}
    assert (
        "- 1 declared unimplemented here: ZZB: accepted by a keyword parser in "
        "zzinline _InlineFormsSegment" in message
    )


def test_unimplemented_with_own_segment_is_found() -> None:
    """Test the check finds a dialect's own segment and an inherited one.

    The parent defines ZzfmtKeywordSegment by hand. A child that declares
    ZZFMT unimplemented contradicts the segment it inherits, and is told how
    to drop it for itself alone; a dialect's own segment needs no such note.
    """
    own = load_raw_dialect("ansi").copy_as("zzownsegment")
    own.add(ZzownKeywordSegment=StringParser("zzown", KeywordSegment))
    _declare(_inherited(own, "ZZOWN"), unimplemented=["ZZOWN"])
    own_found = _unimplemented_with_own_segment(own.expand())
    parent = load_raw_dialect("ansi").copy_as("zzfmtparent")
    parent.add(ZzfmtKeywordSegment=StringParser("ZZFMT", KeywordSegment))
    _declare(parent, unreserved=["ZZFMT"])
    inherited = parent.copy_as("zzfmtchild")
    _declare(inherited, unimplemented=["ZZFMT"])
    with _registered(parent):
        inherited_expanded = inherited.expand()
        inherited_found = _unimplemented_with_own_segment(inherited_expanded)
        message = _flat(
            _unimplemented_with_own_segment_message(inherited_expanded, inherited_found)
        )

    assert own_found == {"ZZOWN": "dialect_zzownsegment"}
    assert inherited_found == {"ZZFMT": "dialect_zzfmtparent"}
    assert (
        "- 1 declared unimplemented here: ZZFMT: ZzfmtKeywordSegment, defined in"
        in message
    )
    assert "dialect_zzfmtparent.py" in message
    assert "replace it with Nothing() in zzfmtchild" in message
    own_message = _flat(
        _unimplemented_with_own_segment_message(own.expand(), own_found)
    )
    assert "replace it with Nothing()" not in own_message


class _AcceptsUnimplementedSegment(BaseSegment):
    """Grammar that matches an unimplemented word through a keyword parser."""

    type = "zz_accepts_unimplemented"
    match_grammar = MultiStringParser(["ZZACCEPTED"], KeywordSegment)


_AcceptsUnimplementedSegment.__module__ = "sqlfluff.dialects.dialect_zzaccepts"


def test_unused_unimplemented_words_are_info() -> None:
    """Test that an unimplemented word no grammar uses is info, not a notice.

    ZZPARENTWORD is used by the grammar the dialect inherits, so it switches
    that off and stays a notice; ZZSETTLED is used by nothing.
    """
    parent = _parent_dialect()
    dialect = _inherited(parent.copy_as("zzsettled"), "ZZSETTLED")
    _declare(dialect, unimplemented=["ZZPARENTWORD", "ZZSETTLED"])
    with _registered(parent):
        findings = _audit_findings("zzsettled", dialect.expand())
    settled = [
        f for f in findings if f.title == "Unimplemented keywords no grammar uses"
    ]

    assert [f.level for f in settled] == ["info"]
    assert "ZZSETTLED" in settled[0].message
    assert "ZZPARENTWORD" not in settled[0].message


def test_unimplemented_words_no_ancestor_has_are_info() -> None:
    """Test that excluding a word no ancestor has is listed at info, and no more.

    The exclusion switches nothing off, so it's no problem, and the dialect
    declared it, so it's no lead to follow either. ZZPARENTWORD, which the
    parent has, takes effect and isn't listed.
    """
    parent = _parent_dialect()
    dialect = parent.copy_as("zzpromise")
    _declare(dialect, unimplemented=["ZZPARENTWORD", "ZZNEVER"])
    with _registered(parent):
        findings = _audit_findings("zzpromise", dialect.expand())
    listed = [f for f in findings if f.title == "Unimplemented words no ancestor has"]

    assert [f.level for f in listed] == ["info"]
    assert "- ZZNEVER" in listed[0].message
    assert "ZZPARENTWORD" not in listed[0].message


def test_unimplemented_words_a_keyword_parser_matches_are_used() -> None:
    """Test that an unimplemented word a keyword parser matches isn't unused.

    The parser is its own warning; here it only means grammar uses the word.
    """
    dialect = load_raw_dialect("ansi").copy_as("zzaccepts")
    _hooked(dialect, _AcceptsUnimplementedSegment)
    _inherited(dialect, "ZZACCEPTED", "ZZSETTLED")
    _declare(dialect, unimplemented=["ZZACCEPTED", "ZZSETTLED"])

    assert _unused_unimplemented(dialect.expand()) == ["ZZSETTLED"]


# The tests below check the checker: each builds a dialect with one kind of
# fault and asserts it is found and explained. Without them, a gap in the walk
# would pass silently and simply check less.


class _ZzNamedSegment(BaseSegment):
    """A segment the faulty dialect has, for a Ref() to point at."""

    type = "zz_named"
    match_grammar = Nothing()


class _FaultySegment(BaseSegment):
    """A segment whose grammar has one of each fault the checker must find."""

    type = "zz_hook"
    match_grammar = Sequence(
        Ref.keyword("ZZPLAIN"),
        Ref("ZzNamedSegment", exclude=Ref.keyword("ZZEXCLUDED")),
        Sequence("ZZSELECT", terminators=[Ref.keyword("ZZTERMINATOR")]),
        Ref("ZzMissingSegment"),
        Ref.keyword("OPTIMIZER_COST"),
    )


def _hooked(dialect: Dialect, hook: type[BaseSegment]) -> Dialect:
    """Make the dialect reach a test's own segment, through no segment of its own.

    A new root matches either the dialect's real root or the hook, so all of the
    dialect's grammar stays reachable and the test names nothing inside it. A
    child keeps the hook, and replaces ZzHookSegment to change it.
    """
    real_root = dialect.root_segment_name

    class ZzRootSegment(BaseSegment):
        """The dialect's real root, or the test's hook."""

        type = "file"
        match_grammar = OneOf(Ref(real_root), Ref("ZzHookSegment"))

    dialect.add(ZzRootSegment=ZzRootSegment, ZzHookSegment=hook)
    dialect.root_segment_name = "ZzRootSegment"
    return dialect


def _declare(dialect: Dialect, mode: str = "add", **lists: list[str]) -> None:
    """Call declare_keyword_sets() with empty lists for those not given."""
    dialect.declare_keyword_sets(
        reserved=lists.get("reserved", []),
        reserved_mode=mode,
        unreserved=lists.get("unreserved", []),
        unimplemented=lists.get("unimplemented", []),
        future_reserved=lists.get("future_reserved", []),
        future_reserved_mode="replace",
        unspecified_parent_keywords="unreserved",
    )


def _inherited(dialect: Dialect, *words: str) -> Dialect:
    """Give the dialect these words, unreserved, as if its parent listed them.

    A dialect can only exclude a word an ancestor has, so a test excluding a
    word of its own invention gives it to the dialect this way first. Call it
    before _declare(), which takes the dialect's sets as what it inherited.
    """
    dialect.sets("unreserved_keywords").update(words)
    return dialect


def test_undeclared_keywords_are_the_inherited_ones_not_listed() -> None:
    """Test the undeclared set through a parent, a child and a grandchild.

    The child lists two words, so they're declared there; everything it
    inherited from the parent is undeclared, whoever decided it upstream. The
    grandchild lists nothing, so all its words are undeclared.
    """
    parent = _inherited(
        load_raw_dialect("ansi").copy_as("zzundeclaredparent"), "ZZPARENTOFF"
    )
    _declare(
        parent,
        unreserved=["ZZPARENTWORD", "ZZCHILDOFF"],
        unimplemented=["ZZPARENTOFF"],
    )
    child = parent.copy_as("zzundeclaredchild")
    _declare(child, reserved=["ZZCHILDRES"], unimplemented=["ZZCHILDOFF"])
    grandchild = child.copy_as("zzundeclaredgrandchild")
    _declare(grandchild)
    child_undeclared = _undeclared_present_keywords(child.expand())
    grandchild_expanded = grandchild.expand()

    assert not {"ZZCHILDRES", "ZZCHILDOFF"} & child_undeclared
    assert {"ZZPARENTWORD", "ZZPARENTOFF", "SELECT"} <= child_undeclared
    assert child_undeclared == _present_keywords(child) - {"ZZCHILDRES", "ZZCHILDOFF"}
    assert _undeclared_present_keywords(grandchild_expanded) == _present_keywords(
        grandchild_expanded
    )


def test_a_dialect_with_no_parent_has_no_undeclared_keywords() -> None:
    """Test that ansi, which never calls declare_keyword_sets(), owns its words."""
    assert _undeclared_present_keywords(dialect_selector("ansi")) == set()


def test_a_dialect_with_a_parent_but_no_call_declared_nothing() -> None:
    """Test that a child that never calls has every word undeclared."""
    child = load_raw_dialect("ansi").copy_as("zznocall").expand()

    assert _undeclared_present_keywords(child) == _present_keywords(child)


@pytest.mark.parametrize("dialect_name", ALL_DIALECTS)
def test_undeclared_keywords_are_present_and_not_declared(dialect_name: str) -> None:
    """Test the undeclared set on every real dialect against its definition."""
    dialect = _report_dialect(dialect_name)
    undeclared = _undeclared_present_keywords(dialect)
    declared = dialect._declared_present_keywords or frozenset()

    assert undeclared <= _present_keywords(dialect)
    assert not undeclared & declared


class _ClassWordModifierSegment(BaseSegment):
    """A segment whose grammar uses ZZCLS, whose segment name a class takes."""

    type = "zz_hook"
    match_grammar = Sequence("ZZCLS")


_ClassWordModifierSegment.__module__ = "sqlfluff.dialects.dialect_zzclsused"


def _faulty_dialect(name: str) -> Dialect:
    """An expanded ansi copy whose grammar reaches _FaultySegment."""
    dialect = load_raw_dialect("ansi").copy_as(name)
    _hooked(dialect, _FaultySegment)
    dialect.add(ZzNamedSegment=_ZzNamedSegment)
    _inherited(dialect, "OPTIMIZER_COSTS")
    _declare(dialect, reserved=["ZZSELECT"], unimplemented=["OPTIMIZER_COSTS"])
    dialect.bracket_sets("bracket_pairs").add(
        ("zz", "ZzStartSegment", "ZzEndSegment", True)
    )
    return dialect.expand()


def _ready_dialect(name: str) -> Dialect:
    """An expanded ansi copy that passes every check."""
    return load_raw_dialect("ansi").copy_as(name).expand()


def _failing_dialect(name: str) -> Dialect:
    """A _faulty_dialect that also has a warning: ZZSELECT in two statuses."""
    dialect = _faulty_dialect(name)
    dialect.sets("unreserved_keywords").add("ZZSELECT")
    return dialect


def test_checker_finds_every_kind_of_unresolved_reference() -> None:
    """Test that the walk reaches plain uses, exclude=, terminators= and brackets."""
    unresolved = _unresolved_references(_faulty_dialect("zzfaulty"))

    for name in (
        "ZzplainKeywordSegment",
        "ZzexcludedKeywordSegment",
        "ZzterminatorKeywordSegment",
        "ZzMissingSegment",
        "ZzStartSegment",
        "ZzEndSegment",
    ):
        assert name in unresolved, name


def test_checker_says_where_inherited_grammar_comes_from() -> None:
    """Test that grammar a dialect inherits sends the reader to the parent."""
    dialect = _faulty_dialect("zzchild")
    unresolved = _unresolved_references(dialect)
    keywords = {"ZZPLAIN": unresolved["ZzplainKeywordSegment"]}

    message = _missing_keywords_message(dialect, keywords)

    # _FaultySegment is defined in this test module, not in zzchild's.
    assert "- ZZPLAIN (in keyword_audit_test _FaultySegment):" in message
    assert (
        "zzchild sets its keywords in src/sqlfluff/dialects/dialect_zzchild.py."
        in message
    )


def test_checker_never_suggests_an_unimplemented_word() -> None:
    """Test that a near miss of an unimplemented word isn't offered as a fix.

    OPTIMIZER_COSTS is unimplemented here, so the dialect doesn't have it and
    "did you mean OPTIMIZER_COSTS, which zzfaulty already has" would be false.
    """
    dialect = _faulty_dialect("zzfaulty")
    unresolved = _unresolved_references(dialect)
    keywords = {"OPTIMIZER_COST": unresolved["Optimizer_costKeywordSegment"]}

    message = _missing_keywords_message(dialect, keywords)

    assert "Did you mean" not in message


def test_checker_suggests_a_close_segment_name() -> None:
    """Test that a misspelt Ref() gets a suggestion and a file to fix."""
    dialect = _faulty_dialect("zzfaulty")
    segments = {"ZzNamedSegmnt": {("SomeSegment", "dialect_zzfaulty")}}

    message = _missing_segments_message(dialect, segments)

    assert "Did you mean ZzNamedSegment?" in message
    assert "src/sqlfluff/dialects/dialect_zzfaulty.py" in message


def test_checker_finds_and_explains_an_overlap() -> None:
    """Test that a word given a second status after declaring is found."""
    dialect = load_raw_dialect("ansi").copy_as("zzoverlap")
    _declare(dialect, reserved=["ZZSELECT"], future_reserved=["ZZLATER"])
    dialect.sets("unreserved_keywords").add("ZZSELECT")
    dialect.sets("future_reserved_keywords").add("ZZSELECT")
    # A future reserved word may also be unreserved.
    dialect.sets("unreserved_keywords").add("ZZLATER")
    # Unimplemented is a present status too, so it can't join another.
    dialect.sets("unreserved_keywords").add("ZZBOTH")
    dialect.sets("unimplemented_keywords").update(["ZZBOTH", "ZZRES"])
    dialect.sets("reserved_keywords").add("ZZRES")

    overlaps = _overlaps(dialect)
    message = _flat(_overlaps_message(dialect, overlaps))
    expanded = dialect.expand()

    assert overlaps == {
        "ZZSELECT": [
            "reserved_keywords",
            "unreserved_keywords",
            "future_reserved_keywords",
        ],
        "ZZBOTH": ["unreserved_keywords", "unimplemented_keywords"],
        "ZZRES": ["reserved_keywords", "unimplemented_keywords"],
    }
    assert (
        "- ZZSELECT: reserved_keywords and unreserved_keywords and "
        "future_reserved_keywords. If the server never lets it be a name, take "
        "it out of unreserved_keywords; if it does, out of reserved_keywords. "
        "If the server reserves it now, take it out of future_reserved_keywords; "
        "if the vendor only plans to, out of reserved_keywords." in message
    )
    assert (
        "- ZZBOTH: unreserved_keywords and unimplemented_keywords. "
        "If the database has the word, take it "
        "out of unimplemented_keywords; if it doesn't, out of "
        "unreserved_keywords." in message
    )
    assert "if it doesn't, out of reserved_keywords." in message
    assert "behaves" not in message
    assert "never parses" not in message
    # The overlap is reported once, here, not again as a missing parser.
    assert not _keywords_without_a_parser(expanded)
    assert "src/sqlfluff/dialects/dialect_zzoverlap.py" in message


def test_checker_explains_a_keyword_in_the_dialects_own_grammar() -> None:
    """Test the advice for grammar the failing dialect defines itself.

    It points at the dialect's own keyword file, offers a close keyword the
    dialect really has, and doesn't offer the unimplemented route.
    """
    dialect = _faulty_dialect("zzfaulty")
    keywords = {
        "ZZSELEECT": {("SomeSegment", "dialect_zzfaulty")},
        "ZZNOTHINGLIKEIT": {("SomeSegment", "dialect_zzfaulty")},
    }

    message = _missing_keywords_message(dialect, keywords)

    assert "- ZZSELEECT (in zzfaulty SomeSegment):" in message
    assert "Did you mean ZZSELECT, which zzfaulty has?" in message
    assert "- ZZNOTHINGLIKEIT (in zzfaulty SomeSegment): no close" in message
    assert (
        "zzfaulty sets its keywords in src/sqlfluff/dialects/dialect_zzfaulty.py."
        in message
    )


def test_checker_spots_a_keyword_written_as_a_segment() -> None:
    """Test that Ref("COLUMN") is read as a keyword, not a missing segment.

    The advice must not be to define a COLUMN segment.
    """
    dialect = _faulty_dialect("zzfaulty")
    known = {"ZZSELECT": {("SomeSegment", "dialect_zzfaulty")}}
    unknown = {"ZZNOWORD": {("SomeSegment", "dialect_zzfaulty")}}

    known_message = _missing_segments_message(dialect, known)
    unknown_message = _missing_segments_message(dialect, unknown)

    assert (
        "ZZSELECT is a zzfaulty keyword, so this is probably meant to be "
        'Ref.keyword("ZZSELECT")' in known_message
    )
    assert "define ZZSELECT" not in known_message
    assert (
        "this may be a keyword written as a segment. As a keyword it would be "
        'Ref.keyword("ZZNOWORD")' in unknown_message
    )
    assert "and would need a status in zzfaulty." in unknown_message
    assert "define ZZNOWORD" not in unknown_message


def test_checker_offers_no_guess_for_an_unlike_segment_name() -> None:
    """Test that a Ref() with no close name gets no guess, only that fact."""
    dialect = _faulty_dialect("zzfaulty")
    segments = {"QqqqqqSegment": {("SomeSegment", "dialect_zzfaulty")}}

    message = _missing_segments_message(dialect, segments)

    assert "Did you mean" not in message
    assert "No segment or grammar in zzfaulty has a similar name." in message


class _OwnGrammarSegment(BaseSegment):
    """A segment that the zzown dialect defines itself, using ZZOWNWORD."""

    type = "zz_hook"
    match_grammar = Sequence(Ref.keyword("ZZOWNWORD"))


_OwnGrammarSegment.__module__ = "sqlfluff.dialects.dialect_zzown"


def test_checker_finds_an_unimplemented_word_in_own_grammar() -> None:
    """Test that unimplemented can't switch off the dialect's own grammar.

    The same word used only by inherited grammar is fine: unimplemented
    switches that grammar off. A use in own grammar is reported once, as the
    warning, not again in the notice about inherited grammar.
    """
    dialect = load_raw_dialect("ansi").copy_as("zzown")
    _hooked(dialect, _OwnGrammarSegment)
    _declare(_inherited(dialect, "ZZOWNWORD"), unimplemented=["ZZOWNWORD"])
    expanded = dialect.expand()

    found = _unimplemented_in_own_grammar(expanded)
    message = _unimplemented_in_own_grammar_message(expanded, found)

    assert found == {"ZZOWNWORD": {("_OwnGrammarSegment", "dialect_zzown")}}
    assert (
        "- 1 declared unimplemented here:\n    ZZOWNWORD: in zzown _OwnGrammarSegment"
        in message
    )
    titles = {finding.title for finding in _audit_findings("zzown", expanded)}
    assert "Unimplemented words in own grammar" in titles
    assert "Inherited grammar that stops matching" not in titles

    inherited = _faulty_dialect("zzinherits")
    assert "OPTIMIZER_COSTS" in inherited.sets("unimplemented_keywords")
    assert not _unimplemented_in_own_grammar(inherited)


class _ParentWordSegment(BaseSegment):
    """A parent's own segment, whose grammar uses ZZPARENTWORD."""

    type = "zz_hook"
    match_grammar = Sequence(Ref.keyword("ZZPARENTWORD"))


_ParentWordSegment.__module__ = "sqlfluff.dialects.dialect_zzparent"


def _parent_dialect() -> Dialect:
    """An ansi copy, zzparent, whose hook uses ZZPARENTWORD as unreserved."""
    parent = _hooked(load_raw_dialect("ansi").copy_as("zzparent"), _ParentWordSegment)
    _declare(parent, unreserved=["ZZPARENTWORD"])
    return parent


class _WrappingSegment(BaseSegment):
    """A zzwrap segment that wraps the parent's grammar and adds ZZOWNWORD."""

    type = "zz_hook"
    match_grammar = Sequence(_ParentWordSegment.match_grammar, Ref.keyword("ZZOWNWORD"))


_WrappingSegment.__module__ = "sqlfluff.dialects.dialect_zzwrap"


class _CopyingSegment(BaseSegment):
    """A zzcopy segment that copies the parent's grammar and inserts ZZOWNWORD."""

    type = "zz_hook"
    match_grammar = _ParentWordSegment.match_grammar.copy(
        insert=[Ref.keyword("ZZOWNWORD")]
    )


_CopyingSegment.__module__ = "sqlfluff.dialects.dialect_zzcopy"


def test_checker_counts_copied_parent_grammar_as_inherited() -> None:
    """Test that keywords in a .copy() of the parent's grammar are inherited."""
    parent = _parent_dialect()
    dialect = parent.copy_as("zzcopy")
    dialect.replace(ZzHookSegment=_CopyingSegment)
    _declare(
        _inherited(dialect, "ZZOWNWORD"), unimplemented=["ZZPARENTWORD", "ZZOWNWORD"]
    )

    with _registered(parent):
        found = _unimplemented_in_own_grammar(dialect.expand())

    assert set(found) == {"ZZOWNWORD"}


class _RewritingSegment(BaseSegment):
    """A zzrewrite segment that writes the parent's grammar again, by hand."""

    type = "zz_hook"
    match_grammar = Sequence(Ref.keyword("ZZPARENTWORD"))


_RewritingSegment.__module__ = "sqlfluff.dialects.dialect_zzrewrite"


def test_checker_counts_rewritten_parent_grammar_as_own() -> None:
    """Test that a keyword the dialect writes itself is its own grammar.

    The parent's segment of the same name uses ZZPARENTWORD too, but this
    grammar is the dialect's own, not a copy, so the word is its own use.
    """
    parent = _parent_dialect()
    dialect = parent.copy_as("zzrewrite")
    dialect.replace(ZzHookSegment=_RewritingSegment)
    _declare(dialect, unimplemented=["ZZPARENTWORD"])

    with _registered(parent):
        found = _unimplemented_in_own_grammar(dialect.expand())

    assert found == {"ZZPARENTWORD": {("_RewritingSegment", "dialect_zzrewrite")}}


class _RemovingSegment(BaseSegment):
    """A zzremove segment: a copy of the parent's grammar, its keyword removed."""

    type = "zz_hook"
    match_grammar = OneOf(Ref.keyword("ZZKEPT"), Ref.keyword("ZZREMOVED")).copy(
        remove=[Ref.keyword("ZZREMOVED")]
    )


_RemovingSegment.__module__ = "sqlfluff.dialects.dialect_zzremove"


def test_walk_doesnt_reach_what_a_copy_removed() -> None:
    """Test that the walk doesn't follow a copy back to its original."""
    dialect = _hooked(load_raw_dialect("ansi").copy_as("zzremove"), _RemovingSegment)
    _declare(dialect, unreserved=["ZZKEPT", "ZZREMOVED"])
    used = _keywords_used(dialect.expand())

    assert "ZZKEPT" in used
    assert "ZZREMOVED" not in used


class _CopySourceSegment(BaseSegment):
    """A zzcopysrc segment whose grammar a child copies."""

    type = "zz_hook"
    match_grammar = OneOf(
        Ref.keyword("ZZLOSTWORD"),
        StringParser("ZZPARSEDWORD", KeywordSegment),
    )


_CopySourceSegment.__module__ = "sqlfluff.dialects.dialect_zzcopysrc"


class _CopiedSourceSegment(BaseSegment):
    """A zzcopydst segment that copies zzcopysrc's grammar."""

    type = "zz_hook"
    match_grammar = _CopySourceSegment.match_grammar.copy()


_CopiedSourceSegment.__module__ = "sqlfluff.dialects.dialect_zzcopydst"


def test_findings_name_the_parent_behind_copied_grammar() -> None:
    """Test that findings on copied grammar point at the parent it came from.

    zzcopydst copies zzcopysrc's grammar. ZZLOSTWORD, which the parent
    lists, lost its status in the child, so it is grouped as lost, and
    labelled as a copy. ZZPARSEDWORD is unimplemented in the child but
    matched by the parent's parser, so the inherited-parser advice applies.
    """
    parent = _hooked(load_raw_dialect("ansi").copy_as("zzcopysrc"), _CopySourceSegment)
    _declare(parent, unreserved=["ZZLOSTWORD", "ZZPARSEDWORD"])
    child = parent.copy_as("zzcopydst")
    child.replace(ZzHookSegment=_CopiedSourceSegment)
    _declare(child, unimplemented=["ZZPARSEDWORD"])
    child.sets("unreserved_keywords").discard("ZZLOSTWORD")

    with _registered(parent):
        expanded = child.expand()
        missing = _flat(
            _missing_keywords_message(
                expanded,
                {
                    word.removesuffix("KeywordSegment").upper(): owners
                    for word, owners in _unresolved_references(expanded).items()
                    if word.endswith("KeywordSegment")
                },
            )
        )
        accepted = _keyword_parsers_accepting_unimplemented(expanded)
        accepted_message = _flat(
            _keyword_parsers_accepting_unimplemented_message(expanded, accepted)
        )

    assert "- 1 that zzcopysrc lists, lost in zzcopydst." in missing
    assert (
        "ZZLOSTWORD in zzcopydst _CopiedSourceSegment (copied from zzcopysrc "
        "_CopySourceSegment)" in missing
    )
    assert (
        "accepted by a keyword parser in zzcopydst _CopiedSourceSegment (using "
        "zzcopysrc _CopySourceSegment)" in accepted_message
    )
    assert "Some of these parsers come from a dialect zzcopydst inherits" in (
        accepted_message
    )


def test_checker_counts_wrapped_parent_grammar_as_inherited() -> None:
    """Test that parent grammar inside a dialect's own segment is inherited.

    The parent's grammar uses ZZPARENTWORD; marking it unimplemented switches
    off inherited grammar, which is allowed. ZZOWNWORD is the dialect's own,
    so marking it unimplemented is not.
    """
    parent = _parent_dialect()
    dialect = parent.copy_as("zzwrap")
    dialect.replace(ZzHookSegment=_WrappingSegment)
    _declare(
        _inherited(dialect, "ZZOWNWORD"), unimplemented=["ZZPARENTWORD", "ZZOWNWORD"]
    )

    with _registered(parent):
        found = _unimplemented_in_own_grammar(dialect.expand())

    assert set(found) == {"ZZOWNWORD"}


def test_checker_says_a_symbol_or_number_is_not_a_keyword() -> None:
    """Test the hint for a bare string in grammar that isn't a word."""
    dialect = load_raw_dialect("ansi").copy_as(
        "zzsymbol", keyword_reference_error_docs="See the zz manual."
    )
    owners = {("SomeSegment", "dialect_zzsymbol")}
    keywords = {"=": owners, "1": owners, "->": owners}

    message = _missing_keywords_message(dialect.expand(), keywords)

    assert """'=' isn't a word""" in message
    assert 'probably means Ref("EqualsSegment")' in message
    assert "'1' isn't a word" in message and "numeric literal segment" in message
    assert "'->' isn't a word" in message and "a symbol or literal segment" in message
    assert "How to look up a zzsymbol keyword: See the zz manual." in message


def test_checker_finds_keyword_list_entries_that_are_not_words() -> None:
    """Test that punctuation in keyword lists is reported, and phrases aren't."""
    parent = load_raw_dialect("ansi").copy_as("zzlistsparent")
    # A non-word in the parent's own set, so the message has to trace it there.
    parent.sets("unreserved_keywords").add("ZZ,")
    dialect = parent.copy_as("zzlists")
    _declare(
        dialect,
        reserved=["=", "ZZWITHIN ZZGROUP"],
        unreserved=["Arrow", "ZZ-PHRASE"],
    )
    with _registered(parent):
        found = _non_word_keywords(dialect)
        message = _non_word_keywords_message(dialect, found)

    assert set(found) == {"=", "ZZ,"}
    flat = _flat(message)
    assert "'=' (reserved, in zzlists's own lists)" in flat
    assert "delete it from zzlists's reserved list" in flat
    assert "'ZZ,' (unreserved, inherited from zzlistsparent)" in flat
    assert "delete it from zzlistsparent's unreserved list" in flat


class _FutureSegment(BaseSegment):
    """A segment whose grammar uses the future reserved word ZZFUTURE."""

    type = "zz_hook"
    match_grammar = Sequence(Ref.keyword("ZZFUTURE"))


def _future_dialect(name: str, also_unreserved: bool) -> Dialect:
    """An ansi copy whose grammar uses ZZFUTURE, which is future reserved."""
    dialect = load_raw_dialect("ansi").copy_as(name)
    _hooked(dialect, _FutureSegment)
    if also_unreserved:
        _declare(dialect, unreserved=["ZZFUTURE"], future_reserved=["ZZFUTURE"])
    else:
        _declare(dialect, future_reserved=["ZZFUTURE"])
    return dialect.expand()


def test_a_grammar_keyword_that_is_only_future_reserved_is_missing() -> None:
    """Test that future reserved alone doesn't make a grammar keyword resolve.

    The audit reports it as a missing keyword, says why, and lists every
    future-only word as info, so nobody is puzzled by one.
    """
    only_future = _future_dialect("zzfuture", also_unreserved=False)
    with_status = _future_dialect("zzfuture", also_unreserved=True)

    unresolved = _unresolved_references(only_future)
    message = _flat(
        _missing_keywords_message(
            only_future, {"ZZFUTURE": unresolved["ZzfutureKeywordSegment"]}
        )
    )
    findings = {f.title: f for f in _audit_findings("zzfuture", only_future)}

    assert "ZzfutureKeywordSegment" in unresolved
    assert "ZZFUTURE is only future reserved, a future status" in message
    assert "ZzfutureKeywordSegment" not in _unresolved_references(with_status)
    assert findings["Keywords only future reserved"].level == "info"
    assert "ZZFUTURE" in findings["Keywords only future reserved"].message


class _SharedUnmatchableSegment(BaseSegment):
    """A segment from another module whose grammar uses ZZWITHIN ZZGROUP."""

    type = "zz_shared_unmatchable"
    match_grammar = Sequence(Ref.keyword("ZZWITHIN ZZGROUP"))


class _UnmatchableSegment(BaseSegment):
    """A dialect's own segment whose grammar uses ZZEND-ZZEXEC as a keyword."""

    type = "zz_hook"
    match_grammar = Sequence(
        Ref.keyword("ZZEND-ZZEXEC"),
        Ref("ZzSharedUnmatchableSegment"),
        Ref.keyword("ZZ-NO-STATUS"),
    )


_UnmatchableSegment.__module__ = "sqlfluff.dialects.dialect_zzunmatchable"


def test_checker_finds_grammar_keywords_that_can_never_match() -> None:
    """Test that a keyword the lexer splits is reported, with the split.

    ZZEND-ZZEXEC has a status, so it resolves and silently never matches. ZZ-NO-STATUS has none, so the missing keyword check owns it and
    names it as several tokens instead.
    """
    dialect = load_raw_dialect("ansi").copy_as("zzunmatchable")
    _hooked(dialect, _UnmatchableSegment)
    dialect.add(ZzSharedUnmatchableSegment=_SharedUnmatchableSegment)
    _declare(dialect, unreserved=["ZZWITHIN ZZGROUP", "ZZEND-ZZEXEC"])
    expanded = dialect.expand()

    found = _unmatchable_keywords(expanded)
    message = _flat(_unmatchable_keywords_message(expanded, found))

    assert set(found) == {"ZZEND-ZZEXEC", "ZZWITHIN ZZGROUP"}
    assert (
        "'ZZEND-ZZEXEC' (unreserved, in zzunmatchable _UnmatchableSegment)" in message
    )
    assert "the lexer makes ZZEND, -, ZZEXEC of it." in message
    assert (
        "'ZZWITHIN ZZGROUP' (unreserved, in keyword_audit_test "
        "_SharedUnmatchableSegment): the lexer makes ZZWITHIN, ZZGROUP of it."
    ) in message
    assert "is several tokens to the lexer" in _not_a_word("ZZ-NO-STATUS")

    report = _audit_report_of({"zzunmatchable": expanded}).text
    assert "-- Grammar keywords that can never match (2) [warning] --" in report


def test_with_descendants_adds_children_at_any_depth() -> None:
    """Test that naming a parent dialect also checks the dialects below it."""
    assert _with_descendants(["mysql"]) == ["mysql", "doris", "mariadb", "starrocks"]
    assert _with_descendants(["tsql"]) == ["tsql"]
    assert set(_with_descendants(["ansi"])) == set(ALL_DIALECTS)


def _flat(text: str) -> str:
    """Text with every run of whitespace as one space, to match across wraps."""
    return " ".join(text.split())


def test_audit_report_covers_passing_and_failing_dialects() -> None:
    """Test that the report answers for a passing and a failing dialect."""
    dialects = {
        "zzclean": _ready_dialect("zzclean"),
        "zzfailing": _failing_dialect("zzfailing"),
    }
    report = _audit_report_of(dialects).text

    assert "== zzclean ==" in report
    assert "  No errors or warnings." in report
    assert "== zzfailing ==" in report
    assert "ZZPLAIN (in keyword_audit_test _FaultySegment" in report
    assert "zzclean    PASS  0 errors, 0 warnings, " in report
    assert re.search(r"zzclean    PASS  [^\n]* \d+ info\b", report)
    assert re.search(r"zzfailing  FAIL  \d+ errors?, \d+ warnings?", report)


def test_audit_report_covers_segments_and_overlaps() -> None:
    """Test the report's other parts on a broken dialect."""
    broken = _faulty_dialect("zzbroken")
    broken.sets("unreserved_keywords").add("ZZSELECT")
    # _FaultySegment isn't zzbroken's own grammar, so this is inherited use.
    broken.sets("unimplemented_keywords").add("ZZTERMINATOR")
    broken.sets("unreserved_keywords").add("ZZ,")
    report = _audit_report_of({"zzbroken": broken}, level="notice").text

    flat = _flat(report)

    assert "refers to segments or grammars that don't exist" in flat
    assert "two statuses that can't go together" in flat
    assert "-- Inherited grammar that stops matching (1) [notice] --" in report
    assert (
        "* 1 unimplemented here, set directly rather than declared:\n"
        "      ZZTERMINATOR: in keyword_audit_test _FaultySegment" in report
    )
    assert "-- Keyword list entries that aren't words (1) [warning] --" in report


def test_audit_report_shows_a_dialect_its_pytest_failures() -> None:
    """Test that a broken dialect gets the messages pytest gives it."""
    broken = _faulty_dialect("zzbroken")
    broken.sets("unreserved_keywords").add("ZZSELECT")
    own = load_raw_dialect("ansi").copy_as("zzown")
    _hooked(own, _OwnGrammarSegment)
    _declare(_inherited(own, "ZZOWNWORD"), unimplemented=["ZZOWNWORD"])

    result = _audit_report_of({"zzbroken": broken, "zzown": own.expand()})
    report = result.text
    flat = _flat(report)

    assert result.failed
    assert report.startswith("*** FAIL *** 2 of 2 dialects have errors")

    assert "== zzbroken ==" in report
    assert "These words have two statuses that can't go together in" in flat
    assert "== zzown ==" in report
    assert (
        "* 1 declared unimplemented here:\n      ZZOWNWORD: in zzown _OwnGrammarSegment"
        in report
    )


def test_checker_says_when_a_lower_dialect_dropped_a_keyword() -> None:
    """Test the advice when the grammar's own dialect already lists the word.

    The word got lost lower down, when a dialect replaced its keyword lists,
    so the fix belongs in the failing dialect, not in the parent.
    """
    child = load_raw_dialect("ansi").copy_as("zzdropped")
    child.sets("unreserved_keywords").clear()
    expanded = child.expand()
    unresolved = _unresolved_references(expanded)
    keywords = {
        name[: -len("KeywordSegment")].upper(): owners
        for name, owners in unresolved.items()
        if name.endswith("KeywordSegment")
        and any(module == "dialect_ansi" for _, module in owners)
    }
    word = sorted(keywords)[0]

    message = _missing_keywords_message(expanded, {word: keywords[word]})

    assert "- 1 that ansi lists, lost in zzdropped." in message
    assert f"    {word}  in " in message


def test_audit_report_lists_unused_keywords_as_info() -> None:
    """Test that unused keywords are an inventory, shown only at info level."""
    dialect = load_raw_dialect("ansi").copy_as("zzunused")
    dialect.sets("unreserved_keywords").add("ZZNOGRAMMAR")
    sibling = load_raw_dialect("ansi").copy_as("zzsibling")
    dialects = {"zzunused": dialect.expand(), "zzsibling": sibling.expand()}
    shown = _audit_report_of(dialects, level="info").text
    hidden = _audit_report_of(dialects, level="notice").text
    alone = _audit_report_of({"zzunused": dialects["zzunused"]}, level="info").text

    assert "-- Unreserved keywords no grammar uses (" in shown
    assert re.search(r"no grammar uses \(\d+ of \d+\) \[info\] --", shown)
    assert re.search(
        r"\* \d+ unreserved in ansi, and not declared with a present status here:",
        shown,
    )
    assert (
        "* 1 unreserved here, set directly rather than declared:\n      ZZNOGRAMMAR"
        in shown
    )
    assert re.search(
        r"== Reserved or unreserved keywords no grammar in these 2 dialects uses "
        r"\(\d+\) \[info\]",
        shown,
    )
    assert re.search(r"\* the dialects:\n +zzsibling zzunused\n", shown)
    assert "no grammar in these" not in alone
    assert "These are unreserved and do not change parsing" in _flat(shown)
    assert "Unreserved keywords no grammar uses (" not in hidden
    assert re.search(
        r"\nInfo not shown \(\d+\)\. Show them with --level info:\n  \d", hidden
    )


class _ParserWordsSegment(BaseSegment):
    """Grammar that matches words through parsers, with no keyword reference."""

    type = "zz_parser_words"
    match_grammar = OneOf(
        StringParser("ZZPARSED", KeywordSegment),
        MultiStringParser(["ZZMULTI"], KeywordSegment),
        StringParser("ZZNOTKEYWORD", CodeSegment),
    )


_ParserWordsSegment.__module__ = "sqlfluff.dialects.dialect_zzparserwords"


def test_words_a_keyword_parser_matches_are_used() -> None:
    """Test that a word grammar matches through a keyword parser counts as used.

    ZZPARSED and ZZMULTI are matched by parsers that make keywords, so they
    are used. ZZNOTKEYWORD's parser makes a plain segment, so its word isn't
    used as a keyword, and ZZUNREACHED's parser is one no grammar reaches.
    """
    dialect = load_raw_dialect("ansi").copy_as("zzparserwords")
    _hooked(dialect, _ParserWordsSegment)
    dialect.add(ZzunreachedGrammar=StringParser("ZZUNREACHED", KeywordSegment))
    words = ["ZZPARSED", "ZZMULTI", "ZZNOTKEYWORD", "ZZUNREACHED"]
    _declare(dialect, unreserved=words)
    expanded = dialect.expand()

    used = _keywords_used(expanded)
    finding = _unused_finding("zzparserwords", expanded)

    assert {"ZZPARSED", "ZZMULTI"} <= used
    assert not {"ZZNOTKEYWORD", "ZZUNREACHED"} & used
    assert finding is not None
    message = _flat(finding.message)
    assert "ZZNOTKEYWORD" in message
    assert "ZZUNREACHED" in message
    assert "ZZPARSED" not in message
    assert "ZZMULTI" not in message


def test_status_origins_say_where_each_status_came_from() -> None:
    """Test each origin a word's status can have, on a parent and two children.

    zzorigins keeps the parent's unlisted words unreserved; zzoriginsoff
    makes them unimplemented. Both replace the parent's reserved words.
    """
    parent = _inherited(load_raw_dialect("ansi").copy_as("zzoriginsparent"), "ZZPOFF")
    _declare(
        parent,
        reserved=["ZZPRES", "ZZPFUT"],
        unreserved=["ZZPUNRES"],
        unimplemented=["ZZPOFF"],
    )
    child = parent.copy_as("zzorigins")
    _declare(
        child,
        mode="replace",
        unreserved=["ZZOWN"],
        future_reserved=["ZZPFUT"],
    )
    child.sets("unreserved_keywords").add("ZZBYHAND")
    off = _inherited(parent.copy_as("zzoriginsoff"), "ZZOWNOFF")
    off.declare_keyword_sets(
        reserved=[],
        reserved_mode="replace",
        unreserved=[],
        unimplemented=["ZZOWNOFF"],
        future_reserved=[],
        future_reserved_mode="replace",
        unspecified_parent_keywords="unimplemented",
    )

    with _registered(parent):
        unreserved = _status_origins(
            child,
            ["ZZOWN", "ZZPUNRES", "ZZPRES", "ZZPFUT", "ZZBYHAND"],
            "unreserved_keywords",
        )
        unimplemented = _status_origins(
            off, ["ZZOWNOFF", "ZZPOFF", "ZZPUNRES"], "unimplemented_keywords"
        )
        ansi = _status_origins(
            load_raw_dialect("ansi"), ["SELECT"], "reserved_keywords"
        )

    assert unreserved == {
        "ZZOWN": (_Origin.DECLARED, "declared unreserved here"),
        "ZZPUNRES": (
            _Origin.SAME_IN_PARENT,
            "unreserved in zzoriginsparent, and not declared with a present "
            "status here",
        ),
        "ZZPRES": (
            _Origin.RESERVED_MODE_REPLACE,
            "reserved in zzoriginsparent, and unreserved here because of "
            'reserved_mode="replace"',
        ),
        "ZZPFUT": (
            _Origin.LISTED_ONLY_FUTURE,
            "reserved in zzoriginsparent, and listed here only as future "
            "reserved, so unreserved now",
        ),
        "ZZBYHAND": (
            _Origin.SET_DIRECTLY,
            "unreserved here, set directly rather than declared",
        ),
    }
    assert unimplemented == {
        "ZZOWNOFF": (_Origin.DECLARED, "declared unimplemented here"),
        "ZZPOFF": (
            _Origin.SAME_IN_PARENT,
            "unimplemented in zzoriginsparent, and not declared with a present "
            "status here",
        ),
        "ZZPUNRES": (
            _Origin.UNSPECIFIED_UNIMPLEMENTED,
            'unimplemented because of unspecified_parent_keywords="unimplemented"',
        ),
    }
    assert ansi == {"SELECT": (_Origin.DECLARED, "declared reserved here")}


class _InheritedUseSegment(BaseSegment):
    """Parent grammar that uses ZZPARENTUSED and ZZPARENTRES."""

    type = "zz_inherited_use"
    match_grammar = Sequence(Ref.keyword("ZZPARENTUSED"), Ref.keyword("ZZPARENTRES"))


_InheritedUseSegment.__module__ = "sqlfluff.dialects.dialect_zzuseparent"


def test_inherited_keywords_grammar_uses_are_listed_by_status() -> None:
    """Test the info finding and the tally for undeclared words grammar uses.

    zzusechild inherits ZZPARENTUSED (unreserved) and ZZPARENTRES (reserved)
    and lists neither; it declares ZZPARENTUNUSED, so that one isn't listed. It
    also inherits ansi's words through the parent, undeclared.
    """
    parent = _hooked(
        load_raw_dialect("ansi").copy_as("zzuseparent"), _InheritedUseSegment
    )
    _declare(
        parent, reserved=["ZZPARENTRES"], unreserved=["ZZPARENTUSED", "ZZPARENTUNUSED"]
    )
    child = parent.copy_as("zzusechild")
    _declare(child, unreserved=["ZZPARENTUNUSED"])

    with _registered(parent):
        expanded = child.expand()
        found = _undeclared_used_keywords(expanded)
        report = _audit_report_of({"zzusechild": expanded}, level="info").text
        hidden = _audit_report_of({"zzusechild": expanded}).text

    assert "ZZPARENTUSED" in found["unreserved_keywords"]
    assert "ZZPARENTUNUSED" not in found["unreserved_keywords"]
    assert "ZZPARENTRES" in found["reserved_keywords"]
    assert (
        "-- Inherited keywords grammar uses, not declared with a present status "
        "here (" in report
    )
    assert re.search(
        r"\* \d+ reserved in zzuseparent, and not declared with a present status "
        r"here:",
        report,
    )
    assert re.search(
        r"\* \d+ unreserved in zzuseparent, and not declared with a present "
        r"status here:",
        report,
    )
    # Each word says where grammar uses it, not the word's own parser.
    assert "ZZPARENTUSED: in zzuseparent _InheritedUseSegment" in report
    assert "ZzparentusedKeywordSegment" not in report
    assert re.search(
        r"\d+ inherited keyword\(s\) kept from zzuseparent without being "
        r"declared here\. Grammar uses \d+ of them\.",
        _flat(report),
    )
    assert "--level info lists them." not in _flat(report)
    assert "of them. --level info lists them." in _flat(hidden)


def test_segments_by_dialect_groups_each_dialects_segments() -> None:
    """Test that segments are grouped under the dialect that defines them."""
    owners = {
        ("FromClauseSegment", "dialect_ansi"),
        ("AlterOperatorStatementSegment", "dialect_postgres"),
        ("AccessSchemaPluralObjectSegment", "dialect_ansi"),
    }

    assert _segments_by_dialect(owners) == (
        "ansi AccessSchemaPluralObjectSegment, FromClauseSegment; in "
        "postgres AlterOperatorStatementSegment"
    )


def test_tally_counts_what_unspecified_parent_keywords_made_unimplemented() -> None:
    """Test that the tally counts the flag's words apart from the others.

    zzflagged makes every unlisted inherited keyword unimplemented, so all
    its undeclared words are the flag's. zzunflagged keeps them, so none are.
    """
    parent = load_raw_dialect("ansi").copy_as("zzflagparent")
    _declare(parent, unreserved=["ZZPARENTWORD"])
    flagged = parent.copy_as("zzflagged")
    flagged.declare_keyword_sets(
        reserved=[],
        reserved_mode="replace",
        unreserved=[],
        unimplemented=[],
        future_reserved=[],
        future_reserved_mode="replace",
        unspecified_parent_keywords="unimplemented",
    )
    unflagged = parent.copy_as("zzunflagged")
    _declare(unflagged)

    with _registered(parent):
        flagged_tally = _undeclared_tally(flagged.expand(), info_shown=True)
        unflagged_tally = _undeclared_tally(unflagged.expand(), info_shown=True)

    assert len(flagged_tally) == 1
    assert re.fullmatch(
        r"\d+ inherited keyword\(s\) made unimplemented by "
        r'unspecified_parent_keywords="unimplemented"\. '
        r"Grammar uses \d+ of them\.",
        flagged_tally[0],
    )
    assert not any("unspecified_parent_keywords" in line for line in unflagged_tally)
    assert any(
        "inherited keyword(s) kept from zzflagparent without being declared here."
        in line
        for line in unflagged_tally
    )


def test_unused_findings_are_absent_when_everything_is_used() -> None:
    """Test that a dialect whose keywords are all used has no unused notice."""
    dialect = load_raw_dialect("ansi").copy_as("zzallused").expand()
    used = _keywords_used(dialect)
    dialect.sets("unreserved_keywords").intersection_update(used)

    assert _unused_finding("zzallused", dialect) is None
    assert _never_used_finding({}) is None


def test_audit_report_at_error_level_still_mentions_warnings() -> None:
    """Test that hiding warnings never makes a failing dialect look clean."""
    report = _audit_report_of(
        {"zzfailing": _failing_dialect("zzfailing")}, level="error"
    ).text
    flat = _flat(report)

    assert "[error]" in report
    assert "[warning]" not in report
    assert "The audit would also fail on" in flat
    assert "Warnings not shown (" in flat
    assert "Show them with --level warning:" in flat
    assert "Info not shown (" in flat
    # Each hidden level is its own block, a blank line before the next.
    assert re.search(r"\n  \d[^\n]*\n\nInfo not shown \(", report)


def test_audit_report_reads_real_dialects_by_name() -> None:
    """Test the by-name entry point the command line uses.

    Only the shape is checked, so no dialect has to be in any state for it.
    """
    report = _audit_report(["ansi"], level="info").text

    assert "== ansi =" in report
    assert re.search(r"\*\*\* (PASS|FAIL) \*\*\*", report)


def test_audit_verdict_judges_what_was_asked() -> None:
    """Test the verdict on one named dialect, and on all of them."""
    clean = {"zzclean": _ready_dialect("zzclean")}
    tidy = {"zztidy": _ready_dialect("zztidy")}
    failing = {"zzfailing": _failing_dialect("zzfailing")}
    one = _audit_report_of(clean, named=frozenset({"zzclean"}))
    named_failing = _audit_report_of(failing, named=frozenset({"zzfailing"}))
    passing = _audit_report_of(clean | tidy)
    everything = _audit_report_of(clean | failing)

    assert not one.failed
    assert one.text.startswith("*** PASS *** zzclean has no errors or warnings.")
    assert one.text.rstrip().endswith("*** PASS *** zzclean has no errors or warnings.")
    assert named_failing.failed
    assert named_failing.text.startswith("*** FAIL *** zzfailing (")
    assert not passing.failed
    assert passing.text.startswith("*** PASS *** the 2 dialects have no errors")
    assert everything.failed
    assert everything.text.startswith(
        "*** FAIL *** 1 of 2 dialects has errors or warnings: zzfailing ("
    )


def test_audit_verdict_counts_several_named_dialects() -> None:
    """Test the wording when several named dialects pass or one fails."""
    clean = {"zzclean": _ready_dialect("zzclean"), "zztidy": _ready_dialect("zztidy")}
    failing = {"zzfailing": _failing_dialect("zzfailing")}
    passing = _audit_report_of(clean, named=frozenset(clean))
    mixed = _audit_report_of(
        {"zzclean": clean["zzclean"]} | failing,
        named=frozenset({"zzclean", "zzfailing"}),
    )

    assert passing.text.startswith("*** PASS *** the 2 named dialects have no")
    assert mixed.text.startswith("*** FAIL *** 1 of 2 named dialects has errors")


def test_audit_verdict_counts_descendants() -> None:
    """Test that a named parent fails when a child fails.

    The report holds the named dialect and its descendants; zzfailing stands
    in for a child.
    """
    clean = {"zzclean": _ready_dialect("zzclean")}
    failing = {"zzfailing": _failing_dialect("zzfailing")}
    required_child = _audit_report_of(clean | failing, named=frozenset({"zzclean"}))

    assert required_child.failed
    assert _flat(required_child.text).startswith(
        "*** FAIL *** 1 of 2 dialects checked (zzclean and the 1 dialect(s) "
        "that inherit from it) has errors or warnings: zzfailing ("
    )


def test_parse_args_reads_names_and_level() -> None:
    """Test the command line: dialect names, --level, and their errors."""
    assert _parse_args([]) == ([], "warning", True)
    assert _parse_args(["mysql", "--level", "notice"]) == (["mysql"], "notice", True)
    assert _parse_args(["--level=error", "tsql"]) == (["tsql"], "error", True)
    assert _parse_args(["--no-children", "mysql"]) == (["mysql"], "warning", False)
    with pytest.raises(SystemExit, match="--level takes one of"):
        _parse_args(["--level", "loud"])
    with pytest.raises(SystemExit, match="--level takes one of"):
        _parse_args(["--level=loud"])
    with pytest.raises(SystemExit, match="Unknown dialect"):
        _parse_args(["tsq"])
    with pytest.raises(SystemExit, match="--no-children needs dialect names"):
        _parse_args(["--no-children"])


def test_audit_report_without_children_still_judges_them() -> None:
    """Test --no-children: a child gets no section, but still decides."""
    dialects = {
        "zzclean": _ready_dialect("zzclean"),
        "zzfailing": _failing_dialect("zzfailing"),
    }
    report = _audit_report_of(
        dialects, named=frozenset({"zzclean"}), show_children=False
    )
    flat = _flat(report.text)

    assert report.failed
    assert "== zzclean ==" in flat
    assert "== zzfailing" not in flat
    assert "Not shown (--no-children): zzfailing." in flat
    assert "zzfailing FAIL" in flat
    assert "Add --no-children" not in flat


def test_audit_report_with_children_says_how_to_hide_them() -> None:
    """Test that a long report showing children ends with how to hide them.

    Only at notice and info, where the children's sections are long.
    """
    dialects = {
        "zzclean": _ready_dialect("zzclean"),
        "zztidy": _ready_dialect("zztidy"),
    }
    with_children = _flat(
        _audit_report_of(dialects, "info", named=frozenset({"zzclean"})).text
    )
    at_warning = _flat(_audit_report_of(dialects, named=frozenset({"zzclean"})).text)
    leaf = _flat(
        _audit_report_of(
            {"zzclean": dialects["zzclean"]}, "info", named=frozenset({"zzclean"})
        ).text
    )
    everything = _flat(_audit_report_of(dialects, "info").text)

    assert (
        "This report includes 1 dialect(s) that inherit from zzclean. "
        "Add --no-children to see only the named ones"
    ) in with_children
    assert "--no-children" not in at_warning
    assert "--no-children" not in leaf
    assert "--no-children" not in everything


def test_verdict_colour_only_on_a_terminal() -> None:
    """Test that colour is added on a terminal and nowhere else."""

    class _Terminal:
        def isatty(self) -> bool:
            return True

    assert _use_colour(_Terminal(), {})
    assert not _use_colour(_Terminal(), {"NO_COLOR": "1"})
    assert not _use_colour(object(), {})
    coloured = _coloured("*** FAIL *** x\n*** PASS *** y")
    assert "\033[1;31m*** FAIL ***\033[0m x" in coloured
    assert "\033[1;32m*** PASS ***\033[0m y" in coloured


def test_copied_from_follows_each_copy_back() -> None:
    """Test that a copy, and the grammar copied inside it, link back.

    copy() copies the nested Sequence too, and that inner copy is what the
    audit usually holds when it asks where some grammar came from, so it must
    link back as well. Grammar nobody copied links to nothing.
    """
    original = Sequence(Ref.keyword("FOO"), Sequence(Ref.keyword("BAR")))
    copied = original.copy()

    assert _copied_from(copied) is original
    assert _copied_from(copied._elements[1]) is original._elements[1]
    assert _copied_from(original) is None


def test_copied_from_refuses_when_a_dialect_loaded_first() -> None:
    """Test that a dialect loaded before recording makes _copied_from() refuse.

    That dialect's copies went unrecorded, so "nothing copied it" could be
    wrong and the audit would blame a dialect for its parent's grammar. It
    must refuse, and name the dialect that loaded too early. This needs a
    fresh process, because the test suite records from the start.
    """
    script = (
        "import sqlfluff.dialects.dialect_ansi\n"
        "from sqlfluff.core.parser.grammar import Sequence\n"
        "from utils.keyword_audit import _copied_from, record_grammar_copies\n"
        "record_grammar_copies()\n"
        "try:\n"
        "    _copied_from(Sequence('FOO'))\n"
        "except RuntimeError as error:\n"
        "    print(error)\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", script],
        capture_output=True,
        text=True,
        check=True,
        # The repo root, so the script can import utils.
        cwd=Path(__file__).parents[2],
    )
    assert "sqlfluff.dialects.dialect_ansi" in result.stdout
