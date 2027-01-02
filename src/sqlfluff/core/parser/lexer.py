"""The code for the Lexer."""

import logging
import re
from collections import OrderedDict
from collections.abc import Iterator, Sequence
from functools import lru_cache
from typing import Any, NamedTuple, Optional, Union
from uuid import UUID, uuid4

import regex
import regex._regex_core as _regex_core

from sqlfluff.core.config import FluffConfig
from sqlfluff.core.errors import SQLLexError
from sqlfluff.core.helpers.slice import is_zero_slice, offset_slice, to_tuple
from sqlfluff.core.parser.markers import PositionMarker
from sqlfluff.core.parser.segments import (
    BaseSegment,
    Dedent,
    EndOfFile,
    ImplicitIndent,
    Indent,
    LiteralKeywordSegment,
    MetaSegment,
    RawSegment,
    TemplateLoop,
    TemplateSegment,
    UnlexableSegment,
)
from sqlfluff.core.templaters import TemplatedFile
from sqlfluff.core.templaters.base import TemplatedFileSlice

# Instantiate the lexer logger
lexer_logger = logging.getLogger("sqlfluff.lexer")

_ALL_ASCII = (1 << 128) - 1
_MASK_64 = (1 << 64) - 1


def _node_first_bytes(node: object) -> tuple[int, bool, bool]:
    """Return ``(ascii_mask_128, non_ascii, nullable)`` for a regex AST node.

    Sound over-approximation: every byte that can legally start a match of
    ``node`` is guaranteed to be included in the returned set.
    """
    node_type = type(node).__name__
    if node_type == "Sequence":
        mask, non_ascii, nullable = 0, False, True
        for item in node.items:  # type: ignore[attr-defined]
            m, na, n = _node_first_bytes(item)
            mask |= m
            non_ascii |= na
            if not n:
                nullable = False
                break
        return mask, non_ascii, nullable
    if node_type == "Branch":
        mask, non_ascii, nullable = 0, False, False
        for branch in node.branches:  # type: ignore[attr-defined]
            m, na, n = _node_first_bytes(branch)
            mask |= m
            non_ascii |= na
            nullable |= n
        return mask, non_ascii, nullable
    if node_type in ("Group", "Atomic"):
        return _node_first_bytes(node.subpattern)  # type: ignore[attr-defined]
    if node_type in ("GreedyRepeat", "LazyRepeat"):
        m, na, n = _node_first_bytes(node.subpattern)  # type: ignore[attr-defined]
        return m, na, (node.min_count == 0 or n)  # type: ignore[attr-defined]
    if node_type in (
        "Boundary",
        "LookAround",
        "EndOfString",
        "EndOfStringLine",
        "StartOfString",
        "StartOfStringLine",
        "ZeroWidthBase",
    ):
        return 0, False, True
    if node_type == "Character":
        ign = bool(node.case_flags & _regex_core.IGNORECASE)  # type: ignore[attr-defined]
        mask, non_ascii = 0, False
        val: int = node.value  # type: ignore[attr-defined]
        if val < 128:
            mask |= 1 << val
            if ign:
                ch = chr(val)
                for alt in (ch.lower(), ch.upper()):
                    if len(alt) == 1 and ord(alt) < 128:
                        mask |= 1 << ord(alt)
                if ch.lower() in ("i", "k", "s"):
                    # Unicode dotless/dotted i (U+0130/U+0131), Kelvin sign
                    # (U+212A), and long s (U+017F) fold to i/k/s.
                    non_ascii = True
        else:
            non_ascii = True
        if not node.positive:  # type: ignore[attr-defined]
            return _ALL_ASCII ^ mask, True, False
        return mask, non_ascii, False
    if node_type == "Range":
        ign = bool(node.case_flags & _regex_core.IGNORECASE)  # type: ignore[attr-defined]
        lower: int = node.lower  # type: ignore[attr-defined]
        upper: int = node.upper  # type: ignore[attr-defined]
        mask, non_ascii = 0, upper >= 128
        for c in range(max(0, lower), min(127, upper) + 1):
            mask |= 1 << c
            if ign:
                ch = chr(c)
                for alt in (ch.lower(), ch.upper()):
                    if len(alt) == 1 and ord(alt) < 128:
                        mask |= 1 << ord(alt)
                if ch.lower() in ("i", "k", "s"):
                    non_ascii = True
        if not node.positive:  # type: ignore[attr-defined]
            return _ALL_ASCII ^ mask, True, False
        return mask, non_ascii, False
    if node_type == "SetUnion":
        mask, non_ascii = 0, False
        for item in node.items:  # type: ignore[attr-defined]
            im, ina, _ = _node_first_bytes(item)
            mask |= im
            non_ascii |= ina
        if not node.positive:  # type: ignore[attr-defined]
            return _ALL_ASCII ^ mask, True, False
        return mask, non_ascii, False
    if node_type == "Property":
        mask = 0
        for c in range(128):
            if node.matches(c):  # type: ignore[attr-defined]
                mask |= 1 << c
        # Conservative for Unicode properties: allow non-ASCII bytes.
        return mask, True, False
    if node_type == "Any":
        return _ALL_ASCII ^ (1 << 10), True, False
    if node_type == "AnyAll":
        return _ALL_ASCII, True, False
    # Unknown AST node: conservatively allow any leading byte.
    return _ALL_ASCII, True, False  # pragma: no cover


def _node_needs_suffix(node: object, at_start: bool) -> bool:
    r"""Return True if ``node`` depends on ``forward_string[pos:]`` starting at 0.

    ``Pattern.match(text, pos)`` anchors ``^`` and ``\A`` to index 0 of ``text``
    and lets leading lookbehinds / ``\b`` inspect ``text[pos - 1]``. Patterns
    using those constructs must match against the remaining suffix instead.
    """
    node_type = type(node).__name__
    if node_type in ("StartOfString", "StartOfStringLine"):
        return True
    if node_type == "Boundary":
        return at_start
    if node_type == "LookAround":
        if at_start and getattr(node, "behind", False):
            return True
        return _node_needs_suffix(node.subpattern, at_start)  # type: ignore[attr-defined]
    if node_type == "Sequence":
        cur_start = at_start
        for item in node.items:  # type: ignore[attr-defined]
            if _node_needs_suffix(item, cur_start):
                return True
            if cur_start and not _node_first_bytes(item)[2]:
                cur_start = False
        return False
    if node_type == "Branch":
        return any(
            _node_needs_suffix(branch, at_start)
            for branch in node.branches  # type: ignore[attr-defined]
        )
    if node_type in ("Group", "Atomic", "GreedyRepeat", "LazyRepeat"):
        return _node_needs_suffix(node.subpattern, at_start)  # type: ignore[attr-defined]
    if node_type in (
        "Character",
        "Range",
        "SetUnion",
        "Property",
        "Any",
        "AnyAll",
        "EndOfString",
        "EndOfStringLine",
        "ZeroWidthBase",
    ):
        return False
    # Unknown or reference nodes (e.g. RefGroup, CallGroup) may be nullable at
    # offset 0 (allowing a following lookbehind to see before `pos`), so fall
    # back conservatively when still at_start.
    return at_start


@lru_cache(maxsize=None)
def _parse_regex_pattern(pattern: str) -> object:
    rc: Any = _regex_core
    return rc._parse_pattern(
        rc.Source(pattern),
        rc.Info(rc.DOTALL, pattern),
    )


@lru_cache(maxsize=None)
def compute_first_byte_set(pattern: str) -> tuple[int, int, bool]:
    """Compute ``(ascii_lo, ascii_hi, non_ascii)`` for a regex pattern."""
    parsed = _parse_regex_pattern(pattern)
    mask, non_ascii, nullable = _node_first_bytes(parsed)
    if nullable:
        mask, non_ascii = _ALL_ASCII, True
    return mask & _MASK_64, (mask >> 64) & _MASK_64, non_ascii


@lru_cache(maxsize=None)
def _needs_suffix_match(pattern: str) -> bool:
    """Return True if ``pattern`` cannot use ``Pattern.match(text, pos)`` safely."""
    return _node_needs_suffix(_parse_regex_pattern(pattern), True)


class BlockTracker:
    """This is an object for keeping track of templating blocks.

    Using the .enter() and .exit() methods on opening and closing
    blocks, we can match up tags of the same level so that later
    it's easier to treat them the same way in the linting engine.

    In case looping means that we encounter the same block more
    than once, we use cache uuids against their source location
    so that if we try to re-enter the block again, it will get
    the same uuid on the second pass.
    """

    def __init__(self) -> None:
        self._stack: list[UUID] = []
        self._map: dict[tuple[int, int], UUID] = {}

    def enter(self, src_slice: slice) -> None:
        """Add a block to the stack."""
        key = to_tuple(src_slice)
        uuid = self._map.get(key, None)

        if not uuid:
            uuid = uuid4()
            self._map[key] = uuid
            lexer_logger.debug(
                "        Entering block stack @ %s: %s (fresh)",
                src_slice,
                uuid,
            )
        else:
            lexer_logger.debug(
                "        Entering block stack @ %s: %s (cached)",
                src_slice,
                uuid,
            )

        self._stack.append(uuid)

    def exit(self) -> None:
        """Pop a block from the stack."""
        uuid = self._stack.pop()
        lexer_logger.debug(
            "        Exiting block stack: %s",
            uuid,
        )

    def top(self) -> UUID:
        """Get the uuid on top of the stack."""
        return self._stack[-1]


class LexedElement(NamedTuple):
    """An element matched during lexing."""

    raw: str
    matcher: "StringLexer"


class TemplateElement(NamedTuple):
    """A LexedElement, bundled with it's position in the templated file."""

    raw: str
    template_slice: slice
    matcher: "StringLexer"

    @classmethod
    def from_element(
        cls, element: LexedElement, template_slice: slice
    ) -> "TemplateElement":
        """Make a TemplateElement from a LexedElement."""
        return cls(
            raw=element.raw, template_slice=template_slice, matcher=element.matcher
        )

    def to_segment(
        self, pos_marker: PositionMarker, subslice: Optional[slice] = None
    ) -> RawSegment:
        """Create a segment from this lexed element."""
        return self.matcher.construct_segment(
            self.raw[subslice] if subslice else self.raw, pos_marker=pos_marker
        )


class LexMatch(NamedTuple):
    """A class to hold matches from the Lexer."""

    forward_string: str
    elements: list[LexedElement]

    def __bool__(self) -> bool:
        """A LexMatch is truthy if it contains a non-zero number of matched elements."""
        return len(self.elements) > 0


LexerType = Union["RegexLexer", "StringLexer"]


class StringLexer:
    """This singleton matcher matches strings exactly.

    This is the simplest usable matcher, but it also defines some of the
    mechanisms for more complicated matchers, which may simply override the
    `_match` function rather than the public `match` function.  This acts as
    the base class for matchers.
    """

    def __init__(
        self,
        name: str,
        template: str,
        segment_class: type[RawSegment],
        subdivider: Optional[LexerType] = None,
        trim_post_subdivide: Optional[LexerType] = None,
        segment_kwargs: Optional[dict[str, Any]] = None,
    ) -> None:
        self.name = name
        self.template = template
        self.segment_class = segment_class
        self.subdivider = subdivider
        self.trim_post_subdivide = trim_post_subdivide
        self.segment_kwargs = segment_kwargs or {}
        # Guard against the recurring `trim_start="--"` / `trim_chars="'"` typo.
        # These must be tuples/lists of whole sequences to strip: a bare str
        # silently means "strip each of these characters" in Python, and the
        # Rust codegen (utils/build_lexers.py) char-splits it into per-character
        # entries, so the two engines diverge on what a token trims to. Fail
        # loudly at construction instead of shipping that divergence.
        for _key in ("trim_start", "trim_chars"):
            _val = self.segment_kwargs.get(_key)
            if isinstance(_val, str):
                raise TypeError(
                    f"{name}: segment_kwargs[{_key!r}] must be a tuple/list of "
                    f"strings, not a bare str ({_val!r}); write ({_val!r},)."
                )
        self.__post_init__()

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__}: {self.name}>"

    def __post_init__(self) -> None:
        """Optional post-init method called after __init__().

        Designed for subclasses to use.
        """
        pass

    def _match(self, forward_string: str) -> Optional[LexedElement]:
        """The private match function. Just look for a literal string."""
        if forward_string.startswith(self.template):
            return LexedElement(self.template, self)
        else:
            return None

    def search(self, forward_string: str) -> Optional[tuple[int, int]]:
        """Use string methods to find a substring."""
        loc = forward_string.find(self.template)
        if loc >= 0:
            return loc, loc + len(self.template)
        else:
            return None

    def _trim_match(self, matched_str: str) -> list[LexedElement]:
        """Given a string, trim if we are allowed to.

        Returns:
            :obj:`tuple` of LexedElement

        """
        elem_buff: list[LexedElement] = []
        content_buff = ""
        str_buff = matched_str

        if self.trim_post_subdivide:
            while str_buff:
                # Iterate through subdividing as appropriate
                trim_pos = self.trim_post_subdivide.search(str_buff)
                # No match? Break
                if not trim_pos:
                    break
                # Start match?
                elif trim_pos[0] == 0:
                    elem_buff.append(
                        LexedElement(
                            str_buff[: trim_pos[1]],
                            self.trim_post_subdivide,
                        )
                    )
                    str_buff = str_buff[trim_pos[1] :]
                # End Match?
                elif trim_pos[1] == len(str_buff):
                    elem_buff += [
                        LexedElement(
                            content_buff + str_buff[: trim_pos[0]],
                            self,
                        ),
                        LexedElement(
                            str_buff[trim_pos[0] : trim_pos[1]],
                            self.trim_post_subdivide,
                        ),
                    ]
                    content_buff, str_buff = "", ""
                # Mid Match? (carry on)
                else:
                    content_buff += str_buff[: trim_pos[1]]
                    str_buff = str_buff[trim_pos[1] :]

        # Do we have anything left? (or did nothing happen)
        if content_buff + str_buff:
            elem_buff.append(
                LexedElement(content_buff + str_buff, self),
            )
        return elem_buff

    def _subdivide(self, matched: LexedElement) -> list[LexedElement]:
        """Given a string, subdivide if we area allowed to.

        Returns:
            :obj:`tuple` of segments

        """
        # Can we have to subdivide?
        if self.subdivider:
            # Yes subdivision
            elem_buff: list[LexedElement] = []
            str_buff = matched.raw
            while str_buff:
                # Iterate through subdividing as appropriate
                div_pos = self.subdivider.search(str_buff)
                if div_pos:
                    # Found a division
                    trimmed_elems = self._trim_match(str_buff[: div_pos[0]])
                    div_elem = LexedElement(
                        str_buff[div_pos[0] : div_pos[1]], self.subdivider
                    )
                    elem_buff += trimmed_elems + [div_elem]
                    str_buff = str_buff[div_pos[1] :]
                else:
                    # No more division matches. Trim?
                    trimmed_elems = self._trim_match(str_buff)
                    elem_buff += trimmed_elems
                    break
            return elem_buff
        else:
            return [matched]

    def match(self, forward_string: str) -> LexMatch:
        """Given a string, match what we can and return the rest.

        Returns:
            :obj:`LexMatch`

        """
        if len(forward_string) == 0:  # pragma: no cover
            raise ValueError("Unexpected empty string!")
        matched = self._match(forward_string)

        if matched:
            # Handle potential subdivision elsewhere.
            new_elements = self._subdivide(matched)

            return LexMatch(
                forward_string[len(matched.raw) :],
                new_elements,
            )
        else:
            return LexMatch(forward_string, [])

    def construct_segment(self, raw: str, pos_marker: PositionMarker) -> RawSegment:
        """Construct a segment using the given class a properties.

        Unless an override `type` is provided in the `segment_kwargs`,
        it is assumed that the `name` of the lexer is designated as the
        intended `type` of the segment.
        """
        # NOTE: Using a private attribute here feels a bit wrong.
        _segment_class_types = self.segment_class._class_types
        _kwargs = self.segment_kwargs
        assert not ("type" in _kwargs and "instance_types" in _kwargs), (
            f"Cannot set both `type` and `instance_types` in segment kwargs: {_kwargs}"
        )
        if "type" in _kwargs:
            # TODO: At some point we should probably deprecate this API and only
            # allow setting `instance_types`.
            assert _kwargs["type"]
            _kwargs["instance_types"] = (_kwargs.pop("type"),)
        elif "instance_types" not in _kwargs and self.name not in _segment_class_types:
            _kwargs["instance_types"] = (self.name,)
        return self.segment_class(raw=raw, pos_marker=pos_marker, **_kwargs)


class RegexLexer(StringLexer):
    """This RegexLexer matches based on regular expressions."""

    def __post_init__(self) -> None:
        """Handle setup for RegexLexer."""
        # Prefer stdlib `re` (~2x faster per .match() call than third-party
        # `regex`) and fall back to `regex` for patterns using features stdlib
        # `re` does not support (e.g. `\p{L}`, `(?R)`, duplicate named groups,
        # or `(?>...)` on Python 3.10).
        self._compiled_regex: Union[re.Pattern[str], regex.Pattern[str]]
        try:
            self._compiled_regex = re.compile(self.template, re.DOTALL)
        except re.error:
            self._compiled_regex = regex.compile(self.template, regex.DOTALL)

    def _match(self, forward_string: str) -> Optional[LexedElement]:
        """Use regexes to match chunks."""
        match = self._compiled_regex.match(forward_string)
        if match:
            # We can only match strings with length
            match_str = match.group(0)
            if match_str:
                return LexedElement(match_str, self)
            else:  # pragma: no cover
                lexer_logger.warning(
                    f"Zero length Lex item returned from {self.name!r}. Report this as "
                    "a bug."
                )
        return None

    def search(self, forward_string: str) -> Optional[tuple[int, int]]:
        """Use regex to find a substring."""
        match = self._compiled_regex.search(forward_string)
        if match:
            # We can only match strings with length
            if match.group(0):
                return match.span()
            else:  # pragma: no cover
                lexer_logger.warning(
                    f"Zero length Lex item returned from {self.name!r}. Report this as "
                    "a bug."
                )
        return None


def _handle_zero_length_slice(
    tfs: TemplatedFileSlice,
    next_tfs: Optional[TemplatedFileSlice],
    block_stack: BlockTracker,
    templated_file: TemplatedFile,
    add_indents: bool,
) -> Iterator[MetaSegment]:
    """Generate placeholders and loop segments from a zero length slice.

    This method checks for:
    1. Backward jumps (inserting :obj:`TemplateLoop`).
    2. Forward jumps (inserting :obj:`TemplateSegment`).
    3. Blocks (inserting :obj:`TemplateSegment`).
    4. Unrendered template elements(inserting :obj:`TemplateSegment`).

    For blocks and loops, :obj:`Indent` and :obj:`Dedent` segments are
    yielded around them as appropriate.

    NOTE: block_stack is _mutated_ by this method.
    """
    assert is_zero_slice(tfs.templated_slice)
    # First check for jumps. Backward initially, because in the backward
    # case we don't render the element we find first.
    # That requires being able to look past to the next element.
    if tfs.slice_type.startswith("block") and next_tfs:
        # Look for potential backward jump
        if next_tfs.source_slice.start < tfs.source_slice.start:
            lexer_logger.debug("      Backward jump detected. Inserting Loop Marker")
            # If we're here remember we're on the tfs which is the block end
            # i.e. not the thing we want to render.
            pos_marker = PositionMarker.from_point(
                tfs.source_slice.start,
                tfs.templated_slice.start,
                templated_file,
            )
            if add_indents:
                yield Dedent(
                    is_template=True,
                    pos_marker=pos_marker,
                )

            yield TemplateLoop(pos_marker=pos_marker, block_uuid=block_stack.top())

            if add_indents:
                yield Indent(
                    is_template=True,
                    pos_marker=pos_marker,
                )
            # Move on to the next templated slice. Don't render this directly.
            return

    # Then handle blocks (which aren't jumps backward)
    if tfs.slice_type.startswith("block"):
        # It's a block. Yield a placeholder with potential indents.

        # Update block stack or add indents
        if tfs.slice_type == "block_start":
            block_stack.enter(tfs.source_slice)
        elif add_indents and tfs.slice_type in ("block_end", "block_mid"):
            yield Dedent(
                is_template=True,
                pos_marker=PositionMarker.from_point(
                    tfs.source_slice.start,
                    tfs.templated_slice.start,
                    templated_file,
                ),
                # NOTE: We mark the dedent with the block uuid too.
                block_uuid=block_stack.top(),
            )

        yield TemplateSegment.from_slice(
            tfs.source_slice,
            tfs.templated_slice,
            block_type=tfs.slice_type,
            templated_file=templated_file,
            block_uuid=block_stack.top(),
        )

        # Update block stack or add indents
        if tfs.slice_type == "block_end":
            block_stack.exit()
        elif add_indents and tfs.slice_type in ("block_start", "block_mid"):
            yield Indent(
                is_template=True,
                pos_marker=PositionMarker.from_point(
                    tfs.source_slice.stop,
                    tfs.templated_slice.stop,
                    templated_file,
                ),
                # NOTE: We mark the indent with the block uuid too.
                block_uuid=block_stack.top(),
            )

        # Before we move on, we might have a _forward_ jump to the next
        # element. That element can handle itself, but we'll add a
        # placeholder for it here before we move on.
        if next_tfs and next_tfs.source_slice.start > tfs.source_slice.stop:
            # We do so extract the string.
            placeholder_str = templated_file.source_str[
                tfs.source_slice.stop : next_tfs.source_slice.start
            ]
            # Trim it if it's too long to show.
            if len(placeholder_str) >= 20:
                placeholder_str = (
                    f"... [{len(placeholder_str)} unused template characters] ..."
                )
            lexer_logger.debug("      Forward jump detected. Inserting placeholder")
            yield TemplateSegment(
                pos_marker=PositionMarker(
                    slice(tfs.source_slice.stop, next_tfs.source_slice.start),
                    # Zero slice in the template.
                    tfs.templated_slice,
                    templated_file,
                ),
                source_str=placeholder_str,
                block_type="skipped_source",
            )

        # Move on
        return

    # Always return the slice, even if the source slice was also zero length.  Some
    # templaters might want to pass through totally zero length slices as a way of
    # marking locations in the middle of templated output.
    yield TemplateSegment.from_slice(
        tfs.source_slice,
        tfs.templated_slice,
        tfs.slice_type,
        templated_file,
    )


def _iter_segments(
    lexed_elements: list[TemplateElement],
    templated_file: TemplatedFile,
    add_indents: bool = True,
) -> Iterator[RawSegment]:
    # An index to track where we've got to in the templated file.
    tfs_idx = 0
    # We keep a map of previous block locations in case they re-occur.
    block_stack = BlockTracker()
    templated_file_slices = templated_file.sliced_file

    # Now work out source slices, and add in template placeholders.
    for idx, element in enumerate(lexed_elements):
        # We're working through elements in the rendered file.
        # When they enter this code they don't have a position in the source.
        # We already have a map of how templated elements map to the source file
        # so we work through them to work out what's going on. In theory we can
        # step through the two lists in lock step.

        # i.e. we worked through the lexed elements, but check off the templated
        # file slices as we go.

        # Output the slice as we lex.
        lexer_logger.debug("  %s: %s. [tfs_idx = %s]", idx, element, tfs_idx)

        # All lexed elements, by definition, have a position in the templated
        # file. That means we've potentially got zero-length elements we also
        # need to consider. We certainly need to consider templated slices
        # at tfs_idx. But we should consider some others after that which we
        # might also need to consider.

        # A lexed element is either a literal in the raw file or the result
        # (or part of the result) of a template placeholder. We don't make
        # placeholders for any variables which return a non-zero length of
        # code. We do add placeholders for others.

        # The amount of the current element which has already been consumed.
        consumed_element_length = 0
        # The position in the source which we still need to yield from.
        stashed_source_idx = None

        for tfs_idx, tfs in enumerate(templated_file_slices[tfs_idx:], tfs_idx):
            lexer_logger.debug("      %s: %s", tfs_idx, tfs)

            # Is it a zero slice?
            if is_zero_slice(tfs.templated_slice):
                next_tfs = (
                    templated_file_slices[tfs_idx + 1]
                    if tfs_idx + 1 < len(templated_file_slices)
                    else None
                )
                yield from _handle_zero_length_slice(
                    tfs, next_tfs, block_stack, templated_file, add_indents
                )
                continue

            if tfs.slice_type == "literal":
                # There's a literal to deal with here. Yield as much as we can.

                # Can we cover this whole lexed element with the current templated
                # slice without moving on?
                tfs_offset = tfs.source_slice.start - tfs.templated_slice.start
                # NOTE: Greater than OR EQUAL, to include the case of it matching
                # length exactly.
                if element.template_slice.stop <= tfs.templated_slice.stop:
                    lexer_logger.debug(
                        "     Consuming whole from literal. Existing Consumed: %s",
                        consumed_element_length,
                    )
                    # If we have a stashed start use that. Otherwise infer start.
                    if stashed_source_idx is not None:
                        slice_start = stashed_source_idx
                    else:
                        slice_start = (
                            element.template_slice.start
                            + consumed_element_length
                            + tfs_offset
                        )
                    yield element.to_segment(
                        pos_marker=PositionMarker(
                            slice(
                                slice_start,
                                element.template_slice.stop + tfs_offset,
                            ),
                            element.template_slice,
                            templated_file,
                        ),
                        subslice=slice(consumed_element_length, None),
                    )

                    # If it was an exact match, consume the templated element too.
                    if element.template_slice.stop == tfs.templated_slice.stop:
                        tfs_idx += 1
                    # In any case, we're done with this element. Move on
                    break
                elif element.template_slice.start == tfs.templated_slice.stop:
                    # Did we forget to move on from the last tfs and there's
                    # overlap?
                    # NOTE: If the rest of the logic works, this should never
                    # happen.
                    lexer_logger.debug("     NOTE: Missed Skip")  # pragma: no cover
                    continue  # pragma: no cover
                else:
                    # This means that the current lexed element spans across
                    # multiple templated file slices.
                    lexer_logger.debug("     Consuming whole spanning literal")
                    # This almost certainly means there's a templated element
                    # in the middle of a whole lexed element.

                    # What we do here depends on whether we're allowed to split
                    # lexed elements. This is basically only true if it's whitespace.
                    # NOTE: We should probably make this configurable on the
                    # matcher object, but for now we're going to look for the
                    # name of the lexer.
                    if element.matcher.name == "whitespace":
                        # We *can* split it!
                        # Consume what we can from this slice and move on.
                        lexer_logger.debug(
                            "     Consuming split whitespace from literal. "
                            "Existing Consumed: %s",
                            consumed_element_length,
                        )
                        if stashed_source_idx is not None:
                            raise NotImplementedError(  # pragma: no cover
                                "Found literal whitespace with stashed idx!"
                            )
                        incremental_length = (
                            tfs.templated_slice.stop - element.template_slice.start
                        )
                        yield element.to_segment(
                            pos_marker=PositionMarker(
                                slice(
                                    element.template_slice.start
                                    + consumed_element_length
                                    + tfs_offset,
                                    tfs.templated_slice.stop + tfs_offset,
                                ),
                                element.template_slice,
                                templated_file,
                            ),
                            # Subdivide the existing segment.
                            subslice=offset_slice(
                                consumed_element_length,
                                incremental_length,
                            ),
                        )
                        consumed_element_length += incremental_length
                        continue
                    else:
                        # We can't split it. We're going to end up yielding a segment
                        # which spans multiple slices. Stash the type, and if we haven't
                        # set the start yet, stash it too.
                        lexer_logger.debug("     Spilling over literal slice.")
                        if stashed_source_idx is None:
                            stashed_source_idx = (
                                element.template_slice.start + tfs_offset
                            )
                            lexer_logger.debug(
                                "     Stashing a source start. %s", stashed_source_idx
                            )
                        continue

            elif tfs.slice_type in ("templated", "block_start", "escaped"):
                # Found a templated slice. Does it have length in the templated file?
                # If it doesn't, then we'll pick it up next.
                if not is_zero_slice(tfs.templated_slice):
                    # If it's a block_start. Append to the block stack.
                    # NOTE: This is rare, but call blocks do occasionally
                    # have length (and so don't get picked up by
                    # _handle_zero_length_slice)
                    if tfs.slice_type == "block_start":
                        block_stack.enter(tfs.source_slice)

                    # Is our current element totally contained in this slice?
                    if element.template_slice.stop <= tfs.templated_slice.stop:
                        lexer_logger.debug("     Contained templated slice.")
                        # Yes it is. Add lexed element with source slices as the whole
                        # span of the source slice for the file slice.
                        # If we've got an existing stashed source start, use that
                        # as the start of the source slice.
                        if stashed_source_idx is not None:
                            slice_start = stashed_source_idx
                        else:
                            slice_start = (
                                tfs.source_slice.start + consumed_element_length
                            )
                        yield element.to_segment(
                            pos_marker=PositionMarker(
                                slice(
                                    slice_start,
                                    # The end in the source is the end of the templated
                                    # slice. We can't subdivide any better.
                                    tfs.source_slice.stop,
                                ),
                                element.template_slice,
                                templated_file,
                            ),
                            subslice=slice(consumed_element_length, None),
                        )

                        # If it was an exact match, consume the templated element too.
                        if element.template_slice.stop == tfs.templated_slice.stop:
                            tfs_idx += 1
                        # Carry on to the next lexed element
                        break
                    # We've got an element which extends beyond this templated slice.
                    # This means that a _single_ lexed element claims both some
                    # templated elements and some non-templated elements. That could
                    # include all kinds of things (and from here we don't know what
                    # else is yet to come, comments, blocks, literals etc...).

                    # In the `literal` version of this code we would consider
                    # splitting the literal element here, but in the templated
                    # side we don't. That's because the way that templated tokens
                    # are lexed, means that they should arrive "pre-split".
                    else:
                        # Stash the source idx for later when we do make a segment.
                        lexer_logger.debug("     Spilling over templated slice.")
                        if stashed_source_idx is None:
                            stashed_source_idx = tfs.source_slice.start
                            lexer_logger.debug(
                                "     Stashing a source start as lexed element spans "
                                "over the end of a template slice. %s",
                                stashed_source_idx,
                            )
                        # Move on to the next template slice
                        continue

            raise NotImplementedError(
                f"Unable to process slice: {tfs}"
            )  # pragma: no cover

    # If templated elements are left, yield them.
    # We can assume they're all zero length if we're here.
    for tfs_idx, tfs in enumerate(templated_file_slices[tfs_idx:], tfs_idx):
        next_tfs = (
            templated_file_slices[tfs_idx + 1]
            if tfs_idx + 1 < len(templated_file_slices)
            else None
        )
        yield from _handle_zero_length_slice(
            tfs, next_tfs, block_stack, templated_file, add_indents
        )


_MATCHER_STRING = 0
_MATCHER_REGEX = 1
_MATCHER_CUSTOM = 2

_DispatchEntry = tuple["StringLexer", int, Any, Any]
_FirstByteDispatch = tuple[
    tuple[tuple[_DispatchEntry, ...], ...], tuple[_DispatchEntry, ...]
]


def _build_dispatch(lexer_matchers: Sequence[StringLexer]) -> _FirstByteDispatch:
    """Build a 128-entry ASCII + non-ASCII first-byte dispatch table."""
    ascii_buckets: list[list[_DispatchEntry]] = [[] for _ in range(128)]
    non_ascii_bucket: list[_DispatchEntry] = []

    for matcher in lexer_matchers:
        m_type = type(matcher)
        if m_type is StringLexer and matcher.template:
            tmpl = matcher.template
            b0 = ord(tmpl[0])
            entry: _DispatchEntry = (
                matcher,
                _MATCHER_STRING,
                tmpl,
                (len(tmpl), matcher.subdivider is not None),
            )
            if b0 < 128:
                ascii_buckets[b0].append(entry)
            else:
                non_ascii_bucket.append(entry)
        elif m_type is RegexLexer:
            assert isinstance(matcher, RegexLexer)
            lo, hi, non_ascii = compute_first_byte_set(matcher.template)
            if _needs_suffix_match(matcher.template):
                entry = (matcher, _MATCHER_CUSTOM, None, None)
            else:
                entry = (
                    matcher,
                    _MATCHER_REGEX,
                    matcher._compiled_regex,
                    matcher.subdivider is not None,
                )
            for b in range(64):
                if lo & (1 << b):
                    ascii_buckets[b].append(entry)
            for b in range(64):
                if hi & (1 << b):
                    ascii_buckets[b + 64].append(entry)
            if non_ascii:
                non_ascii_bucket.append(entry)
        else:
            # Custom matcher subclass (or empty-template StringLexer):
            # conservatively include in every bucket and delegate to .match().
            entry = (matcher, _MATCHER_CUSTOM, None, None)
            for bucket in ascii_buckets:
                bucket.append(entry)
            non_ascii_bucket.append(entry)

    return (
        tuple(tuple(b) for b in ascii_buckets),
        tuple(non_ascii_bucket),
    )


_MAX_MATCHER_LIST_CACHE = 32
_MATCHER_LIST_DISPATCH_CACHE: OrderedDict[
    int, tuple[list[StringLexer], tuple[StringLexer, ...], _FirstByteDispatch]
] = OrderedDict()


def _matchers_unchanged(
    snapshot: tuple[StringLexer, ...], lexer_matchers: list[StringLexer]
) -> bool:
    return len(snapshot) == len(lexer_matchers) and all(
        a is b for a, b in zip(snapshot, lexer_matchers)
    )


def _get_matchers_dispatch(lexer_matchers: list[StringLexer]) -> _FirstByteDispatch:
    """Return a cached dispatch table for ``lexer_matchers`` (bounded LRU)."""
    key = id(lexer_matchers)
    cached = _MATCHER_LIST_DISPATCH_CACHE.get(key)
    if (
        cached is not None
        and cached[0] is lexer_matchers
        and _matchers_unchanged(cached[1], lexer_matchers)
    ):
        _MATCHER_LIST_DISPATCH_CACHE.move_to_end(key)
        return cached[2]
    dispatch = _build_dispatch(lexer_matchers)
    _MATCHER_LIST_DISPATCH_CACHE[key] = (
        lexer_matchers,
        tuple(lexer_matchers),
        dispatch,
    )
    _MATCHER_LIST_DISPATCH_CACHE.move_to_end(key)
    if len(_MATCHER_LIST_DISPATCH_CACHE) > _MAX_MATCHER_LIST_CACHE:
        _MATCHER_LIST_DISPATCH_CACHE.popitem(last=False)
    return dispatch


def _get_dialect_dispatch(
    dialect_obj: Any, lexer_matchers: list[StringLexer]
) -> _FirstByteDispatch:
    """Return a cached first-byte dispatch table for ``dialect_obj``."""
    cached = getattr(dialect_obj, "_py_lexer_dispatch", None)
    if (
        cached is not None
        and cached[0] is lexer_matchers
        and _matchers_unchanged(cached[1], lexer_matchers)
    ):
        dispatch: _FirstByteDispatch = cached[2]
        return dispatch
    dispatch = _build_dispatch(lexer_matchers)
    dialect_obj._py_lexer_dispatch = (
        lexer_matchers,
        tuple(lexer_matchers),
        dispatch,
    )
    return dispatch


def _lex_match_dispatch(forward_string: str, dispatch: _FirstByteDispatch) -> LexMatch:
    """Iteratively match ``forward_string`` using first-byte dispatch and ``pos``."""
    n = len(forward_string)
    if n == 0:
        return LexMatch("", [])

    ascii_buckets, non_ascii_bucket = dispatch
    elem_buff: list[LexedElement] = []
    append = elem_buff.append
    extend = elem_buff.extend
    pos = 0

    while pos < n:
        o = ord(forward_string[pos])
        bucket = ascii_buckets[o] if o < 128 else non_ascii_bucket
        for matcher, kind, obj, extra in bucket:
            if kind == _MATCHER_REGEX:
                mt = obj.match(forward_string, pos)
                if mt is not None:
                    end = mt.end()
                    if end > pos:
                        elem = LexedElement(forward_string[pos:end], matcher)
                        if extra:
                            extend(matcher._subdivide(elem))
                        else:
                            append(elem)
                        pos = end
                        break
                    else:  # pragma: no cover
                        lexer_logger.warning(
                            f"Zero length Lex item returned from {matcher.name!r}. "
                            "Report this as a bug."
                        )
            elif kind == _MATCHER_STRING:
                if forward_string.startswith(obj, pos):
                    elem = LexedElement(obj, matcher)
                    tmpl_len, has_subdivider = extra
                    if has_subdivider:
                        extend(matcher._subdivide(elem))
                    else:
                        append(elem)
                    pos += tmpl_len
                    break
            else:
                res = matcher.match(forward_string[pos:])
                if res.elements:
                    extend(res.elements)
                    pos = n - len(res.forward_string)
                    break
        else:
            return LexMatch(forward_string[pos:], elem_buff)

    return LexMatch("", elem_buff)


class PyLexer:
    """The Lexer class actually does the lexing step."""

    def __init__(
        self,
        config: Optional[FluffConfig] = None,
        last_resort_lexer: Optional[StringLexer] = None,
        dialect: Optional[str] = None,
    ):
        if config and dialect:
            raise ValueError(  # pragma: no cover
                "Lexer does not support setting both `config` and `dialect`."
            )
        # Use the provided config or create one from the dialect.
        self.config = config or FluffConfig.from_kwargs(dialect=dialect)
        # Store the matchers
        dialect_obj = self.config.get("dialect_obj")
        self.lexer_matchers = dialect_obj.get_lexer_matchers()
        self._dispatch_matchers = self.lexer_matchers
        self._dispatch = _get_dialect_dispatch(dialect_obj, self.lexer_matchers)

        self.last_resort_lexer = last_resort_lexer or RegexLexer(
            "<unlexable>",
            r"[^\t\n\ ]*",
            UnlexableSegment,
        )

    def lex(
        self, raw: Union[str, TemplatedFile]
    ) -> tuple[tuple[BaseSegment, ...], list[SQLLexError]]:
        """Take a string or TemplatedFile and return segments.

        If we fail to match the *whole* string, then we must have
        found something that we cannot lex. If that happens we should
        package it up as unlexable and keep track of the exceptions.
        """
        lexer_logger.info("Lexing file using PyLexer.")
        # Make sure we've got a string buffer and a template
        # regardless of what was passed in.
        if isinstance(raw, str):
            template = TemplatedFile.from_string(raw)
            str_buff = raw
        else:
            template = raw
            str_buff = str(template)

        # Lex the string to get a tuple of LexedElement
        element_buffer = self.lex_elements(str_buff)

        # Map tuple LexedElement to list of TemplateElement.
        # This adds the template_slice to the object.
        templated_buffer = self.map_template_slices(element_buffer, template)

        # Turn lexed elements into segments.
        segments: tuple[RawSegment, ...] = self.elements_to_segments(
            templated_buffer, template
        )

        # Generate any violations
        violations: list[SQLLexError] = self.violations_from_segments(segments)

        return segments, violations

    def lex_elements(self, str_buff: str) -> list[LexedElement]:
        """Lex a string into elements.

        A dialect for scripts run through a command-line client (see
        `ClientCommandRules`) is lexed with the client's state. Any other is
        lexed by its matchers alone.
        """
        rules = self.config.get("dialect_obj").client_commands
        if rules:
            # Imported here: the module imports this one.
            from sqlfluff.core.parser.client_commands import ClientScriptLexer

            client_lexer = ClientScriptLexer(
                rules, self.lexer_matchers, self.last_resort_lexer
            )
            return client_lexer.lex(str_buff)

        dispatch = (
            self._dispatch
            if self.lexer_matchers is self._dispatch_matchers
            else _build_dispatch(self.lexer_matchers)
        )
        element_buffer: list[LexedElement] = []
        while True:
            res = _lex_match_dispatch(str_buff, dispatch)
            element_buffer += res.elements
            if res.forward_string:
                resort_res = self.last_resort_lexer.match(res.forward_string)
                if not resort_res:  # pragma: no cover
                    # If we STILL can't match, then just panic out.
                    raise SQLLexError(
                        "Fatal. Unable to lex characters: {0!r}".format(
                            res.forward_string[:10] + "..."
                            if len(res.forward_string) > 9
                            else res.forward_string
                        )
                    )
                str_buff = resort_res.forward_string
                element_buffer += resort_res.elements
            else:  # pragma: no cover TODO?
                break
        return element_buffer

    def elements_to_segments(
        self, elements: list[TemplateElement], templated_file: TemplatedFile
    ) -> tuple[RawSegment, ...]:
        """Convert a tuple of lexed elements into a tuple of segments."""
        lexer_logger.info("Elements to Segments.")
        add_indents = self.config.get("template_blocks_indent", "indentation")
        # Delegate to _iter_segments
        segment_buffer: list[RawSegment] = list(
            _iter_segments(elements, templated_file, add_indents)
        )

        # Add an end of file marker
        segment_buffer.append(
            EndOfFile(
                pos_marker=(
                    segment_buffer[-1].pos_marker.end_point_marker()
                    if segment_buffer
                    else PositionMarker.from_point(0, 0, templated_file)
                )
            )
        )
        # Convert to tuple before return
        return tuple(segment_buffer)

    @staticmethod
    def violations_from_segments(
        segments: tuple[RawSegment, ...],
    ) -> list[SQLLexError]:
        """Generate any lexing errors for any unlexables."""
        violations = []
        for segment in segments:
            if segment.is_type("unlexable"):
                violations.append(
                    SQLLexError(
                        "Unable to lex characters: {!r}".format(
                            segment.raw[:10] + "..."
                            if len(segment.raw) > 9
                            else segment.raw
                        ),
                        pos=segment.pos_marker,
                    )
                )
        return violations

    @staticmethod
    def lex_match(forward_string: str, lexer_matchers: list[StringLexer]) -> LexMatch:
        """Iteratively match strings using the selection of submatchers."""
        return _lex_match_dispatch(
            forward_string, _get_matchers_dispatch(lexer_matchers)
        )

    @staticmethod
    def map_template_slices(
        elements: list[LexedElement], template: TemplatedFile
    ) -> list[TemplateElement]:
        """Create a tuple of TemplateElement from a tuple of LexedElement.

        This adds slices in the templated file to the original lexed
        elements. We'll need this to work out the position in the source
        file.
        """
        idx = 0
        templated_buff: list[TemplateElement] = []
        for element in elements:
            template_slice = offset_slice(idx, len(element.raw))
            idx += len(element.raw)
            templated_buff.append(TemplateElement.from_element(element, template_slice))
            if (
                template.templated_str[template_slice] != element.raw
            ):  # pragma: no cover
                raise ValueError(
                    "Template and lexed elements do not match. This should never "
                    f"happen {element.raw!r} != "
                    f"{template.templated_str[template_slice]!r}"
                )
        return templated_buff


try:
    from sqlfluffrs import RsLexer, RsToken

    def get_segment_type_map(
        base_class: type[RawSegment],
    ) -> dict[str, type[RawSegment]]:
        """Dynamically create a map of segment types to their subclasses."""
        segment_map = {}
        for subclass in base_class.__subclasses__():
            if subclass is LiteralKeywordSegment or subclass is ImplicitIndent:
                continue
            if (
                hasattr(subclass, "type") and subclass.type
            ):  # Ensure the subclass has a type
                segment_map[subclass.type] = subclass
            # Recursively add subclasses of subclasses
            segment_map.update(get_segment_type_map(subclass))
        return segment_map

    # Dynamically generate the segment_types map
    segment_types = get_segment_type_map(RawSegment)

    _LEX_KIND_RAW = 0
    _LEX_KIND_META = 1
    _LEX_KIND_TEMPLATE = 2
    _LEX_KIND_CUSTOM = 3

    _RAW_FROM_RSTOKEN = getattr(RawSegment.from_rstoken, "__func__", None)
    _META_FROM_RSTOKEN = getattr(MetaSegment.from_rstoken, "__func__", None)
    _TEMPLATE_FROM_RSTOKEN = getattr(TemplateSegment.from_rstoken, "__func__", None)

    def _classify_lex_segment(cls: type[RawSegment]) -> int:
        """Classify a lexer segment class for Rust batch materialization."""
        if (
            cls.__new__ is not object.__new__
            or cls.__setattr__ is not RawSegment.__setattr__
            or cls.normalize is not RawSegment.normalize
            or cls.raw is not RawSegment.raw
        ):
            return _LEX_KIND_CUSTOM
        cls_init: Any = cls.__init__
        from_rs = getattr(cls.from_rstoken, "__func__", None)
        if cls_init is RawSegment.__init__ and from_rs is _RAW_FROM_RSTOKEN:
            return _LEX_KIND_RAW
        if (
            cls_init is MetaSegment.__init__
            and from_rs is _META_FROM_RSTOKEN
            and cls._default_raw == ""
        ):
            return _LEX_KIND_META
        if (
            cls_init is TemplateSegment.__init__
            and from_rs is _TEMPLATE_FROM_RSTOKEN
            and cls._default_raw == ""
        ):
            return _LEX_KIND_TEMPLATE
        return _LEX_KIND_CUSTOM

    _segment_type_cache: tuple[
        dict[str, type[RawSegment]],
        dict[str, tuple[type[RawSegment], int]],
    ] = (
        dict(segment_types),
        {k: (cls, _classify_lex_segment(cls)) for k, cls in segment_types.items()},
    )

    def _get_segment_type_entries() -> dict[str, tuple[type[RawSegment], int]]:
        """Return classified segment_types, refreshing if segment_types mutated."""
        global _segment_type_cache
        snapshot, entries = _segment_type_cache
        if segment_types != snapshot:
            new_snapshot = dict(segment_types)
            new_entries = {
                k: (cls, _classify_lex_segment(cls)) for k, cls in new_snapshot.items()
            }
            _segment_type_cache = (new_snapshot, new_entries)
            return new_entries
        return entries

    class PyRsLexer(RsLexer):
        """A wrapper around the sqlfluffrs lexer."""

        @staticmethod
        def _tokens_to_segments(
            tokens: Sequence["RsToken"], py_template: TemplatedFile
        ) -> tuple[BaseSegment, ...]:
            """Convert tokens to segments."""
            return RsLexer.tokens_to_segments(
                tokens,
                py_template,
                _get_segment_type_entries(),
                RawSegment,
                PositionMarker,
                object.__new__,
            )

        def lex(
            self, raw: Union[str, TemplatedFile]
        ) -> tuple[tuple[BaseSegment, ...], list[SQLLexError]]:
            """Take a string or TemplatedFile and return segments."""
            lexer_logger.info("Lexing file using RsLexer.")
            tokens, errors = self._lex(raw)
            if isinstance(raw, TemplatedFile):
                py_template = raw
            else:
                first_token = tokens[0]
                assert first_token
                template = first_token.pos_marker.templated_file
                py_template = TemplatedFile(
                    template.source_str,
                    template.fname,
                    template.templated_str,
                    template.sliced_file,  # type: ignore
                    template.raw_sliced,  # type: ignore
                )

            return (
                self._tokens_to_segments(tokens, py_template),
                [SQLLexError.from_rs_error(error) for error in errors],
            )

    _HAS_RUST_LEXER = True
except ImportError:
    PyRsLexer = None  # type: ignore[assignment, misc]
    _HAS_RUST_LEXER = False


def get_lexer_class() -> type[Union[PyLexer, "PyRsLexer"]]:
    """Get the appropriate lexer class based on availability.

    Returns PyRsLexer if the Rust extension is available,
    otherwise returns PyLexer.

    This function provides a single point of lexer selection,
    making it easy to instantiate the correct lexer:

        Lexer = get_lexer_class()
        lexer = Lexer(config=config)

    Returns:
        The lexer class to use (PyRsLexer or PyLexer).
    """
    if _HAS_RUST_LEXER:
        lexer_logger.info("Rust extensions are available. Using PyRsLexer.")
        return PyRsLexer
    lexer_logger.info("Rust extensions are not available. Using PyLexer.")
    return PyLexer
