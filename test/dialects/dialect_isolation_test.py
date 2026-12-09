"""Tests that one dialect can change without breaking the dialects built on it.

Most dialects inherit from a parent: ansi, or a dialect that inherits from
ansi. A child dialect gets its parent's keywords and grammar, and changes the
parts its database does differently. This only works if the parent can keep
changing. If an ordinary change to a parent could fail one of its children in
CI, then whoever changes the parent would have to fix that child first, often
without knowing the child's database. They'd guess, often incorrectly, or
stop changing the parent. ansi, which every dialect inherits from, would
freeze solid.

The default is strict: every problem the keyword audit finds in a dialect
fails it, and so does anything the audit doesn't recognise. A dialect failing
on its own code is normal: whoever changed it fixes it, in their own file.

These tests guard the one exception, and it's narrow. The audit anticipates
a few kinds of parent change, the ones tested below: excluding a word,
demoting a reserved word, adding words and grammar, dropping a word a child
excluded, and changing grammar a child copied. What one of those does to a
child is reported as a notice, in the dialect where it first takes effect,
instead of failing the child. Only those. Any other parent change that breaks
a child fails it, and that's right only when it's rare and the fix is a
mechanical, easily reviewable edit in the child, when there's no other way to
handle it, or when the audit didn't anticipate it.

So each anticipated parent change tested here must leave its children and
grandchildren loading and expanding without a crash, and failing on nothing
they didn't fail on before. And the opposite must hold too, or these tests
could pass just because nothing fails at all: a child's own mistakes still
fail the child.

Terms used below:

- test family: a few dialects made for one test only, each inheriting from the
  one before: an ancestor, a parent, a child and a grandchild. The test
  changes the parent and watches the rest. Real dialects can't be used for
  that: changing one in a test would change it for every other test.
- parent change: any edit to a parent dialect's keyword lists or grammar,
  made here by building the family twice, once without it and once with it.
- inherited grammar: grammar a dialect got from its parent, as it is or as a
  copy() of it.
- own grammar: grammar a dialect wrote itself, in its own module.
- promise: what a dialect says about its words. An exclude says "this word
  isn't in my dialect"; a complete list says "these words and no more".
  Inherited grammar that needs a word outside the promise stops matching
  (its keyword resolves to Nothing()) and generates a notice where it first
  takes effect, unless that child specified the word in its own exclude
  list, proving it was intentional within the child. Own grammar that needs
  one is a broken promise, and fails.
"""

import functools
import json
import subprocess
import sys
from collections.abc import Collection
from pathlib import Path
from typing import Literal, NamedTuple, Optional

from sqlfluff.core.dialects import _dialect_lookup, load_raw_dialect
from sqlfluff.core.dialects.base import Dialect
from sqlfluff.core.parser import BaseSegment, StringParser
from sqlfluff.core.parser.grammar.anyof import OneOf
from sqlfluff.core.parser.grammar.base import BaseGrammar, Nothing, Ref
from sqlfluff.core.parser.grammar.sequence import Sequence
from test.dialects.dialect_fingerprint import fingerprint
from utils.keyword_audit import (
    FAILING_LEVELS,
    _audit_findings,
    _parent_source,
    _registered,
)

REPO_ROOT = Path(__file__).parents[2]


# Part 1: loading one real dialect leaves every other dialect as it was.
#
# A dialect module that changed its parent while loading (adding a word to
# the parent's set, or editing a grammar the parent owns instead of a copy of
# it) would change that parent for every other dialect too, in an order that
# depends on which dialects happened to load first.


def _ancestor_count(label: str) -> int:
    """How many dialects the dialect inherits from, ansi included."""
    count = 0
    dialect = load_raw_dialect(label)
    while dialect.inherits_from:
        count += 1
        dialect = load_raw_dialect(dialect.inherits_from)
    return count


def _parents_first(reverse_names: bool) -> list[str]:
    """Every dialect, each after all of its ancestors.

    Within a generation, by name, or by name backwards: two different orders
    in which every dialect loads after its parent.
    """
    by_generation: dict[int, list[str]] = {}
    for label in _dialect_lookup:
        by_generation.setdefault(_ancestor_count(label), []).append(label)
    order = []
    for generation in sorted(by_generation):
        order.extend(sorted(by_generation[generation], reverse=reverse_names))
    return order


class _LoadReport(NamedTuple):
    """What test/dialects/dialect_fingerprint.py reports for one load order."""

    first: dict[str, str]
    changed: list[str]


@functools.cache
def _load_in_fresh_process(order: tuple[str, ...]) -> _LoadReport:
    """Load the dialects in this order in a new process, fingerprinting each.

    A new process, because this one loaded every dialect long ago.
    """
    result = subprocess.run(
        [sys.executable, "-m", "test.dialects.dialect_fingerprint", ",".join(order)],
        capture_output=True,
        text=True,
        check=True,
        cwd=REPO_ROOT,
    )
    report = json.loads(result.stdout)
    return _LoadReport(report["first"], report["changed"])


def _culprits_in_fresh_process(order: tuple[str, ...]) -> list[str]:
    """Which load or expansion changed which dialect, in a new process.

    Slow, so only run once a change has been found, to say who made it.
    """
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "test.dialects.dialect_fingerprint",
            "--find-culprits",
            ",".join(order),
        ],
        capture_output=True,
        text=True,
        check=True,
        cwd=REPO_ROOT,
    )
    changes: list[str] = json.loads(result.stdout)
    return changes


def test_loading_a_dialect_changes_no_other_dialect() -> None:
    """Test that no dialect changes once it has loaded.

    Each dialect is fingerprinted as soon as it loads, and again after every
    dialect has loaded and been expanded for use. Loading parents first means
    each child loads after its parent's first fingerprint, so a child that
    changed its parent while loading shows up as the parent changing.
    """
    order = tuple(_parents_first(reverse_names=False))
    report = _load_in_fresh_process(order)
    if not report.changed:
        return

    culprits = _culprits_in_fresh_process(order)
    raise AssertionError(
        "A dialect changed after it loaded, so loading or expanding another "
        "dialect changed it. A dialect must change only copies of its "
        "parent's grammar and sets, never the parent's own.\n"
        + "\n".join(culprits or report.changed)
    )


def test_a_dialect_is_the_same_whatever_loads_before_it() -> None:
    """Test that a dialect loads the same in two different load orders.

    Siblings load in opposite orders in the two runs, so a dialect that
    depended on what loaded before it gets a different fingerprint.
    """
    forward = _load_in_fresh_process(tuple(_parents_first(reverse_names=False)))
    backward = _load_in_fresh_process(tuple(_parents_first(reverse_names=True)))

    differ = sorted(
        label
        for label in forward.first
        if forward.first[label] != backward.first[label]
    )
    assert differ == [], (
        "These dialects loaded differently depending on which dialects loaded "
        "before them."
    )


def test_the_fingerprint_sees_a_change_to_a_dialect() -> None:
    """Test that changing a set, a grammar or a segment changes the fingerprint.

    Without this, the two tests above would also pass with a fingerprint that
    saw nothing.
    """
    family = _test_family()
    dialect = family.parent
    before = fingerprint(dialect)

    dialect.sets("zz_isolation_values").add("ZZ_SET_VALUE")
    after_set = fingerprint(dialect)
    _hook_grammar(dialect)._elements.append(Ref.keyword("ZZ_APPENDED"))
    after_grammar = fingerprint(dialect)

    assert len({before, after_set, after_grammar}) == 3


# Part 2: a parent's keyword changes don't fail its children.
#
# Everything from here builds test families. The ancestor lists two words,
# ZZ_ANCESTOR_UNRESERVED (unreserved) and ZZ_ANCESTOR_RESERVED (reserved), and its own
# grammar, the hook, uses both. The rest of the family inherits that grammar, and each
# test changes the parent's keywords and compares the family before and after.


class _Family(NamedTuple):
    """A test family, oldest first."""

    ancestor: Dialect
    parent: Dialect
    child: Dialect
    grandchild: Dialect


def _dialect_name(role: str) -> str:
    """The name a family member gets, from its role."""
    return f"zzisolation{role}"


def _own_segment(role: str, grammar: BaseGrammar) -> type[BaseSegment]:
    """A hook segment written in the family member's own module.

    The keyword audit tells own grammar from inherited grammar by the module
    a segment was written in, so this puts it in that dialect's module.
    """

    class ZzIsolationHookSegment(BaseSegment):
        """The test's hook: grammar for the test to change and watch."""

        type = "zz_isolation_hook"
        match_grammar = grammar

    ZzIsolationHookSegment.__module__ = (
        f"sqlfluff.dialects.dialect_{_dialect_name(role)}"
    )
    return ZzIsolationHookSegment


def _declare_keywords(
    dialect: Dialect,
    reserved: Collection[str] = (),
    unreserved: Collection[str] = (),
    exclude: Collection[str] = (),
    complete: Literal["none", "reserved", "all"] = "none",
) -> None:
    """Declare a family member's keywords.

    The only place these tests call the keyword declaration API, so that a
    change to the API changes this function and no assertion. complete says
    which of the member's lists promise "these words and no more". "none":
    the member keeps every inherited word, with its inherited status unless
    listed. "reserved": inherited reserved words not listed as reserved
    become unreserved. "all": inherited words not listed are excluded.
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


def _test_family(
    parent_keywords: Optional[dict] = None,
    child_keywords: Optional[dict] = None,
    grandchild_keywords: Optional[dict] = None,
    parent_hook: Optional[BaseGrammar] = None,
    child_hook: Optional[BaseGrammar] = None,
) -> _Family:
    """A new test family: the ancestor, a parent, a child and a grandchild.

    The ancestor, made from ansi, lists ZZ_ANCESTOR_UNRESERVED and ZZ_ANCESTOR_RESERVED,
    and its hook uses both. Each later member declares the keywords given for it, and
    the parent and child can write their own hook grammar instead of inheriting it. The
    root of every member matches the dialect's real root or the hook, so all of ansi's
    grammar stays in use.
    """
    ansi = load_raw_dialect("ansi")
    ancestor = ansi.copy_as(_dialect_name("ancestor"))
    real_root = ancestor.root_segment_name

    class ZzIsolationRootSegment(BaseSegment):
        """The dialect's real root, or the test's hook."""

        type = "file"
        match_grammar = OneOf(Ref(real_root), Ref("ZzIsolationHookSegment"))

    ancestor_hook = Sequence(
        Ref.keyword("ZZ_ANCESTOR_UNRESERVED"), Ref.keyword("ZZ_ANCESTOR_RESERVED")
    )
    ancestor.add(
        ZzIsolationRootSegment=ZzIsolationRootSegment,
        ZzIsolationHookSegment=_own_segment("ancestor", ancestor_hook),
    )
    ancestor.root_segment_name = "ZzIsolationRootSegment"
    _declare_keywords(
        ancestor,
        reserved=["ZZ_ANCESTOR_RESERVED"],
        unreserved=["ZZ_ANCESTOR_UNRESERVED"],
    )

    parent = ancestor.copy_as(_dialect_name("parent"))
    if parent_hook is not None:
        parent.replace(ZzIsolationHookSegment=_own_segment("parent", parent_hook))
    _declare_keywords(parent, **(parent_keywords or {}))

    child = parent.copy_as(_dialect_name("child"))
    if child_hook is not None:
        child.replace(ZzIsolationHookSegment=_own_segment("child", child_hook))
    _declare_keywords(child, **(child_keywords or {}))

    grandchild = child.copy_as(_dialect_name("grandchild"))
    _declare_keywords(grandchild, **(grandchild_keywords or {}))
    return _Family(ancestor, parent, child, grandchild)


def _findings(family: _Family, role: str) -> list[tuple[str, str, str]]:
    """Everything the keyword audit finds in one member: level, title, message."""
    dialect = getattr(family, role)
    # The audit finds a member's ancestors by name.
    with _registered(*family):
        found = _audit_findings(dialect.name, dialect.expand())
    return sorted((finding.level, finding.title, finding.message) for finding in found)


def _levels_mentioning(family: _Family, role: str, word: str) -> list[str]:
    """The level of each finding in one member that mentions the word."""
    return [level for level, _, message in _findings(family, role) if word in message]


def _failures(family: _Family, role: str) -> list[tuple[str, str, str]]:
    """The findings in one member that fail CI."""
    return [
        finding for finding in _findings(family, role) if finding[0] in FAILING_LEVELS
    ]


def _assert_descendants_unharmed(before: _Family, after: _Family) -> None:
    """Assert the parent's change added no CI failure to its descendants.

    Expanding each member also checks it loads and expands without a crash.
    """
    for role in ("child", "grandchild"):
        assert _failures(after, role) == _failures(before, role), (
            f"A change to the parent made the {role} fail. A parent change may "
            "only fail a descendant if the fix is a mechanical, easily "
            "reviewable edit in the child and the case is rare, or there's no "
            "other way to handle it."
        )


def _hook_grammar(dialect: Dialect) -> BaseGrammar:
    """The grammar of the segment the dialect's hook resolves to."""
    hook = dialect._library["ZzIsolationHookSegment"]
    grammar = getattr(hook, "match_grammar", None)
    assert isinstance(grammar, BaseGrammar)
    return grammar


def _slot(family: _Family, role: str, word: str) -> object:
    """What the member's grammar gets when it asks for the word's keyword."""
    dialect = getattr(family, role).expand()
    return dialect._library[word.capitalize() + "KeywordSegment"]


def test_a_parent_excluding_a_word_its_children_inherit_grammar_for() -> None:
    """Test that a parent can exclude a word that inherited grammar needs.

    The ancestor's hook needs ZZ_ANCESTOR_UNRESERVED; the parent's database doesn't have
    it. The hook stops matching in the parent and everything below it, nothing below the
    parent fails, and only the parent's own report says what stopped.
    """
    before = _test_family()
    after = _test_family(parent_keywords={"exclude": ["ZZ_ANCESTOR_UNRESERVED"]})

    _assert_descendants_unharmed(before, after)
    assert isinstance(_slot(after, "child", "ZZ_ANCESTOR_UNRESERVED"), Nothing)
    assert isinstance(_slot(after, "grandchild", "ZZ_ANCESTOR_UNRESERVED"), Nothing)
    # Reported once, in the parent, where it first takes effect: at info,
    # because the parent named the word on purpose. The child and grandchild
    # aren't told again about a decision their ancestor made.
    assert _levels_mentioning(after, "parent", "ZZ_ANCESTOR_UNRESERVED") == ["info"]
    assert _levels_mentioning(after, "child", "ZZ_ANCESTOR_UNRESERVED") == []
    assert _levels_mentioning(after, "grandchild", "ZZ_ANCESTOR_UNRESERVED") == []


def test_a_parent_demoting_a_reserved_word() -> None:
    """Test that a parent can make a reserved word unreserved."""
    before = _test_family()
    after = _test_family(parent_keywords={"unreserved": ["ZZ_ANCESTOR_RESERVED"]})

    _assert_descendants_unharmed(before, after)
    assert isinstance(_slot(after, "grandchild", "ZZ_ANCESTOR_RESERVED"), StringParser)


def test_a_parent_adding_a_word_and_grammar_for_it() -> None:
    """Test that a parent can grow, under children with either kind of promise.

    The parent adds ZZ_PARENT_ADDS and grammar that needs it. A child that extends
    its parent gets both. A child whose list is complete promised "these and
    no more", so the new grammar stops matching there. Neither fails.
    """
    new_hook = Sequence(
        Ref.keyword("ZZ_ANCESTOR_UNRESERVED"),
        Ref.keyword("ZZ_ANCESTOR_RESERVED"),
        Ref.keyword("ZZ_PARENT_ADDS"),
    )
    extending_before = _test_family()
    extending_after = _test_family(
        parent_keywords={"unreserved": ["ZZ_PARENT_ADDS"]}, parent_hook=new_hook
    )
    complete = {
        "reserved": ["ZZ_ANCESTOR_RESERVED"],
        "unreserved": ["ZZ_ANCESTOR_UNRESERVED"],
        "complete": "all",
    }
    complete_before = _test_family(child_keywords=complete)
    complete_after = _test_family(
        parent_keywords={"unreserved": ["ZZ_PARENT_ADDS"]},
        parent_hook=new_hook,
        child_keywords=complete,
    )

    _assert_descendants_unharmed(extending_before, extending_after)
    _assert_descendants_unharmed(complete_before, complete_after)
    assert isinstance(
        _slot(extending_after, "grandchild", "ZZ_PARENT_ADDS"), StringParser
    )
    assert isinstance(_slot(complete_after, "grandchild", "ZZ_PARENT_ADDS"), Nothing)
    # Nobody named ZZ_PARENT_ADDS in the complete child, so the grammar it switches
    # off there is a notice: a lead for the child's maintainer, who may never
    # have looked at the word. Its grandchild isn't told again.
    assert _levels_mentioning(complete_after, "child", "ZZ_PARENT_ADDS") == ["notice"]
    assert _levels_mentioning(complete_after, "grandchild", "ZZ_PARENT_ADDS") == []


def test_a_complete_child_excluding_a_word_its_parent_adds() -> None:
    """Test that an exclude in a complete list records intent.

    A child whose lists are complete already switches off a word its parent
    adds, so excluding it there changes no grammar. It says the child meant
    it: the grammar that stops matching is listed at info, not as a notice.
    The exclude can be written before the parent has the word.
    """
    complete = {
        "reserved": ["ZZ_ANCESTOR_RESERVED"],
        "unreserved": ["ZZ_ANCESTOR_UNRESERVED"],
        "exclude": ["ZZ_PARENT_ADDS"],
        "complete": "all",
    }
    new_hook = Sequence(
        Ref.keyword("ZZ_ANCESTOR_UNRESERVED"),
        Ref.keyword("ZZ_ANCESTOR_RESERVED"),
        Ref.keyword("ZZ_PARENT_ADDS"),
    )
    before = _test_family(child_keywords=complete)
    after = _test_family(
        parent_keywords={"unreserved": ["ZZ_PARENT_ADDS"]},
        parent_hook=new_hook,
        child_keywords=complete,
    )

    _assert_descendants_unharmed(before, after)
    assert isinstance(_slot(after, "child", "ZZ_PARENT_ADDS"), Nothing)
    assert _levels_mentioning(before, "child", "ZZ_PARENT_ADDS") == ["info"]
    assert _levels_mentioning(after, "child", "ZZ_PARENT_ADDS") == ["info"]
    assert _levels_mentioning(after, "grandchild", "ZZ_PARENT_ADDS") == []


def test_a_parent_adding_a_reserved_word_under_a_complete_reserved_list() -> None:
    """Test that a parent can reserve a new word above a child that doesn't.

    The child's reserved list is complete, so the parent's new reserved word
    is unreserved there. Nothing stops matching: the grammar that needs the
    word still works, and the word can also be a name. That is what the
    child's list says, so it's info, not a notice.
    """
    reserved_complete = {
        "reserved": ["ZZ_ANCESTOR_RESERVED"],
        "unreserved": ["ZZ_ANCESTOR_UNRESERVED"],
        "complete": "reserved",
    }
    new_hook = Sequence(
        Ref.keyword("ZZ_ANCESTOR_UNRESERVED"),
        Ref.keyword("ZZ_ANCESTOR_RESERVED"),
        Ref.keyword("ZZ_ADDED_RESERVED"),
    )
    before = _test_family(child_keywords=reserved_complete)
    after = _test_family(
        parent_keywords={"reserved": ["ZZ_ADDED_RESERVED"]},
        parent_hook=new_hook,
        child_keywords=reserved_complete,
    )

    _assert_descendants_unharmed(before, after)
    child = after.child.expand()
    assert "ZZ_ADDED_RESERVED" in after.parent.keywords.reserved
    assert "ZZ_ADDED_RESERVED" not in child.keywords.reserved
    assert "ZZ_ADDED_RESERVED" in child.keywords.unreserved
    assert isinstance(_slot(after, "grandchild", "ZZ_ADDED_RESERVED"), StringParser)
    assert _levels_mentioning(after, "child", "ZZ_ADDED_RESERVED") == ["info"]


def test_a_parent_dropping_a_word_its_child_excluded() -> None:
    """Test that a child's exclude outlives the parent dropping the word.

    The child promised ZZ_PARENT_ADDS isn't in its dialect. The parent had the word
    and grammar for it, then drops both. The promise is still true, so
    nothing fails.
    """
    with_word = Sequence(
        Ref.keyword("ZZ_ANCESTOR_UNRESERVED"), Ref.keyword("ZZ_PARENT_ADDS")
    )
    before = _test_family(
        parent_keywords={"unreserved": ["ZZ_PARENT_ADDS"]},
        parent_hook=with_word,
        child_keywords={"exclude": ["ZZ_PARENT_ADDS"]},
    )
    after = _test_family(
        parent_hook=Sequence(Ref.keyword("ZZ_ANCESTOR_UNRESERVED")),
        child_keywords={"exclude": ["ZZ_PARENT_ADDS"]},
    )

    _assert_descendants_unharmed(before, after)
    # The child said so on purpose, so it's listed at info: no ancestor has
    # the word now, and the exclusion takes effect again if one adds it.
    assert _levels_mentioning(after, "child", "ZZ_PARENT_ADDS") == ["info"]
    assert "Zz_parent_addsKeywordSegment" not in after.child.expand()._library


def test_a_grandchild_can_take_back_a_word_its_parent_excluded() -> None:
    """Test that an exclusion passes down, and a descendant can undo it.

    The parent excludes ZZ_ANCESTOR_UNRESERVED, so the child inherits the exclusion. The
    grandchild's database has the word: listing it switches the inherited
    grammar that needs it back on there.
    """
    family = _test_family(
        parent_keywords={"exclude": ["ZZ_ANCESTOR_UNRESERVED"]},
        grandchild_keywords={"unreserved": ["ZZ_ANCESTOR_UNRESERVED"]},
    )

    assert isinstance(_slot(family, "child", "ZZ_ANCESTOR_UNRESERVED"), Nothing)
    assert isinstance(
        _slot(family, "grandchild", "ZZ_ANCESTOR_UNRESERVED"), StringParser
    )
    assert _failures(family, "grandchild") == []


def test_a_parent_changing_grammar_its_child_copied() -> None:
    """Test that a child's copy of the parent's grammar follows the parent.

    The child copies the parent's hook and adds its own word to the copy.
    When the parent's hook changes, the child's copy has the change, and
    nothing below the parent fails.
    """

    def family(parent_hook: Sequence) -> _Family:
        return _test_family(
            parent_hook=parent_hook,
            child_hook=parent_hook.copy(insert=[Ref.keyword("ZZ_CHILD_WORD")]),
            child_keywords={"unreserved": ["ZZ_CHILD_WORD"]},
        )

    before = family(Sequence(Ref.keyword("ZZ_ANCESTOR_UNRESERVED")))
    after = family(
        Sequence(
            Ref.keyword("ZZ_ANCESTOR_UNRESERVED"), Ref.keyword("ZZ_ANCESTOR_RESERVED")
        )
    )

    _assert_descendants_unharmed(before, after)
    copied = []
    for element in _hook_grammar(after.child.expand())._elements:
        assert isinstance(element, Ref)
        copied.append(element._ref)
    assert copied == [
        "Zz_ancestor_unreservedKeywordSegment",
        "Zz_ancestor_reservedKeywordSegment",
        "Zz_child_wordKeywordSegment",
    ]


def _keyword_authors(family: _Family) -> dict[str, str]:
    """Who the keyword audit says wrote each keyword Ref in the child's hook.

    "parent" when the Ref is the parent's own object, or a copy of one;
    "child" when the child wrote it.
    """
    child = family.child.expand()
    authors: dict[str, str] = {}
    pending: list[BaseGrammar] = [_hook_grammar(child)]
    # The audit finds the child's parent by name.
    with _registered(*family):
        while pending:
            grammar = pending.pop()
            for element in grammar._elements:
                if isinstance(element, Ref):
                    if _parent_source(child, element) is None:
                        authors[element._ref] = "child"
                    else:
                        authors[element._ref] = "parent"
                elif isinstance(element, BaseGrammar):
                    pending.append(element)
    return authors


def test_a_parent_removing_a_branch_beside_one_its_child_edited() -> None:
    """Test that a child's edit inside a copy keeps who wrote what apart.

    The parent's hook has two branches. The child copies the hook, and copies
    its second branch to add ZZ_CHILD_WORD. The parent then drops ZZ_DROPPED and
    the alternative in the first branch that needs it. The child's copy
    loses that alternative too, nothing below the parent fails, and the
    audit still says the parent wrote every keyword use except the child's
    own word, including the ones inside the branch the child edited.
    """

    def family(first_branch: OneOf, parent_keywords: dict) -> _Family:
        second_branch = Sequence(Ref.keyword("ZZ_ANCESTOR_RESERVED"))
        parent_hook = Sequence(first_branch, second_branch)
        edited_branch = second_branch.copy(insert=[Ref.keyword("ZZ_CHILD_WORD")])
        child_hook = parent_hook.copy(remove=[second_branch], insert=[edited_branch])
        return _test_family(
            parent_keywords=parent_keywords,
            parent_hook=parent_hook,
            child_hook=child_hook,
            child_keywords={"unreserved": ["ZZ_CHILD_WORD"]},
        )

    before = family(
        OneOf(Ref.keyword("ZZ_ANCESTOR_UNRESERVED"), Ref.keyword("ZZ_DROPPED")),
        {"unreserved": ["ZZ_DROPPED"]},
    )
    after = family(OneOf(Ref.keyword("ZZ_ANCESTOR_UNRESERVED")), {})

    _assert_descendants_unharmed(before, after)
    assert _keyword_authors(before) == {
        "Zz_ancestor_unreservedKeywordSegment": "parent",
        "Zz_droppedKeywordSegment": "parent",
        "Zz_ancestor_reservedKeywordSegment": "parent",
        "Zz_child_wordKeywordSegment": "child",
    }
    assert _keyword_authors(after) == {
        "Zz_ancestor_unreservedKeywordSegment": "parent",
        "Zz_ancestor_reservedKeywordSegment": "parent",
        "Zz_child_wordKeywordSegment": "child",
    }


# Part 3: a child's own mistakes still fail the child.
#
# Without these, the tests above could pass because nothing ever fails.


def test_own_grammar_breaking_its_own_promise_fails() -> None:
    """Test that a child whose own grammar needs a word it excluded fails."""
    family = _test_family(
        child_keywords={"exclude": ["ZZ_ANCESTOR_UNRESERVED"]},
        child_hook=Sequence(Ref.keyword("ZZ_ANCESTOR_UNRESERVED")),
    )

    assert _failures(family, "child") != []


def test_own_grammar_naming_a_keyword_nobody_has_fails() -> None:
    """Test that a child whose own grammar needs an unknown keyword fails.

    That's a crash waiting for the first statement to reach the grammar, so
    it must fail, not quietly never match.
    """
    family = _test_family(child_hook=Sequence(Ref.keyword("ZZ_TYPO")))

    assert _failures(family, "child") != []
