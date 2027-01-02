"""Source for the MatchResult class.

This should be the default response from any `match` method.
"""

from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from types import MappingProxyType
from typing import TYPE_CHECKING, Any, DefaultDict, Optional, Union

from sqlfluff.core.parser.markers import PositionMarker
from sqlfluff.core.parser.metadata import MetaSegmentExclusions, match_bounds

if TYPE_CHECKING:  # pragma: no cover
    from sqlfluff.core.parser.context import ParseContext
    from sqlfluff.core.parser.segments import BaseSegment, MetaSegment


def _get_point_pos_at_idx(
    segments: Sequence["BaseSegment"], idx: int
) -> PositionMarker:
    if idx < len(segments):
        _next_pos = segments[idx].pos_marker
        assert _next_pos, "Segments passed to .apply() should all have position."
        return _next_pos.start_point_marker()
    else:
        _prev_pos = segments[idx - 1].pos_marker
        assert _prev_pos, "Segments passed to .apply() should all have position."
        return _prev_pos.end_point_marker()


# Shared immutable empty mapping for default segment_kwargs to avoid allocating
# a fresh dict on every MatchResult (especially MatchResult.empty_at).
_EMPTY_SEGMENT_KWARGS: Mapping[str, Any] = MappingProxyType({})


class MatchResult:
    """This should be the default response from any `match` method.

    Implemented as a ``__slots__`` class rather than ``@dataclass(frozen=True)``
    to avoid per-instance ``object.__setattr__`` and default-dict allocation
    overhead on the parser's hottest allocation path. Instances are treated as
    immutable by convention.

    All references and indices are in reference to a single root tuple
    of segments. This result contains enough information to actually
    create the nested tree structure, but shouldn't actually contain
    any new segments itself. That means keeping information about:
    1. Ranges of segments which should be included segments to be
       created.
    2. References to the segment classes which we would create.
    3. Information about any _new_ segments to add in the process,
       such as MetaSegment classes.

    Given the segments aren't yet "nested", the structure of this
    result *will* need to be nested, ideally self nested.

    In the case of finding unparsable locations, we should return the
    "best" result, referencing the furthest that we got. That allows
    us to identify those parsing issues and create UnparsableSegment
    classes later.
    """

    __slots__ = (
        "matched_slice",
        "matched_class",
        "segment_kwargs",
        "insert_segments",
        "child_matches",
    )

    def __init__(
        self,
        matched_slice: slice,
        matched_class: Optional[type["BaseSegment"]] = None,
        segment_kwargs: Optional[Mapping[str, Any]] = None,
        insert_segments: tuple[tuple[int, type["MetaSegment"]], ...] = (),
        child_matches: tuple["MatchResult", ...] = (),
    ) -> None:
        self.matched_slice = matched_slice
        self.matched_class = matched_class
        self.segment_kwargs: Mapping[str, Any] = (
            _EMPTY_SEGMENT_KWARGS if segment_kwargs is None else segment_kwargs
        )
        self.insert_segments = insert_segments
        self.child_matches = child_matches
        if matched_slice.stop <= matched_slice.start:
            # Zero length matches with inserts are allowed, but not with
            # matched_class or child_matches.
            assert not matched_class, (
                "Tried to create zero length MatchResult with "
                "`matched_class`. This MatchResult is invalid. "
                f"{matched_class} @{matched_slice}"
            )
            assert not child_matches, (
                "Tried to create zero length MatchResult with "
                "`child_matches`. Is this allowed?! "
                f"Result: {self}"
            )

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, MatchResult):
            return NotImplemented
        return (
            self.matched_slice == other.matched_slice
            and self.matched_class == other.matched_class
            and self.segment_kwargs == other.segment_kwargs
            and self.insert_segments == other.insert_segments
            and self.child_matches == other.child_matches
        )

    def __repr__(self) -> str:
        return (
            f"MatchResult(matched_slice={self.matched_slice!r}, "
            f"matched_class={self.matched_class!r}, "
            f"segment_kwargs={self.segment_kwargs!r}, "
            f"insert_segments={self.insert_segments!r}, "
            f"child_matches={self.child_matches!r})"
        )

    def __len__(self) -> int:
        length: int = self.matched_slice.stop - self.matched_slice.start
        return length

    def __bool__(self) -> bool:
        """A MatchResult is truthy if it has length or inserts."""
        return bool(
            self.matched_slice.stop > self.matched_slice.start or self.insert_segments
        )

    def __str__(self) -> str:
        return self.stringify()

    def stringify(self, indent: str = "") -> str:
        """Pretty print a match for debugging."""
        prefix = f"Match ({self.matched_class}): {self.matched_slice}"
        buffer = prefix
        for key, value in self.segment_kwargs.items():
            buffer += f"\n  {indent}-{key}: {value!r}"
        if self.insert_segments:
            for idx, insert in self.insert_segments:
                buffer += f"\n  {indent}+{idx}: {insert}"
        if self.child_matches:
            for child in self.child_matches:
                buffer += f"\n  {indent}+{child.stringify(indent + '  ')}"
        return buffer

    @classmethod
    def empty_at(cls, idx: int) -> "MatchResult":
        """Create an empty match at a particular index."""
        # Hot path: bypass __init__ validation since an empty slice with no
        # matched_class or child_matches is always valid.
        res = cls.__new__(cls)
        res.matched_slice = slice(idx, idx)
        res.matched_class = None
        res.segment_kwargs = _EMPTY_SEGMENT_KWARGS
        res.insert_segments = ()
        res.child_matches = ()
        return res

    def is_better_than(self, other: "MatchResult") -> bool:
        """A match is better compared on length."""
        better: bool = (self.matched_slice.stop - self.matched_slice.start) > (
            other.matched_slice.stop - other.matched_slice.start
        )
        return better

    def append(
        self,
        other: "MatchResult",
        insert_segments: tuple[tuple[int, type["MetaSegment"]], ...] = (),
    ) -> "MatchResult":
        """Combine another subsequent match onto this one.

        NOTE: Because MatchResult is frozen, this returns a new
        match.
        """
        # If the current match is empty, just return the other.
        if (
            self.matched_slice.stop <= self.matched_slice.start
            and not self.insert_segments
        ):
            return other
        # If the same is true of the other, just return self.
        if (
            other.matched_slice.stop <= other.matched_slice.start
            and not other.insert_segments
        ):
            return self  # pragma: no cover

        # Otherwise the two must follow each other.
        # NOTE: A gap is allowed, but is assumed to be included in the
        # match.
        assert self.matched_slice.stop <= other.matched_slice.start
        new_slice = slice(self.matched_slice.start, other.matched_slice.stop)
        child_matches: tuple[MatchResult, ...] = ()
        for match in (self, other):
            # If it's got a matched class, add it as a child.
            if match.matched_class:
                child_matches += (match,)
            # Otherwise incorporate
            else:
                # Note: We're appending to the optional insert segments
                # provided in the kwargs.
                insert_segments += match.insert_segments
                child_matches += match.child_matches
        return MatchResult(
            new_slice,
            insert_segments=insert_segments,
            child_matches=child_matches,
        )

    def wrap(
        self,
        outer_class: type["BaseSegment"],
        insert_segments: tuple[tuple[int, type["MetaSegment"]], ...] = (),
        segment_kwargs: Optional[Mapping[str, Any]] = None,
    ) -> "MatchResult":
        """Wrap this result with an outer class.

        NOTE: Because MatchResult is frozen, this returns a new
        match.
        """
        # If it's a failed (empty) match, then just pass straight
        # through. It's not valid to add a matched class to an empty
        # result.
        if (
            self.matched_slice.stop <= self.matched_slice.start
            and not self.insert_segments
        ):
            assert not insert_segments, "Cannot wrap inserts onto an empty match."
            return self

        child_matches: tuple[MatchResult, ...]
        if self.matched_class:
            # If the match already has a class, then make
            # the current one and child match and clear the
            # other buffers.
            child_matches = (self,)
        else:
            # Otherwise flatten the existing match into
            # the new one.
            insert_segments = self.insert_segments + insert_segments
            child_matches = self.child_matches

        # Otherwise flatten the content
        return MatchResult(
            self.matched_slice,
            matched_class=outer_class,
            segment_kwargs=segment_kwargs,
            insert_segments=insert_segments,
            child_matches=child_matches,
        )

    def apply(
        self,
        segments: tuple["BaseSegment", ...],
        parse_context: Optional["ParseContext"] = None,
    ) -> tuple["BaseSegment", ...]:
        """Actually this match to segments to instantiate.

        This turns a theoretical match into a nested structure of segments.

        We handle child segments _first_ so that we can then include them when
        creating the parent. That means sequentially working through the children
        and any inserts. If there are overlaps, then we have a problem, and we
        should abort.
        """
        # NOTE: Accumulate into a list and build the tuple once at the end.
        # `tuple += ...` looks equivalent but isn't: tuples are immutable, so
        # each `+=` allocates a new tuple and copies everything accumulated
        # so far, making a loop of N appends O(N^2). A list amortises
        # appends/extends to O(N), which matters here since this runs at
        # every level of a potentially large tree (e.g. long column/UNION/IN
        # lists produce nodes with many trigger locations).
        result_segments_list: list["BaseSegment"] = []
        if self.matched_slice.stop <= self.matched_slice.start:
            assert not self.matched_class, (
                "Tried to apply zero length MatchResult with "
                "`matched_class`. This MatchResult is invalid. "
                f"{self.matched_class} @{self.matched_slice}"
            )
            assert not self.child_matches, (
                "Tried to apply zero length MatchResult with "
                "`child_matches`. This MatchResult is invalid. "
                f"Result: {self}"
            )
            if self.insert_segments:
                assert segments, "Cannot insert segments without reference position."
                for idx, seg in self.insert_segments:
                    assert idx == self.matched_slice.start, (
                        f"Tried to insert @{idx} outside of matched "
                        f"slice {self.matched_slice}"
                    )
                    _pos = _get_point_pos_at_idx(segments, idx)
                    if parse_context:
                        parse_context.increment_parse_nodes()
                    result_segments_list.append(seg(pos_marker=_pos))
            return tuple(result_segments_list)

        assert len(segments) >= self.matched_slice.stop, (
            f"Matched slice ({self.matched_slice}) sits outside segment "
            f"bounds: {len(segments)}"
        )

        # Which are the locations we need to care about?
        trigger_locs: DefaultDict[
            int, list[Union[MatchResult, type["MetaSegment"]]]
        ] = defaultdict(list)
        # Add the inserts first...
        for insert in self.insert_segments:
            trigger_locs[insert[0]].append(insert[1])
        # ...and then the matches
        for match in self.child_matches:
            trigger_locs[match.matched_slice.start].append(match)

        # Then work through creating any subsegments.
        max_idx = self.matched_slice.start
        for idx in sorted(trigger_locs.keys()):
            # Have we passed any untouched segments?
            if idx > max_idx:
                # If so, add them in unchanged.
                result_segments_list.extend(segments[max_idx:idx])
                max_idx = idx
            elif idx < max_idx:  # pragma: no cover
                raise ValueError(
                    "Segment skip ahead error. An outer match contains "
                    "overlapping child matches. This MatchResult was "
                    "wrongly constructed."
                )
            # Then work through each of the triggers.
            for trigger in trigger_locs[idx]:
                # If it's a match, apply it.
                if isinstance(trigger, MatchResult):
                    result_segments_list.extend(
                        trigger.apply(segments=segments, parse_context=parse_context)
                    )
                    # Update the end slice.
                    max_idx = trigger.matched_slice.stop
                    continue

                # Otherwise it's a segment.
                # Get the location from the next segment unless there isn't one.
                _pos = _get_point_pos_at_idx(segments, idx)
                result_segments_list.append(trigger(pos_marker=_pos))

        # If we finish working through the triggers and there's
        # still something left, then add that too.
        if max_idx < self.matched_slice.stop:
            result_segments_list.extend(segments[max_idx : self.matched_slice.stop])

        result_segments = tuple(result_segments_list)

        if not self.matched_class:
            return result_segments

        # Otherwise construct the subsegment
        new_seg: "BaseSegment" = self.matched_class.from_result_segments(
            result_segments, self.segment_kwargs
        )
        if parse_context:
            parse_context.increment_parse_nodes()
        return (new_seg,)

    def matches_with_child_class(self, name: str) -> list["MatchResult"]:
        """Find accepted parent matches without recursing or building an AST."""
        found = []
        pending = [self]
        while pending:
            match = pending.pop()
            if any(
                child.matched_class is not None and child.matched_class.__name__ == name
                for child in match.child_matches
            ):
                found.append(match)
            pending.extend(reversed(match.child_matches))
        return found

    def without_meta_inserts(self, exclusions: MetaSegmentExclusions) -> "MatchResult":
        """Filter selected grammar inserts while sharing unchanged match data.

        Both traversal and reconstruction are iterative so this operation does
        not impose a new Python recursion limit on parser nesting.
        """
        if not exclusions:
            return self
        pending = [(self, False)]
        rebuilt: list[MatchResult] = []
        while pending:
            match, visited = pending.pop()
            if not visited:
                pending.append((match, True))
                pending.extend(
                    (child, False) for child in reversed(match.child_matches)
                )
                continue
            count = len(match.child_matches)
            children = tuple(rebuilt[-count:]) if count else ()
            if count:
                del rebuilt[-count:]
            name = match.matched_class.__name__ if match.matched_class else ""
            start, stop = match_bounds(match)
            remaining = Counter(exclusions.get((name, start, stop), ()))
            inserts = []
            for index, cls in match.insert_segments:
                key = (index, cls.__name__)
                if remaining[key]:
                    remaining[key] -= 1
                else:
                    inserts.append((index, cls))
            if tuple(inserts) == match.insert_segments and all(
                a is b for a, b in zip(children, match.child_matches)
            ):
                rebuilt.append(match)
            else:
                rebuilt.append(
                    MatchResult(
                        matched_slice=match.matched_slice,
                        matched_class=match.matched_class,
                        segment_kwargs=match.segment_kwargs,
                        insert_segments=tuple(inserts),
                        child_matches=children,
                    )
                )
        return rebuilt[0]
