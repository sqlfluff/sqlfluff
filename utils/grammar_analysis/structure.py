"""Inspect grammar structure without following dialect references."""

from collections.abc import Iterator
from itertools import chain
from typing import cast

from sqlfluff.core.parser.grammar import (
    AnyNumberOf,
    AnySetOf,
    Anything,
    Bracketed,
    Conditional,
    ConfigEnabled,
    Delimited,
    Nothing,
    OneOf,
    OptionallyBracketed,
    OptionallyDelimited,
    Ref,
    Sequence,
)
from sqlfluff.core.parser.grammar.base import BaseGrammar
from sqlfluff.core.parser.grammar.lookbehind import PrecededByMatcher
from sqlfluff.core.parser.grammar.noncode import NonCodeMatcher
from sqlfluff.core.parser.grammar.standalone import StandaloneLineMatcher
from sqlfluff.core.parser.matchable import Matchable
from sqlfluff.core.parser.parsers import (
    BaseParser,
    MultiStringParser,
    RegexParser,
    StringParser,
    TypedParser,
)
from sqlfluff.core.parser.segments import Indent
from sqlfluff.core.parser.types import ParseMode

REPETITIONS = (AnyNumberOf, AnySetOf, OneOf, OptionallyBracketed)
LISTS = (Delimited, OptionallyDelimited)
GRAMMARS = (
    *REPETITIONS,
    *LISTS,
    Anything,
    Bracketed,
    Conditional,
    ConfigEnabled,
    Nothing,
    Ref,
    Sequence,
)
PARSERS = (MultiStringParser, RegexParser, StringParser, TypedParser)
Fingerprint = tuple[object, ...]


def positional_children(matcher: Matchable) -> list[Matchable]:
    """Get the sequence elements or alternatives declared on a grammar."""
    return matcher._elements if isinstance(matcher, BaseGrammar) else []


def auxiliary_children(matcher: Matchable) -> Iterator[tuple[str, Matchable]]:
    """Yield other matcher arguments with their grammar-relative locations."""
    if isinstance(matcher, BaseGrammar):
        for index, terminator in enumerate(matcher.terminators):
            yield f"terminators[{index}]", terminator
    if isinstance(matcher, (AnyNumberOf, Ref)) and matcher.exclude is not None:
        yield "exclude", matcher.exclude
    if isinstance(matcher, Delimited):
        yield "delimiter", matcher.delimiter
    if isinstance(matcher, Bracketed):
        if matcher.start_bracket is not None:
            yield "start_bracket", matcher.start_bracket
        if matcher.end_bracket is not None:
            yield "end_bracket", matcher.end_bracket
    if isinstance(matcher, StandaloneLineMatcher):
        yield "matcher", matcher.matcher


def is_metadata(matcher: Matchable) -> bool:
    """Check whether a sequence handles this element as indentation metadata."""
    return isinstance(matcher, Conditional) or (
        isinstance(matcher, type) and issubclass(matcher, Indent)
    )


def has_default_matching(grammar: BaseGrammar) -> bool:
    """Check whether a wrapper has the standard strict matching configuration."""
    return (
        grammar.allow_gaps
        and not grammar.optional
        and not grammar.terminators
        and not grammar.reset_terminators
        and grammar.parse_mode == ParseMode.STRICT
        and (
            not isinstance(grammar, AnyNumberOf)
            or (grammar.exclude is None and grammar.max_times_per_element is None)
        )
    )


def _class_name(cls: type) -> tuple[str, str]:
    return cls.__module__, cls.__qualname__


def _parameters(matcher: Matchable) -> Fingerprint | None:
    """Capture matching and output options for explicitly supported types."""
    kind = type(matcher)
    if kind in GRAMMARS:
        grammar = cast(BaseGrammar, matcher)
        common = (
            grammar.optional,
            grammar.allow_gaps,
            grammar.parse_mode.name,
            grammar.reset_terminators,
        )
        if isinstance(grammar, Ref):
            return (*common, grammar._ref)
        if isinstance(grammar, Delimited):
            return (
                *common,
                grammar.allow_trailing,
                grammar.min_delimiters,
                grammar.bracket_pairs_set,
                grammar.optional_delimiter,
            )
        if isinstance(grammar, AnyNumberOf):
            return (
                *common,
                grammar.min_times,
                grammar.max_times,
                grammar.max_times_per_element,
            )
        if isinstance(grammar, Bracketed):
            return (*common, grammar.bracket_type, grammar.bracket_pairs_set)
        if isinstance(grammar, Conditional):
            return (
                *common,
                _class_name(grammar._meta),
                grammar._config_type,
                tuple(sorted(grammar._config_rules.items())),
            )
        if isinstance(grammar, ConfigEnabled):
            return (
                *common,
                grammar._config_type,
                tuple(sorted(grammar._config_rules.items())),
            )
        return common
    if kind in PARSERS:
        parser = cast(BaseParser, matcher)
        # An arbitrary callable may depend on state outside the grammar.
        if parser.casefold not in (None, str.lower, str.upper, str.casefold):
            return None
        parser_options = (
            _class_name(parser.raw_class),
            parser._instance_types,
            parser.optional,
            parser._trim_chars,
            parser.casefold.__name__ if parser.casefold else None,
        )
        if isinstance(parser, RegexParser):
            return (
                *parser_options,
                parser.template,
                parser.anti_template,
                parser.ignore_case,
            )
        if isinstance(parser, MultiStringParser):
            return (*parser_options, tuple(sorted(parser.templates)))
        assert isinstance(parser, (StringParser, TypedParser))
        return (*parser_options, parser.template)
    if isinstance(matcher, type) and issubclass(matcher, Indent):
        return (*_class_name(matcher), matcher.indent_val, matcher.is_implicit)
    if kind is NonCodeMatcher:
        return ()
    if kind is PrecededByMatcher and isinstance(matcher, PrecededByMatcher):
        return (matcher.preceding_sequences,)
    if kind is StandaloneLineMatcher and isinstance(matcher, StandaloneLineMatcher):
        return (tuple(sorted(matcher.resume_keywords)),)
    return None


def fingerprint(matcher: Matchable) -> Fingerprint | None:
    """Return an ordered structural key, or None for unsupported matchers."""
    parameters = _parameters(matcher)
    if parameters is None:
        return None
    parts: list[tuple[str, Fingerprint]] = []
    elements = positional_children(matcher)
    positional = ((f"elements[{i}]", item) for i, item in enumerate(elements))
    for name, child in chain(positional, auxiliary_children(matcher)):
        child_key = fingerprint(child)
        if child_key is None:
            return None
        parts.append((name, child_key))

    # Per-element limits count cache keys. Preserve sharing relationships
    # without depending on the actual keys, which vary between processes.
    option_groups: list[int] = []
    if isinstance(matcher, AnyNumberOf) and matcher.max_times_per_element:
        first_uses: dict[str, int] = {}
        for index, element in enumerate(elements):
            option_groups.append(first_uses.setdefault(element.cache_key(), index))

    return (_class_name(type(matcher)), parameters, tuple(parts), tuple(option_groups))


def has_generated_branches(grammar: OptionallyBracketed) -> bool:
    """Recognise the bracketed and bare copies made by the constructor."""
    if len(grammar._elements) != 2:
        return False
    bracketed, bare = grammar._elements
    if type(bracketed) is not Bracketed or not has_default_matching(bracketed):
        return False
    if (
        bracketed.bracket_type != "round"
        or bracketed.bracket_pairs_set != "bracket_pairs"
        or bracketed.start_bracket is not None
        or bracketed.end_bracket is not None
    ):
        return False
    if len(bracketed._elements) == 1:
        bare_elements = [bare]
    elif type(bare) is Sequence and has_default_matching(bare):
        bare_elements = bare._elements
    else:
        return False
    if len(bracketed._elements) != len(bare_elements):
        return False
    for left, right in zip(bracketed._elements, bare_elements):
        if left is not right and (
            (key := fingerprint(left)) is None or key != fingerprint(right)
        ):
            return False
    return True
