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

You get these almost for free by using declare_keyword_sets(), and
test/dialects/keyword_reference_test.py locks them in for every dialect, in CI.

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

   unspecified_parent_keywords decides the default for inherited keywords you
   don't list. "unreserved" keeps them as keywords, which suits a dialect that
   follows its parent closely: words it doesn't list are likely ones its
   server shares with its parent but doesn't publish. "unimplemented" (with
   reserved_mode="replace") makes them unimplemented, which suits a dialect
   that only borrows its parent's syntax and has lists complete for its
   server. Step 3 shows what your lists leave out, under either default.

This is a good place to stop. You never have to do step 3 or later, but if you
want RF04 cleaned up, or want to know what your lists leave out, do step 3.

Optional:

3. Find out what your lists leave out. Run
   ``python utils/keyword_audit.py <dialect> --level info``. "Inherited
   keywords grammar uses, not declared with a present status here" lists
   every inherited keyword your grammar needs that your lists don't cover,
   with where grammar uses it, the dialect that grammar comes from, and
   whether your dialect copied it. For each word:

   - If your server has it, list it in unreserved= or reserved=, with a
     comment saying where it comes from.
   - If it doesn't, list it in unimplemented=. Grammar that uses it then
     stops matching. In your own grammar that's a warning, so fix the
     grammar. In inherited grammar it's info, since you said so on purpose,
     and you can also override that grammar in your own dialect, with
     Nothing() or with a copy of the parent's grammar minus the parts your
     server lacks, so anyone reading the code later can see it.

   The report shows what to decide, not the answers: check each word against
   the server's docs or behaviour. If your vendor publishes only its reserved
   words, expect a long list. "Unreserved keywords no grammar uses" lists the
   inherited words nothing needs; RF04 still flags them.

   Then decide the default for words you still don't list, with
   unspecified_parent_keywords: keep "unreserved", or switch to
   "unimplemented" (with reserved_mode="replace"), which also takes the
   unused ones out of RF04. Either is defensible; it depends on which
   default you want for a word nobody has checked. Run --level notice to see
   the inherited grammar "unimplemented" switches off, and don't pick it only
   to quiet RF04.

   You can list a word in unimplemented= at any time, under either default,
   but only with evidence. A word missing from a vendor's grammar file isn't
   enough on its own: the server may still accept it as a plain identifier.

Even more optional:

4. Update your keyword lists from the server's docs or source at least every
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

What the audit checks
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
where, and what has to become true. test/utils/keyword_audit_test.py checks the
checker itself, so that a gap in it fails rather than quietly checking less.

The report
==========

Run ``python utils/keyword_audit.py`` for a report, which ends in PASS or FAIL
and exits 1 on FAIL. Passing means nothing crashes and no check fails, not that
the keyword lists are right. It shows what these checks find in each dialect:
errors and warnings are the failures CI would show. Inherited grammar that
stops matching is reported once, in the dialect where it first stops: as a
notice, unless that dialect named the word in its own unimplemented= list,
which shows it meant it, and makes it info. Also as info: the keywords no
grammar uses, inherited keywords grammar uses that the dialect didn't declare,
unimplemented words no ancestor has, and words that are only future reserved. --level error, warning, notice or info
sets how much is shown. Name dialects as arguments to
report on just those and the dialects that inherit from them, as the parser's
"not found in the ... dialect" errors suggest. The verdict then counts those
descendants too; --no-children leaves their sections out, but they still count.
"""

import contextlib
import functools
import inspect
import os
import re
import signal
import sys
import textwrap
from collections.abc import Iterator, Mapping
from difflib import get_close_matches
from enum import IntEnum
from typing import Any, NamedTuple, Optional, Union
from weakref import WeakKeyDictionary

from sqlfluff.core.dialects import (
    _dialect_lookup,
    dialect_selector,
    load_raw_dialect,
)
from sqlfluff.core.dialects.base import (
    KEYWORD_STATUS_SETS,
    Dialect,
)
from sqlfluff.core.parser import (
    BaseSegment,
    KeywordSegment,
    MultiStringParser,
    RegexParser,
    StringParser,
    TypedParser,
)
from sqlfluff.core.parser.grammar.base import BaseGrammar, Nothing, Ref
from sqlfluff.core.parser.lexer import PyLexer
from sqlfluff.core.parser.parsers import BaseParser

# Which grammar each copy was made from.
#
# A dialect often builds its grammar by copying its parent's:
# parent.X.match_grammar.copy(insert=[...]). copy() copies every grammar
# element inside, so the copy shares no objects with the parent's grammar.
# Nothing on the copy says where it came from, and core shouldn't carry that
# link just for the audit. But the audit needs it: a keyword problem in
# grammar the dialect copied belongs to the parent, not the dialect, and
# blaming the wrong one sends someone to fix the wrong file.
#
# So the audit replaces BaseGrammar.copy with _copy_and_record(), which does
# the real copy and notes which grammar it came from. That has to start
# before any dialect module is imported, because a dialect copies grammar
# while it is being imported. The audit's command line starts it first thing,
# and test/conftest.py starts it before the test suite loads anything.

# BaseGrammar.copy as core defines it, saved before record_grammar_copies()
# replaces it. _copy_and_record() calls this to do the real copy; calling
# BaseGrammar.copy there would call _copy_and_record() again, forever.
_ORIGINAL_COPY = BaseGrammar.copy

# id(copy) -> (copy, original). Python reuses an object's id once the object
# is gone, so this holds the copy too: while the copy is alive, no other
# object can have its id. Holding the original also keeps a chain of copies
# linked when the middle one is thrown away, as in X.copy(...).copy(...).
# Keyed by id, not by the grammar itself, because grammars with the same
# contents compare equal, and two equal copies made by different dialects
# must not share an entry.
_ORIGINAL_BY_COPY_ID: dict[int, tuple[BaseGrammar, BaseGrammar]] = {}

# Why _ORIGINAL_BY_COPY_ID may be missing copies, or None if it can't be.
# Set by record_grammar_copies().
_WHY_COPIES_MAY_BE_MISSING: Optional[str] = (
    "record_grammar_copies() hasn't been called."
)


def _copy_and_record(self: BaseGrammar, *args: Any, **kwargs: Any) -> BaseGrammar:
    """BaseGrammar.copy, noting which grammar the copy was made from."""
    copied = _ORIGINAL_COPY(self, *args, **kwargs)
    _ORIGINAL_BY_COPY_ID[id(copied)] = (copied, self)
    return copied


def record_grammar_copies() -> None:
    """Start noting which grammar each copy() was made from.

    Call it before any dialect module is imported. Calling it again does
    nothing: the first call decides whether the record can be trusted.
    """
    global _WHY_COPIES_MAY_BE_MISSING
    if BaseGrammar.copy is _copy_and_record:
        return
    loaded_early = sorted(
        name for name in sys.modules if name.startswith("sqlfluff.dialects.dialect_")
    )
    if not inspect.isfunction(_ORIGINAL_COPY):
        # mypyc compiles methods into something that isn't a Python function.
        # Compiled, copy()'s own calls to copy() on the grammar nested inside
        # go straight to the compiled method and never reach the replacement.
        _WHY_COPIES_MAY_BE_MISSING = (
            "BaseGrammar.copy is compiled (mypyc), so the copies it makes of "
            "nested grammar can't be recorded."
        )
    elif loaded_early:
        _WHY_COPIES_MAY_BE_MISSING = (
            "These dialect modules were imported before record_grammar_copies() "
            "ran, so their copies weren't recorded: " + ", ".join(loaded_early) + "."
        )
    else:
        _WHY_COPIES_MAY_BE_MISSING = None
    BaseGrammar.copy = _copy_and_record  # type: ignore[method-assign, assignment]


def _copied_from(grammar: BaseGrammar) -> Optional[BaseGrammar]:
    """The grammar this one is a copy of, or None if nothing copied it.

    Refuses to answer if a copy may have gone unrecorded: "nothing copied it"
    could then be wrong, and the audit would blame a dialect for grammar it
    copied from its parent.
    """
    if _WHY_COPIES_MAY_BE_MISSING is not None:
        raise RuntimeError(
            "Can't tell which grammar was copied from which. "
            + _WHY_COPIES_MAY_BE_MISSING
        )
    if BaseGrammar.copy is not _copy_and_record:
        raise RuntimeError(
            "Something replaced BaseGrammar.copy after record_grammar_copies() "
            "did, so later copies may be missing."
        )
    entry = _ORIGINAL_BY_COPY_ID.get(id(grammar))
    if entry is None:
        return None
    _copy, original = entry
    return original


ALL_DIALECTS = sorted(_dialect_lookup)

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
    for value in vars(node).values():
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

    These are the statuses it inherited without deciding them. The audit reads
    _declared_present_keywords only here, in _excluded_without_an_ancestor(),
    _status_origins() and _audit_findings(). A dialect with no parent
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
        source = _copied_from(source)
        copied = True
    return None


# Where a dialect's own segments use their parent's grammar, by Ref name.
_Sources = dict[str, dict[Owner, tuple[Owner, bool]]]
_USE_SOURCES: "WeakKeyDictionary[Dialect, _Sources]" = WeakKeyDictionary()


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

    Like "ansi SelectSegment", or "postgres AccessPermissionSegment (copied
    from ansi AccessPermissionSegment)" for a segment of the dialect's own
    that copies its parent's grammar. See _segments_by_dialect().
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


def _lexed_tokens(dialect: Dialect, text: str) -> list[BaseSegment]:
    """The tokens the dialect's lexer makes of the text on its own.

    Whitespace, meta segments and the end of file marker are left out.
    PyLexer takes its matchers from a config's dialect, and a dialect built in
    a test has no config, so it is given the dialect's matchers directly. The
    Rust lexer is generated from the same matchers.
    """
    lexer = _LEXERS.get(dialect)
    if lexer is None:
        lexer = PyLexer(dialect="ansi")
        lexer.lexer_matchers = dialect.get_lexer_matchers()
        _LEXERS[dialect] = lexer
    segments, _ = lexer.lex(text)
    return [segment for segment in segments if segment.raw.strip()]


def _lexed_as(dialect: Dialect, word: str) -> list[str]:
    """The text of each token the dialect's lexer makes of the word."""
    return [segment.raw for segment in _lexed_tokens(dialect, word)]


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


# A word no dialect has as a keyword. A keyword parser that accepts it would
# accept other unrelated words too, so it isn't a parser for its own word.
# Plain capitals, so every dialect's lexer makes it one ordinary word token;
# _unrelated_word_token() fails loudly if one ever doesn't.
UNRELATED_WORD = "DEFINITELYNOTAREALWORD"


def _single_token(dialect: Dialect, text: str) -> Optional[BaseSegment]:
    """The one token the dialect's lexer makes of the text, or None.

    The parser is then given the token parsing would give it: its text, and
    its type, which a TypedParser matches on.
    """
    tokens = _lexed_tokens(dialect, text)
    if len(tokens) != 1:
        return None
    return tokens[0]


def _unrelated_word_token(dialect: Dialect) -> BaseSegment:
    """UNRELATED_WORD as the dialect's lexer makes it: one word token.

    Anything else means the probe would test nothing, so it's an error in the
    audit itself, not a finding about the dialect.
    """
    token = _single_token(dialect, UNRELATED_WORD)
    if token is None or not token.is_type("word"):
        raise RuntimeError(
            f"The keyword audit's probe word {UNRELATED_WORD} doesn't lex as one "
            f"word token in {dialect.name}: "
            f"{_lexed_as(dialect, UNRELATED_WORD)!r}. Pick a word that does."
        )
    return token


def _parser_matches(parser: BaseParser, token: BaseSegment) -> bool:
    """Whether the parser's own match() takes the token."""
    return bool(parser.match([token], 0, None))


def _describe_parser(parser: BaseParser) -> str:
    """What a parser matches, in words, for a report."""
    if isinstance(parser, StringParser):
        return parser.template
    if isinstance(parser, MultiStringParser):
        return ", ".join(sorted(parser.templates))
    if isinstance(parser, RegexParser):
        return f"the regex {parser.template!r}"
    if isinstance(parser, TypedParser):
        return f"any {parser.template} token"
    return type(parser).__name__


def _misnamed_keyword_parsers(dialect: Dialect) -> dict[str, tuple[str, str]]:
    """Keyword parsers that don't match their word, or match any word.

    Grammar that uses a word reaches <Word>KeywordSegment, so a parser
    registered under that name has to accept the word, though it may accept
    other forms too, such as a plural. SQL keywords are case-insensitive, so
    the word is tried in upper case, lower case and capitalised, the last
    standing in for mixed case. The parser must also refuse UNRELATED_WORD:
    one that takes it, like TypedParser("word") or the regex ".*", takes
    anything. Every kind of parser is checked the same way, through its own
    match() on the token the lexer makes, so the answer is what parsing would
    do. Segment classes are left out: a class lands in the library under its
    own name whenever a dialect module imports it, as ansi does
    LiteralKeywordSegment. Returns each word with what its parser matches and
    what went wrong, and where the parser came from.
    """
    found: dict[str, tuple[str, str]] = {}
    unrelated = _unrelated_word_token(dialect)
    for segment_name, element in dialect._library.items():
        if segment_name == "KeywordSegment":
            continue
        if not segment_name.endswith("KeywordSegment"):
            continue
        if not isinstance(element, BaseParser):
            continue
        word = segment_name[: -len("KeywordSegment")].upper()
        refused = []
        # Every dialect's keyword parsers are case-insensitive, ClickHouse's
        # included, but ClickHouse's server isn't: keywords outside standard
        # SQL and MySQL/Postgres usage are case-sensitive there. Modelling that
        # would take other changes in sqlfluff too: keyword lists that keep
        # each word's case, parsers that compare it, capitalisation rules
        # that leave it alone, and possibly others too. This check would then
        # need each keyword's case rule, not try all three forms.
        for form in (word, word.lower(), word.capitalize()):
            token = _single_token(dialect, form)
            # A form the lexer doesn't make one token of can't match anything;
            # _unmatchable_keywords() reports that.
            if token is None:
                continue
            if _parser_matches(element, token):
                continue
            if token.is_type("word"):
                refused.append(form)
            else:
                # The lexer made the form into something else, so no grammar
                # ever sees it as this keyword: either the word isn't a keyword
                # at all (as oracle's PROMPT, a SQL*Plus command its lexer takes
                # as a comment, wasn't), or the lexer is wrong. The type shows
                # which matcher took it.
                refused.append(f"{form} (lexed as {token.get_type()})")
        problems = []
        if refused:
            problems.append("which refuses " + ", ".join(refused))
        if _parser_matches(element, unrelated):
            problems.append(f"which also accepts the unrelated word {UNRELATED_WORD}")
        if problems:
            found[word] = (
                _describe_parser(element) + ", " + ", and ".join(problems),
                _parser_origin(dialect, segment_name),
            )
    return found


def _parser_origin(dialect: Dialect, segment_name: str) -> str:
    """Where a keyword parser came from, for a report.

    A parser the raw dialect doesn't hold was made by expand() from the
    keyword lists; anything else was registered by hand in a dialect module.
    """
    raw, _ = _lineage(dialect)
    if raw._library.get(segment_name) is None:
        return f"made by expand() from {dialect.name}'s keyword lists"
    return f"defined in {_dialect_file(_defining_module(dialect, segment_name))}"


def _misnamed_keyword_parsers_message(
    dialect: Dialect, found: dict[str, tuple[str, str]]
) -> str:
    """Say which keyword parsers don't match the word they are named for."""
    name = dialect.name
    lines = [
        f"These keyword parsers in {name} don't match the word they are named "
        "for in every case, or match unrelated words as well. Grammar that "
        "uses the word reaches the parser by its name, so it matches what the "
        "parser matches instead: the word, written that way, never parses, or "
        "other words parse as the keyword. Nothing crashes. Make each parser "
        "match its word in any case, as well as any other forms it should "
        "accept, and nothing else. Where a form is shown as lexed as something "
        "else, the lexer takes the word before the parser sees it, so the fix "
        "is in the lexer."
    ]
    for word, (matches, origin) in sorted(found.items()):
        segment_name = word.capitalize() + "KeywordSegment"
        lines.append(
            f"- {word} ({_status_of(dialect, word)}): {segment_name} matches "
            f"{matches}, {origin}"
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


def _keyword_users(dialect: Dialect) -> dict[str, set[Owner]]:
    """Where the dialect's grammar uses each keyword, as _keywords_used() counts.

    A keyword reference counts, and so does a parser that matches the word as
    a keyword.
    """
    users: dict[str, set[Owner]] = {}
    for name, owners in _reference_uses(dialect).items():
        if name.endswith("KeywordSegment") and name != "KeywordSegment":
            word = name[: -len("KeywordSegment")].upper()
            users.setdefault(word, set()).update(owners)
    for owner, parser in _parser_walk(dialect):
        for word in _keyword_parser_words(parser):
            # A word's own <Word>KeywordSegment parser is where its keyword
            # references lead, not a separate use of the word.
            if owner[0] == word.capitalize() + "KeywordSegment":
                continue
            users.setdefault(word, set()).add(owner)
    return users


def _undeclared_used_message(dialect: Dialect, found: dict[str, list[str]]) -> str:
    """List inherited keywords grammar uses that the dialect didn't declare."""
    name = dialect.name
    lines = [
        f"{name}'s grammar uses these keywords, but {name}'s "
        "declare_keyword_sets() call doesn't list them: they are keywords here "
        f"only because {dialect.inherits_from} has them. If {name}'s server has "
        "a word, list it with its status. If it doesn't, list it as "
        "unimplemented; step 3 of the guide at the top of "
        "utils/keyword_audit.py says what to do with the "
        "grammar that then stops matching."
    ]
    users = _keyword_users(dialect)
    for label, words in found.items():
        details = {
            word: f"in {_where_used(dialect, word, users.get(word, set()))}"
            for word in words
        }
        lines.extend(_details_by_origin(dialect, details, label))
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


def _audit_report(
    dialect_names: list[str],
    level: str = "warning",
    named: frozenset[str] = frozenset(),
    show_children: bool = True,
) -> "AuditReport":
    """What the audit's checks find in each of these dialects.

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


def _first_unimplemented_here(dialect: Dialect) -> set[str]:
    """Unimplemented words that aren't unimplemented in the dialect's parent.

    Grammar that needs one of these first stops matching here. The one case
    left out is a word the parent has unimplemented too: that grammar already
    stopped there, or further up, and is reported where that happened, once,
    to whoever decided it, not again in every descendant.
    """
    unimplemented = set(dialect.sets("unimplemented_keywords"))
    if dialect.inherits_from is None:
        return unimplemented
    parent = _raw_dialect(dialect.inherits_from)
    return unimplemented - set(parent.sets("unimplemented_keywords"))


def _switched_off(dialect: Dialect) -> dict[str, set[Owner]]:
    """Grammar the dialect can reach that first stops matching here, by word."""
    uses = _reference_uses(dialect)
    found: dict[str, set[Owner]] = {}
    for word in _first_unimplemented_here(dialect):
        owners = uses.get(word.capitalize() + "KeywordSegment")
        if owners:
            found[word] = owners
    return found


def _excluded_without_an_ancestor(dialect: Dialect) -> list[str]:
    """Words the dialect declared unimplemented that no ancestor has.

    Every word a declaration lists gets the status it's listed with, except
    these: no inherited grammar can need them, so they get no status, and
    grammar that names one fails to resolve like any other unknown keyword.
    So they're the declared words in none of the keyword sets.
    """
    declared = dialect._declared_present_keywords
    if declared is None:
        return []
    return sorted(declared - _present_keywords(dialect))


def _excluded_without_an_ancestor_message(dialect: Dialect, words: list[str]) -> str:
    """Explain excluded words no ancestor has, so nobody thinks they're broken."""
    name = dialect.name
    return "\n".join(
        [
            f"{name} declares these words unimplemented, but no dialect it "
            "inherits from has them, so there's nothing for the exclusion to "
            "switch off yet. That's fine, and may well be right: it can be made "
            "ahead of a parent adding the word, or kept after a parent dropped "
            "it.",
            *(f"- {word}" for word in words),
        ]
    )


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
            f"Unimplemented in {name}, and no grammar {name} reaches uses them.",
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
            "doesn't resolve), and lint rules see them only as future reserved.",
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

# The levels that fail a dialect: its tests and the report's verdict.
#
# A failure blocks whoever made the change, so it must mean something is
# broken now: a crash (error), or a dialect contradicting itself (warning).
# That holds even when fixing it needs knowledge the person lacks. Notices
# must not fail, because nothing is broken: a notice is inherited grammar
# that a dialect's unimplemented word switches off, which is that dialect's
# decision. If notices failed, someone adding grammar to a parent would be
# blocked until they decided, for every child, whether that child's server
# has the syntax. They usually don't know the child well, so a ruling
# forced out of them would often be a wrong guess, made to get past CI. The
# child's maintainer does know, so the notice is a lead for them, not a
# failure for the person who changed the parent.
#
# Failing on notices would also freeze every parent dialect again: any
# change to its grammar would need a ruling from each of its descendants
# first. The more descendants, the harder the freeze, and ansi, which every
# dialect inherits from, would be frozen solid. Someone changing a parent
# must not be drafted into maintaining its children, nor left stuck waiting
# on a child with no maintainer to give the ruling. Otherwise the choice is
# between dropping dialects and making whoever changes a parent decide
# things they are poorly equipped to decide. That is the freeze
# unimplemented keywords exist to lift: they let a child decline a parent's
# syntax, so the parent can change without the child crashing.
#
# It makes grammar that uses keywords work the same as grammar that
# doesn't. A parent adding syntax without new keywords never needed a ruling
# from each child: the children inherit it, and a child whose server lacks
# it overrides it. Grammar using keywords gets the same deal, and the notice
# is how the child finds out. Don't add "notice" here.
FAILING_LEVELS = ("error", "warning")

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
    """List inherited grammar that stops matching, unlisted by complete lists."""
    name = dialect.name
    lines = [
        f"{name}'s keyword lists are complete for its server, and these words "
        "its parent has aren't on them, so inherited grammar that needs them "
        f"stops matching in {name}. Nobody listed them one by one, so check "
        "that the server really lacks them. Step 3 of the guide at the top of "
        "utils/keyword_audit.py says what to do with each."
    ]
    details = {
        word: f"in {_where_used(dialect, word, owners)}"
        for word, owners in switched_off.items()
    }
    lines.extend(_details_by_origin(dialect, details, "unimplemented_keywords"))
    return "\n".join(lines)


def _excluded_off_message(dialect: Dialect, switched_off: dict[str, set[Owner]]) -> str:
    """List inherited grammar the dialect's own exclusions switch off."""
    name = dialect.name
    lines = [
        f"{name} declares these words unimplemented, so inherited grammar that "
        f"needs them stops matching in {name}, as it said it should."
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
    # Inherited grammar that first stops matching here is a notice, unless
    # the dialect named the word in its own declaration, which shows it meant
    # it: then it's info. A use in the dialect's own grammar is the warning
    # above, so it isn't repeated in either.
    declared = dialect._declared_present_keywords or frozenset()
    switched_off: dict[str, set[Owner]] = {}
    excluded_off: dict[str, set[Owner]] = {}
    for word, owners in _switched_off(dialect).items():
        inherited = owners - own_unimplemented.get(word, set())
        if not inherited:
            continue
        if word in declared:
            excluded_off[word] = inherited
        else:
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
    if excluded_off:
        findings.append(
            Finding(
                "Inherited grammar its own exclusions switch off",
                "info",
                len(excluded_off),
                _excluded_off_message(dialect, excluded_off),
            )
        )
    # Info for now, not because these words are intended: nothing yet asks a
    # dialect to declare the words its own grammar uses, and as notices they
    # would bury the real ones. Once dialects must declare them, the dialect's
    # own grammar using an undeclared word becomes a failure, and inherited
    # grammar using one isn't reported at all.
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
    # Info, not a notice: the dialect declared these on purpose.
    without_an_ancestor = _excluded_without_an_ancestor(dialect)
    if without_an_ancestor:
        findings.append(
            Finding(
                "Unimplemented words no ancestor has",
                "info",
                len(without_an_ancestor),
                _excluded_without_an_ancestor_message(dialect, without_an_ancestor),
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


def failing_findings(name: str) -> list[Finding]:
    """The findings that fail a real dialect: its errors and warnings.

    The test in test/dialects/keyword_reference_test.py gates CI on this, so
    every check the audit runs at a failing level gates CI too.
    """
    findings = _audit_findings(name, _report_dialect(name))
    return [finding for finding in findings if finding.level in FAILING_LEVELS]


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
    return ", ".join(_plural(counts[lvl], lvl) for lvl in FAILING_LEVELS if counts[lvl])


def _verdict(
    findings: dict[str, list[Finding]], named: set[str]
) -> tuple[list[str], bool]:
    """The pass or fail lines for the report, and whether it failed.

    Every dialect in the report decides. With dialects named, the report
    holds them and their descendants, because a change to a dialect reaches
    them: a parent's change that breaks a child fails.
    """

    def has_problems(name: str) -> bool:
        return any(finding.level in FAILING_LEVELS for finding in findings[name])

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
            "What the checks in utils/keyword_audit.py find in "
            "each dialect. Errors crash the parser; warnings fail the audit "
            "without crashing; notices are leads worth a look, not problems; info "
            "is an inventory. Passing means nothing crashes and no check fails; "
            "it doesn't mean a dialect's keyword lists match its server. A "
            "dialect's tests fail on its errors and warnings. How to set up a "
            "dialect's keywords, and reconcile them with its server as far as "
            "you want to go, is in the docstring at "
            "the top of utils/keyword_audit.py.",
            "",
        )
    )
    lines.append("")
    width = max(len(name) for name in dialects)
    for name, found in findings.items():
        counts = _level_counts(found)
        passes = not any(counts[lvl] for lvl in FAILING_LEVELS)
        # Errors and warnings decide, so they are always shown, zeros too;
        # notices and info only when there are some.
        parts = [
            _level_count(counts[lvl], lvl)
            for lvl in LEVELS
            if lvl in FAILING_LEVELS or counts[lvl]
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

    Usage: keyword_audit.py [--level error|warning|notice|info]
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


if __name__ == "__main__":
    record_grammar_copies()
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
