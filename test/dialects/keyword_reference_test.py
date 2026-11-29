"""Keyword and reference checks for the dialects, and how to set up keywords.

How to set up a dialect's keywords
==================================

Every keyword has a present status: reserved (never a name), unreserved (a
keyword that can also be a name), or unimplemented (the dialect's server
doesn't have it). These don't overlap. Future reserved is a future status that
can go with unreserved or unimplemented, or stand alone. Alone it says nothing
about what parses today: the word has no present status. A dialect sets its
statuses with one call to declare_keyword_sets() (see its docstring in
src/sqlfluff/core/dialects/base.py). A word the grammar uses with no present
status crashes the parser.

The essentials:

You get these almost for free by using declare_keyword_sets(), and the audit
tests lock them in for every dialect, in CI.

1. Get the reserved keywords from the docs, or better, from the server's own
   grammar or keyword table: docs can be wrong. Pass them as reserved=, with
   reserved_mode="replace", so the list is exhaustive and any reserved word
   you inherit and don't list becomes unreserved (or unimplemented with
   unspecified_parent_keywords="unimplemented": see step 2).

2. Get the unreserved keywords the same way and pass them as unreserved=.
   Also add any words sqlfluff's grammar needs that aren't in the docs.
   Postgres manages this well internally (dialect_postgres_keywords.py), but
   other ways are fine; it's up to the dialect.

   Too many unreserved words costs little: RF04 flags aliases named after
   them, and RF06 (only with prefer_quoted_keywords) treats them as keywords.
   Both may flag names they arguably shouldn't.

   unspecified_parent_keywords decides what happens to inherited keywords you
   don't list. If your dialect follows its parent closely, pass "unreserved":
   words you don't list are likely ones your server shares with its parent but
   doesn't publish. If your dialect only borrows its parent's syntax, and your
   lists are complete for the server, "unimplemented" (with
   reserved_mode="replace") is probably right, and those words become
   unimplemented. Then do step 4, and list any word the server uses that its
   published list leaves out. Don't pass "unimplemented" only to quiet RF04:
   it switches off inherited grammar that uses those words, which the server
   may actually support.

This is a good place to stop. You never have to do step 3 or later, but if you
want RF04 cleaned up, or you know for sure your server doesn't use a word, do
step 3 too.

Optional:

3. When the docs, or anything else you know about this server, show that it
   doesn't implement a word, pass it in unimplemented=. That does two things:
   if the parent dialect adds grammar that uses the word, that grammar won't
   match in your dialect, and RF04 is more accurate. Only do this with
   evidence. A word missing from a vendor's grammar file isn't enough on its
   own: the server may still accept it as a plain identifier.

Even more optional:

4. Run ``python test/dialects/keyword_reference_test.py <dialect> --level
   notice`` to see the inherited grammar your unimplemented words switch off.
   If you picked those words correctly, every entry is right. If you didn't,
   this finds grammar support that a wrong choice is hiding. Check each one:

   - If your server supports it, list the word in unreserved= or
     reserved=, and take it out of unimplemented= if it's there.
   - If it doesn't, you can override that grammar in your own dialect, with
     Nothing() or with a copy of the parent's grammar minus the parts your
     server lacks, so anyone reading the code later can see it was on
     purpose. The word then drops off the notice list, which makes the next
     audit easy after the parent dialect (usually ansi) changes.

5. Update your keyword lists from the server's docs or source at least every
   few years, to keep the dialect current. Remember, the server may use words
   that aren't in its published list, and sqlfluff needs some of them to parse
   correctly, so don't remove a word without checking whether the server uses
   it anyway. sqlfluff doesn't always implement all of a server's grammar, so
   a word no sqlfluff grammar uses can still be one the server has.

   To look for syntax sqlfluff may not parse yet, run --level info
   <dialect>. Words listed only in your dialect's keywords that no grammar
   uses are leads, not a to-do list. One may be syntax sqlfluff is missing,
   a function name the generic function rule already parses, or something
   else. Investigate each against the server's docs, and against how
   sqlfluff parses it today, before changing grammar or keyword lists.

To make the above work, the audit can't encourage dialects to remove words
from unimplemented if the dialect's grammar doesn't use them. A dialect that
has really researched a word may have overridden the grammar that needed it
with Nothing(), or with a custom version of the parent's minus the unsupported
parts; then no grammar uses the word, and that's correct. db2's NATURAL is an
example. Few dialects will get that far, and none has to.

If you have to guess to stop a crash, as clickhouse and db2 do, say so in a
comment at the call. The lists are not always up to date, and may need help.

Why declare_keyword_sets():

1. When a parent dialect adds a keyword, it never crashes a child with a
   missing ref, and a poorly kept child puts no burden on whoever adds the
   feature. To see where a keyword isn't supported, run the audit with
   --level notice or --level info.
2. It gives every dialect a clear path toward better keyword lists, without
   making that work the price of not crashing.

What this file checks
=====================

Every dialect is held to these rules, checked on its final keyword sets however
it built them:

- No word has two statuses that exclude each other: reserved and unreserved,
  unimplemented and either of those, or reserved and future reserved.
- Every keyword and reference its grammar can reach resolves: keywords,
  segments, bracket pairs, and those inside a Ref's exclude= and terminators=.
  One that doesn't crashes the parser on any statement that reaches the rule
  using it, even when the statement doesn't contain the word. A word that is
  only future reserved doesn't resolve: it has no present status.
- Its keyword lists hold only words, or words joined by - or a space.
- Its own grammar doesn't use its unimplemented words.
- Every keyword its grammar uses is one token to its lexer, so it can match.
- A parser registered as <Word>KeywordSegment matches WORD (it may match
  other forms too).
- A reserved or unreserved word's <Word>KeywordSegment is a parser, not
  Nothing() or other grammar put there by hand.
- An unimplemented word has no hand-made matcher under its name, and no
  parser that makes a KeywordSegment accepts it.
- No keyword's <Word>KeywordSegment name is taken by a segment class. This one
  is an error: grammar using such a keyword crashes the parser.

The failure messages are written for someone who has never touched the
dialect, usually because they changed its parent: each says what is wrong,
where, and what has to become true. The tests at the end check the checker
itself, so that a gap in it fails rather than quietly checking less.

The report
==========

Run this file directly, ``python test/dialects/keyword_reference_test.py``, for
a report, which ends in PASS or FAIL and exits 1 on FAIL. Passing means nothing
crashes and no check fails, not that the keyword lists are right. It shows
what these checks find in each dialect: errors and warnings are the failures
pytest would show. As notices, it also lists
inherited grammar that unimplemented words switch off; as info, the keywords no
grammar uses, inherited keywords grammar uses that the dialect didn't declare,
and words that are only future reserved. --level error,
warning, notice or info sets how much is shown. Name dialects as arguments to
report on just those and the dialects that inherit from them, as the parser's
"not found in the ... dialect" errors suggest. The verdict then counts those
descendants too; --no-children leaves their sections out, but they still count.
"""

import contextlib
import functools
import gc
import inspect
import os
import re
import signal
import sys
import textwrap
import weakref
from collections.abc import Iterator, Mapping
from difflib import get_close_matches
from enum import IntEnum
from typing import NamedTuple, Optional, Union
from weakref import WeakKeyDictionary

import pytest

from sqlfluff.core.dialects import (
    dialect_readout,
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
    StringParser,
)
from sqlfluff.core.parser.grammar.anyof import OneOf
from sqlfluff.core.parser.grammar.base import BaseGrammar, Nothing, Ref
from sqlfluff.core.parser.grammar.sequence import Sequence
from sqlfluff.core.parser.lexer import PyLexer

ALL_DIALECTS = sorted(info.label for info in dialect_readout())

# What a missing keyword does, said wherever one is reported.
CRASH_EFFECT = (
    "Any statement that reaches that grammar crashes the parser, and the whole "
    "file is dropped from the output, even when the statement doesn't contain "
    "the word."
)

DIALECTS_DIR = "src/sqlfluff/dialects"

# A segment that uses an unresolved reference: (class name, dialect module).
Owner = tuple[str, str]


def _is_grammar_node(item: object) -> bool:
    """Whether item is a grammar element or a segment class to walk into."""
    if inspect.isclass(item):
        return issubclass(item, BaseSegment)
    if isinstance(item, (str, bytes, int, float, bool)) or item is None:
        return False
    return callable(getattr(item, "match", None)) and callable(
        getattr(item, "simple", None)
    )


def _grammar_children(node: object) -> Iterator[object]:
    """The grammar elements and segment classes directly inside node."""
    if inspect.isclass(node):
        match_grammar = getattr(node, "match_grammar", None)
        if match_grammar is not None:
            yield match_grammar
        return
    for attribute, value in vars(node).items():
        # The grammar a copy was made from isn't inside it: following it
        # would reach what the copy's remove= took out.
        if attribute == "_copied_from":
            continue
        if isinstance(value, (list, tuple, set, frozenset)):
            items = value
        else:
            items = [value]
        for item in items:
            if _is_grammar_node(item):
                yield item


def _owner(segment: type) -> Owner:
    """A segment's class name and the dialect module that defines it.

    A failure in one dialect often comes from grammar it inherits, so the
    module says where the fix belongs.
    """
    return segment.__name__, segment.__module__.rsplit(".", 1)[-1]


def _defining_module(dialect: Dialect, element_name: str) -> str:
    """The dialect module where a named library element was first defined.

    Dialects inherit their parent's library as is, so the defining dialect is
    the furthest ancestor still holding the very same object.
    """
    current, ancestors = _lineage(dialect)
    element = current._library.get(element_name)
    for parent in ancestors:
        if parent._library.get(element_name) is not element:
            break
        current = parent
    return f"dialect_{current.name}"


class _Lineage(NamedTuple):
    """A dialect's raw form, as loaded by name, and its ancestors, nearest first.

    raw is None for a dialect built in a test, which isn't loadable by name
    and so is its own raw form. It isn't stored then: _LINEAGES holds its
    values strongly, so a value holding its own key would keep that dialect
    alive for good.
    """

    raw: Optional[Dialect]
    ancestors: list[Dialect]


# Dialects built by tests, found by name the way real ones are. The checks
# look a dialect's parent up by name, so a test's own parent has to be
# findable.
_TEST_DIALECTS: dict[str, Dialect] = {}


def _raw_dialect(name: str) -> Dialect:
    """A dialect by name as it is before expand(): a test's own, or a real one."""
    made = _TEST_DIALECTS.get(name)
    if made is not None:
        return made
    return load_raw_dialect(name)


@contextlib.contextmanager
def _registered(*dialects: Dialect) -> Iterator[None]:
    """Make these test-built dialects findable by name, for a while."""
    for dialect in dialects:
        _TEST_DIALECTS[dialect.name] = dialect
    try:
        yield
    finally:
        for dialect in dialects:
            del _TEST_DIALECTS[dialect.name]


# One lineage per dialect object. load_raw_dialect() rescans the dialect's
# module each time it is called, and the checks name where elements were
# defined tens of thousands of times, so loading the ancestors once per
# dialect is most of what keeps the audit quick. Keyed weakly, like _WALKS.
_LINEAGES: "WeakKeyDictionary[Dialect, _Lineage]" = WeakKeyDictionary()


def _lineage(dialect: Dialect) -> tuple[Dialect, list[Dialect]]:
    """The raw dialect and its ancestors, nearest first, loaded once.

    A dialect built in a test isn't loadable by name, so the lineage starts
    from it as given.
    """
    cached = _LINEAGES.get(dialect)
    if cached is None:
        try:
            raw: Optional[Dialect] = _raw_dialect(dialect.name)
        except KeyError:
            raw = None
        current = dialect if raw is None else raw
        ancestors = []
        while current.inherits_from:
            current = _raw_dialect(current.inherits_from)
            ancestors.append(current)
        cached = _Lineage(raw, ancestors)
        _LINEAGES[dialect] = cached
    start = dialect if cached.raw is None else cached.raw
    return start, cached.ancestors


def _present_keywords(dialect: Dialect) -> set[str]:
    """Every word with a present status: reserved, unreserved or unimplemented."""
    words: set[str] = set()
    for label in ("reserved_keywords", "unreserved_keywords", "unimplemented_keywords"):
        words |= dialect.sets(label)
    return words


def _undeclared_present_keywords(dialect: Dialect) -> set[str]:
    """The dialect's present-status words its own declare_keyword_sets() didn't list.

    These are the statuses it inherited without deciding them. This is the one
    place the audit reads _declared_present_keywords. A dialect with no parent
    inherits nothing, so it has none; one with a parent that never made the
    call declared nothing, so all of its words are undeclared.
    """
    if dialect.inherits_from is None:
        return set()
    declared = dialect._declared_present_keywords or frozenset()
    return _present_keywords(dialect) - declared


# One walk per dialect object: the checks each need it, and a walk takes
# hundreds of milliseconds. Keyed weakly, so a dialect built for one test is
# forgotten with it. The walk follows the library, which doesn't change after
# expand(), so later changes to keyword sets don't make it stale.
TemplateParser = Union[StringParser, MultiStringParser]


class _Walk(NamedTuple):
    """What a walk of a dialect's grammar found, each with where it is used."""

    refs: list[tuple[Owner, Ref]]
    parsers: list[tuple[Owner, TemplateParser]]


_WALKS: "WeakKeyDictionary[Dialect, _Walk]" = WeakKeyDictionary()


def _cached_walk(dialect: Dialect) -> _Walk:
    """The dialect's walk, made once."""
    cached = _WALKS.get(dialect)
    if cached is not None:
        return cached
    found = _walk_grammar(dialect)
    _WALKS[dialect] = found
    return found


def _reference_walk(dialect: Dialect) -> list[tuple[Owner, Ref]]:
    """Every Ref the dialect's grammar can reach, with where it is used.

    Walks everything reachable from the dialect's root. Where a Ref is used is
    the segment whose grammar uses it, or the named grammar (a dialect.add()
    entry) that does.
    """
    return _cached_walk(dialect).refs


def _parser_walk(dialect: Dialect) -> list[tuple[Owner, TemplateParser]]:
    """Every StringParser and MultiStringParser the dialect's grammar can reach.

    Inline ones are found too, not just those registered under a name. Where
    a parser is used is its segment or named grammar, as for Refs.
    """
    return _cached_walk(dialect).parsers


def _walk_grammar(dialect: Dialect) -> _Walk:
    """The walk behind _cached_walk(), uncached."""
    found: list[tuple[Owner, Ref]] = []
    parsers: list[tuple[Owner, TemplateParser]] = []
    seen: set[int] = set()
    root = dialect.get_root_segment()
    assert isinstance(root, type)
    stack: list[tuple[Owner, object]] = [(_owner(root), root)]
    while stack:
        owner, node = stack.pop()
        if id(node) in seen:
            continue
        seen.add(id(node))
        if isinstance(node, (StringParser, MultiStringParser)):
            # A leaf: its templates are text, not grammar.
            parsers.append((owner, node))
            continue
        if not inspect.isclass(node) and isinstance(node, Ref):
            found.append((owner, node))
            try:
                target = dialect.ref(node._ref)
            except RuntimeError:
                pass
            else:
                if inspect.isclass(target):
                    stack.append((owner, target))
                else:
                    named = (node._ref, _defining_module(dialect, node._ref))
                    stack.append((named, target))
            # A Ref's own exclude= and terminators= are grammar too.
            for child in _grammar_children(node):
                stack.append((owner, child))
            continue
        if inspect.isclass(node):
            child_owner = _owner(node)
        else:
            child_owner = owner
        for child in _grammar_children(node):
            stack.append((child_owner, child))
    return _Walk(found, parsers)


def _reference_uses(dialect: Dialect) -> dict[str, set[Owner]]:
    """Every name the dialect's grammar refers to, and where it is used."""
    uses: dict[str, set[Owner]] = {}
    for owner, ref in _reference_walk(dialect):
        uses.setdefault(ref._ref, set()).add(owner)
    return uses


def _unresolved_references(dialect: Dialect) -> dict[str, set[Owner]]:
    """References reachable from the dialect's root that don't resolve.

    Also checks every bracket pair the dialect defines, since the parser
    resolves all of them whenever it looks for brackets.
    """
    unresolved: dict[str, set[Owner]] = {}
    for name, owners in _reference_uses(dialect).items():
        try:
            dialect.ref(name)
        except RuntimeError:
            unresolved[name] = owners
    for bracket_set in ("bracket_pairs", "angle_bracket_pairs"):
        for bracket_type, start, end, _ in dialect.bracket_sets(bracket_set):
            for reference in (start, end):
                try:
                    dialect.ref(reference)
                except RuntimeError:
                    where = (
                        f"the {bracket_set} pair {bracket_type!r}",
                        f"dialect_{dialect.name}",
                    )
                    unresolved.setdefault(reference, set()).add(where)
    return unresolved


class _ParentRefs(NamedTuple):
    """The parent's grammar, expanded, and every Ref it reaches by identity.

    The parent is kept so its Refs stay alive: an id() is only unique while
    its object exists.
    """

    parent: Optional[Dialect]
    owners: dict[int, Owner]


_PARENT_REFS: "WeakKeyDictionary[Dialect, _ParentRefs]" = WeakKeyDictionary()


def _parent_refs(dialect: Dialect) -> _ParentRefs:
    """Where the dialect's parent uses each Ref its grammar reaches, made once."""
    cached = _PARENT_REFS.get(dialect)
    if cached is not None:
        return cached
    parent_name = dialect.inherits_from
    if not parent_name:
        cached = _ParentRefs(None, {})
    else:
        test_parent = _TEST_DIALECTS.get(parent_name)
        if test_parent is None:
            parent = _report_dialect(parent_name)
        else:
            parent = test_parent.expand()
        owners = {id(ref): owner for owner, ref in _reference_walk(parent)}
        cached = _ParentRefs(parent, owners)
    _PARENT_REFS[dialect] = cached
    return cached


def _parent_parser_owners(dialect: Dialect) -> dict[int, Owner]:
    """Where the dialect's parent uses each parser its grammar reaches.

    copy() shares parsers rather than copying them, so a parser in grammar a
    dialect copied from its parent is the parent's own object.
    """
    parent = _parent_refs(dialect).parent
    if parent is None:
        return {}
    return {id(parser): owner for owner, parser in _parser_walk(parent)}


def _parent_source(dialect: Dialect, ref: Ref) -> Optional[tuple[Owner, bool]]:
    """Where the parent uses this Ref, if it is the parent's grammar.

    It is when it is the parent's own object, from grammar the dialect uses
    by reference (OneOf(parent.X.match_grammar, ...)), or a copy() of one,
    perhaps of a copy. Returns where the parent uses it, and whether it was
    copied. None means the dialect wrote it.
    """
    owners = _parent_refs(dialect).owners
    source: Optional[BaseGrammar] = ref
    copied = False
    while source is not None:
        owner = owners.get(id(source))
        if owner is not None:
            return owner, copied
        source = source._copied_from
        copied = True
    return None


_USE_SOURCES: "WeakKeyDictionary[Dialect, dict[str, dict[Owner, tuple[Owner, bool]]]]" = WeakKeyDictionary()


def _use_sources(dialect: Dialect) -> dict[str, dict[Owner, tuple[Owner, bool]]]:
    """For each name, the dialect's own segments whose use is its parent's.

    Each such segment maps to where the parent uses that grammar, and
    whether it was copied: see _parent_source(). Made once per dialect.
    """
    cached = _USE_SOURCES.get(dialect)
    if cached is not None:
        return cached
    own_module = f"dialect_{dialect.name}"
    found: dict[str, dict[Owner, tuple[Owner, bool]]] = {}
    for owner, ref in _reference_walk(dialect):
        if owner[1] != own_module:
            continue
        source = _parent_source(dialect, ref)
        if source is not None:
            found.setdefault(ref._ref, {})[owner] = source
    _USE_SOURCES[dialect] = found
    return found


def _unimplemented_in_own_grammar(dialect: Dialect) -> dict[str, set[Owner]]:
    """Unimplemented keywords that the dialect's own grammar uses.

    Unimplemented is for grammar a dialect inherits but doesn't have. If the
    dialect's own grammar uses the word, the dialect does have it, and the
    entry switches that grammar off.

    Own means written for this dialect. A dialect's segment often reuses its
    parent's grammar (match_grammar.copy(...), or OneOf(parent.X.match_grammar,
    ...)), and the parent's keywords inside it are still inherited, so a
    parent's later change to that grammar never fails the child. Grammar the
    dialect wrote in its own segment, even where it matches the parent's, is
    its own: _parent_source() tells the two apart.
    """
    own_module = f"dialect_{dialect.name}"
    unimplemented = {
        word.capitalize() + "KeywordSegment": word
        for word in dialect.sets("unimplemented_keywords")
    }
    found: dict[str, set[Owner]] = {}
    for owner, ref in _reference_walk(dialect):
        word = unimplemented.get(ref._ref)
        if not word or owner[1] != own_module:
            continue
        if _parent_source(dialect, ref) is not None:
            continue
        found.setdefault(word, set()).add(owner)
    return found


def _dialect_file(module: str) -> str:
    """The file holding a dialect module's grammar."""
    return f"{DIALECTS_DIR}/{module}.py"


def _did_you_mean(name: str, candidates: set[str]) -> str:
    """A ' Did you mean X?' hint, or nothing if no candidate is close."""
    matches = get_close_matches(name, candidates, n=1, cutoff=0.8)
    if not matches:
        return ""
    return f" Did you mean {matches[0]}?"


def _segments_and_files(owners: set[Owner]) -> tuple[str, list[str]]:
    """The owning segment names, and the dialect modules defining them."""
    names = ", ".join(sorted(name for name, _ in owners))
    modules = sorted({module for _, module in owners})
    return names, modules


def _where_used(dialect: Dialect, word: str, owners: set[Owner]) -> str:
    """Where grammar uses a keyword, with the dialect behind each segment.

    Like "SelectSegment (ansi)", or "AccessPermissionSegment (postgres,
    copied from ansi's AccessPermissionSegment)" for a segment of the
    dialect's own that copies its parent's grammar.
    """
    sources = _use_sources(dialect).get(word.capitalize() + "KeywordSegment")
    return _segments_by_dialect(owners, sources)


def _dialect_knows(dialect_name: str, word: str) -> bool:
    """Whether a dialect gives the word a keyword status: reserved or unreserved.

    A dialect built in a test is found by name too, once it is registered.
    """
    dialect = _TEST_DIALECTS.get(dialect_name)
    if dialect is None:
        try:
            dialect = _report_dialect(dialect_name)
        except KeyError:
            return False
    return any(
        word in dialect.sets(label)
        for label in ("reserved_keywords", "unreserved_keywords")
    )


def _docs_line(dialect: Dialect) -> str:
    """The dialect's own advice on looking keywords up, if it gives any."""
    docs = dialect.keyword_reference_error_docs
    if not docs:
        return ""
    return f"\nHow to look up a {dialect.name} keyword: {docs}"


def _where_keywords_are_set(dialect_name: str) -> str:
    """Where a dialect sets its keywords, as a sentence.

    The keyword setup is in the dialect file. Many dialects keep the lists it
    reads in a separate keyword file, and a fix may belong in either.
    """
    dialect_file = _dialect_file(f"dialect_{dialect_name}")
    keyword_file = _keyword_source_file(dialect_name)
    if keyword_file == dialect_file:
        return f"{dialect_name} sets its keywords in {dialect_file}."
    return (
        f"{dialect_name} sets its keywords in {dialect_file}, from the lists in "
        f"{keyword_file}."
    )


def _status_needed(dialect: Dialect) -> str:
    """What a word without a status needs to become, without saying how.

    Dialects build their keyword sets in different ways (by hand, generated
    from vendor source, computed), so messages say what has to be true and
    where the dialect sets its keywords, and leave the method to whoever
    fixes it.
    """
    name = dialect.name
    vendor = dialect.formatted_name
    return (
        f"Each needs a status in {name}: unreserved if {vendor} has it as a "
        f"keyword (reserved if it can never be a name there), or unimplemented "
        f"if {vendor}'s server doesn't implement it (a word missing from its "
        "published lists isn't enough on its own), which stops the parts of "
        "grammar that need it from matching. If you can't check yet, unreserved "
        "keeps the grammar working until someone can. "
        f"{_where_keywords_are_set(name)}"
    )


# A bare string in grammar is a keyword reference, so punctuation or a number
# written that way is a bug: the segment it probably meant.
_SYMBOL_SEGMENTS = {
    ",": "CommaSegment",
    "=": "EqualsSegment",
    ".": "DotSegment",
    ";": "SemicolonSegment",
    "*": "StarSegment",
    "(": "StartBracketSegment",
    ")": "EndBracketSegment",
}


def _not_a_word(word: str) -> str:
    """The hint for a "keyword" that isn't a word at all, or nothing."""
    if WORD.match(word):
        return ""
    if KEYWORD_LIST_ENTRY.match(word):
        return (
            f" {word!r} is several tokens to the lexer, so no keyword can match "
            "it. Each keyword reference has to name one token."
        )
    meant = _SYMBOL_SEGMENTS.get(word)
    if meant:
        guess = f'Ref("{meant}")'
    elif word.isdigit():
        guess = "a numeric literal segment"
    else:
        guess = "a symbol or literal segment"
    return (
        f" {word!r} isn't a word: a bare string in grammar is a keyword "
        f"reference, so this probably means {guess}."
    )


# A keyword is matched against one word token: letters, digits, _ and $, not
# starting with a digit. Anything else in grammar is a bug.
WORD = re.compile(r"^[A-Za-z_][A-Za-z0-9_$]*$")

# A keyword list may also hold words joined by - or a space, as vendors publish
# them (the SQL standard's END-EXEC, T-SQL's WITHIN GROUP). No grammar can
# match one, but RF04 still flags it as a quoted identifier ("END-EXEC").
# Anything else in a keyword list is a bug.
KEYWORD_LIST_ENTRY = re.compile(
    r"^[A-Za-z_][A-Za-z0-9_$]*(?:[- ][A-Za-z_][A-Za-z0-9_$]*)*$"
)


# One lexer per dialect object, built from that dialect's own lexer matchers.
_LEXERS: "WeakKeyDictionary[Dialect, PyLexer]" = WeakKeyDictionary()


def _lexed_as(dialect: Dialect, word: str) -> list[str]:
    """The tokens the dialect's lexer makes of the word on its own.

    PyLexer takes its matchers from a config's dialect, and a dialect built in
    a test has no config, so it is given the dialect's matchers directly. The
    Rust lexer is generated from the same matchers.
    """
    lexer = _LEXERS.get(dialect)
    if lexer is None:
        lexer = PyLexer(dialect="ansi")
        lexer.lexer_matchers = dialect.get_lexer_matchers()
        _LEXERS[dialect] = lexer
    segments, _ = lexer.lex(word)
    return [segment.raw for segment in segments if segment.raw.strip()]


def _unmatchable_keywords(dialect: Dialect) -> dict[str, tuple[list[str], set[Owner]]]:
    """Keywords the grammar uses that the dialect's lexer never makes one token.

    A keyword matches one token whose text is the word. If the lexer makes
    anything else of the word, no input can match it, and the grammar that
    needs it is dead. A keyword with no status is left to the missing keyword
    check, which already fails for it.
    """
    found: dict[str, tuple[list[str], set[Owner]]] = {}
    for name, owners in _reference_uses(dialect).items():
        if not name.endswith("KeywordSegment"):
            continue
        word = name[: -len("KeywordSegment")].upper()
        tokens = _lexed_as(dialect, word)
        if [token.upper() for token in tokens] == [word]:
            continue
        try:
            dialect.ref(name)
        except RuntimeError:
            continue
        found[word] = (tokens, owners)
    return found


def _unmatchable_keywords_message(
    dialect: Dialect, found: dict[str, tuple[list[str], set[Owner]]]
) -> str:
    """Say which grammar keywords can never match, and what the lexer makes of them."""
    name = dialect.name
    lines = [
        f"{name}'s grammar uses keywords that {name}'s lexer never makes into one "
        "token, so the grammar that needs them can never match. Nothing "
        "crashes, but those parts of the grammar are dead: input that needs "
        "them is unparsable."
    ]
    for word, (tokens, owners) in sorted(found.items()):
        lines.append(
            f"- {word!r} ({_status_of(dialect, word)}, in "
            f"{_where_used(dialect, word, owners)}): the lexer makes "
            f"{', '.join(tokens) or 'nothing'} of it."
        )
    lines.append(
        "Each keyword reference has to name one token. A phrase is separate "
        'keywords in sequence, e.g. Sequence("WITHIN", "GROUP"). A word the '
        "server reads as one token needs the lexer to produce that token first."
    )
    return "\n".join(lines)


def _missing_keywords_message(dialect: Dialect, keywords: dict[str, set[Owner]]) -> str:
    """Say which keywords the dialect's grammar uses without a status, and where.

    Words a parent still lists, that this dialect lost, are grouped: one
    cause, one fix. The rest are listed one by one, with a guess when a close
    keyword or a symbol was probably meant.
    """
    name = dialect.name
    own_module = f"dialect_{name}"
    # Unimplemented words aren't keywords of this dialect, so they are never
    # suggested as what was meant.
    known = dialect.sets("reserved_keywords") | dialect.sets("unreserved_keywords")
    future = dialect.sets("future_reserved_keywords")
    lines = [
        f"{name}'s grammar uses keywords that have no present status in {name}. "
        f"{CRASH_EFFECT}"
    ]
    dropped: dict[str, list[tuple[str, str]]] = {}
    singles: list[tuple[str, str, str]] = []
    for word, owners in sorted(keywords.items()):
        _, modules = _segments_and_files(owners)
        # Grammar of this dialect's own that is its parent's, copied or used
        # by reference, belongs to the dialect it came from.
        sources = _use_sources(dialect).get(word.capitalize() + "KeywordSegment", {})
        modules = sorted(
            set(modules)
            | {source[1] for owner, (source, _) in sources.items() if owner in owners}
        )
        listers = sorted(
            module.removeprefix("dialect_")
            for module in modules
            if module != own_module
            and _dialect_knows(module.removeprefix("dialect_"), word)
        )
        where = _where_used(dialect, word, owners)
        if listers:
            dropped.setdefault(" and ".join(listers), []).append((word, where))
            continue
        hint = _not_a_word(word)
        if not hint and word in future:
            hint = (
                f" {word} is only future reserved, a future status, so it "
                "doesn't resolve on its own. To resolve, it needs a present "
                "status too, usually unreserved."
            )
        if not hint:
            match = get_close_matches(word, known, n=1, cutoff=0.8)
            if match:
                hint = f" Did you mean {match[0]}, which {name} has?"
        singles.append((word, where, hint))
    for word, where, hint in singles:
        lines.append(f"- {word} (in {where}):{hint or ' no close keyword.'}")
    if singles:
        lines.append(_status_needed(dialect))
    for listed_by, words in sorted(dropped.items()):
        width = max(len(word) for word, _ in words)
        lines.append(
            f"- {len(words)} that {listed_by} lists, lost in {name}. {name}'s "
            "keyword setup drops words it inherits; declare_keyword_sets() "
            "never drops them, in either mode:"
        )
        for word, where in words:
            lines.append(f"    {word.ljust(width)}  in {where}")
        lines.append(f"  {_status_needed(dialect)}")
    return "\n".join(lines) + _docs_line(dialect)


def _missing_segments_message(dialect: Dialect, segments: dict[str, set[Owner]]) -> str:
    """Say, for each reference to a segment that doesn't exist, where it is."""
    name = dialect.name
    lines = [
        f"{name}'s grammar refers to segments or grammars that don't exist in "
        f"{name}. {CRASH_EFFECT.replace('the word', 'the name')} These are "
        "usually typos in a Ref()."
    ]
    for missing, owners in sorted(segments.items()):
        users, modules = _segments_and_files(owners)
        files = " and ".join(_dialect_file(module) for module in modules)
        lines.append(
            f'- Ref("{missing}") (in {users}, in {files}):'
            f"{_keyword_meant(dialect, missing)}"
        )
    return "\n".join(lines)


def _keyword_meant(dialect: Dialect, missing: str) -> str:
    """The advice for one missing Ref(), spotting a keyword written as a segment.

    Segment names are CamelCase, so an all-capitals name like Ref("COLUMN") is
    often a keyword meant as Ref.keyword("COLUMN"). Without this, the hint would
    only be that no segment has a similar name.
    """
    if not missing.isupper():
        existing = {
            element
            for element in dialect._library
            if not element.endswith("KeywordSegment")
        }
        guess = _did_you_mean(missing, existing)
        if guess:
            return guess
        return f" No segment or grammar in {dialect.name} has a similar name."
    name = dialect.name
    known = any(
        missing in dialect.sets(label)
        for label in (
            "reserved_keywords",
            "unreserved_keywords",
            "future_reserved_keywords",
        )
    )
    if known:
        return (
            f" {missing} is a {name} keyword, so this is probably meant to be "
            f'Ref.keyword("{missing}"), or just "{missing}".'
        )
    return (
        " this may be a keyword written as a segment. As a keyword it would be "
        f'Ref.keyword("{missing}"), or just "{missing}" (a bare string in '
        f"grammar is a keyword reference), and would need a status in {name}."
    )


def _overlaps(dialect: Dialect) -> dict[str, list[str]]:
    """Each word in two statuses that can't go together, and those statuses.

    A word has at most one present status (reserved, unreserved or
    unimplemented), and a future reserved word is never reserved. These are
    the pairs declare_keyword_sets() refuses, so an overlap means something
    set the lists directly.
    """
    pairs = [
        ("reserved_keywords", "unreserved_keywords"),
        ("reserved_keywords", "unimplemented_keywords"),
        ("unreserved_keywords", "unimplemented_keywords"),
        ("reserved_keywords", "future_reserved_keywords"),
    ]
    overlaps: dict[str, list[str]] = {}
    for first, second in pairs:
        for word in dialect.sets(first) & dialect.sets(second):
            overlaps.setdefault(word, [])
            for label in (first, second):
                if label not in overlaps[word]:
                    overlaps[word].append(label)
    return overlaps


def _overlap_advice(labels: list[str]) -> str:
    """Which of a word's clashing statuses to take out.

    Which one to keep depends on what the server does with the word. Each
    clashing pair gets one sentence saying how to tell.
    """
    reserved = "reserved_keywords" in labels
    unreserved = "unreserved_keywords" in labels
    advice: list[str] = []
    if "unimplemented_keywords" in labels:
        keyword_lists = " and ".join(
            label
            for label in labels
            if label in ("reserved_keywords", "unreserved_keywords")
        )
        advice.append(
            "If the database has the word, take it out of unimplemented_keywords; "
            f"if it doesn't, out of {keyword_lists}."
        )
    elif reserved and unreserved:
        advice.append(
            "If the server never lets it be a name, take it out of "
            "unreserved_keywords; if it does, out of reserved_keywords."
        )
    if reserved and "future_reserved_keywords" in labels:
        advice.append(
            "If the server reserves it now, take it out of "
            "future_reserved_keywords; if the vendor only plans to, out of "
            "reserved_keywords."
        )
    return " ".join(advice)


def _overlaps_message(dialect: Dialect, overlaps: dict[str, list[str]]) -> str:
    """Say which words have two statuses, how they behave, and what's needed."""
    name = dialect.name
    lines = [
        f"These words have two statuses that can't go together in {name}. "
        "Nothing crashes. Each needs one status; declare_keyword_sets() never "
        "leaves a word in two, so something set these directly. "
        f"{_where_keywords_are_set(name)}"
    ]
    for word, labels in sorted(overlaps.items()):
        lines.append(f"- {word}: {' and '.join(labels)}. {_overlap_advice(labels)}")
    return "\n".join(lines) + _docs_line(dialect)


def _known_keywords(dialect: Dialect) -> set[str]:
    """Every word the dialect gives any status."""
    known: set[str] = set()
    for label in KEYWORD_STATUS_SETS:
        known.update(dialect.sets(label))
    return known


def _status_of(dialect: Dialect, word: str) -> str:
    """The word's statuses in the dialect, for a finding's per-word details.

    Usually one, like "reserved". A word in two sets gets both, joined by
    "and"; a word in none is "no status".
    """
    statuses = [
        label.removesuffix("_keywords").replace("_", " ")
        for label in KEYWORD_STATUS_SETS
        if word in dialect.sets(label)
    ]
    if not statuses:
        return "no status"
    return " and ".join(statuses)


def _non_word_keywords(dialect: Dialect) -> dict[str, list[str]]:
    """Entries in the dialect's keyword sets that aren't words or phrases."""
    found: dict[str, list[str]] = {}
    for label in KEYWORD_STATUS_SETS:
        for entry in dialect.sets(label):
            if not KEYWORD_LIST_ENTRY.match(entry):
                found.setdefault(entry, []).append(label)
    return found


def _introduced_by(dialect: Dialect, entry: str, label: str) -> str:
    """The dialect that first put an entry in that keyword set.

    Walks up the parents while they hold the same entry in the same set; the
    last one that does is where it was written.
    """
    origin = dialect.name
    parent_name = dialect.inherits_from
    while parent_name:
        parent = _raw_dialect(parent_name)
        if entry not in parent.sets(label):
            break
        origin = parent_name
        parent_name = parent.inherits_from
    return origin


def _keyword_source_file(dialect_name: str) -> str:
    """Where a dialect's keyword lists are written: its keyword file if any."""
    keyword_file = f"{DIALECTS_DIR}/dialect_{dialect_name}_keywords.py"
    if os.path.exists(keyword_file):
        return keyword_file
    return _dialect_file(f"dialect_{dialect_name}")


def _non_word_keywords_message(dialect: Dialect, found: dict[str, list[str]]) -> str:
    """Say which keyword list entries aren't words, and where to delete them.

    A non-word can't be referenced by any grammar, so deleting it can't crash
    anything; the only question is where it was written.
    """
    name = dialect.name
    lines = [
        f"These entries in {name}'s keyword sets aren't words. A keyword list "
        "holds words, or words joined by - or a space as a vendor publishes "
        "them (END-EXEC, WITHIN GROUP). These are neither, so they are bugs in "
        "the lists. Nothing crashes, and since no grammar can refer to them, "
        "deleting them can't break anything."
    ]
    for entry, labels in sorted(found.items()):
        for label in labels:
            origin = _introduced_by(dialect, entry, label)
            status = label.removesuffix("_keywords")
            where = (
                f"in {name}'s own lists"
                if origin == name
                else f"inherited from {origin}"
            )
            lines.append(
                f"- {entry!r} ({status}, {where}): delete it from {origin}'s "
                f"{status} list in {_keyword_source_file(origin)}"
                + (
                    "; every dialect that inherits it is fixed too."
                    if origin != name
                    else "."
                )
            )
    return "\n".join(lines)


def _misnamed_keyword_parsers(dialect: Dialect) -> dict[str, tuple[str, str]]:
    """Keyword parsers named for one word that don't match that word.

    Grammar that uses a word reaches <Word>KeywordSegment, so a parser
    registered under that name has to match the word, though it may match
    other forms too, such as a plural. Segment classes are left out: a class
    lands in the library under its own name whenever a dialect module
    imports it, as ansi does LiteralKeywordSegment. Returns each word with
    what its parser matches and the dialect module that defined it.
    """
    found: dict[str, tuple[str, str]] = {}
    for segment_name, element in dialect._library.items():
        if segment_name == "KeywordSegment":
            continue
        if not segment_name.endswith("KeywordSegment"):
            continue
        word = segment_name[: -len("KeywordSegment")].upper()
        if isinstance(element, StringParser):
            matches = {element.template}
        elif isinstance(element, MultiStringParser):
            matches = set(element.templates)
        else:
            continue
        if word not in matches:
            found[word] = (
                ", ".join(sorted(matches)),
                _defining_module(dialect, segment_name),
            )
    return found


def _misnamed_keyword_parsers_message(
    dialect: Dialect, found: dict[str, tuple[str, str]]
) -> str:
    """Say which keyword parsers don't match the word they are named for."""
    name = dialect.name
    lines = [
        f"These keyword parsers in {name} don't match the word they are named "
        "for. Grammar that uses the word reaches the parser by its name, so it "
        "matches what the parser matches instead, and the word itself never "
        "parses. Nothing crashes. Make each parser match its word, as well as "
        "any other forms it should accept."
    ]
    for word, (matches, module) in sorted(found.items()):
        segment_name = word.capitalize() + "KeywordSegment"
        lines.append(
            f"- {word} ({_status_of(dialect, word)}): {segment_name} matches "
            f"{matches}, defined in "
            f"{_dialect_file(module)}"
        )
    return "\n".join(lines) + _docs_line(dialect)


def _keywords_without_a_parser(dialect: Dialect) -> dict[str, tuple[str, str]]:
    """Reserved or unreserved words whose keyword segment isn't a parser.

    A word with one of these statuses is a keyword, so <Word>KeywordSegment
    must be a parser for it. expand() makes none when the name is already
    taken, so a Nothing(), a Sequence or any other grammar registered there
    by hand means the word never parses as a keyword. Parsers are checked by
    _misnamed_keyword_parsers() and segment classes by
    _keyword_names_taken_by_classes(). Returns each word with what is
    registered and the dialect module that registered it.
    """
    found: dict[str, tuple[str, str]] = {}
    keywords = dialect.sets("reserved_keywords") | dialect.sets("unreserved_keywords")
    # A word that is also unimplemented gets Nothing() from expand() itself;
    # _overlaps() reports that contradiction.
    keywords -= dialect.sets("unimplemented_keywords")
    for word in keywords:
        segment_name = word.capitalize() + "KeywordSegment"
        element = dialect._library.get(segment_name)
        if element is None:
            continue
        if isinstance(element, (StringParser, MultiStringParser)):
            continue
        if isinstance(element, type):
            continue
        found[word] = (
            type(element).__name__,
            _defining_module(dialect, segment_name),
        )
    return found


def _keywords_without_a_parser_message(
    dialect: Dialect, found: dict[str, tuple[str, str]]
) -> str:
    """Say which keywords have something other than a parser under their name."""
    name = dialect.name
    lines = [
        f"These words are reserved or unreserved in {name}, but what is "
        "registered under their <Word>KeywordSegment name isn't a parser for "
        "them. expand() makes no parser when the name is taken, so the word "
        "never parses as a keyword. Nothing crashes."
    ]
    kinds = {kind for kind, _ in found.values()}
    if "Nothing" in kinds:
        lines[0] += (
            " Where it is a Nothing(), the word was switched off by hand. If the "
            "database doesn't have the word, declare it unimplemented as well, "
            "so the keyword lists agree. If it does, remove the Nothing() so the "
            "word gets its parser back."
        )
    if kinds - {"Nothing"}:
        lines[0] += (
            " Where it is other grammar, that grammar is sitting on the "
            "keyword's name: give the grammar a name of its own, so the word "
            "gets its parser back."
        )
    for word, (kind, module) in sorted(found.items()):
        segment_name = word.capitalize() + "KeywordSegment"
        lines.append(
            f"- {word} ({_status_of(dialect, word)}): {segment_name} is a {kind}, "
            f"defined in {_dialect_file(module)}"
        )
    return "\n".join(lines) + _docs_line(dialect)


def _keyword_parsers_accepting_unimplemented(
    dialect: Dialect,
) -> dict[str, set[Owner]]:
    """Unimplemented words that a parser making a KeywordSegment accepts.

    A StringParser or MultiStringParser whose class is a KeywordSegment says
    each word it matches is a keyword here, so none of them may be
    unimplemented. Inline parsers count, and so do named ones nothing reaches.
    A parser registered under the unimplemented word's own name is left to
    _unimplemented_with_own_segment(). Returns each word with where the
    parsers that accept it are used.
    """
    found: dict[str, set[Owner]] = {}
    for owner, parser in _parser_walk(dialect):
        for word in _unimplemented_words_claimed(dialect, parser):
            found.setdefault(word, set()).add(owner)
    # The library holds hundreds of parsers, and naming where one was defined
    # loads every ancestor dialect, so that is done only for a parser found.
    for name, element in dialect._library.items():
        if not isinstance(element, (StringParser, MultiStringParser)):
            continue
        words = _unimplemented_words_claimed(dialect, element)
        if not words:
            continue
        owner = (name, _defining_module(dialect, name))
        for word in words:
            found.setdefault(word, set()).add(owner)
    return found


def _keyword_parser_words(parser: TemplateParser) -> set[str]:
    """The words a parser matches as keywords.

    Empty unless the parser makes a KeywordSegment: a parser making any other
    segment, such as a literal or an identifier, doesn't treat its words as
    keywords.
    """
    raw_class = parser.raw_class
    if not (isinstance(raw_class, type) and issubclass(raw_class, KeywordSegment)):
        return set()
    if isinstance(parser, StringParser):
        return {parser.template}
    return set(parser.templates)


def _unimplemented_words_claimed(dialect: Dialect, parser: TemplateParser) -> list[str]:
    """The unimplemented words a parser claims as keywords.

    Empty unless the parser makes a KeywordSegment. A word whose own
    <Word>KeywordSegment is this parser is left to
    _unimplemented_with_own_segment().
    """
    unimplemented = dialect.sets("unimplemented_keywords")
    claimed = []
    for word in sorted(_keyword_parser_words(parser) & unimplemented):
        own_name = word.capitalize() + "KeywordSegment"
        if dialect._library.get(own_name) is not parser:
            claimed.append(word)
    return claimed


def _keyword_parsers_accepting_unimplemented_message(
    dialect: Dialect, found: dict[str, set[Owner]]
) -> str:
    """Say which unimplemented words a keyword parser still accepts."""
    name = dialect.name
    lines = [
        f"These words are unimplemented in {name}, but a parser that makes a "
        "KeywordSegment still accepts them, so grammar using that parser "
        "parses the word as a keyword. Nothing crashes, but one says the "
        "database doesn't have the word and the other says it's a keyword "
        "here, so decide which: if the database has the word, give it a "
        "present status other than unimplemented; if it doesn't, take it out "
        "of the parser."
    ]
    own_module = f"dialect_{name}"
    parent_parsers = _parent_parser_owners(dialect)
    sources: dict[str, dict[Owner, tuple[Owner, bool]]] = {}
    for owner, parser in _parser_walk(dialect):
        parent_owner = parent_parsers.get(id(parser))
        if owner[1] != own_module or parent_owner is None:
            continue
        for word in _unimplemented_words_claimed(dialect, parser):
            sources.setdefault(word, {})[owner] = (parent_owner, False)
    inherited = False
    details: dict[str, str] = {}
    for word, owners in found.items():
        _, modules = _segments_and_files(owners)
        where = _segments_by_dialect(owners, sources.get(word))
        files = ", ".join(_dialect_file(module) for module in modules)
        details[word] = f"accepted by a keyword parser in {where} ({files})"
        if word in sources or any(module != own_module for module in modules):
            inherited = True
    lines.extend(_details_by_origin(dialect, details, "unimplemented_keywords"))
    if inherited:
        lines.append(
            f"Some of these parsers come from a dialect {name} inherits from. "
            f"The conflict is only in {name}, so to take the word out for {name} "
            f"alone, override the parser or the grammar using it in {name}. "
            "Changing the original changes every dialect that uses it."
        )
    return "\n".join(lines) + _docs_line(dialect)


def _unimplemented_with_own_segment(dialect: Dialect) -> dict[str, str]:
    """Unimplemented words with a keyword segment defined by hand.

    expand() resolves an unimplemented word to Nothing() only where no
    <Word>KeywordSegment is defined already, so a hand-written one survives
    and grammar still matches the word. Returns each word with the dialect
    module that defined its segment.
    """
    found: dict[str, str] = {}
    for word in dialect.sets("unimplemented_keywords"):
        segment_name = word.capitalize() + "KeywordSegment"
        element = dialect._library.get(segment_name)
        if element is None or isinstance(element, Nothing):
            continue
        # A segment class under this name is a different collision, reported
        # by _keyword_names_taken_by_classes().
        if isinstance(element, type):
            continue
        found[word] = _defining_module(dialect, segment_name)
    return found


def _keyword_names_taken_by_classes(
    dialect: Dialect,
) -> dict[str, tuple[set[Owner], str]]:
    """Keywords whose <Word>KeywordSegment name is taken by a segment class.

    A segment class lands in the library under its own name whenever a
    dialect module imports it, as ansi does LiteralKeywordSegment. If that
    name is also the one a keyword resolves to, expand() makes no parser for
    the word, and grammar that uses it gets the class instead: a statement
    reaching it crashes the parser. Found for any word grammar uses or any word
    in a keyword set, used or not. Returns each word with the grammar that
    uses it, if any, and the dialect module that defined the class.
    """
    used: dict[str, set[Owner]] = {
        name[: -len("KeywordSegment")].upper(): owners
        for name, owners in _reference_uses(dialect).items()
        if name.endswith("KeywordSegment") and name != "KeywordSegment"
    }
    listed: set[str] = set()
    for label in KEYWORD_STATUS_SETS:
        listed.update(dialect.sets(label))
    found: dict[str, tuple[set[Owner], str]] = {}
    for word in sorted(used.keys() | listed):
        if not word:
            continue
        segment_name = word.capitalize() + "KeywordSegment"
        element = dialect._library.get(segment_name)
        if isinstance(element, type) and issubclass(element, BaseSegment):
            owners = used.get(word, set())
            found[word] = (owners, _defining_module(dialect, segment_name))
    return found


def _keyword_names_taken_by_classes_message(
    dialect: Dialect, found: dict[str, tuple[set[Owner], str]]
) -> str:
    """Say which keywords' segment names are taken by a segment class."""
    name = dialect.name
    lines = [
        f"These keywords' <Word>KeywordSegment names in {name} are taken by a "
        "segment class, which a dialect module imported or defined. expand() "
        "makes no parser for such a word, so grammar that uses it gets the "
        "class instead, and a statement that reaches it crashes the parser. "
        "Rename the class, or stop treating the word as a keyword."
    ]
    for word, (owners, module) in sorted(found.items()):
        segment_name = word.capitalize() + "KeywordSegment"
        if owners:
            usage = f"in {_where_used(dialect, word, owners)}"
        else:
            usage = "no grammar uses it"
        lines.append(
            f"- {word} ({_status_of(dialect, word)}, {usage}): {segment_name} is "
            f"a class, defined in {_dialect_file(module)}"
        )
    return "\n".join(lines) + _docs_line(dialect)


def _unimplemented_with_own_segment_message(
    dialect: Dialect, found: dict[str, str]
) -> str:
    """Say which unimplemented words also have a hand-written keyword segment."""
    name = dialect.name
    lines = [
        f"These words are unimplemented in {name}, but a <Word>KeywordSegment "
        "is also defined for them by hand. One says the word doesn't exist in "
        f"{name}, the other gives it a matcher, and the matcher wins: grammar "
        "still matches the word. Nothing crashes, but the two can't both be "
        "right, so decide which: if the database has the word, give it a "
        "present status other than unimplemented; if it doesn't, the segment "
        f"is wrong for {name}."
    ]
    details = {
        word: f"{word.capitalize()}KeywordSegment, defined in {_dialect_file(module)}"
        for word, module in found.items()
    }
    lines.extend(_details_by_origin(dialect, details, "unimplemented_keywords"))
    if any(module != f"dialect_{name}" for module in found.values()):
        lines.append(
            f"Some of these segments come from a dialect {name} inherits from. "
            f"To drop one for {name} alone, replace it with Nothing() in {name}. "
            "Changing the original changes every dialect that uses it."
        )
    return "\n".join(lines) + _docs_line(dialect)


@pytest.mark.parametrize("dialect_name", ALL_DIALECTS)
def test_grammar_keywords_can_match(dialect_name: str) -> None:
    """Test that every keyword the grammar uses is one token to the lexer."""
    dialect = _report_dialect(dialect_name)
    found = _unmatchable_keywords(dialect)

    assert not found, _unmatchable_keywords_message(dialect, found)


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


@pytest.mark.parametrize("dialect_name", ALL_DIALECTS)
def test_keyword_parsers_match_their_word(dialect_name: str) -> None:
    """Test that every <Word>KeywordSegment parser matches its word.

    A misnamed one makes the word unparsable wherever grammar uses it.
    """
    dialect = _report_dialect(dialect_name)
    found = _misnamed_keyword_parsers(dialect)

    assert not found, _misnamed_keyword_parsers_message(dialect, found)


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

    assert found == {"ZZORC": ("ZZORCFILE", "dialect_zzmisnamed")}
    assert (
        "- ZZORC (no status): ZzorcKeywordSegment matches ZZORCFILE, defined in"
        in message
    )


@pytest.mark.parametrize("dialect_name", ALL_DIALECTS)
def test_unimplemented_keywords_have_no_own_segment(dialect_name: str) -> None:
    """Test that no unimplemented word also has a hand-written keyword segment.

    The two contradict each other.
    """
    dialect = _report_dialect(dialect_name)
    found = _unimplemented_with_own_segment(dialect)

    assert not found, _unimplemented_with_own_segment_message(dialect, found)


@pytest.mark.parametrize("dialect_name", ALL_DIALECTS)
def test_keyword_names_are_not_taken_by_classes(dialect_name: str) -> None:
    """Test that no keyword's segment name is a segment class.

    Grammar using such a keyword would get the class, not a parser.
    """
    dialect = _report_dialect(dialect_name)
    found = _keyword_names_taken_by_classes(dialect)

    assert not found, _keyword_names_taken_by_classes_message(dialect, found)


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
        expected = {"ZZCLS": (set(), f"dialect_zzcls{status}")}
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

    expected = {"ZZCLS": (set(), "dialect_zzclsparent")}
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


@pytest.mark.parametrize("dialect_name", ALL_DIALECTS)
def test_keywords_have_a_parser(dialect_name: str) -> None:
    """Test that every reserved or unreserved word's segment is a parser.

    A Nothing() or other grammar under a keyword's name means the keyword
    never parses.
    """
    dialect = _report_dialect(dialect_name)
    found = _keywords_without_a_parser(dialect)

    assert not found, _keywords_without_a_parser_message(dialect, found)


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


@pytest.mark.parametrize("dialect_name", ALL_DIALECTS)
def test_keyword_parsers_accept_no_unimplemented_word(dialect_name: str) -> None:
    """Test that no parser making a KeywordSegment accepts an unimplemented word.

    The two contradict each other.
    """
    dialect = _report_dialect(dialect_name)
    found = _keyword_parsers_accepting_unimplemented(dialect)

    assert not found, _keyword_parsers_accepting_unimplemented_message(dialect, found)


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
    _declare(parent, unreserved=["ZZFMT"])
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
    _declare(inline, unimplemented=["ZZB", "ZZC"])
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
    _declare(own, unimplemented=["ZZOWN"])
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


@pytest.mark.parametrize("dialect_name", ALL_DIALECTS)
def test_keyword_lists_hold_only_words(dialect_name: str) -> None:
    """Test that every keyword set entry is a single word."""
    dialect = _report_dialect(dialect_name)
    found = _non_word_keywords(dialect)

    assert not found, _non_word_keywords_message(dialect, found)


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
    dialect = parent.copy_as("zzsettled")
    _declare(dialect, unimplemented=["ZZPARENTWORD", "ZZSETTLED"])
    with _registered(parent):
        findings = _audit_findings("zzsettled", dialect.expand())
    settled = [
        f for f in findings if f.title == "Unimplemented keywords no grammar uses"
    ]

    assert [f.level for f in settled] == ["info"]
    assert "ZZSETTLED" in settled[0].message
    assert "ZZPARENTWORD" not in settled[0].message


def test_unimplemented_words_a_keyword_parser_matches_are_used() -> None:
    """Test that an unimplemented word a keyword parser matches isn't unused.

    The parser is its own warning; here it only means grammar uses the word.
    """
    dialect = load_raw_dialect("ansi").copy_as("zzaccepts")
    _hooked(dialect, _AcceptsUnimplementedSegment)
    _declare(dialect, unimplemented=["ZZACCEPTED", "ZZSETTLED"])

    assert _unused_unimplemented(dialect.expand()) == ["ZZSETTLED"]


def _unimplemented_in_own_grammar_message(
    dialect: Dialect, found: dict[str, set[Owner]]
) -> str:
    """Say which unimplemented words the dialect's own grammar needs."""
    name = dialect.name
    vendor = dialect.formatted_name
    lines = [
        f"{name}'s own grammar uses these words, but they're unimplemented in "
        f"{name}, so that grammar never matches. Either {vendor} has the words, "
        "and they need to be reserved or unreserved, or the grammar is wrong "
        f"for {name}. {_where_keywords_are_set(name)}"
    ]
    details = {
        word: f"in {_where_used(dialect, word, owners)}"
        for word, owners in found.items()
    }
    lines.extend(_details_by_origin(dialect, details, "unimplemented_keywords"))
    return "\n".join(lines)


@pytest.mark.parametrize("dialect_name", ALL_DIALECTS)
def test_unimplemented_keywords_are_not_in_own_grammar(dialect_name: str) -> None:
    """Test that no unimplemented keyword is used by the dialect's own grammar."""
    dialect = _report_dialect(dialect_name)
    found = _unimplemented_in_own_grammar(dialect)

    assert not found, _unimplemented_in_own_grammar_message(dialect, found)


@pytest.mark.parametrize("dialect_name", ALL_DIALECTS)
def test_keyword_statuses_are_disjoint(dialect_name: str) -> None:
    """Test that no word has two statuses that can't go together."""
    dialect = _report_dialect(dialect_name)
    overlaps = _overlaps(dialect)

    assert not overlaps, _overlaps_message(dialect, overlaps)


@pytest.mark.parametrize("dialect_name", ALL_DIALECTS)
def test_grammar_references_resolve(dialect_name: str) -> None:
    """Test that every reference the dialect's grammar can reach resolves."""
    dialect = _report_dialect(dialect_name)
    unresolved = _unresolved_references(dialect)
    keywords = {
        name[: -len("KeywordSegment")].upper(): owners
        for name, owners in unresolved.items()
        if name.endswith("KeywordSegment")
    }
    segments = {
        name: owners
        for name, owners in unresolved.items()
        if not name.endswith("KeywordSegment")
    }

    assert not keywords, _missing_keywords_message(dialect, keywords)
    assert not segments, _missing_segments_message(dialect, segments)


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


def test_undeclared_keywords_are_the_inherited_ones_not_listed() -> None:
    """Test the undeclared set through a parent, a child and a grandchild.

    The child lists two words, so they're declared there; everything it
    inherited from the parent is undeclared, whoever decided it upstream. The
    grandchild lists nothing, so all its words are undeclared.
    """
    parent = load_raw_dialect("ansi").copy_as("zzundeclaredparent")
    _declare(parent, unreserved=["ZZPARENTWORD"], unimplemented=["ZZPARENTOFF"])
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
    assert "- ZZPLAIN (in keyword_reference_test _FaultySegment):" in message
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
    _declare(dialect, unimplemented=["ZZOWNWORD"])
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
    _declare(dialect, unimplemented=["ZZPARENTWORD", "ZZOWNWORD"])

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
    _declare(dialect, unimplemented=["ZZPARENTWORD", "ZZOWNWORD"])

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
        "'ZZWITHIN ZZGROUP' (unreserved, in keyword_reference_test "
        "_SharedUnmatchableSegment): the lexer makes ZZWITHIN, ZZGROUP of it."
    ) in message
    assert "is several tokens to the lexer" in _not_a_word("ZZ-NO-STATUS")

    report = _audit_report_of({"zzunmatchable": expanded}).text
    assert "-- Grammar keywords that can never match (2) [warning] --" in report


def _keywords_used(dialect: Dialect) -> set[str]:
    """The words the dialect's grammar uses as keywords.

    A word is used when grammar the dialect can reach refers to it as a
    keyword, or reaches a parser that matches it as one, like a
    StringParser("TRUE", LiteralKeywordSegment) for a boolean literal.
    """
    used = {
        name[: -len("KeywordSegment")].upper()
        for name in _reference_uses(dialect)
        if name.endswith("KeywordSegment")
    }
    for _, parser in _parser_walk(dialect):
        used |= _keyword_parser_words(parser)
    return used


def _wrapped(words: list[str], indent: str = "    ", width: int = 88) -> list[str]:
    """Words as indented lines of at most width characters."""
    lines: list[str] = []
    line = indent
    for word in words:
        if len(line) + len(word) + 1 > width and line.strip():
            lines.append(line.rstrip())
            line = indent
        line += word + " "
    if line.strip():
        lines.append(line.rstrip())
    return lines


def _word_rows(words: list[str]) -> list[str]:
    """Words as rows under a message item.

    The report indents rows by six, two more than the message's four, so they
    are wrapped two characters short to stay within the report width.
    """
    return _wrapped(words, indent="    ", width=REPORT_WIDTH - 2)


class _Origin(IntEnum):
    """Where a word's status came from, in the order findings list them."""

    DECLARED = 0
    SAME_IN_PARENT = 1
    UNSPECIFIED_UNIMPLEMENTED = 2
    LISTED_ONLY_FUTURE = 3
    RESERVED_MODE_REPLACE = 4
    SET_DIRECTLY = 5


def _status_origins(
    dialect: Dialect, words: list[str], label: str
) -> dict[str, tuple[_Origin, str]]:
    """Where the dialect got each word's status in this keyword set.

    A word the dialect's own declare_keyword_sets() call lists was declared
    here. Any other came from the parent: with the same status, or changed by
    the call (unspecified_parent_keywords="unimplemented", listing it only as
    future reserved, or reserved_mode="replace"). Failing all of those,
    something set it directly. Each word gets its _Origin, which orders the
    origins the same way in every finding, and a sentence fragment saying it.
    """
    status = label.removesuffix("_keywords")
    parent_name = dialect.inherits_from
    undeclared = _undeclared_present_keywords(dialect)
    origins: dict[str, tuple[_Origin, str]] = {}
    for word in sorted(set(words) - undeclared):
        origins[word] = (_Origin.DECLARED, f"declared {status} here")
    inherited = sorted(set(words) & undeclared)
    if not inherited:
        return origins
    # A dialect with no parent declares everything, so undeclared words
    # always have a parent to have come from.
    assert parent_name
    parent = _raw_dialect(parent_name)
    parent_status = set(parent.sets(label))
    parent_reserved = set(parent.sets("reserved_keywords"))
    parent_keywords = parent_reserved | set(parent.sets("unreserved_keywords"))
    made_a_call = dialect._declared_present_keywords is not None
    declared_future = dialect._declared_future_keywords or frozenset()
    for word in inherited:
        if word in parent_status:
            origins[word] = (
                _Origin.SAME_IN_PARENT,
                f"{status} in {parent_name}, and not declared with a present "
                "status here",
            )
        elif (
            made_a_call
            and label == "unimplemented_keywords"
            and word in parent_keywords
        ):
            origins[word] = (
                _Origin.UNSPECIFIED_UNIMPLEMENTED,
                f'{status} because of unspecified_parent_keywords="unimplemented"',
            )
        elif (
            label == "unreserved_keywords"
            and word in parent_reserved
            and word in declared_future
        ):
            # Future reserved means not reserved yet, so the call keeps the
            # word a keyword, as unreserved.
            origins[word] = (
                _Origin.LISTED_ONLY_FUTURE,
                f"reserved in {parent_name}, and listed here only as future "
                "reserved, so unreserved now",
            )
        elif made_a_call and label == "unreserved_keywords" and word in parent_reserved:
            # In add mode an unlisted inherited reserved word stays reserved,
            # so only replace mode makes it unreserved.
            origins[word] = (
                _Origin.RESERVED_MODE_REPLACE,
                f"reserved in {parent_name}, and unreserved here because of "
                'reserved_mode="replace"',
            )
        else:
            origins[word] = (
                _Origin.SET_DIRECTLY,
                f"{status} here, set directly rather than declared",
            )
    return origins


def _origin_groups(
    dialect: Dialect, words: list[str], label: str
) -> list[tuple[str, list[str]]]:
    """These words grouped by where their status came from, in _Origin order."""
    groups: dict[tuple[_Origin, str], list[str]] = {}
    for word, origin in _status_origins(dialect, words, label).items():
        groups.setdefault(origin, []).append(word)
    return [(origin, sorted(group)) for (_, origin), group in sorted(groups.items())]


def _words_by_origin(dialect: Dialect, words: list[str], label: str) -> list[str]:
    """Message lines listing these words under a heading for each origin."""
    lines: list[str] = []
    for origin, group in _origin_groups(dialect, words, label):
        lines.append(f"- {len(group)} {origin}:")
        lines.extend(_word_rows(group))
    return lines


def _details_by_origin(
    dialect: Dialect, details: dict[str, str], label: str
) -> list[str]:
    """Message lines giving each word's details, under a heading for each origin.

    One row per word, as "WORD: details", for findings whose details fit on
    one. The report wraps a long row with a hanging indent.
    """
    lines: list[str] = []
    for origin, group in _origin_groups(dialect, list(details), label):
        lines.append(f"- {len(group)} {origin}:")
        lines.extend(f"    {word}: {details[word]}" for word in group)
    return lines


def _undeclared_used_keywords(dialect: Dialect) -> dict[str, list[str]]:
    """Reserved and unreserved words grammar uses that the dialect didn't declare.

    Keyed by keyword set. Unimplemented ones aren't here: grammar that uses
    one stops matching, and "Inherited grammar that stops matching" lists
    those.
    """
    words = _undeclared_present_keywords(dialect) & _keywords_used(dialect)
    found: dict[str, list[str]] = {}
    for label in ("reserved_keywords", "unreserved_keywords"):
        in_set = sorted(words & dialect.sets(label))
        if in_set:
            found[label] = in_set
    return found


def _undeclared_used_message(dialect: Dialect, found: dict[str, list[str]]) -> str:
    """List inherited keywords grammar uses that the dialect didn't declare."""
    name = dialect.name
    lines = [
        f"{name}'s grammar uses these keywords, but {name}'s "
        "declare_keyword_sets() call doesn't list them: they are keywords here "
        f"only because {dialect.inherits_from} has them. If {name}'s server has "
        "a word, list it with its status. If it doesn't, list it as "
        "unimplemented; step 4 of the guide at the top of "
        "test/dialects/keyword_reference_test.py says what to do with the "
        "grammar that then stops matching."
    ]
    for label, words in found.items():
        lines.extend(_words_by_origin(dialect, words, label))
    return "\n".join(lines)


def _undeclared_tally(dialect: Dialect, info_shown: bool) -> list[str]:
    """Sentences counting the keywords the dialect didn't declare, by origin.

    One sentence for each way such a word got its status, in _Origin order,
    each saying how many of them grammar uses. Empty for a dialect with no
    parent, which declares all its words.
    """
    undeclared = _undeclared_present_keywords(dialect)
    if not undeclared:
        return []
    parent_name = dialect.inherits_from
    by_origin: dict[_Origin, set[str]] = {}
    for label in ("reserved_keywords", "unreserved_keywords", "unimplemented_keywords"):
        words = sorted(undeclared & dialect.sets(label))
        for word, (origin, _) in _status_origins(dialect, words, label).items():
            by_origin.setdefault(origin, set()).add(word)
    how = {
        _Origin.SAME_IN_PARENT: (
            f"inherited keyword(s) kept from {parent_name} without being declared here"
        ),
        _Origin.UNSPECIFIED_UNIMPLEMENTED: (
            "inherited keyword(s) made unimplemented by "
            'unspecified_parent_keywords="unimplemented"'
        ),
        _Origin.LISTED_ONLY_FUTURE: (
            f"inherited keyword(s) reserved in {parent_name}, and unreserved here "
            "because they're listed only as future reserved"
        ),
        _Origin.RESERVED_MODE_REPLACE: (
            f"inherited keyword(s) reserved in {parent_name}, and unreserved here "
            'because of reserved_mode="replace"'
        ),
        _Origin.SET_DIRECTLY: "keyword(s) set directly here rather than declared",
    }
    used = _keywords_used(dialect)
    sentences = [
        f"{len(words)} {how[origin]}. Grammar uses {len(words & used)} of them."
        for origin, words in sorted(by_origin.items())
    ]
    if not info_shown:
        sentences.append("--level info lists them.")
    return sentences


def _unused_finding(name: str, dialect: Dialect) -> "Finding | None":
    """The dialect's unreserved keywords no grammar it can reach uses.

    Used means referred to as a keyword. An entry is a lead, not a verdict:
    it may be syntax sqlfluff doesn't parse yet, a word that can go, or a
    function name the function-name parser matches, like ABS.
    """
    unreserved = dialect.sets("unreserved_keywords")
    unused = sorted(unreserved - _keywords_used(dialect))
    if not unused:
        return None
    lines = [
        "These are unreserved and do not change parsing, but RF04 flags them "
        "as keywords when used as names. That might or might not be "
        "intentional. These are leads to follow, not a to-do list: "
        "check each against the server's docs, and against how sqlfluff parses "
        "it today, before changing grammar or keyword lists."
    ]
    lines.extend(_words_by_origin(dialect, unused, "unreserved_keywords"))
    return Finding(
        "Unreserved keywords no grammar uses",
        "info",
        len(unused),
        "\n".join(lines),
        f"{len(unused)} of {len(unreserved)}",
    )


def _never_used_finding(dialects: dict[str, Dialect]) -> "Finding | None":
    """Listed keywords that no grammar in any of these dialects uses.

    For one dialect this would repeat its own unused-keywords list, so it is
    only made for two or more.
    """
    if len(dialects) < 2:
        return None
    used: set[str] = set()
    listed: set[str] = set()
    for dialect in dialects.values():
        used |= _keywords_used(dialect)
        for label in ("reserved_keywords", "unreserved_keywords"):
            listed |= dialect.sets(label)
    never = sorted(listed - used)
    if not never:
        return None
    message = "\n".join(
        [
            "Reserved or unreserved in at least one of these dialects, and used "
            "by the grammar of none of them. These are leads to investigate, not "
            "a to-do list: check each against the servers' docs, and against how "
            "sqlfluff parses it today, before changing grammar or keyword lists.",
            "- the dialects:",
            *_word_rows(sorted(dialects)),
            "- the words:",
            *_word_rows(never),
        ]
    )
    return Finding(
        f"Reserved or unreserved keywords no grammar in these {len(dialects)} "
        "dialects uses",
        "info",
        len(never),
        message,
    )


def _with_descendants(dialect_names: list[str]) -> list[str]:
    """These dialects and every dialect that inherits from them, at any depth.

    Grammar added to a dialect reaches its children, so a change is checked
    there too, without the person making it having to know the family tree.
    """
    parents = {name: load_raw_dialect(name).inherits_from for name in ALL_DIALECTS}
    chosen = list(dialect_names)
    for name in ALL_DIALECTS:
        ancestor = parents[name]
        while ancestor is not None and ancestor not in dialect_names:
            ancestor = parents.get(ancestor)
        if ancestor is not None and name not in chosen:
            chosen.append(name)
    return chosen


def test_with_descendants_adds_children_at_any_depth() -> None:
    """Test that naming a parent dialect also checks the dialects below it."""
    assert _with_descendants(["mysql"]) == ["mysql", "doris", "mariadb", "starrocks"]
    assert _with_descendants(["tsql"]) == ["tsql"]
    assert set(_with_descendants(["ansi"])) == set(ALL_DIALECTS)


def _audit_report(
    dialect_names: list[str],
    level: str = "warning",
    named: frozenset[str] = frozenset(),
    show_children: bool = True,
) -> "AuditReport":
    """What the checks in this file find in each of these dialects.

    Errors and warnings are the failures pytest would show.
    """
    return _audit_report_of(
        {name: _report_dialect(name) for name in dialect_names},
        level,
        named,
        show_children,
    )


@functools.lru_cache(maxsize=None)
def _report_dialect(name: str) -> Dialect:
    """A real dialect for the report, expanded once and shared.

    Expanding a dialect makes a new object, so without this every report would
    walk every dialect again. The report never changes a dialect it reads.
    """
    return dialect_selector(name)


def _switched_off(dialect: Dialect) -> dict[str, set[Owner]]:
    """Unimplemented words that grammar the dialect can reach uses."""
    uses = _reference_uses(dialect)
    found: dict[str, set[Owner]] = {}
    for word in dialect.sets("unimplemented_keywords"):
        owners = uses.get(word.capitalize() + "KeywordSegment")
        if owners:
            found[word] = owners
    return found


def _unused_unimplemented(dialect: Dialect) -> list[str]:
    """Unimplemented words that no grammar the dialect can reach uses.

    Used means the same as for the unreserved words no grammar uses: see
    _keywords_used().
    """
    unimplemented = dialect.sets("unimplemented_keywords")
    return sorted(unimplemented - _keywords_used(dialect))


def _unused_unimplemented_message(dialect: Dialect, words: list[str]) -> str:
    """List unimplemented words that no longer hide any grammar."""
    name = dialect.name
    return "\n".join(
        [
            f"Unimplemented in {name}, and no grammar {name} reaches uses "
            "them: grammar that needed them is overridden, or was never "
            "inherited. This is where a word the server lacks should end up.",
            *_words_by_origin(dialect, words, "unimplemented_keywords"),
        ]
    )


def _future_only_words(dialect: Dialect) -> list[str]:
    """Words whose only status in the dialect is future reserved."""
    present = set().union(
        *(
            dialect.sets(label)
            for label in (
                "reserved_keywords",
                "unreserved_keywords",
                "unimplemented_keywords",
            )
        )
    )
    return sorted(dialect.sets("future_reserved_keywords") - present)


def _future_only_message(name: str, words: list[str]) -> str:
    """Explain words that are only future reserved, so they don't puzzle anyone."""
    return "\n".join(
        [
            f"These words are only future reserved in {name}. The vendor "
            "plans to reserve them, but they have no present status, so they "
            "aren't keywords now: grammar can't use them (a reference to one "
            "doesn't resolve), and lint rules see them only as future reserved. "
            f"Give one a present status, usually unreserved, if {name}'s grammar "
            "needs it.",
            "- the words:",
            *_word_rows(words),
        ]
    )


REPORT_WIDTH = 88


def _heading(text: str, rule: str) -> list[str]:
    """A heading line padded with a rule to the report width."""
    return [f"{rule}{rule} {text} ".ljust(REPORT_WIDTH, rule)]


def _paragraph(text: str, indent: str) -> list[str]:
    """Text wrapped to the report width, keeping words (and pasted calls) whole."""
    return textwrap.wrap(
        text,
        width=REPORT_WIDTH,
        initial_indent=indent,
        subsequent_indent=indent,
        break_long_words=False,
        break_on_hyphens=False,
    )


def _render_message(message: str) -> list[str]:
    """A check's message laid out for reading: paragraphs, then one item each.

    The messages are written for pytest: an introduction, items starting "- "
    (a word or reference and its advice), rows indented by four spaces (a
    list under an item), lines indented by two (more advice for the item),
    and closing notes. Here each item gets its own block, separated by blank
    lines, wrapped with hanging indents. A row too long for the report wraps
    with a hanging indent too, so its continuation can't pass for a row.
    """
    lines: list[str] = []
    for line in message.splitlines():
        if line.startswith("    "):
            lines.extend(
                textwrap.wrap(
                    line.strip(),
                    width=REPORT_WIDTH,
                    initial_indent="      ",
                    subsequent_indent="        ",
                    break_long_words=False,
                    break_on_hyphens=False,
                )
            )
        elif line.startswith("  "):
            lines.extend(_paragraph(line.strip(), "      "))
        elif line.startswith("- "):
            item = line[2:]
            if item.endswith(":"):
                head, rest = item, ""
            elif "): " in item:
                head, _, rest = item.partition("): ")
                head += "):"
            else:
                head, _, rest = item.partition(": ")
                head += ":"
            lines.append("")
            lines.extend(
                textwrap.wrap(
                    f"* {head}",
                    width=REPORT_WIDTH,
                    initial_indent="  ",
                    subsequent_indent="    ",
                    break_long_words=False,
                    break_on_hyphens=False,
                )
            )
            if rest:
                lines.extend(_paragraph(rest, "      "))
        else:
            lines.append("")
            lines.extend(_paragraph(line, "  "))
    return lines


LEVELS = ("error", "warning", "notice", "info")

# How the footer names each level's hidden findings.
_LEVEL_PLURALS = {
    "error": "Errors",
    "warning": "Warnings",
    "notice": "Notices",
    "info": "Info",
}


class Finding(NamedTuple):
    """One kind of problem, or lead, found in a dialect.

    error: a statement reaching the grammar crashes. warning: the audit fails
    on it, but nothing crashes. notice: a lead worth a person's look, not a
    problem. info: an inventory of facts about the dialect.
    """

    title: str
    level: str
    number: int
    message: str
    number_text: str = ""


def _segments_by_dialect(
    owners: set[Owner], sources: Optional[dict[Owner, tuple[Owner, bool]]] = None
) -> str:
    """The segments, each group after the dialect that defines it.

    Like "ansi DateTimeLiteralGrammar, IntervalExpressionSegment; in tsql
    PartitionClauseSegment", for a caller to put after "in": the definitions
    in use, which are the ones to read or override. A segment whose use is
    its parent's grammar, as sources says, is named on its own with where
    that grammar came from: "postgres AccessPermissionSegment (copied from
    ansi AccessPermissionSegment)".
    """
    sources = sources or {}
    by_dialect: dict[str, list[str]] = {}
    from_parent: list[str] = []
    for segment, module in owners:
        dialect_name = module.removeprefix("dialect_")
        source = sources.get((segment, module))
        if source is None:
            by_dialect.setdefault(dialect_name, []).append(segment)
            continue
        (source_segment, source_module), copied = source
        how = "copied from" if copied else "using"
        from_parent.append(
            f"{dialect_name} {segment} ({how} "
            f"{source_module.removeprefix('dialect_')} {source_segment})"
        )
    groups = [
        f"{dialect_name} {', '.join(sorted(segments))}"
        for dialect_name, segments in sorted(by_dialect.items())
    ]
    return "; in ".join(groups + sorted(from_parent))


def _switched_off_message(dialect: Dialect, switched_off: dict[str, set[Owner]]) -> str:
    """List inherited grammar that stops matching because of unimplemented words."""
    name = dialect.name
    lines = [
        f"These words are unimplemented in {name}, so inherited grammar that "
        "needs them stops matching. Check that the server really lacks them. "
        "Step 4 of the guide at the top of "
        "test/dialects/keyword_reference_test.py says what to do with each."
    ]
    details = {
        word: f"in {_where_used(dialect, word, owners)}"
        for word, owners in switched_off.items()
    }
    lines.extend(_details_by_origin(dialect, details, "unimplemented_keywords"))
    return "\n".join(lines)


def _audit_findings(name: str, dialect: Dialect) -> list[Finding]:
    """Everything found in a dialect, most severe first."""
    unresolved = _unresolved_references(dialect)
    keywords = {
        reference[: -len("KeywordSegment")].upper(): owners
        for reference, owners in unresolved.items()
        if reference.endswith("KeywordSegment")
    }
    segments = {
        reference: owners
        for reference, owners in unresolved.items()
        if not reference.endswith("KeywordSegment")
    }
    overlaps = _overlaps(dialect)
    own_unimplemented = _unimplemented_in_own_grammar(dialect)
    # The notice is about inherited grammar. A use in the dialect's own grammar
    # is the warning above, so it isn't repeated there.
    switched_off: dict[str, set[Owner]] = {}
    for word, owners in _switched_off(dialect).items():
        inherited = owners - own_unimplemented.get(word, set())
        if inherited:
            switched_off[word] = inherited
    findings: list[Finding] = []
    if keywords:
        findings.append(
            Finding(
                "Missing keywords",
                "error",
                len(keywords),
                _missing_keywords_message(dialect, keywords),
            )
        )
    if segments:
        findings.append(
            Finding(
                "Missing segments",
                "error",
                len(segments),
                _missing_segments_message(dialect, segments),
            )
        )
    if own_unimplemented:
        findings.append(
            Finding(
                "Unimplemented words in own grammar",
                "warning",
                len(own_unimplemented),
                _unimplemented_in_own_grammar_message(dialect, own_unimplemented),
            )
        )
    unmatchable = _unmatchable_keywords(dialect)
    if unmatchable:
        findings.append(
            Finding(
                "Grammar keywords that can never match",
                "warning",
                len(unmatchable),
                _unmatchable_keywords_message(dialect, unmatchable),
            )
        )
    misnamed = _misnamed_keyword_parsers(dialect)
    if misnamed:
        findings.append(
            Finding(
                "Keyword parsers that don't match their word",
                "warning",
                len(misnamed),
                _misnamed_keyword_parsers_message(dialect, misnamed),
            )
        )
    no_parser = _keywords_without_a_parser(dialect)
    if no_parser:
        findings.append(
            Finding(
                "Keywords without a parser",
                "warning",
                len(no_parser),
                _keywords_without_a_parser_message(dialect, no_parser),
            )
        )
    taken = _keyword_names_taken_by_classes(dialect)
    if taken:
        findings.append(
            Finding(
                "Keyword names taken by a segment class",
                "error",
                len(taken),
                _keyword_names_taken_by_classes_message(dialect, taken),
            )
        )
    accepted = _keyword_parsers_accepting_unimplemented(dialect)
    if accepted:
        findings.append(
            Finding(
                "Unimplemented words a keyword parser accepts",
                "warning",
                len(accepted),
                _keyword_parsers_accepting_unimplemented_message(dialect, accepted),
            )
        )
    own_segment = _unimplemented_with_own_segment(dialect)
    if own_segment:
        findings.append(
            Finding(
                "Unimplemented words with their own segment",
                "warning",
                len(own_segment),
                _unimplemented_with_own_segment_message(dialect, own_segment),
            )
        )
    non_words = _non_word_keywords(dialect)
    if non_words:
        findings.append(
            Finding(
                "Keyword list entries that aren't words",
                "warning",
                len(non_words),
                _non_word_keywords_message(dialect, non_words),
            )
        )
    if overlaps:
        findings.append(
            Finding(
                "Two statuses",
                "warning",
                len(overlaps),
                _overlaps_message(dialect, overlaps),
            )
        )
    future_only = _future_only_words(dialect)
    if future_only:
        findings.append(
            Finding(
                "Keywords only future reserved",
                "info",
                len(future_only),
                _future_only_message(name, future_only),
            )
        )
    if switched_off:
        findings.append(
            Finding(
                "Inherited grammar that stops matching",
                "notice",
                len(switched_off),
                _switched_off_message(dialect, switched_off),
            )
        )
    undeclared_used = _undeclared_used_keywords(dialect)
    if undeclared_used:
        findings.append(
            Finding(
                "Inherited keywords grammar uses, not declared with a present "
                "status here",
                "info",
                sum(len(words) for words in undeclared_used.values()),
                _undeclared_used_message(dialect, undeclared_used),
            )
        )
    unused_unimplemented = _unused_unimplemented(dialect)
    if unused_unimplemented:
        findings.append(
            Finding(
                "Unimplemented keywords no grammar uses",
                "info",
                len(unused_unimplemented),
                _unused_unimplemented_message(dialect, unused_unimplemented),
            )
        )
    unused = _unused_finding(name, dialect)
    if unused:
        findings.append(unused)
    return findings


def _level_counts(findings: list[Finding]) -> dict[str, int]:
    """How many findings of each level, by number of items."""
    counts = dict.fromkeys(LEVELS, 0)
    for finding in findings:
        counts[finding.level] += finding.number
    return counts


def _level_count(count: int, level: str) -> str:
    """A count of findings at a level: '2 notices', '631 info'."""
    if level == "info":
        return f"{count} info"
    return _plural(count, level)


def _plural(count: int, word: str) -> str:
    """A count and a word, plural unless the count is one."""
    return f"{count} {word}" if count == 1 else f"{count} {word}s"


class AuditReport(NamedTuple):
    """The report's text, and whether a dialect failed."""

    text: str
    failed: bool


def _problem_counts(found: list[Finding]) -> str:
    """'5 errors, 39 warnings', leaving out notices, info and zero counts."""
    counts = _level_counts(found)
    return ", ".join(
        _plural(counts[lvl], lvl) for lvl in ("error", "warning") if counts[lvl]
    )


def _verdict(
    findings: dict[str, list[Finding]], named: set[str]
) -> tuple[list[str], bool]:
    """The pass or fail lines for the report, and whether it failed.

    Every dialect in the report decides. With dialects named, the report
    holds them and their descendants, because a change to a dialect reaches
    them: a parent's change that breaks a child fails.
    """

    def has_problems(name: str) -> bool:
        return any(finding.level in ("error", "warning") for finding in findings[name])

    judged = list(findings)
    if named:
        named_judged = [name for name in judged if name in named]
        inherited = len(judged) - len(named_judged)
        if len(named_judged) == 1:
            subject = named_judged[0]
        else:
            subject = f"the {len(named_judged)} named dialects"
        if inherited:
            parent = "it" if len(named_judged) == 1 else "them"
            scope = (
                f"{subject} and the {inherited} dialect(s) that inherit from {parent}"
            )
            what = f"dialects checked ({scope})"
        else:
            scope = subject
            what = "named dialects"
    else:
        what = "dialects"
        scope = f"the {len(judged)} {what}"
    failing = [name for name in judged if has_problems(name)]
    if failing:
        detail = ", ".join(
            f"{name} ({_problem_counts(findings[name])})" for name in failing
        )
        if len(judged) == 1:
            lines = [f"*** FAIL *** {detail}."]
        else:
            lines = [
                f"*** FAIL *** {len(failing)} of {len(judged)} {what} "
                f"{'has' if len(failing) == 1 else 'have'} errors or warnings: "
                f"{detail}."
            ]
    elif len(judged) == 1:
        lines = [f"*** PASS *** {judged[0]} has no errors or warnings."]
    else:
        lines = [f"*** PASS *** {scope} have no errors or warnings."]
    return lines, bool(failing)


def _audit_report_of(
    dialects: dict[str, Dialect],
    level: str = "warning",
    named: frozenset[str] = frozenset(),
    show_children: bool = True,
) -> AuditReport:
    """The audit report for these dialects, by name, down to a level.

    named are the dialects asked about; the verdict covers them and their
    descendants, or every dialect when none are named. Findings below the level
    are counted in a footer, never silently dropped. Without show_children,
    the named dialects' descendants are audited and counted in the verdict
    and the summary, but get no sections of their own.
    """
    shown_levels = LEVELS[: LEVELS.index(level) + 1]
    findings = {name: _audit_findings(name, d) for name, d in dialects.items()}
    if show_children or not named:
        sectioned = list(findings)
        never = _never_used_finding(dialects)
    else:
        sectioned = [name for name in findings if name in named]
        never = None
    children_not_shown = [name for name in findings if name not in sectioned]
    children_shown = [name for name in sectioned if named and name not in named]
    verdict_lines, failed = _verdict(findings, set(named))
    verdict = [
        wrapped
        for line in verdict_lines
        for wrapped in textwrap.wrap(line, REPORT_WIDTH, subsequent_indent="  ")
    ]
    lines = list(verdict)
    lines.append("")
    lines.extend(_heading("Keyword audit", "="))
    lines.extend(
        _paragraph(
            "What the checks in test/dialects/keyword_reference_test.py find in "
            "each dialect. Errors crash the parser; warnings fail the audit "
            "without crashing; notices are leads worth a look, not problems; info "
            "is an inventory. Passing means nothing crashes and no check fails; "
            "it doesn't mean a dialect's keyword lists match its server. A "
            "dialect's tests fail on its errors and warnings. How to set up a dialect's keywords, and reconcile them "
            "with its server as far as you want to go, is in the docstring at "
            "the top of test/dialects/keyword_reference_test.py.",
            "",
        )
    )
    lines.append("")
    width = max(len(name) for name in dialects)
    for name, found in findings.items():
        counts = _level_counts(found)
        passes = not counts["error"] and not counts["warning"]
        # Errors and warnings decide, so they are always shown, zeros too;
        # notices and info only when there are some.
        parts = [
            _level_count(counts[lvl], lvl)
            for lvl in LEVELS
            if lvl in ("error", "warning") or counts[lvl]
        ]
        lines.extend(
            textwrap.wrap(
                f"{name.ljust(width)}  {'PASS' if passes else 'FAIL'}  "
                f"{', '.join(parts)}",
                width=REPORT_WIDTH,
                initial_indent="  ",
                subsequent_indent=" " * (2 + width + 2 + 4 + 2),
                break_long_words=False,
            )
        )
    if children_not_shown:
        lines.append("")
        lines.extend(
            _paragraph(
                f"Not shown (--no-children): {', '.join(children_not_shown)}. "
                "They are still audited, and count toward the verdict. Run "
                "without --no-children to see them.",
                "  ",
            )
        )
    hidden: dict[str, list[str]] = {}
    for name in sectioned:
        found = findings[name]
        counts = _level_counts(found)
        lines.append("")
        lines.append("")
        lines.extend(_heading(name, "="))
        tally = _undeclared_tally(dialects[name], "info" in shown_levels)
        if tally:
            lines.append("")
            for sentence in tally:
                lines.extend(_paragraph(sentence, "  "))
        if not counts["error"] and not counts["warning"]:
            lines.append("")
            lines.append("  No errors or warnings.")
        for finding in found:
            if finding.level not in shown_levels:
                hidden.setdefault(finding.level, []).append(
                    f"{finding.number_text or finding.number} "
                    f"{finding.title.lower()} in {name}"
                )
                continue
            count = finding.number_text or str(finding.number)
            lines.append("")
            lines.extend(_heading(f"{finding.title} ({count}) [{finding.level}]", "-"))
            lines.extend(_render_message(finding.message))
        if "warning" not in shown_levels and counts["warning"]:
            lines.append("")
            lines.extend(
                _paragraph(
                    f"The audit would also fail on "
                    f"{_plural(counts['warning'], 'warning')} not shown here. Run "
                    "with --level warning to see them.",
                    "  ",
                )
            )
    if never:
        if never.level in shown_levels:
            lines.append("")
            lines.append("")
            lines.extend(
                _heading(f"{never.title} ({never.number}) [{never.level}]", "=")
            )
            lines.extend(_render_message(never.message))
        else:
            hidden.setdefault(never.level, []).append(
                f"{never.number} {never.title.lower()}"
            )
    if hidden:
        lines.append("")
        lines.append("")
    # Each line starts with what the hidden findings are, so a reader scanning
    # the footer doesn't take notices for warnings. A blank line separates the
    # levels.
    groups_written = 0
    for hidden_level in LEVELS:
        items = hidden.get(hidden_level)
        if items:
            if groups_written:
                lines.append("")
            groups_written += 1
            lines.append(
                f"{_LEVEL_PLURALS[hidden_level]} not shown ({len(items)}). Show them "
                f"with --level {hidden_level}:"
            )
            for item in items:
                lines.extend(_paragraph(item, "  "))
    # At notice and info a parent's report is mostly its children's, so the
    # way to see only the parent is given where a reader ends up after
    # scrolling, just above the verdict.
    if children_shown and level in ("notice", "info"):
        lines.append("")
        lines.append("")
        lines.extend(
            _paragraph(
                f"This report includes {len(children_shown)} dialect(s) that "
                f"inherit from {', '.join(sorted(named))}. Add --no-children to "
                "see only the named ones; the others are still audited, and still "
                "count toward the verdict.",
                "",
            )
        )
    lines.append("")
    lines.append("")
    lines.extend(verdict)
    return AuditReport("\n".join(lines), failed)


def _parse_args(argv: list[str]) -> tuple[list[str], str, bool]:
    """The dialect names, the level and whether to show children.

    Usage: keyword_reference_test.py [--level error|warning|notice|info]
    [--no-children] [dialect ...]
    """
    level = "warning"
    names: list[str] = []
    show_children = True
    args = iter(argv)
    for arg in args:
        if arg == "--no-children":
            show_children = False
        elif arg == "--level":
            level = next(args, "")
            if level not in LEVELS:
                raise SystemExit(f"--level takes one of: {', '.join(LEVELS)}.")
        elif arg.startswith("--level="):
            level = arg.split("=", 1)[1]
            if level not in LEVELS:
                raise SystemExit(f"--level takes one of: {', '.join(LEVELS)}.")
        else:
            names.append(arg)
    unknown = [name for name in names if name not in ALL_DIALECTS]
    if unknown:
        raise SystemExit(
            f"Unknown dialect(s): {', '.join(unknown)}. "
            f"Dialects: {', '.join(ALL_DIALECTS)}."
        )
    if not show_children and not names:
        raise SystemExit("--no-children needs dialect names: it hides their children.")
    return names, level, show_children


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
    assert "ZZPLAIN (in keyword_reference_test _FaultySegment" in report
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
        "      ZZTERMINATOR: in keyword_reference_test _FaultySegment" in report
    )
    assert "-- Keyword list entries that aren't words (1) [warning] --" in report


def test_audit_report_shows_a_dialect_its_pytest_failures() -> None:
    """Test that a broken dialect gets the messages pytest gives it."""
    broken = _faulty_dialect("zzbroken")
    broken.sets("unreserved_keywords").add("ZZSELECT")
    own = load_raw_dialect("ansi").copy_as("zzown")
    _hooked(own, _OwnGrammarSegment)
    _declare(own, unimplemented=["ZZOWNWORD"])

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
    parent = load_raw_dialect("ansi").copy_as("zzoriginsparent")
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
    off = parent.copy_as("zzoriginsoff")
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


# ANSI colours for the verdict markers, red for FAIL and green for PASS.
_VERDICT_COLOURS = {"*** FAIL ***": "\033[1;31m", "*** PASS ***": "\033[1;32m"}


def _coloured(text: str) -> str:
    """The report with its verdict markers coloured, for a terminal."""
    for marker, colour in _VERDICT_COLOURS.items():
        text = text.replace(marker, f"{colour}{marker}\033[0m")
    return text


def _use_colour(stream: object, environ: Mapping[str, str]) -> bool:
    """Whether to colour output: only on a terminal, and not under NO_COLOR."""
    isatty = getattr(stream, "isatty", None)
    return bool(isatty and isatty()) and "NO_COLOR" not in environ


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


if __name__ == "__main__":  # pragma: no cover
    # Piped into head or less, end quietly when the reader stops, like any
    # Unix tool, instead of Python's BrokenPipeError. Windows has no SIGPIPE.
    if hasattr(signal, "SIGPIPE"):
        signal.signal(signal.SIGPIPE, signal.SIG_DFL)
    # With dialect names as arguments, report on those and their descendants.
    names, level, show_children = _parse_args(sys.argv[1:])
    chosen = _with_descendants(names) if names else ALL_DIALECTS
    report = _audit_report(chosen, level, frozenset(names), show_children)
    if _use_colour(sys.stdout, os.environ):
        print(_coloured(report.text))
    else:
        print(report.text)
    sys.exit(1 if report.failed else 0)
