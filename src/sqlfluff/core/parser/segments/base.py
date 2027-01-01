"""Base segment definitions.

Here we define:
- BaseSegment. This is the root class for all segments, and is
  designed to hold other subsegments.
- UnparsableSegment. A special wrapper to indicate that the parse
  function failed on this block of segments and to prevent further
  analysis.
"""

# Import annotations for py 3.7 to allow `weakref.Referencetype["BaseSegment"]`
from __future__ import annotations

import logging
import weakref
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from functools import cached_property
from io import StringIO
from itertools import chain
from typing import (
    TYPE_CHECKING,
    Any,
    Callable,
    ClassVar,
    Optional,
    Union,
    cast,
)

from sqlfluff.core.errors import SQLParseBudgetError
from sqlfluff.core.helpers.identity import get_next_id
from sqlfluff.core.helpers.slice import is_zero_slice
from sqlfluff.core.parser.context import ParseContext
from sqlfluff.core.parser.helpers import (
    inside_next_segment_flags,
    trim_non_code_segments,
)
from sqlfluff.core.parser.markers import PositionMarker
from sqlfluff.core.parser.match_result import MatchResult
from sqlfluff.core.parser.matchable import Matchable
from sqlfluff.core.parser.types import SimpleHintType

if TYPE_CHECKING:  # pragma: no cover
    from sqlfluff.core.dialects import Dialect
    from sqlfluff.core.parser.segments.raw import RawSegment

    _cached_property = cached_property
else:
    # Lock-free cached_property descriptor for single-threaded segment trees.
    # Python 3.10/3.11's functools.cached_property acquires a per-attribute
    # RLock on every cache miss. Segment trees are used on a single thread, so
    # this minimal non-data descriptor avoids lock overhead while storing
    # values in ``instance.__dict__`` (preserving ``del obj.attr`` and
    # ``__dict__.pop(...)`` invalidation).
    class _cached_property:
        __slots__ = ("func", "attrname", "__doc__")

        def __init__(self, func: Callable[[Any], Any]) -> None:
            self.func = func
            self.attrname = func.__name__
            self.__doc__ = func.__doc__

        def __set_name__(self, owner: type[Any], name: str) -> None:
            self.attrname = name

        def __get__(self, instance: Any, owner: Optional[type[Any]] = None) -> Any:
            if instance is None:
                return self
            val = self.func(instance)
            instance.__dict__[self.attrname] = val
            return val


try:
    from sqlfluffrs import RsParseError, RsParser

    _HAS_RUST_PARSER = True
except ImportError:  # pragma: no cover
    RsParseError = None  # type: ignore[assignment, misc]
    RsParser = None  # type: ignore[assignment, misc]
    _HAS_RUST_PARSER = False

# Instantiate the linter logger (only for use in methods involved with fixing.)
linter_logger = logging.getLogger("sqlfluff.linter")

# Can be either 2-element (backward compatible) or 3-element (with position)
TupleSerialisedSegment = Union[
    tuple[str, Union[str, tuple["TupleSerialisedSegment", ...]]],
    tuple[str, Union[str, tuple["TupleSerialisedSegment", ...]], dict[str, int]],
]
RecordSerialisedSegment = dict[
    str,
    Union[
        None,
        str,
        int,
        "RecordSerialisedSegment",
        list["RecordSerialisedSegment"],
    ],
]


@dataclass(frozen=True)
class SourceFix:
    """A stored reference to a fix in the non-templated file."""

    edit: str
    source_slice: slice
    # TODO: It might be possible to refactor this to not require
    # a templated_slice (because in theory it's unnecessary).
    # However much of the fix handling code assumes we need
    # a position in the templated file to interpret it.
    # More work required to achieve that if desired.
    templated_slice: slice

    def __hash__(self) -> int:
        # Only hash based on the source slice, not the
        # templated slice (which might change)
        return hash((self.edit, self.source_slice.start, self.source_slice.stop))


@dataclass(frozen=True)
class PathStep:
    """An element of the response to BaseSegment.path_to().

    Attributes:
        segment (:obj:`BaseSegment`): The segment in the chain.
        idx (int): The index of the target within its `segment`.
        len (int): The number of children `segment` has.
        code_idxs (:obj:`tuple` of int): The indices which contain code.
    """

    segment: BaseSegment
    idx: int
    len: int
    code_idxs: tuple[int, ...]


# Cached properties on BaseSegment that depend solely on `segments` (never on
# `pos_marker`). Reassigning `pos_marker` only needs to clear cached properties
# outside this set (such as `_hash`, `is_templated`, `representation`, and any
# custom subclass cached properties).
_SEGMENTS_ONLY_CACHED_PROPS = frozenset(
    {
        "is_code",
        "_code_indices",
        "is_comment",
        "is_whitespace",
        "raw",
        "descendant_type_set",
        "direct_descendant_type_set",
        "raw_upper",
        "raw_segments",
        "_raw_segment_id_indices",
        "raw_segments_with_ancestors",
        "source_fixes",
        "first_non_whitespace_segment_raw_upper",
    }
)

# Immutable cached properties that remain valid when `BaseSegment.copy()`
# deep-copies children without altering them (properties holding child segment
# references or mutable containers are excluded and cleared on copy).
_IMMUTABLE_COPY_SAFE_CACHED_PROPS = frozenset(
    {
        "_hash",
        "is_code",
        "_code_indices",
        "is_comment",
        "is_whitespace",
        "raw",
        "descendant_type_set",
        "raw_upper",
        "first_non_whitespace_segment_raw_upper",
        "is_templated",
    }
)


def _iter_base_types(
    new_type: Optional[str], bases: tuple[type[BaseSegment]]
) -> Iterator[str]:
    """Iterate types for a new segment class.

    This is a helper method used within in the construction of
    SegmentMetaclass so that we can construct a frozenset directly
    off the results.
    """
    if new_type is not None:
        yield new_type
    for base in bases:
        yield from base._class_types


class SegmentMetaclass(type, Matchable):
    """The metaclass for segments.

    This metaclass provides pre-computed class attributes
    based on the defined attributes of specific classes.

    Segments as a *type* should also implement the Matchable
    interface too. Once instantiated they no longer need to
    but we should be able to treat the BaseSegment class
    as a Matchable interface.
    """

    def __new__(
        mcs: type[type],
        name: str,
        bases: tuple[type[BaseSegment]],
        class_dict: dict[str, Any],
    ) -> SegmentMetaclass:
        """Generate a new class.

        We use the `type` class attribute for the class
        and it's parent base classes to build up a `set`
        of types on construction to use in type checking
        later in the process. Doing it on construction
        here saves calculating it at runtime for each
        instance of the class.
        """
        # Create a cache key on definition.
        # We do it here so every _definition_ of a segment
        # gets a unique key regardless of dialect.
        class_dict["_cache_key"] = format(get_next_id(), "x")

        # Populate the `_class_types` property on creation.
        added_type = class_dict.get("type", None)
        class_dict["_class_types"] = frozenset(_iter_base_types(added_type, bases))

        # Auto-detect @cached_property names so _recalculate_caches()
        # can invalidate them without a hardcoded list that drifts.
        cached_props: set[str] = set()
        for base in bases:
            if hasattr(base, "_cached_property_names"):
                cached_props.update(base._cached_property_names)
        for key, val in class_dict.items():
            if isinstance(val, (cached_property, _cached_property)):
                cached_props.add(key)
        class_dict["_cached_property_names"] = frozenset(cached_props)
        class_dict["_pos_cached_property_names"] = frozenset(
            cached_props - _SEGMENTS_ONLY_CACHED_PROPS
        )
        class_dict["_copy_invalidated_cached_props"] = frozenset(
            cached_props - _IMMUTABLE_COPY_SAFE_CACHED_PROPS
        )
        class_dict["_reposition_invalidated_cached_props"] = frozenset(
            cached_props
            - (_IMMUTABLE_COPY_SAFE_CACHED_PROPS & _SEGMENTS_ONLY_CACHED_PROPS)
        )

        # Track whether a subclass overrides class_is_type so instance is_type()
        # can bypass classmethod dispatch on the common path while remaining
        # faithful for custom overrides.
        if bases and (
            "class_is_type" in class_dict
            or any(
                getattr(base, "_custom_class_is_type", False)
                or (
                    not isinstance(base, SegmentMetaclass)
                    and hasattr(base, "class_is_type")
                )
                for base in bases
            )
        ):
            class_dict["_custom_class_is_type"] = True

        return cast(type["BaseSegment"], type.__new__(mcs, name, bases, class_dict))


class BaseSegment(metaclass=SegmentMetaclass):
    """The base segment element.

    This defines the base element which drives both Lexing, Parsing and Linting.
    A large chunk of the logic which defines those three operations are centered
    here. Much of what is defined in the BaseSegment is also used by its many
    subclasses rather than directly here.

    For clarity, the `BaseSegment` is mostly centered around a segment which contains
    other subsegments. For segments which don't have *children*, refer to the
    `RawSegment` class (which still inherits from this one).

    Segments are used both as instances to hold chunks of text, but also as classes
    themselves where they function a lot like grammars, and return instances of
    themselves when they match. The many classmethods in this class are usually to serve
    their purpose as a matcher.
    """

    # `type` should be the *category* of this kind of segment
    type: ClassVar[str] = "base"
    _class_types: ClassVar[frozenset[str]]  # NOTE: Set by SegmentMetaclass
    _cached_property_names: ClassVar[frozenset[str]]  # NOTE: Set by SegmentMetaclass
    _pos_cached_property_names: ClassVar[
        frozenset[str]
    ]  # NOTE: Set by SegmentMetaclass
    _copy_invalidated_cached_props: ClassVar[frozenset[str]]  # Set by SegmentMetaclass
    _reposition_invalidated_cached_props: ClassVar[frozenset[str]]  # Metaclass
    _custom_class_is_type: ClassVar[bool] = False
    # We define the type here but no value. Subclasses must provide a value.
    match_grammar: Matchable
    comment_separate = False
    is_meta = False
    # Are we able to have non-code at the start or end?
    can_start_end_non_code = False
    # Can we allow it to be empty? Usually used in combination
    # with the can_start_end_non_code.
    allow_empty = False
    # What other kwargs need to be copied when applying fixes.
    additional_kwargs: list[str] = []
    pos_marker: Optional[PositionMarker]
    # NOTE: `segments` and `uuid` are written straight into self.__dict__ in
    # __init__ for performance (see the NOTE there), so mypy can't infer
    # their types from a plain `self.x = value` assignment the way it
    # normally would - hence the explicit declarations here.
    segments: tuple[BaseSegment, ...]
    uuid: int
    # NOTE: Cache key is generated by the SegmentMetaclass
    _cache_key: str
    # _preface_modifier used in ._preface()
    _preface_modifier: str = ""
    # Optional reference to the parent. Stored as a weakref.
    _parent: Optional[weakref.ReferenceType[BaseSegment]] = None
    _parent_idx: Optional[int] = None
    # Optional Rust arena handle attached to the root segment when
    # `core.use_rust_rules` is enabled. Stripped on pickle (see __getstate__).
    _rs_tree: Optional[Any] = None

    def __init__(
        self,
        segments: tuple[BaseSegment, ...],
        pos_marker: Optional[PositionMarker] = None,
        uuid: Optional[int] = None,
    ) -> None:
        if len(segments) == 0:  # pragma: no cover
            raise RuntimeError(
                "Setting {} with a zero length segment set. This shouldn't "
                "happen.".format(self.__class__)
            )

        if not pos_marker:
            # If no pos given, work it out from the children in a single pass.
            first_pm = segments[0].pos_marker
            if first_pm is not None:
                if len(segments) == 1:
                    pos_marker = PositionMarker(
                        first_pm.source_slice,
                        first_pm.templated_slice,
                        first_pm.templated_file,
                    )
                else:
                    src_slice = first_pm.source_slice
                    tpl_slice = first_pm.templated_slice
                    src_start = src_slice.start
                    src_stop = src_slice.stop
                    tpl_start = tpl_slice.start
                    tpl_stop = tpl_slice.stop
                    tf = first_pm.templated_file
                    all_have_pm = True
                    for seg in segments[1:]:
                        m = seg.pos_marker
                        if m is None:
                            all_have_pm = False
                            break
                        if m.templated_file != tf:  # pragma: no cover
                            raise ValueError(
                                "Attempted to make a parent marker from multiple files."
                            )
                        ss = m.source_slice
                        if ss.start < src_start:
                            src_start = ss.start
                        if ss.stop > src_stop:
                            src_stop = ss.stop
                        ts = m.templated_slice
                        if ts.start < tpl_start:
                            tpl_start = ts.start
                        if ts.stop > tpl_stop:
                            tpl_stop = ts.stop
                    if all_have_pm:
                        pos_marker = PositionMarker(
                            slice(src_start, src_stop),
                            slice(tpl_start, tpl_stop),
                            tf,
                        )

        assert not hasattr(self, "parse_grammar"), "parse_grammar is deprecated."

        # Bypass __setattr__ for these three fields. __setattr__ special-cases
        # the `segments` key to call _recalculate_caches() - necessary when
        # `.segments` is reassigned on an already-live instance elsewhere in
        # the codebase, but wasted work here: nothing outside this method has
        # a reference to `self` yet, so no cached_property could have been
        # populated to invalidate.
        d = self.__dict__
        d["pos_marker"] = pos_marker
        d["segments"] = segments
        # Tracker for matching when things start moving.
        # NOTE: We store a plain int so that it's swift for comparisons.
        d["uuid"] = uuid or get_next_id()

        self.set_as_parent(recurse=False)
        self.validate_non_code_ends()

    def __setattr__(self, key: str, value: Any) -> None:
        if key == "segments":
            self._recalculate_caches()
            self.__dict__["segments"] = value
            # Propagate invalidation up to ancestors whose aggregate caches
            # (e.g. `raw`, `descendant_type_set`) depend on child segments.
            parent_info = self.get_parent()
            while parent_info is not None:
                parent, _ = parent_info
                parent._recalculate_caches()
                parent_info = parent.get_parent()
            return
        if key == "pos_marker":
            d = self.__dict__
            for prop in self._pos_cached_property_names:
                d.pop(prop, None)
            d["pos_marker"] = value
            return

        object.__setattr__(self, key, value)

    def __eq__(self, other: Any) -> bool:
        # NB: this should also work for RawSegment
        if not isinstance(other, BaseSegment):
            return False  # pragma: no cover
        # If the uuids match, then we can easily return early.
        if self.uuid == other.uuid:
            return True
        return (
            # Same class NAME. (could be constructed elsewhere)
            self.__class__.__name__ == other.__class__.__name__
            and (self.raw == other.raw)
            # Both must have a non-null position marker to compare.
            and self.pos_marker is not None
            and other.pos_marker is not None
            # We only match that the *start* is the same. This means we can
            # still effectively construct searches look for segments.
            # This is important for .apply_fixes().
            # NOTE: `.working_loc` is much more performant than creating
            # a new start point marker for comparison.
            and (self.pos_marker.working_loc == other.pos_marker.working_loc)
        )

    @_cached_property
    def _hash(self) -> int:
        """Cache the hash property to avoid recalculating it often."""
        return hash(
            (
                self.__class__.__name__,
                self.raw,
                # NOTE: We use the start of the source slice because it's
                # the lowest cost way of getting a reliable location in the source
                # file for deduplication.
                self.pos_marker.source_slice.start if self.pos_marker else None,
            )
        )

    def __hash__(self) -> int:
        return self._hash

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__}: ({self.pos_marker})>"

    def __getstate__(self) -> dict[str, Any]:
        """Get the current state to allow pickling."""
        s = self.__dict__.copy()
        # Kill the parent ref. It won't pickle well.
        s["_parent"] = None
        # Remove _rstoken if present - RsToken objects can't be pickled.
        # This is set by RawSegment.from_rstoken() for efficient round-trip
        # to the Rust parser, but isn't needed after pickling.
        s.pop("_rstoken", None)
        # Remove _rs_tree if present - RsTree objects can't be pickled.
        # This is set on the root FileSegment by the Rust parser for efficient
        # rule evaluation, but isn't needed after pickling.
        s.pop("_rs_tree", None)
        # Drop id()-keyed segment index because memory addresses change across
        # pickle / deepcopy and worker IPC boundaries.
        s.pop("_raw_segment_id_indices", None)
        return s

    def __setstate__(self, state: dict[str, Any]) -> None:
        """Set state during process of unpickling."""
        self.__dict__ = state.copy()
        # Once state is ingested - repopulate, NOT recursing.
        # Child segments will do it for themselves on unpickling.
        self.set_as_parent(recurse=False)

    # ################ PRIVATE PROPERTIES

    @property
    def _comments(self) -> list[BaseSegment]:
        """Returns only the comment elements of this segment."""
        return [seg for seg in self.segments if seg.is_type("comment")]

    @property
    def _non_comments(self) -> list[BaseSegment]:  # pragma: no cover TODO?
        """Returns only the non-comment elements of this segment."""
        return [seg for seg in self.segments if not seg.is_type("comment")]

    # ################ PUBLIC PROPERTIES
    @_cached_property
    def is_code(self) -> bool:
        """Return True if this segment contains any code.

        NOTE: Written as a plain loop rather than any() over a generator
        expression, so each nesting level costs one Python stack frame
        instead of two, keeping the safe tree depth as high as possible.
        """
        for seg in self.segments:
            if seg.is_code:
                return True
        return False

    @_cached_property
    def _code_indices(self) -> tuple[int, ...]:
        """The indices of code elements.

        This is used in the path_to algorithm for tree traversal.
        """
        return tuple(idx for idx, seg in enumerate(self.segments) if seg.is_code)

    @_cached_property
    def is_comment(self) -> bool:
        """Return True if this is entirely made of comments.

        NOTE: Plain loop, for the same stack-depth reason as is_code().

        NOTE: The final `return True` is unreachable in practice, since no
        dialect groups comment tokens into a container without some other
        whitespace/newline/meta child alongside them.
        """
        for seg in self.segments:
            if not seg.is_comment:
                return False
        return True  # pragma: no cover

    @_cached_property
    def is_whitespace(self) -> bool:
        """Return True if this segment is entirely whitespace.

        NOTE: Plain loop, for the same stack-depth reason as is_code().

        NOTE: The final `return True` is unreachable in practice, same as
        is_comment() above, since e.g. the file root always ends with a
        non-whitespace `end_of_file` meta.
        """
        for seg in self.segments:
            if not seg.is_whitespace:
                return False
        return True  # pragma: no cover

    @_cached_property
    def raw(self) -> str:
        """Make a string from the segments of this segment.

        NOTE: Plain loop, for the same stack-depth reason as is_code().
        Worth keeping in mind here especially, since `.raw` is one of the
        most frequently accessed properties in the codebase.
        """
        parts = []
        for seg in self.segments:
            parts.append(seg.raw)
        return "".join(parts)

    @property
    def class_types(self) -> frozenset[str]:
        """The set of types for this segment."""
        # NOTE: This version is simple, but some dependent classes
        # (notably RawSegment) override this with something more
        # custom.
        return self._class_types

    @_cached_property
    def descendant_type_set(self) -> frozenset[str]:
        """The set of all contained types.

        This is used for rule crawling.

        NOTE: Does not include the types of the parent segment itself.

        NOTE: Plain loop, for the same stack-depth reason as is_code().
        """
        result: set[str] = set()
        for seg in self.segments:
            result.update(seg.descendant_type_set)
            result.update(seg.class_types)
        return frozenset(result)

    @_cached_property
    def direct_descendant_type_set(self) -> set[str]:
        """The set of all directly child types.

        This is used for rule crawling.

        NOTE: Does not include the types of the parent segment itself.
        """
        return set(chain.from_iterable(seg.class_types for seg in self.segments))

    @_cached_property
    def raw_upper(self) -> str:
        """Make an uppercase string from the segments of this segment."""
        return self.raw.upper()

    @_cached_property
    def raw_segments(self) -> list[RawSegment]:
        """Returns a list of raw segments in this segment.

        NOTE: Plain loop, for the same stack-depth reason as is_code().
        Recurses directly into each child's `raw_segments` (rather than
        through `get_raw_segments()`, which now just delegates back to
        this cached_property) so that every descendant's `raw_segments`
        stays cached as a side effect of computing this one, same as
        before, without paying for an extra pass-through frame per level.
        """
        result: list[RawSegment] = []
        for seg in self.segments:
            result.extend(seg.raw_segments)
        return result

    @_cached_property
    def _raw_segment_indices(
        self,
    ) -> tuple[dict[int, int], dict[tuple[str, str, tuple[int, int]], int]]:
        """The first index in `raw_segments` for each uuid and each position key.

        Segments are equal (see `__eq__`) if their uuids match, or if they
        share a class name, raw and working location. These map each of those
        keys to the first raw segment which has it.
        """
        by_uuid: dict[int, int] = {}
        by_position: dict[tuple[str, str, tuple[int, int]], int] = {}
        for idx, seg in enumerate(self.raw_segments):
            by_uuid.setdefault(seg.uuid, idx)
            if seg.pos_marker is not None:
                by_position.setdefault(
                    (seg.__class__.__name__, seg.raw, seg.pos_marker.working_loc), idx
                )
        return by_uuid, by_position

    @_cached_property
    def _raw_segment_id_indices(self) -> dict[int, int]:
        """Map `id(seg)` to its first index in `raw_segments`."""
        raws = self.raw_segments
        return {id(raws[i]): i for i in range(len(raws) - 1, -1, -1)}

    @_cached_property
    def raw_segments_with_ancestors(
        self,
    ) -> list[tuple[RawSegment, list[PathStep]]]:
        """Returns a list of raw segments in this segment with the ancestors.

        NOTE: The recursive branch below is a plain loop, for the same
        stack-depth reason as is_code().
        """
        buffer = []
        for idx, seg in enumerate(self.segments):
            # If it's a raw, yield it with this segment as the parent
            new_step = [PathStep(self, idx, len(self.segments), self._code_indices)]
            if seg.is_type("raw"):
                buffer.append((cast("RawSegment", seg), new_step))
            # If it's not, recurse - prepending self to the ancestor stack
            else:
                for raw_seg, stack in seg.raw_segments_with_ancestors:
                    buffer.append((raw_seg, new_step + stack))
        return buffer

    @_cached_property
    def source_fixes(self) -> list[SourceFix]:
        """Return any source fixes as list.

        NOTE: Plain loop, for the same stack-depth reason as is_code().
        """
        fixes: list[SourceFix] = []
        for seg in self.segments:
            fixes.extend(seg.source_fixes)
        return fixes

    @_cached_property
    def first_non_whitespace_segment_raw_upper(self) -> Optional[str]:
        """Returns the first non-whitespace subsegment of this segment."""
        for seg in self.raw_segments:
            if seg.raw_upper.strip():
                return seg.raw_upper
        return None
        # return [seg.raw_upper for seg in self.raw_segments]

    @_cached_property
    def is_templated(self) -> bool:
        """Returns True if the segment includes any templated code.

        This is a simple, very efficient check that doesn't require looking up
        the RawFileSlices for the segment.

        NOTE: A segment returning a True result may still have some literal
        code as well (i.e. a mixture of literal and templated).
        """
        # We check two things:
        # * Source slice not empty: If it's empty, this means it doesn't appear
        #   in the source, e.g. because it is new code generated by a lint fix.
        #   Return False for these.
        # * It's not a literal slice. If it's a literal and has size then it's
        #   not templated.
        assert self.pos_marker
        return (
            self.pos_marker.source_slice.start != self.pos_marker.source_slice.stop
            and not self.pos_marker.is_literal()
        )

    # ################ STATIC METHODS

    def _suffix(self) -> str:
        """Return any extra output required at the end when logging.

        NB Override this for specific subclasses if we want extra output.
        """
        return ""

    @classmethod
    def _position_segments(
        cls,
        segments: tuple[BaseSegment, ...],
        parent_pos: PositionMarker,
    ) -> tuple[BaseSegment, ...]:
        """Refresh positions of segments within a span.

        This does two things:
        - Assign positions to any segments without them.
        - Updates the working line_no and line_pos for all
          segments during fixing.

        New segments are assumed to be metas or insertions
        and so therefore have a zero-length position in the
        source and templated file.
        """
        assert segments, "_position_segments called on empty sequence."
        line_no = parent_pos.working_line_no
        line_pos = parent_pos.working_line_pos

        # Use the index so that we can look forward
        # and backward.
        segment_buffer: list[BaseSegment] = []
        inside_next: Optional[list[bool]] = None
        for idx, segment in enumerate(segments):
            # Get hold of the current position.
            old_position = segment.pos_marker
            new_position = segment.pos_marker
            # Fill any that don't have a position.
            if not old_position:
                inside_next = inside_next or inside_next_segment_flags(segments)
                # Can we get a position from the previous?
                start_point = None
                if idx > 0:
                    prev_seg = segment_buffer[idx - 1]
                    # Given we're going back in the buffer we should
                    # have set the position marker for everything already
                    # in there. This is mostly a hint to mypy.
                    assert prev_seg.pos_marker
                    start_point = prev_seg.pos_marker.end_point_marker()
                # Can we get it from the parent?
                elif parent_pos:
                    start_point = parent_pos.start_point_marker()

                # Search forward for the end point.
                end_point = None
                for fwd_idx, fwd_seg in enumerate(segments[idx + 1 :], idx + 1):
                    if fwd_seg.pos_marker:
                        # Skip zero-length template placeholders (e.g. a Jinja
                        # variable {{ expr }} that rendered to an empty string).
                        # These may appear before a sibling segment with an
                        # earlier templated position due to the way the lexer
                        # processes spanning elements.  Using their position as
                        # the end-point would produce an over-wide position for
                        # the unpositioned segment (e.g. a replacement whitespace
                        # gaining a source-slice that extends into the Jinja code).
                        # See: https://github.com/sqlfluff/sqlfluff/issues/6261
                        # The same applies to any zero-length segment (e.g. an
                        # `{% if %}` placeholder or its indent) positioned inside
                        # a later sibling.
                        # See: https://github.com/sqlfluff/sqlfluff/issues/8611
                        if (
                            fwd_seg.is_type("placeholder")
                            and fwd_seg.raw == ""
                            and is_zero_slice(fwd_seg.pos_marker.templated_slice)
                            and not is_zero_slice(fwd_seg.pos_marker.source_slice)
                            and getattr(fwd_seg, "block_type", "") == "templated"
                        ) or inside_next[fwd_idx]:
                            continue
                        # NOTE: Use raw segments because it's more reliable.
                        end_point = fwd_seg.raw_segments[
                            0
                        ].pos_marker.start_point_marker()
                        # Unless an earlier fix changed the start of that segment,
                        # e.g. from `CAST(a AS INT)` to `a::INT`, or by reordering
                        # columns. Its first raw can then be from elsewhere in the
                        # file, and the new position would cover other code. Use
                        # the position where the segment started before that fix.
                        fwd_start = fwd_seg.pos_marker.templated_slice.start
                        if end_point.templated_slice.start != fwd_start:
                            templated_file = fwd_seg.pos_marker.templated_file
                            end_point = PositionMarker.from_point(
                                templated_file.templated_pos_to_source_pos(fwd_start),
                                fwd_start,
                                templated_file,
                            )
                        break

                # The previous sibling can also be a zero-length segment
                # positioned inside a later sibling. The start point is then
                # after the end point, so start at the end point instead.
                # See: https://github.com/sqlfluff/sqlfluff/issues/8611
                if end_point and idx > 0 and inside_next[idx - 1]:
                    start_point = end_point

                if start_point and end_point and start_point != end_point:
                    # We should construct a wider position marker.
                    new_position = PositionMarker.from_points(
                        start_point,
                        end_point,
                    )
                # If we have start point (or if they were equal above),
                # just apply start point.
                elif start_point:
                    new_position = start_point
                # Do we have an end?
                elif end_point:  # pragma: no cover
                    new_position = end_point
                else:  # pragma: no cover
                    raise ValueError("Unable to position new segment")

            assert new_position

            # Regardless of whether we change the position, we still need to
            # update the working location and keep track of it.
            new_position = new_position.with_working_position(line_no, line_pos)
            seg_raw = segment.raw
            if seg_raw:
                if "\n" not in seg_raw:
                    line_pos += len(seg_raw)
                else:
                    line_no += seg_raw.count("\n")
                    line_pos = len(seg_raw) - seg_raw.rfind("\n")

            # If the position is already correct and the segment has no live
            # parent (e.g. a freshly constructed segment returned by recursive
            # apply_fixes), reuse it directly instead of deep-copying its
            # entire subtree at every ancestor level.
            if old_position == new_position and segment.get_parent() is None:
                segment_buffer.append(segment)
                continue

            # NOTE: If the position is already correct, we still
            # need to copy, but we don't need to reposition any further.
            if segment.segments and old_position != new_position:
                # Recurse to work out the child segments FIRST, before
                # copying the parent so we don't double the work.
                assert new_position
                child_segments = cls._position_segments(
                    segment.segments, parent_pos=new_position
                )
                seg_cls = segment.__class__
                if seg_cls.copy is BaseSegment.copy:
                    # Repositioning preserves child structure/types/raw, so
                    # keep immutable segment-only caches (like descendant_type_set
                    # and raw) and clear only position/child-ref caches.
                    new_seg = seg_cls.__new__(seg_cls)
                    new_dict = segment.__dict__.copy()
                    new_dict.pop("_rs_tree", None)
                    for prop in segment._reposition_invalidated_cached_props:
                        new_dict.pop(prop, None)
                    new_dict["segments"] = child_segments
                    new_dict["pos_marker"] = new_position
                    object.__setattr__(new_seg, "__dict__", new_dict)
                    new_seg.set_as_parent(recurse=False)
                else:
                    new_seg = segment.copy(segments=child_segments)
                    new_seg.pos_marker = new_position
            else:
                new_seg = segment.copy()
                if old_position is not new_position:
                    new_seg.pos_marker = new_position

            segment_buffer.append(new_seg)

        return tuple(segment_buffer)

    # ################ CLASS METHODS

    @classmethod
    def simple(
        cls, parse_context: ParseContext, crumbs: Optional[tuple[str, ...]] = None
    ) -> Optional[SimpleHintType]:
        """Does this matcher support an uppercase hash matching route?

        This should be true if the MATCH grammar is simple. Most more
        complicated segments will be assumed to overwrite this method
        if they wish to be considered simple.
        """
        if cls.match_grammar:
            return cls.match_grammar.simple(parse_context=parse_context, crumbs=crumbs)
        else:  # pragma: no cover TODO?
            # Other segments will either override this method, or aren't
            # simple.
            return None

    @classmethod
    def cache_key(cls) -> str:
        """Return the cache key for this segment definition.

        NOTE: The key itself is generated on _definition_ by the metaclass.
        """
        return cls._cache_key

    @classmethod
    def is_optional(cls) -> bool:  # pragma: no cover
        """Returns False because Segments are never optional.

        This is used _only_ in the `Sequence` & `Bracketed` grammars
        to indicate optional elements in a sequence which may not be
        present while still returning a valid match.

        Typically in dialect definition, Segments are rarely referred to
        directly, but normally are referenced via a `Ref()` grammar.
        The `Ref()` grammar supports optional referencing and so we
        recommend wrapping a segment in an optional `Ref()` to take
        advantage of optional sequence elements as this is not
        supported directly on the Segment itself.
        """
        return False

    @classmethod
    def class_is_type(cls, *seg_type: str) -> bool:
        """Is this segment class (or its parent) of the given type."""
        # NOTE: This is one of the most called functions in sqlfluff.
        if len(seg_type) == 1:
            return seg_type[0] in cls._class_types
        return not cls._class_types.isdisjoint(seg_type)

    @classmethod
    def structural_simplify(
        cls, elem: TupleSerialisedSegment
    ) -> RecordSerialisedSegment:
        """Simplify the structure recursively so it serializes nicely in json/yaml.

        This is used in the .as_record() method.
        """
        # Handle both 2-element (backward compatible) and 3-element
        # (with position) tuples
        assert len(elem) in (2, 3)
        if len(elem) == 3:
            key, value, position = elem
        else:
            key, value = elem
            position = None
        assert isinstance(key, str)

        # Start building the result dict
        result: RecordSerialisedSegment = {}

        # Add position information if present
        if position is not None:
            result.update(position)

        if isinstance(value, str):
            result[key] = value
            return result
        assert isinstance(value, tuple)
        # If it's an empty tuple return a dict with None.
        if not value:
            result[key] = None
            return result
        # Otherwise value is a tuple with length.
        # Simplify all the child elements
        contents = [cls.structural_simplify(e) for e in value]

        # Any duplicate elements?
        subkeys: list[str] = []
        for _d in contents:
            subkeys.extend(_d.keys())
        if len(set(subkeys)) != len(subkeys):
            # Yes: use a list of single dicts.
            # Recurse directly.
            result[key] = contents
            return result

        # Otherwise there aren't duplicates, un-nest the list into a dict:
        content_dict = {}
        for record in contents:
            for k, v in record.items():
                content_dict[k] = v
        result[key] = content_dict
        return result

    @classmethod
    def match(
        cls, segments: Sequence[BaseSegment], idx: int, parse_context: ParseContext
    ) -> MatchResult:
        """Match a list of segments against this segment.

        Note: Match for segments is done in the ABSTRACT.
        When dealing with concrete then we're always in parse.
        Parse is what happens during expand.

        Matching can be done from either the raw or the segments.
        This raw function can be overridden, or a grammar defined
        on the underlying class.
        """
        if idx >= len(segments):  # pragma: no cover
            return MatchResult.empty_at(idx)

        # Is this already the right kind of segment?
        if isinstance(segments[idx], cls):
            # Very simple "consume one" result.
            return MatchResult(slice(idx, idx + 1))

        assert cls.match_grammar, f"{cls.__name__} has no match grammar."

        with parse_context.deeper_match(name=cls.__name__) as ctx:
            match = cls.match_grammar.match(segments, idx, ctx)

        # Wrap are return regardless of success.
        return match.wrap(cls)

    # ################ PRIVATE INSTANCE METHODS

    def _recalculate_caches(self) -> None:
        d = self.__dict__
        for key in self._cached_property_names:
            d.pop(key, None)

    def _preface(self, ident: int, tabsize: int) -> str:
        """Returns the preamble to any logging."""
        padded_type = "{padding}{modifier}{type}".format(
            padding=" " * (ident * tabsize),
            modifier=self._preface_modifier,
            type=self.get_type() + ":",
        )
        preface = "{pos:20}|{padded_type:60}  {suffix}".format(
            pos=str(self.pos_marker) if self.pos_marker else "-",
            padded_type=padded_type,
            suffix=self._suffix() or "",
        )
        # Trim unnecessary whitespace before returning
        return preface.rstrip()

    # ################ PUBLIC INSTANCE METHODS

    def set_as_parent(self, recurse: bool = True) -> None:
        """Set this segment as parent for child all segments."""
        parent_ref = weakref.ref(self)
        for idx, seg in enumerate(self.segments):
            d = seg.__dict__
            d["_parent"] = parent_ref
            d["_parent_idx"] = idx
            # Recurse if not disabled
            if recurse:
                seg.set_as_parent(recurse=recurse)

    def set_parent(self, parent: BaseSegment, idx: int) -> None:
        """Set the weak reference to the parent.

        We keep a reference to the index within the parent too as that
        is often used at the same point in the operation.

        NOTE: Don't validate on set, because we might not have fully
        initialised the parent yet (because we call this method during
        the instantiation of the parent).
        """
        d = self.__dict__
        d["_parent"] = weakref.ref(parent)
        d["_parent_idx"] = idx

    def get_parent(self) -> Optional[tuple[BaseSegment, int]]:
        """Get the parent segment, with some validation.

        This is provided as a performance optimisation when searching
        through the syntax tree. Any methods which depend on this should
        have an alternative way of assessing position, and ideally also
        set the parent of any segments found without them. As a performance
        optimisation, we also store the index of the segment within the
        parent to avoid needing to recalculate that.

        NOTE: We only store a weak reference to the parent so it might
        not be present. We also validate here that it's _still_ the parent
        and potentially also return None if those checks fail.
        """
        if not self._parent:
            return None
        _parent = self._parent()
        if not _parent:
            return None
        assert self._parent_idx is not None
        # NOTE: Check identity at the stored index first. The membership
        # test below calls `__eq__` on every earlier sibling, which makes
        # walking up through wide segments (e.g. a long select clause)
        # quadratic in their width.
        siblings = _parent.segments
        if self._parent_idx < len(siblings) and siblings[self._parent_idx] is self:
            return _parent, self._parent_idx
        if self not in siblings:
            return None
        return _parent, self._parent_idx

    def get_type(self) -> str:
        """Returns the type of this segment as a string."""
        return self.type

    def count_segments(self, raw_only: bool = False) -> int:
        """Returns the number of segments in this segment.

        NOTE: Plain loop, for the same stack-depth reason as is_code().
        """
        if self.segments:
            total = 0 if raw_only else 1
            for seg in self.segments:
                total += seg.count_segments(raw_only=raw_only)
            return total
        else:
            return 1

    def is_type(self, *seg_type: str) -> bool:
        """Is this segment (or its parent) of the given type."""
        if self._custom_class_is_type:
            return self.class_is_type(*seg_type)
        if len(seg_type) == 1:
            return seg_type[0] in self._class_types
        return not self._class_types.isdisjoint(seg_type)

    def invalidate_caches(self) -> None:
        """Invalidate the cached properties.

        This should be called whenever the segments within this
        segment is mutated.
        """
        for seg in self.segments:
            seg.invalidate_caches()

        self._recalculate_caches()

    def get_start_point_marker(self) -> PositionMarker:  # pragma: no cover
        """Get a point marker at the start of this segment."""
        assert self.pos_marker, f"{self} has no PositionMarker"
        return self.pos_marker.start_point_marker()

    def get_end_point_marker(self) -> PositionMarker:
        """Get a point marker at the end of this segment."""
        assert self.pos_marker, f"{self} has no PositionMarker"
        return self.pos_marker.end_point_marker()

    def get_start_loc(self) -> tuple[int, int]:
        """Get a location tuple at the start of this segment."""
        assert self.pos_marker, f"{self} has no PositionMarker"
        return self.pos_marker.working_loc

    def get_end_loc(self) -> tuple[int, int]:
        """Get a location tuple at the end of this segment."""
        assert self.pos_marker, f"{self} has no PositionMarker"
        return self.pos_marker.working_loc_after(
            self.raw,
        )

    def stringify(
        self, ident: int = 0, tabsize: int = 4, code_only: bool = False
    ) -> str:
        """Use indentation to render this segment and its children as a string."""
        buff = StringIO()
        preface = self._preface(ident=ident, tabsize=tabsize)
        buff.write(preface + "\n")
        if not code_only and self.comment_separate and len(self._comments) > 0:
            if self._comments:  # pragma: no cover TODO?
                buff.write((" " * ((ident + 1) * tabsize)) + "Comments:" + "\n")
                for seg in self._comments:
                    buff.write(
                        seg.stringify(
                            ident=ident + 2,
                            tabsize=tabsize,
                            code_only=code_only,
                        )
                    )
            if self._non_comments:  # pragma: no cover TODO?
                buff.write((" " * ((ident + 1) * tabsize)) + "Code:" + "\n")
                for seg in self._non_comments:
                    buff.write(
                        seg.stringify(
                            ident=ident + 2,
                            tabsize=tabsize,
                            code_only=code_only,
                        )
                    )
        else:
            for seg in self.segments:
                # If we're in code_only, only show the code segments, otherwise always
                # true
                if not code_only or seg.is_code:
                    buff.write(
                        seg.stringify(
                            ident=ident + 1,
                            tabsize=tabsize,
                            code_only=code_only,
                        )
                    )
        return buff.getvalue()

    def to_tuple(
        self,
        code_only: bool = False,
        show_raw: bool = False,
        include_meta: bool = False,
        include_position: bool = False,
    ) -> TupleSerialisedSegment:
        """Return a tuple structure from this segment.

        NOTE: The child tuples are built with plain loops, for the same
        stack-depth reason as is_code().
        """
        # works for both base and raw

        # Build the base tuple (2 elements)
        base_tuple: Union[
            tuple[str, str],
            tuple[str, tuple[TupleSerialisedSegment, ...]],
        ]
        if show_raw and not self.segments:
            base_tuple = (self.get_type(), self.raw)
        elif code_only:
            child_tuples = []
            for seg in self.segments:
                if seg.is_code and not seg.is_meta:
                    child_tuples.append(
                        seg.to_tuple(
                            code_only=code_only,
                            show_raw=show_raw,
                            include_meta=include_meta,
                            include_position=include_position,
                        )
                    )
            base_tuple = (self.get_type(), tuple(child_tuples))
        else:
            child_tuples = []
            for seg in self.segments:
                if include_meta or not seg.is_meta:
                    child_tuples.append(
                        seg.to_tuple(
                            code_only=code_only,
                            show_raw=show_raw,
                            include_meta=include_meta,
                            include_position=include_position,
                        )
                    )
            base_tuple = (self.get_type(), tuple(child_tuples))

        # Add position as third element only if requested
        if include_position and self.pos_marker:
            return cast(
                TupleSerialisedSegment, base_tuple + (self.pos_marker.to_source_dict(),)
            )
        else:
            return base_tuple

    def copy(
        self,
        segments: Optional[tuple[BaseSegment, ...]] = None,
        parent: Optional[BaseSegment] = None,
        parent_idx: Optional[int] = None,
    ) -> BaseSegment:
        """Copy the segment recursively, with appropriate copying of references.

        Optionally provide child segments which have already been dealt
        with to avoid another copy operation.

        NOTE: In the copy operation it's really important that we get
        a clean segregation so that we can't go backward and mutate the
        source object, but at the same time we should be mindful of what
        _needs_ to be copied to avoid a deep copy where one isn't required.
        """
        cls = self.__class__
        new_segment = cls.__new__(cls)
        # Position markers are immutable, and it's important that we keep
        # a reference to the same TemplatedFile, so keep the same position
        # marker. Copying __dict__ transfers those references and cached values.
        new_dict = self.__dict__.copy()
        # Copied segments may be structurally modified, so drop any attached
        # Rust arena handle rather than sharing the source tree's arena.
        new_dict.pop("_rs_tree", None)

        # Reset the parent if provided.
        if parent is not None:
            assert parent_idx is not None, "parent_idx must be provided it parent is."
            new_dict["_parent"] = weakref.ref(parent)
            new_dict["_parent_idx"] = parent_idx

        # If replacement segments were provided, clear all caches and reparent.
        if segments:
            for key in self._cached_property_names:
                new_dict.pop(key, None)
            new_dict["segments"] = segments
            object.__setattr__(new_segment, "__dict__", new_dict)
            new_segment.set_as_parent(recurse=False)
        # Otherwise recursively copy children. Keep immutable value caches
        # (such as descendant_type_set and raw) and clear only caches holding
        # child references or mutable containers.
        #
        # NOTE: Built with a plain loop, for the same stack-depth reason
        # as is_code() above.
        else:
            for key in self._copy_invalidated_cached_props:
                new_dict.pop(key, None)
            object.__setattr__(new_segment, "__dict__", new_dict)
            copied_segments = []
            for idx, seg in enumerate(self.segments):
                copied_segments.append(seg.copy(parent=new_segment, parent_idx=idx))
            new_dict["segments"] = tuple(copied_segments)

        return new_segment

    def as_record(self, **kwargs: bool) -> Optional[RecordSerialisedSegment]:
        """Return the segment as a structurally simplified record.

        This is useful for serialization to yaml or json.
        kwargs passed to to_tuple
        """
        return self.structural_simplify(self.to_tuple(**kwargs))

    def get_raw_segments(self) -> list[RawSegment]:
        """Iterate raw segments, mostly for searching.

        NOTE: Delegates to the `raw_segments` cached_property, which does
        the actual (plain-loop) recursion. This used to be the other way
        round, with `raw_segments` delegating here - but that made every
        level of recursion pay for this method's own frame *on top of*
        the cached_property descriptor's frame, doubling the stack cost
        this whole module works to avoid. Keeping the recursion inside
        `raw_segments` itself matches the pattern used by is_code() et
        al., and still lets every descendant's `raw_segments` end up
        cached as a side effect, same as before.
        """
        return self.raw_segments

    def raw_segment_index(self, raw_segment: BaseSegment) -> int:
        """Return the index of a raw segment within `raw_segments`.

        Gives the same answer as `self.raw_segments.index(raw_segment)`: the
        index of the first raw segment which is equal (see `__eq__`), which
        may be an earlier copy rather than `raw_segment` itself. That compares
        every raw segment before the target, so using it for many segments of
        a large tree is quadratic. Instead we look up the first match for each
        of the ways to be equal.
        """
        by_uuid, by_position = self._raw_segment_indices
        idx = by_uuid.get(raw_segment.uuid)
        if raw_segment.pos_marker is not None:
            position_idx = by_position.get(
                (
                    raw_segment.__class__.__name__,
                    raw_segment.raw,
                    raw_segment.pos_marker.working_loc,
                )
            )
            if position_idx is not None and (idx is None or position_idx < idx):
                idx = position_idx
        if idx is None:
            # Not found. Let `list.index()` raise its usual error.
            return self.raw_segments.index(cast("RawSegment", raw_segment))
        return idx

    def raw_segment_index_by_id(self, raw_segment: BaseSegment) -> int:
        """Return the index of `raw_segment` in `raw_segments` by object identity.

        Unlike `raw_segment_index()`, which mirrors `list.index()` equality
        and can match an earlier equal copy, this locates `raw_segment` itself
        in O(1) after initial caching without indexing every leaf's position
        marker. Falls back to `raw_segments.index()` if `raw_segment` is not
        an element of `raw_segments` by identity.
        """
        idx = self._raw_segment_id_indices.get(id(raw_segment))
        if idx is not None:
            return idx
        return self.raw_segments.index(cast("RawSegment", raw_segment))

    def raw_normalized(self, casefold: bool = True) -> str:
        """Iterate raw segments, return normalized value."""
        return "".join(seg.raw_normalized(casefold) for seg in self.get_raw_segments())

    def iter_segments(
        self, expanding: Optional[Sequence[str]] = None, pass_through: bool = False
    ) -> Iterator[BaseSegment]:
        """Iterate segments, optionally expanding some children."""
        for s in self.segments:
            if expanding and s.is_type(*expanding):
                yield from s.iter_segments(
                    expanding=expanding if pass_through else None
                )
            else:
                yield s

    def iter_unparsables(self) -> Iterator[UnparsableSegment]:
        """Iterate through any unparsables this segment may contain."""
        for s in self.segments:
            yield from s.iter_unparsables()

    def type_set(self) -> set[str]:
        """Return a set of the types contained, mostly for testing."""
        typs = {self.type}
        for s in self.segments:
            typs |= s.type_set()
        return typs

    def is_raw(self) -> bool:
        """Return True if this segment has no children."""
        return len(self.segments) == 0

    def get_child(self, *seg_type: str) -> Optional[BaseSegment]:
        """Retrieve the first of the children of this segment with matching type."""
        for seg in self.segments:
            if seg.is_type(*seg_type):
                return seg
        return None

    def get_children(self, *seg_type: str) -> list[BaseSegment]:
        """Retrieve the all of the children of this segment with matching type."""
        buff = []
        for seg in self.segments:
            if seg.is_type(*seg_type):
                buff.append(seg)
        return buff

    def select_children(
        self,
        start_seg: Optional[BaseSegment] = None,
        stop_seg: Optional[BaseSegment] = None,
        select_if: Optional[Callable[[BaseSegment], Any]] = None,
        loop_while: Optional[Callable[[BaseSegment], Any]] = None,
    ) -> list[BaseSegment]:
        """Retrieve subset of children based on range and filters.

        Often useful by linter rules when generating fixes, e.g. to find
        whitespace segments between two already known segments.
        """
        start_index = self.segments.index(start_seg) if start_seg else -1
        stop_index = self.segments.index(stop_seg) if stop_seg else len(self.segments)
        buff = []
        for seg in self.segments[start_index + 1 : stop_index]:
            if loop_while and not loop_while(seg):
                break
            if not select_if or select_if(seg):
                buff.append(seg)
        return buff

    def recursive_crawl_all(self, reverse: bool = False) -> Iterator[BaseSegment]:
        """Recursively crawl all descendant segments."""
        if reverse:
            for seg in reversed(self.segments):
                yield from seg.recursive_crawl_all(reverse=reverse)
        yield self
        if not reverse:
            for seg in self.segments:
                yield from seg.recursive_crawl_all(reverse=reverse)

    def recursive_crawl(
        self,
        *seg_type: str,
        recurse_into: bool = True,
        no_recursive_seg_type: str | list[str] | None = None,
        allow_self: bool = True,
    ) -> Iterator[BaseSegment]:
        """Recursively crawl for segments of a given type.

        Args:
            seg_type: :obj:`str`: one or more type of segment
                to look for.
            recurse_into: :obj:`bool`: When an element of type "seg_type" is
                found, whether to recurse into it.
            no_recursive_seg_type: :obj:`Union[str, list[str]]`: a type of segment
                not to recurse further into. It is highly recommended
                to set this argument where possible, as it can significantly
                narrow the search pattern.
            allow_self: :obj:`bool`: Whether to allow the initial segment this
                is called on to be one of the results.
        """
        if len(seg_type) == 1:
            target = seg_type[0]
            # Check self first (if allowed).
            if allow_self and self.is_type(target):
                yield self
                if not recurse_into:
                    return
            # Exit early if there are no children or none can contain target.
            if not self.segments or target not in self.descendant_type_set:
                return

            no_rec_norm: Union[None, str, tuple[str, ...]]
            if no_recursive_seg_type is None or isinstance(no_recursive_seg_type, str):
                no_rec_norm = no_recursive_seg_type
            else:
                no_rec = tuple(no_recursive_seg_type)
                if not no_rec:
                    no_rec_norm = None
                elif len(no_rec) == 1:
                    no_rec_norm = no_rec[0]
                else:
                    no_rec_norm = no_rec

            stack: list[BaseSegment] = list(self.segments[::-1])
            pop = stack.pop
            extend = stack.extend
            if no_rec_norm is None:
                while stack:
                    seg = pop()
                    if seg.is_type(target):
                        yield seg
                        if not recurse_into:
                            continue
                    children = seg.segments
                    if children and target in seg.descendant_type_set:
                        extend(children[::-1])
            elif isinstance(no_rec_norm, str):
                while stack:
                    seg = pop()
                    if seg.is_type(no_rec_norm):
                        continue
                    if seg.is_type(target):
                        yield seg
                        if not recurse_into:
                            continue
                    children = seg.segments
                    if children and target in seg.descendant_type_set:
                        extend(children[::-1])
            else:
                while stack:
                    seg = pop()
                    if seg.is_type(*no_rec_norm):
                        continue
                    if seg.is_type(target):
                        yield seg
                        if not recurse_into:
                            continue
                    children = seg.segments
                    if children and target in seg.descendant_type_set:
                        extend(children[::-1])
            return

        # General multi-type (or empty) case.
        if allow_self and self.is_type(*seg_type):
            yield self
            if not recurse_into:
                return
        if not self.segments or self.descendant_type_set.isdisjoint(seg_type):
            return

        no_rec_tuple: tuple[str, ...]
        if no_recursive_seg_type is None:
            no_rec_tuple = ()
        elif isinstance(no_recursive_seg_type, str):
            no_rec_tuple = (no_recursive_seg_type,)
        else:
            no_rec_tuple = tuple(no_recursive_seg_type)

        stack = list(self.segments[::-1])
        pop = stack.pop
        extend = stack.extend
        while stack:
            seg = pop()
            if no_rec_tuple and seg.is_type(*no_rec_tuple):
                continue
            if seg.is_type(*seg_type):
                yield seg
                if not recurse_into:
                    continue
            children = seg.segments
            if children and not seg.descendant_type_set.isdisjoint(seg_type):
                extend(children[::-1])

    def path_to(self, other: BaseSegment) -> list[PathStep]:
        """Given a segment which is assumed within self, get the intermediate segments.

        Returns:
            :obj:`list` of :obj:`PathStep`, not including the segment we're looking
                for. If `other` is not found, then empty list. This includes if
                called on self.

        The result of this should be interpreted as *the path from `self` to `other`*.
        If the return value is `[]` (an empty list), that implies there is no path
        from `self` to `other`. This would include the case where the two are the same
        segment, as there is no path from a segment to itself.

        Technically this could be seen as a "half open interval" of the path between
        two segments: in that it includes the root segment, but not the leaf.

        We first use any existing parent references to work upward, and then if that
        doesn't take us far enough we fill in from the top (setting any missing
        references as we go). This tries to be as efficient in that process as
        possible.
        """
        # Return empty if they are the same segment.
        if self is other:
            return []  # pragma: no cover

        # Do we have any child segments at all?
        if not self.segments:
            return []

        # Identifying the highest parent we can using any preset parent values.
        midpoint = other
        lower_path = []
        while True:
            _higher = midpoint.get_parent()
            # If we've run out of parents, stop for now.
            if not _higher:
                break
            _seg, _idx = _higher
            # If the higher doesn't have a position we'll run into problems.
            # Check that in advance.
            assert _seg.pos_marker, (
                f"`path_to()` found segment {_seg} without position. "
                "This shouldn't happen post-parse."
            )
            lower_path.append(
                PathStep(
                    _seg,
                    _idx,
                    len(_seg.segments),
                    _seg._code_indices,
                )
            )
            midpoint = _seg
            # If we're found the target segment we can also stop.
            if midpoint == self:
                break

        # Reverse the path so far
        lower_path.reverse()

        # Have we already found the parent?
        if midpoint == self:
            return lower_path
        # Have we gone all the way up to the file segment?
        elif midpoint.class_is_type("file"):
            return []  # pragma: no cover
        # Are we in the right ballpark?
        # NOTE: Comparisons have a higher precedence than `not`.
        elif not self.get_start_loc() <= midpoint.get_start_loc() <= self.get_end_loc():
            return []

        # From here, we've worked "up" as far as we can, we now work "down".
        # When working down, we only need to go as far as the `midpoint`.

        # Check through each of the child segments
        for idx, seg in enumerate(self.segments):
            # Set the parent if it's not already set.
            seg.set_parent(self, idx)
            # Build the step.
            step = PathStep(self, idx, len(self.segments), self._code_indices)
            # Have we found the target?
            # NOTE: Check for _equality_ not _identity_ here as that's most reliable.
            if seg == midpoint:
                return [step] + lower_path
            # Is there a path to the target?
            res = seg.path_to(midpoint)
            if res:
                return [step] + res + lower_path

        # Not found.
        return []  # pragma: no cover

    @staticmethod
    def _is_code_or_meta(segment: BaseSegment) -> bool:
        return segment.is_code or segment.is_meta

    def validate_non_code_ends(self) -> None:
        """Validates the start and end of the sequence based on it's config.

        Most normal segments may *not* start or end with whitespace. Any
        surrounding whitespace should be within the outer segment containing
        this one.

        The exception is for segments which configure `can_start_end_non_code`
        for which not check is conducted.

        TODO: Check whether it's only `can_start_end_non_code` is only set for
        FileSegment, in which case - take away the config and just override
        this method for that segment.
        """
        if self.can_start_end_non_code:
            return None
        if not self.segments:  # pragma: no cover
            return None
        assert self._is_code_or_meta(self.segments[0]), (
            f"Segment {self} starts with whitespace segment: "
            f"{self.segments[0].raw!r}.\n{self.segments!r}"
        )
        assert self._is_code_or_meta(self.segments[-1]), (
            f"Segment {self} ends with whitespace segment: "
            f"{self.segments[-1].raw!r}.\n{self.segments!r}"
        )

    def validate_segment_with_reparse(
        self,
        dialect: Dialect,
        max_parse_depth: int,
        max_parse_nodes: int = 0,
        use_rust_parser: bool = False,
        lexed_segments: Optional[Sequence[BaseSegment]] = None,
    ) -> bool:
        """Check a segment against its leaves or freshly lexed fix text."""
        # We're going to check the rematch without any metas because the
        # matching routines will assume they haven't already been added.
        # We also strip any non-code from the ends which might have moved.
        leaves = self.raw_segments if lexed_segments is None else lexed_segments
        raw_content = tuple(s for s in leaves if not s.is_meta)
        _, trimmed_content, _ = trim_non_code_segments(raw_content)
        if not trimmed_content and self.can_start_end_non_code:
            # Edge case for empty segments which are allowed to be empty.
            return True

        if (
            use_rust_parser
            and _HAS_RUST_PARSER
            and trimmed_content
            and not (
                len(trimmed_content) == 1
                and isinstance(trimmed_content[0], self.__class__)
            )
        ):
            has_opening_unparsables = "unparsable" in (
                self.descendant_type_set | self.class_types
            )
            try:
                rs_valid = RsParser.validate_segment_with_reparse(
                    dialect.name,
                    self.__class__.__name__,
                    trimmed_content,
                    max_parse_depth=max_parse_depth,
                    max_parse_nodes=max_parse_nodes,
                    has_opening_unparsables=has_opening_unparsables,
                )
            except RsParseError as err:  # pragma: no cover
                if SQLParseBudgetError.matches(str(err)):
                    raise SQLParseBudgetError(str(err), segment=self) from err
                rs_valid = None
            if rs_valid is not None:
                return rs_valid

        ctx = ParseContext(
            dialect=dialect,
            max_parse_depth=max_parse_depth,
            max_parse_nodes=max_parse_nodes,
        )
        ctx.seed_parse_nodes(len(trimmed_content))
        rematch = self.match(trimmed_content, 0, ctx)
        if not rematch.matched_slice == slice(0, len(trimmed_content)):
            linter_logger.debug(
                f"Validation Check Fail for {self}.Incomplete Match. "
                f"\nMatched: {rematch.apply(trimmed_content, parse_context=ctx)}. "
                f"\nUnmatched: {trimmed_content[rematch.matched_slice.stop :]}."
            )
            return False
        opening_unparsables = set(self.recursive_crawl("unparsable"))
        closing_unparsables: set[BaseSegment] = set()
        new_segments = rematch.apply(trimmed_content, parse_context=ctx)
        for seg in new_segments:
            closing_unparsables.update(seg.recursive_crawl("unparsable"))
        # Check we don't introduce any _additional_ unparsables.
        # Pre-existing unparsables are ok, and for some rules that's as
        # designed. The idea is that we shouldn't make the situation _worse_.
        if opening_unparsables >= closing_unparsables:
            return True

        linter_logger.debug(
            f"Validation Check Fail for {self}.\nFound additional Unparsables: "
            f"{closing_unparsables - opening_unparsables}"
        )
        for unparsable in closing_unparsables - opening_unparsables:
            linter_logger.debug("Unparsable:\n%s\n", unparsable)
        return False

    @staticmethod
    def _log_apply_fixes_check_issue(
        message: str, *args: Any
    ) -> None:  # pragma: no cover
        linter_logger.critical(message, exc_info=True, *args)

    def edit(
        self, raw: Optional[str] = None, source_fixes: Optional[list[SourceFix]] = None
    ) -> BaseSegment:
        """Stub."""
        raise NotImplementedError()

    @classmethod
    def from_result_segments(
        cls,
        result_segments: tuple[BaseSegment, ...],
        segment_kwargs: Mapping[str, Any],
    ) -> BaseSegment:
        """Create an instance of this class from a tuple of matched segments."""
        return cls(segments=result_segments, **segment_kwargs)


class UnparsableSegment(BaseSegment):
    """This is a segment which can't be parsed. It indicates a error during parsing."""

    type = "unparsable"
    # From here down, comments are printed separately.
    comment_separate = True
    # Unparsable segments could contain anything.
    can_start_end_non_code = True
    _expected = ""

    def __init__(
        self,
        segments: tuple[BaseSegment, ...],
        pos_marker: Optional[PositionMarker] = None,
        expected: str = "",
    ) -> None:
        self._expected = expected
        super().__init__(segments=segments, pos_marker=pos_marker)

    def _suffix(self) -> str:
        """Return any extra output required at the end when logging.

        NB Override this for specific subclasses if we want extra output.
        """
        return f"!! Expected: {self._expected!r}"

    def iter_unparsables(self) -> Iterator[UnparsableSegment]:
        """Iterate through any unparsables.

        As this is an unparsable, it should yield itself.
        """
        yield self
