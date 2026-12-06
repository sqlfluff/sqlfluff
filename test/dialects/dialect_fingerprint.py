"""A fingerprint of a dialect's state, for the dialect isolation tests.

Two fingerprints of a dialect are equal when everything that decides how it
parses is equal: its keyword and other sets, its library (every grammar and
segment class, element by element), its lexer and its other settings. So a
change in the fingerprint means something changed the dialect.

Run as a script, it loads the dialects named on the command line, in that
order, in this fresh process, and prints a fingerprint of each as it was just
after it loaded, and which of them changed afterwards. With --find-culprits
first, it says instead which load or expansion changed which dialect. It has
to be a fresh process, because the test session has loaded every dialect
long before.
"""

import enum
import hashlib
import json
import sys
import types
from typing import Any

from sqlfluff.core.dialects import dialect_selector, load_raw_dialect
from sqlfluff.core.dialects.base import Dialect
from sqlfluff.core.parser.segments.base import BaseSegment

# Attributes that differ between two equal grammars, or fill in lazily as the
# dialect is used, so they say nothing about what the dialect is. _copied_from
# links a copy to its original: following it would fingerprint the parent's
# grammar into the child's.
_IGNORED_ATTRIBUTES = ("_cache_key", "_copied_from")
_IGNORED_PREFIXES = ("_cache", "_compiled")


def _ignored(attribute: str) -> bool:
    """Whether an attribute is left out of the fingerprint."""
    if attribute in _IGNORED_ATTRIBUTES:
        return True
    return attribute.startswith(_IGNORED_PREFIXES)


def _describe(item: Any, seen: dict[int, tuple[Any, str]]) -> str:
    """Spell out item and everything inside it, as text.

    seen holds what's already spelled out, by id. It holds each item too:
    Python reuses an id once its object is gone, and the dicts made below
    while spelling out an object are gone as soon as they're spelled out, so
    without that a later one could take an earlier one's id and its text.
    """
    key = id(item)
    if key in seen:
        return seen[key][1]
    # Stands in for item while item is being spelled out, if item contains
    # itself.
    seen[key] = (item, "<cycle>")

    if item is None or isinstance(item, (bool, int, float, str, bytes)):
        text = repr(item)
    elif isinstance(item, enum.Enum):
        text = f"{type(item).__qualname__}.{item.name}"
    elif type(item).__name__ == "Pattern" and hasattr(item, "pattern"):
        # A compiled regex, from re or the regex package.
        text = f"regex({item.pattern!r}, {item.flags})"
    elif isinstance(item, (list, tuple)):
        parts = [_describe(element, seen) for element in item]
        text = type(item).__name__ + "[" + ", ".join(parts) + "]"
    elif isinstance(item, (set, frozenset)):
        parts = sorted(_describe(element, seen) for element in item)
        text = "{" + ", ".join(parts) + "}"
    elif isinstance(item, dict):
        parts = sorted(
            f"{_describe(name, seen)}: {_describe(value, seen)}"
            for name, value in item.items()
        )
        text = "{" + ", ".join(parts) + "}"
    elif isinstance(item, type):
        text = f"class {item.__module__}.{item.__qualname__}"
        if issubclass(item, BaseSegment):
            # A segment class matters through its own type and grammar. Ones
            # it inherits are its base class's, fingerprinted where that is.
            own = vars(item)
            grammar = _describe(own.get("match_grammar"), seen)
            text += f"(type={own.get('type')!r}, match_grammar={grammar})"
    elif isinstance(
        item, (types.FunctionType, types.MethodType, types.BuiltinFunctionType)
    ):
        text = f"function {getattr(item, '__module__', '')}.{item.__qualname__}"
    elif hasattr(item, "__dict__"):
        attributes = {
            name: value for name, value in vars(item).items() if not _ignored(name)
        }
        text = type(item).__qualname__ + _describe(attributes, seen)
    else:
        text = repr(item)
        if " at 0x" in text:
            # The repr names a memory address, which differs between
            # processes, so it can't go in a fingerprint.
            raise TypeError(
                f"No stable fingerprint for {type(item).__qualname__}: {text}. "
                "Teach _describe() about it."
            )

    seen[key] = (item, text)
    return text


def fingerprint(dialect: Dialect) -> str:
    """A short hash of everything that decides how the dialect parses."""
    text = _describe(dialect, {})
    return hashlib.sha256(text.encode()).hexdigest()


def main(labels: list[str]) -> None:
    """Load the dialects in order, and report what each looked like.

    Each dialect is fingerprinted just after it loads, then again once all of
    them are loaded and expanded. Prints, as JSON, the first fingerprint of
    each, and the dialects whose fingerprint changed in between.
    """
    first: dict[str, str] = {}
    for label in labels:
        first[label] = fingerprint(load_raw_dialect(label))
    for label in labels:
        dialect_selector(label)
    changed = [
        label
        for label in labels
        if fingerprint(load_raw_dialect(label)) != first[label]
    ]
    print(json.dumps({"first": first, "changed": changed}))


def find_culprits(labels: list[str]) -> None:
    """Load the dialects in order, and say which step changed which dialect.

    After each dialect loads, and after each is expanded, every dialect
    loaded so far is fingerprinted again, so a change is caught at the step
    that made it. That's slow, so the isolation tests only run it once a
    change has been found, to say who made it. Prints, as JSON, one sentence
    per change.
    """
    current: dict[str, str] = {}
    changes: list[str] = []

    def check(step: str) -> None:
        for label in current:
            now = fingerprint(load_raw_dialect(label))
            if now != current[label]:
                changes.append(f"{label} changed when {step}")
                current[label] = now

    for label in labels:
        load_raw_dialect(label)
        check(f"{label} loaded")
        current[label] = fingerprint(load_raw_dialect(label))
    for label in labels:
        dialect_selector(label)
        check(f"{label} was expanded")
    print(json.dumps(changes))


if __name__ == "__main__":
    if sys.argv[1] == "--find-culprits":
        find_culprits(sys.argv[2].split(","))
    else:
        main(sys.argv[1].split(","))
