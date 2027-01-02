"""Advisory checks for maintainability of dialect grammar definitions."""

import hashlib
import json
from collections.abc import Iterator
from dataclasses import dataclass
from typing import cast

from sqlfluff.core.dialects import Dialect
from sqlfluff.core.parser.grammar import (
    AnyNumberOf,
    AnySetOf,
    Bracketed,
    OneOf,
    OptionallyBracketed,
    Sequence,
)
from sqlfluff.core.parser.grammar.base import BaseGrammar
from sqlfluff.core.parser.matchable import Matchable
from sqlfluff.core.parser.parsers import BaseParser
from sqlfluff.core.parser.segments import BaseSegment
from sqlfluff.core.parser.types import ParseMode
from utils.grammar_analysis.sources import GrammarSources, SourceLocation
from utils.grammar_analysis.structure import (
    LISTS,
    Fingerprint,
    auxiliary_children,
    fingerprint,
    has_default_matching,
    has_generated_branches,
    is_metadata,
    positional_children,
)

RULES = {
    "GL01": "Redundant singleton wrapper",
    "GL02": "Unnecessary nested sequence",
    "GL03": "Unnecessary nested choice",
    "GL04": "Duplicate alternatives",
    "GL05": "Ineffective optionality",
    "GL06": "Unnecessary keyword reference",
}

CHOICES = (OneOf, AnyNumberOf, AnySetOf, *LISTS)
SEQUENCES = (Sequence, Bracketed)


@dataclass(frozen=True)
class GrammarFinding:
    """A finding at a position in one expanded grammar definition."""

    rule_id: str
    dialect: str
    grammar_name: str
    node_path: tuple[str, ...]
    message: str
    evidence: dict[str, str]
    confidence: str
    suggested_change: str | None = None
    source: SourceLocation | None = None
    first_source: SourceLocation | None = None
    parent_source: SourceLocation | None = None
    fingerprint: str | None = None

    @property
    def description(self) -> str:
        """Combine the problem and the suggested edit for display."""
        if self.suggested_change:
            return f"{self.message} {self.suggested_change}"
        return self.message


def _fingerprint(matcher: Matchable) -> str | None:
    structure = fingerprint(matcher)
    if structure is None:
        return None
    return hashlib.sha256(json.dumps(structure).encode("utf-8")).hexdigest()


def _is_single_choice(grammar: OneOf) -> bool:
    return (
        grammar.min_times == grammar.max_times == 1
        and grammar.max_times_per_element is None
        and grammar.parse_mode == ParseMode.STRICT
    )


def _flattenable_choice(parent: Matchable) -> bool:
    if type(parent) not in (OneOf, AnyNumberOf, *LISTS):
        return False
    choice = cast(AnyNumberOf, parent)
    return (
        choice.parse_mode == ParseMode.STRICT
        and choice.max_times_per_element is None
        and not choice.terminators
        and not choice.reset_terminators
        and choice.exclude is None
    )


def _wrapper_rule(matcher: Matchable, parent: Matchable, index: int) -> str | None:
    if type(matcher) not in (Sequence, OneOf):
        return None
    wrapper = cast(BaseGrammar, matcher)
    if not has_default_matching(wrapper):
        return None
    if isinstance(wrapper, OneOf) and not _is_single_choice(wrapper):
        return None
    elements = wrapper._elements
    if not elements or any(is_metadata(child) for child in elements):
        return None

    if type(parent) in SEQUENCES:
        sequence = cast(Sequence, parent)
        if (
            sequence.allow_gaps
            and sequence.parse_mode == ParseMode.STRICT
            and any(not child.is_optional() for child in elements)
        ):
            if len(elements) == 1:
                return "GL01"
            # A sequence containing only optional children can fail as a group.
            # Moving a sequence boundary can also move buffered indentation.
            if isinstance(wrapper, Sequence) and not any(
                is_metadata(child) for child in sequence._elements[:index]
            ):
                return "GL02"

    if isinstance(wrapper, OneOf) and _flattenable_choice(parent):
        if len(elements) > 1:
            return "GL03"
        if not elements[0].is_optional():
            return "GL01"
    return None


def _duplicate_alternatives(choice: OneOf) -> Iterator[tuple[int, int, str]]:
    if len(choice._elements) < 2:
        return
    keys = [fingerprint(child) for child in choice._elements]
    # Copies can share a parser cache key even when their structure differs.
    # Avoid asserting redundancy for alternatives affected by such a collision.
    by_cache_key: dict[str, set[Fingerprint | None]] = {}
    for child, key in zip(choice._elements, keys):
        by_cache_key.setdefault(child.cache_key(), set()).add(key)
    first_seen: dict[Fingerprint, int] = {}
    for index, (child, key) in enumerate(zip(choice._elements, keys)):
        if key is None or len(by_cache_key[child.cache_key()]) > 1:
            continue
        first = first_seen.setdefault(key, index)
        if first != index:
            yield index, first, type(child).__name__


def _walk(
    matcher: Matchable,
    dialect: str,
    name: str,
    path: tuple[str, ...],
    named_wrapper_ids: frozenset[int],
    sources: GrammarSources,
) -> Iterator[GrammarFinding]:
    for shorthand in sources.keyword_shorthands(matcher):
        keyword = json.dumps(shorthand.keyword, ensure_ascii=False)
        yield GrammarFinding(
            "GL06",
            dialect,
            name,
            (*path, shorthand.field) if shorthand.field else path,
            "This `Ref.keyword()` call can be written as a keyword string.",
            {"keyword": shorthand.keyword},
            "high",
            f"Use `{keyword}`.",
            source=shorthand.source,
            fingerprint=shorthand.keyword.capitalize(),
        )

    elements = positional_children(matcher)
    if (
        type(matcher) is OneOf
        and isinstance(matcher, OneOf)
        and _is_single_choice(matcher)
    ):
        for later, first, kind in _duplicate_alternatives(matcher):
            yield GrammarFinding(
                "GL04",
                dialect,
                name,
                (*path, f"elements[{later}]"),
                "This alternative duplicates an earlier one.",
                {
                    "first_path": ".".join((*path, f"elements[{first}]")),
                    "matcher": kind,
                },
                "high",
                "Remove the later alternative.",
                source=sources.child_location(matcher, later),
                first_source=sources.child_location(matcher, first),
                parent_source=sources.location(matcher),
                fingerprint=_fingerprint(elements[later]),
            )

    # Both generated arms contain the same user-authored elements. Visit the
    # bracketed copy once, omitting the generated wrappers from the checks.
    if (
        type(matcher) is OptionallyBracketed
        and isinstance(matcher, OptionallyBracketed)
        and has_generated_branches(matcher)
    ):
        elements = elements[:1]

    for index, child in enumerate(elements):
        child_path = (*path, f"elements[{index}]")
        rule = _wrapper_rule(child, matcher, index)
        if rule and (
            rule not in ("GL02", "GL03") or id(child) not in named_wrapper_ids
        ):
            outside, inside = type(matcher).__name__, type(child).__name__
            if rule == "GL01":
                message = f"Redundant single-element `{inside}` wrapper."
                suggestion = "Replace the wrapper with its only element."
            elif rule == "GL02":
                message = "Unnecessary nested `Sequence`."
                suggestion = f"Flatten its elements into the outer `{outside}`."
            else:
                message = f"Nested `OneOf` within `{outside}`."
                suggestion = "Consider flattening its alternatives if matching behavior is preserved."
            yield GrammarFinding(
                rule,
                dialect,
                name,
                child_path,
                message,
                {"parent": outside, "matcher": inside},
                "medium",
                suggestion,
                source=sources.child_location(matcher, index),
                parent_source=sources.location(matcher),
                fingerprint=_fingerprint(child),
            )
        if (
            type(matcher) in CHOICES
            and isinstance(child, (BaseGrammar, BaseParser))
            and child.optional
        ):
            yield GrammarFinding(
                "GL05",
                dialect,
                name,
                child_path,
                f"The outer `{type(matcher).__name__}` ignores `optional=True` on this alternative.",
                {"parent": type(matcher).__name__, "matcher": type(child).__name__},
                "high",
                "Remove the flag.",
                source=sources.child_location(matcher, index),
                parent_source=sources.location(matcher),
                fingerprint=_fingerprint(child),
            )
        yield from _walk(child, dialect, name, child_path, named_wrapper_ids, sources)

    for field, child in auxiliary_children(matcher):
        yield from _walk(
            child, dialect, name, (*path, field), named_wrapper_ids, sources
        )


def _dialect_named_wrapper_ids(dialect: Dialect) -> frozenset[int]:
    """Collect Sequence/OneOf wrappers referenced by name across the dialect.

    Includes named helper attributes on segment classes and their base classes,
    reused segment `match_grammar` definitions (such as
    ``OtherSegment.match_grammar`` or ``base.Segment.match_grammar``), and
    named library grammars. Checking by object identity ensures an
    independently constructed inline wrapper with equal contents still reports.
    """
    ids: set[int] = set()
    for definition in dialect._library.values():
        if isinstance(definition, type) and issubclass(definition, BaseSegment):
            for owner in definition.__mro__:
                for value in vars(owner).values():
                    if type(value) in (Sequence, OneOf):
                        ids.add(id(value))
        elif type(definition) in (Sequence, OneOf):
            ids.add(id(definition))
    return frozenset(ids)


def find_smells(
    dialect: Dialect,
    grammar: str | None = None,
    *,
    sources: GrammarSources | None = None,
) -> Iterator[GrammarFinding]:
    """Find advisory issues in an expanded dialect's effective definitions."""
    if not dialect.expanded:
        raise ValueError("Grammar analysis requires an expanded dialect.")
    if grammar is not None and grammar not in dialect._library:
        raise ValueError(f"{dialect.name} has no grammar named {grammar!r}.")
    sources = sources if sources is not None else GrammarSources()
    named_wrapper_ids = _dialect_named_wrapper_ids(dialect)
    for name in (grammar,) if grammar is not None else sorted(dialect._library):
        definition = dialect._library[name]
        if isinstance(definition, type) and issubclass(definition, BaseSegment):
            matcher = getattr(definition, "match_grammar", None)
            path = ("match_grammar",)
        else:
            matcher = definition
            path = ("grammar",)
        if matcher is not None:
            yield from _walk(
                matcher, dialect.name, name, path, named_wrapper_ids, sources
            )
