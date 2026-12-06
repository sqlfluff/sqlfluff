"""A dialect's keyword declaration, and how declarations resolve.

A dialect's keywords are decided one dialect at a time, down the inheritance
chain. Each dialect's own decisions are a KeywordSpec. What they add up to is a
KeywordResolution: the words that are reserved, the words that are
unreserved, and the parent keywords that are excluded. resolve_step() applies
one dialect's spec to its parent's resolution, and resolve() applies a whole
chain of them.

Only decisions are stored. A resolution is a consequence: it is computed from
the specs, never edited by hand.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from enum import Enum


def _overlaps(named_sets: Mapping[str, frozenset[str]]) -> list[str]:
    """Each word in two of the sets, as "WORD (first and second)".

    KeywordSpec and KeywordResolution both hold three sets that must not
    share a word; this is the one check for both.
    """
    names = list(named_sets)
    clashes = []
    for index, first in enumerate(names):
        for second in names[index + 1 :]:
            for word in sorted(named_sets[first] & named_sets[second]):
                clashes.append(f"{word} ({first} and {second})")
    return clashes


class CompleteLists(Enum):
    """Which of a dialect's keyword lists say "these words and no more".

    Each step down this list is a stronger claim than the one before it. An
    unlisted inherited reserved word is treated at least as strictly as an
    unlisted inherited unreserved word, so these three are the only claims
    that make sense: keeping the parent's reserved words but dropping its
    unreserved ones would keep its strongest claims and drop its weakest.
    """

    # Every list adds to what the parent has. An inherited word the spec
    # doesn't list keeps its inherited status.
    NONE = "none"
    # The reserved list is complete. An inherited reserved word it doesn't
    # list becomes unreserved; an inherited unreserved word stays unreserved.
    RESERVED = "reserved"
    # Every list is complete. An inherited word the spec doesn't list is
    # excluded.
    ALL = "all"


@dataclass(frozen=True)
class KeywordSpec:
    """One dialect's own keyword declaration: what its author decided.

    Words are upper case. A word is in at most one of the three lists: a
    keyword is reserved or unreserved, not both, and an excluded word is one
    the dialect's server doesn't have, so it is neither.

    exclude_parent_keywords is an instruction: these words, if a parent has
    them, are not in this dialect. A word no ancestor has is still recorded,
    because it is a decision, but it excludes nothing yet; it takes effect if
    a parent ever adds the word.
    """

    reserved: frozenset[str]
    unreserved: frozenset[str]
    exclude_parent_keywords: frozenset[str]
    complete: CompleteLists

    def __post_init__(self) -> None:
        """Refuse a spec that contradicts itself."""
        lists = {
            "reserved": self.reserved,
            "unreserved": self.unreserved,
            "exclude": self.exclude_parent_keywords,
        }
        not_upper = sorted(
            word for words in lists.values() for word in words if word != word.upper()
        )
        if not_upper:
            raise ValueError(
                "KeywordSpec words must be upper case, but these aren't: "
                + ", ".join(not_upper)
                + ". The declaration functions upper-case words before building "
                "a spec, so something built one directly."
            )
        clashes = _overlaps(lists)
        if clashes:
            raise ValueError(
                "Keywords were given in two lists that exclude each other: "
                + ", ".join(clashes)
                + ". A keyword is reserved or unreserved, not both. Exclude means "
                "the server doesn't have the word, so it can't also be a keyword. "
                "Keep each word in one of its two lists. If the server has a word "
                "but not a parent's syntax that uses it, keep the word a keyword "
                "and override that syntax in the dialect."
            )

    @property
    def listed(self) -> frozenset[str]:
        """The words this spec makes keywords: its reserved and unreserved."""
        return self.reserved | self.unreserved


@dataclass(frozen=True)
class KeywordResolution:
    """What a chain of keyword declarations adds up to, for one dialect.

    The three sets don't overlap. Each reserved or unreserved word gets a
    keyword parser in expand(). Each excluded word gets Nothing(), so grammar
    inherited from a parent that needs it resolves but never matches.
    excluded only holds words some ancestor had as keywords: a word no
    ancestor has needs no Nothing(), and giving it one would let a misspelt
    keyword in the dialect's own grammar quietly never match.
    """

    reserved: frozenset[str]
    unreserved: frozenset[str]
    excluded: frozenset[str]

    def __post_init__(self) -> None:
        """Refuse a resolution whose sets overlap."""
        clashes = _overlaps(
            {
                "reserved": self.reserved,
                "unreserved": self.unreserved,
                "excluded": self.excluded,
            }
        )
        if clashes:
            raise ValueError(
                "A keyword resolution has words in two sets: "
                + ", ".join(clashes)
                + ". resolve_step() keeps the three apart, so either it has a "
                "bug or something built a resolution directly."
            )

    @property
    def words(self) -> frozenset[str]:
        """Every word the resolution says anything about."""
        return self.reserved | self.unreserved | self.excluded


# What resolve() starts from: nothing declared yet.
EMPTY_RESOLUTION = KeywordResolution(frozenset(), frozenset(), frozenset())


def resolve_step(parent: KeywordResolution, spec: KeywordSpec) -> KeywordResolution:
    """Apply one dialect's spec to what its parent resolved to.

    The spec's lists always win: a word it lists as reserved is reserved,
    as unreserved is unreserved. What happens to a word the spec doesn't
    list depends on which lists it says are complete (see CompleteLists).
    An excluded word stays excluded until a descendant lists it as a
    keyword, which switches the inherited grammar that needs it back on.
    """
    inherited_words = parent.words
    if spec.complete is CompleteLists.ALL:
        # These words and no more: everything else the parent had is out.
        # The spec's own exclude list is already in that, so it only records
        # that the author meant it.
        return KeywordResolution(
            reserved=spec.reserved,
            unreserved=spec.unreserved,
            excluded=inherited_words - spec.listed,
        )

    # Inherited words that stop being keywords here: those the parent had
    # excluded and this spec doesn't list again, and those this spec
    # excludes. Excluding a word no ancestor has changes nothing.
    excluded = (parent.excluded - spec.listed) | (
        spec.exclude_parent_keywords & inherited_words
    )
    if spec.complete is CompleteLists.RESERVED:
        reserved = spec.reserved
        # The parent's reserved words this spec doesn't list or exclude are
        # still keywords here, but not reserved ones.
        demoted = parent.reserved - spec.listed - excluded
    else:
        reserved = (parent.reserved - spec.unreserved - excluded) | spec.reserved
        demoted = frozenset()
    unreserved = (parent.unreserved | demoted | spec.unreserved) - reserved - excluded
    return KeywordResolution(
        reserved=reserved,
        unreserved=unreserved,
        excluded=excluded,
    )


def resolve(specs: Iterable[KeywordSpec]) -> KeywordResolution:
    """Apply a chain of specs, oldest ancestor first, to nothing."""
    resolution = EMPTY_RESOLUTION
    for spec in specs:
        resolution = resolve_step(resolution, spec)
    return resolution
