"""Dataclasses for reflow work."""

import logging
from collections.abc import Sequence
from dataclasses import dataclass, field
from itertools import chain
from typing import Optional, Union, cast

from sqlfluff.core.helpers.slice import slice_overlaps
from sqlfluff.core.parser import PositionMarker
from sqlfluff.core.parser.segments import (
    BaseSegment,
    Indent,
    NewlineSegment,
    RawSegment,
    SourceFix,
    TemplateSegment,
    WhitespaceSegment,
)
from sqlfluff.core.rules import LintFix, LintResult
from sqlfluff.utils.reflow.config import (
    _DEFAULT_BLOCK_CONFIG,
    _EMPTY_LIST_BLOCK_CONFIG,
    BlockConfig,
    ReflowConfig,
)
from sqlfluff.utils.reflow.depthmap import DepthInfo

# Respace Algorithms
from sqlfluff.utils.reflow.respace import (
    determine_constraints,
    handle_respace__inline_with_space,
    handle_respace__inline_without_space,
    process_spacing,
)

# We're in the utils module, but users will expect reflow
# logs to appear in the context of rules. Hence it's a subset
# of the rules logger.
reflow_logger = logging.getLogger("sqlfluff.rules.reflow")


def get_consumed_whitespace(segment: Optional[RawSegment]) -> Optional[str]:
    """A helper function to extract possible consumed whitespace.

    Args:
        segment (:obj:`RawSegment`, optional): A segment to test for
            suitability and extract the source representation of if
            appropriate. If passed None, then returns None.

    Returns:
        Returns the :code:`source_str` if the segment is of type
        :code:`placeholder` and has a :code:`block_type` of
        :code:`literal`. Otherwise None.
    """
    if not segment or not segment.is_type("placeholder"):
        return None
    placeholder = cast(TemplateSegment, segment)
    if placeholder.block_type != "literal":
        return None
    return placeholder.source_str


_EMPTY_FROZENSET: frozenset[str] = frozenset()


@dataclass(frozen=True, slots=True)
class ReflowElement:
    """Base reflow element class."""

    segments: tuple[RawSegment, ...]
    _cached_class_types: Optional[frozenset[str]] = field(
        default=None, init=False, repr=False, compare=False
    )

    @staticmethod
    def _class_types(segments: Sequence[RawSegment]) -> frozenset[str]:
        if len(segments) == 1:
            return segments[0].class_types
        if not segments:
            return _EMPTY_FROZENSET
        return frozenset(chain.from_iterable(seg.class_types for seg in segments))

    @property
    def class_types(self) -> frozenset[str]:
        """Get the set of contained class types.

        Parallel to `BaseSegment.class_types`
        """
        cached = self._cached_class_types
        if cached is not None:
            return cached
        segs = self.segments
        if len(segs) == 1:
            cached = segs[0].class_types
        elif not segs:
            cached = _EMPTY_FROZENSET
        else:
            cached = frozenset(chain.from_iterable(seg.class_types for seg in segs))
        object.__setattr__(self, "_cached_class_types", cached)
        return cached

    @property
    def raw(self) -> str:
        """Get the current raw representation."""
        segs = self.segments
        if len(segs) == 1:
            return segs[0].raw
        if not segs:
            return ""
        return "".join(seg.raw for seg in segs)

    @property
    def pos_marker(self) -> Optional[PositionMarker]:
        """Get the first position marker of the element."""
        for seg in self.segments:
            if seg.pos_marker:
                return seg.pos_marker
        return None

    def num_newlines(self) -> int:
        """Return the number of newlines in this element.

        These newlines are either newline segments or contained
        within consumed sections of whitespace. This counts
        both.
        """
        total = 0
        for seg in self.segments:
            seg_types = seg.class_types
            if "newline" in seg_types:
                total += 1
            elif "placeholder" in seg_types:
                consumed = get_consumed_whitespace(seg)
                if consumed:
                    total += consumed.count("\n")
        return total

    def is_all_unrendered(self) -> bool:
        """Return whether this element is all unrendered.

        Returns True if contains only whitespace, indents, template loops
        or placeholders.

        Note:
        * ReflowBlocks will contain the placeholders and loops
        * ReflowPoints will contain whitespace, indents and newlines.
        """
        for seg in self.segments:
            if not seg.is_type(
                "whitespace", "placeholder", "newline", "indent", "template_loop"
            ):
                return False
        return True


ParentStackConfigs = tuple[
    dict[int, str],
    dict[int, str],
    dict[int, str],
    dict[int, Union[str, list[str]]],
]


# Per-sequence cache entry keyed by `id(class_types)`:
# (class_types_ref, is_configured, has_spacing_before, has_spacing_after, block_config)
TypeConfigCache = dict[int, tuple[frozenset[str], bool, bool, bool, BlockConfig]]


@dataclass(frozen=True, slots=True)
class ReflowBlock(ReflowElement):
    """Class for keeping track of elements to reflow.

    This class, and its sibling :obj:`ReflowPoint`, should not
    normally be manipulated directly by rules, but instead should
    be manipulated using :obj:`ReflowSequence`.

    It holds segments to reflow and also exposes configuration
    regarding how they are expected to reflow around others. Typically
    it holds only a single element, which is usually code or a
    templated element. Because reflow operations control spacing,
    it would be very unusual for this object to be modified; as
    such it exposes relatively few methods.

    The attributes exposed are designed to be "post configuration"
    i.e. they should reflect configuration appropriately.

    The parent-stack configuration dicts (`stack_spacing_configs`,
    `line_position_configs`, `keyword_line_position_configs`, and
    `keyword_line_position_exclusions_configs`) and
    `keyword_line_position_exclusions` may be shared across blocks
    and must be treated as read-only.
    """

    #: Desired spacing before this block.
    #: See :ref:`layoutspacingconfig`
    spacing_before: str
    #: Desired spacing after this block.
    #: See :ref:`layoutspacingconfig`
    spacing_after: str
    #: Desired line position for this block.
    #: See :ref:`layoutspacingconfig`
    line_position: Optional[str]
    #: Metadata on the depth of this segment within the parse tree
    #: which is used in inferring how and where line breaks should
    #: exist.
    depth_info: DepthInfo
    #: Desired spacing configurations for parent segments
    #: of the segment in this block.
    #: See :ref:`layoutspacingconfig`
    stack_spacing_configs: dict[int, str]
    #: Desired line position configurations for parent segments
    #: of the segment in this block.
    #: See :ref:`layoutspacingconfig`
    line_position_configs: dict[int, str]
    #: Desired line position for this block's keywords.
    #: See :ref:`layoutspacingconfig`
    keyword_line_position: Optional[str]
    #: Desired keyword line position configurations for parent segments
    #: of the segment in this block.
    #: See :ref:`layoutspacingconfig`
    keyword_line_position_configs: dict[int, str]
    #: Parent segments which this block's keyword line positioning
    #: should not apply.
    #: See :ref:`layoutspacingconfig`
    keyword_line_position_exclusions: Union[str, list[str], None]
    #: Configurations for parent segments which this block's keyword
    #: line positioning should not apply.
    #: See :ref:`layoutspacingconfig`
    keyword_line_position_exclusions_configs: dict[int, Union[str, list[str]]]

    @classmethod
    def _build_from_config(
        cls: type["ReflowBlock"],
        segments: tuple[RawSegment, ...],
        config: ReflowConfig,
        depth_info: DepthInfo,
        parent_configs: ParentStackConfigs,
        allow_default: bool = False,
    ) -> "ReflowBlock":
        """Build a ReflowBlock from resolved block config and parent-stack dicts."""
        block_class_types = (
            segments[0].class_types
            if len(segments) == 1
            else cls._class_types(segments)
        )
        block_config = config._get_block_config(
            block_class_types, depth_info, allow_default=allow_default
        )
        (
            stack_spacing_configs,
            line_position_configs,
            keyword_line_position_configs,
            keyword_line_position_exclusions_configs,
        ) = parent_configs
        return cls(
            segments=segments,
            spacing_before=block_config.spacing_before,
            spacing_after=block_config.spacing_after,
            line_position=block_config.line_position,
            depth_info=depth_info,
            stack_spacing_configs=stack_spacing_configs,
            line_position_configs=line_position_configs,
            keyword_line_position=block_config.keyword_line_position,
            keyword_line_position_configs=keyword_line_position_configs,
            keyword_line_position_exclusions=(
                block_config.keyword_line_position_exclusions
            ),
            keyword_line_position_exclusions_configs=(
                keyword_line_position_exclusions_configs
            ),
        )

    @classmethod
    def _from_config_cached(
        cls: type["ReflowBlock"],
        segments: tuple[RawSegment, ...],
        config: ReflowConfig,
        depth_info: DepthInfo,
        parent_config_cache: dict[tuple[int, ...], ParentStackConfigs],
        block_class_types: Optional[frozenset[str]] = None,
        type_config_cache: Optional[TypeConfigCache] = None,
    ) -> "ReflowBlock":
        """Construct a ReflowBlock reusing cached parent-stack config dicts."""
        stack_hashes = depth_info.stack_hashes
        cached = parent_config_cache.get(stack_hashes)
        if cached is None:
            n = len(stack_hashes)
            i = n - 1
            while i > 0 and stack_hashes[:i] not in parent_config_cache:
                i -= 1
            configs = parent_config_cache[stack_hashes[:i]]
            sc, lpc, klpc, klpec = configs
            stack_class_types = depth_info.stack_class_types
            if type_config_cache is not None:
                config_types = config.config_types
                config_dict = config._config_dict
                for j in range(i, n):
                    h = stack_hashes[j]
                    p_ct = stack_class_types[j]
                    p_key = id(p_ct)
                    p_entry = type_config_cache.get(p_key)
                    if p_entry is None:
                        if config_types.isdisjoint(p_ct):
                            p_entry = (
                                p_ct,
                                False,
                                False,
                                False,
                                _DEFAULT_BLOCK_CONFIG,
                            )
                        else:
                            has_before = False
                            has_after = False
                            for seg_type in config_types.intersection(p_ct):
                                seg_cfg = config_dict[seg_type]
                                if seg_cfg.get("spacing_before"):
                                    has_before = True
                                if seg_cfg.get("spacing_after"):
                                    has_after = True
                            p_entry = (
                                p_ct,
                                True,
                                has_before,
                                has_after,
                                config.get_parent_block_config(p_ct),
                            )
                        type_config_cache[p_key] = p_entry
                    if p_entry[1]:
                        cfg = p_entry[4]
                        if cfg.spacing_within:
                            sc = {**sc, h: cfg.spacing_within}
                        if cfg.line_position:
                            lpc = {**lpc, h: cfg.line_position}
                        if cfg.keyword_line_position:
                            klpc = {**klpc, h: cfg.keyword_line_position}
                        if cfg.keyword_line_position_exclusions:
                            klpec = {**klpec, h: cfg.keyword_line_position_exclusions}
                    configs = (sc, lpc, klpc, klpec)
                    parent_config_cache[stack_hashes[: j + 1]] = configs
            else:
                for j in range(i, n):
                    h = stack_hashes[j]
                    cfg = config.get_parent_block_config(stack_class_types[j])
                    if cfg.spacing_within:
                        sc = {**sc, h: cfg.spacing_within}
                    if cfg.line_position:
                        lpc = {**lpc, h: cfg.line_position}
                    if cfg.keyword_line_position:
                        klpc = {**klpc, h: cfg.keyword_line_position}
                    if cfg.keyword_line_position_exclusions:
                        klpec = {**klpec, h: cfg.keyword_line_position_exclusions}
                    configs = (sc, lpc, klpc, klpec)
                    parent_config_cache[stack_hashes[: j + 1]] = configs
            cached = configs

        if block_class_types is None or type_config_cache is None:
            return cls._build_from_config(
                segments, config, depth_info, cached, allow_default=True
            )

        # Resolve block spacing config using the unified per-sequence type
        # config cache, delegating to `config._get_block_config()` only when a
        # parent actually claims spacing_before or spacing_after.
        config_types = config.config_types
        config_dict = config._config_dict
        stack_positions = depth_info.stack_positions
        stack_class_types = depth_info.stack_class_types
        parent_start = True
        parent_end = True
        had_configured_parent = False
        claimed_parent_spacing = False
        for idx in range(len(stack_hashes) - 1, -1, -1):
            pos_type = stack_positions[stack_hashes[idx]].type
            if pos_type == "solo":
                pass
            elif pos_type == "start":
                parent_end = False
            elif pos_type == "end":
                parent_start = False
            else:
                break
            if not (parent_start or parent_end):
                break
            p_ct = stack_class_types[idx]
            p_key = id(p_ct)
            p_entry = type_config_cache.get(p_key)
            if p_entry is None:
                if config_types.isdisjoint(p_ct):
                    p_entry = (p_ct, False, False, False, _DEFAULT_BLOCK_CONFIG)
                else:
                    has_before = False
                    has_after = False
                    for seg_type in config_types.intersection(p_ct):
                        seg_cfg = config_dict[seg_type]
                        if seg_cfg.get("spacing_before"):
                            has_before = True
                        if seg_cfg.get("spacing_after"):
                            has_after = True
                    p_entry = (
                        p_ct,
                        True,
                        has_before,
                        has_after,
                        config.get_parent_block_config(p_ct),
                    )
                type_config_cache[p_key] = p_entry
            if p_entry[1]:
                had_configured_parent = True
                if (parent_start and p_entry[2]) or (parent_end and p_entry[3]):
                    claimed_parent_spacing = True
                    break

        if claimed_parent_spacing:
            block_config = config._get_block_config(
                block_class_types, depth_info, allow_default=True
            )
        else:
            o_key = id(block_class_types)
            o_entry = type_config_cache.get(o_key)
            if o_entry is None:
                if config_types.isdisjoint(block_class_types):
                    o_entry = (
                        block_class_types,
                        False,
                        False,
                        False,
                        _DEFAULT_BLOCK_CONFIG,
                    )
                else:
                    has_before = False
                    has_after = False
                    for seg_type in config_types.intersection(block_class_types):
                        seg_cfg = config_dict[seg_type]
                        if seg_cfg.get("spacing_before"):
                            has_before = True
                        if seg_cfg.get("spacing_after"):
                            has_after = True
                    o_entry = (
                        block_class_types,
                        True,
                        has_before,
                        has_after,
                        config.get_parent_block_config(block_class_types),
                    )
                type_config_cache[o_key] = o_entry
            if o_entry[1]:
                block_config = o_entry[4]
            else:
                block_config = (
                    _EMPTY_LIST_BLOCK_CONFIG
                    if had_configured_parent
                    else _DEFAULT_BLOCK_CONFIG
                )

        block = cls(
            segments,
            block_config.spacing_before,
            block_config.spacing_after,
            block_config.line_position,
            depth_info,
            cached[0],
            cached[1],
            block_config.keyword_line_position,
            cached[2],
            block_config.keyword_line_position_exclusions,
            cached[3],
        )
        object.__setattr__(block, "_cached_class_types", block_class_types)
        return block

    @classmethod
    def from_config(
        cls: type["ReflowBlock"],
        segments: tuple[RawSegment, ...],
        config: ReflowConfig,
        depth_info: DepthInfo,
    ) -> "ReflowBlock":
        """Construct a ReflowBlock while extracting relevant configuration.

        This is the primary route to construct a ReflowBlock, as
        is allows all of the inference of the spacing and position
        configuration from the segments it contains and the
        appropriate config objects.
        """
        stack_spacing_configs: dict[int, str] = {}
        line_position_configs: dict[int, str] = {}
        keyword_line_position_configs: dict[int, str] = {}
        keyword_line_position_exclusions_configs: dict[int, Union[str, list[str]]] = {}
        for hash, class_types in zip(
            depth_info.stack_hashes, depth_info.stack_class_types
        ):
            cfg = config.get_parent_block_config(class_types)
            if cfg.spacing_within:
                stack_spacing_configs[hash] = cfg.spacing_within
            if cfg.line_position:
                line_position_configs[hash] = cfg.line_position
            if cfg.keyword_line_position:
                keyword_line_position_configs[hash] = cfg.keyword_line_position
            if cfg.keyword_line_position_exclusions:
                keyword_line_position_exclusions_configs[hash] = (
                    cfg.keyword_line_position_exclusions
                )
        return cls._build_from_config(
            segments,
            config,
            depth_info,
            (
                stack_spacing_configs,
                line_position_configs,
                keyword_line_position_configs,
                keyword_line_position_exclusions_configs,
            ),
        )


def _indent_description(indent: str) -> str:
    """Construct a human readable description of the indent.

    NOTE: We operate assuming that the "correct" indent is
    never a mix of tabs and spaces. That means if the provided
    indent *does* contain both that this description is likely
    a case where we are matching a pre-existing indent, and can
    assume that the *description* of that indent is non-critical.
    To handle that situation gracefully we just return "Mixed Indent".

    See: https://github.com/sqlfluff/sqlfluff/issues/4255
    """
    if indent == "":
        return "no indent"
    elif " " in indent and "\t" in indent:
        return "mixed indent"
    elif indent[0] == " ":
        assert all(c == " " for c in indent)
        return f"indent of {len(indent)} spaces"
    elif indent[0] == "\t":  # pragma: no cover
        assert all(c == "\t" for c in indent)
        return f"indent of {len(indent)} tabs"
    else:  # pragma: no cover
        raise NotImplementedError(f"Invalid indent construction: {indent!r}")


@dataclass(frozen=True, slots=True)
class IndentStats:
    """Dataclass to hold summary of indents in a point.

    Attributes:
        impulse (int): The net change when summing the impulses
            of all the consecutive indent or dedent segments in
            a point.
        trough (int): The lowest point reached when summing the
            impulses (in order) of all the consecutive indent or
            dedent segments in a point.
        implicit_indents (tuple of int): The indent balance
            corresponding to any detected (and enabled) implicit
            indents. This follows the usual convention that indents
            are identified by their "uphill" side. A positive indent
            is identified by the indent balance _after_ and a negative
            indent is identified by the indent balance _before_.
    """

    impulse: int
    trough: int
    # Defaults to an empty tuple if unset.
    implicit_indents: tuple[int, ...] = ()

    @classmethod
    def from_combination(
        cls, first: Optional["IndentStats"], second: "IndentStats"
    ) -> "IndentStats":
        """Create IndentStats from two consecutive IndentStats.

        This is mostly used for combining the effects of indent and dedent
        tokens either side of a comment.

        NOTE: The *first* is considered optional, because if we're
        calling this function, we're assuming that there's always
        a second.
        """
        # First check for the trivial case that we only have one.
        if not first:
            return second

        # Otherwise, combine the two into one.
        return cls(
            first.impulse + second.impulse,
            min(first.trough, first.impulse + second.trough),
            second.implicit_indents,
        )


_EMPTY_INDENT_STATS = IndentStats(0, 0)


@dataclass(frozen=True, slots=True)
class ReflowPoint(ReflowElement):
    """Class for keeping track of editable elements in reflow.

    This class, and its sibling :obj:`ReflowBlock`, should not
    normally be manipulated directly by rules, but instead should
    be manipulated using :obj:`ReflowSequence`.

    It holds segments which can be changed during a reflow operation
    such as whitespace and newlines.It may also contain :obj:`Indent`
    and :obj:`Dedent` elements.

    It holds no configuration and is influenced by the blocks on either
    side, so that any operations on it usually have that configuration
    passed in as required.
    """

    _stats: Optional[IndentStats] = field(
        default=None, init=False, repr=False, compare=False
    )

    def _get_indent_segment(self) -> Optional[RawSegment]:
        """Get the current indent segment (if there).

        NOTE: This only returns _untemplated_ indents. If templated
        newline or whitespace segments are found they are skipped.
        """
        indent: Optional[RawSegment] = None
        for seg in reversed(self.segments):
            if seg.pos_marker and not seg.pos_marker.is_literal():
                # Skip any templated elements.
                # NOTE: It must _have_ a position marker at this
                # point however to take this route. A segment
                # without a position marker at all, is an edit
                # or insertion, and so should still be considered.
                continue
            elif seg.is_type("newline"):
                return indent
            elif seg.is_type("whitespace"):
                indent = seg
            elif "\n" in (get_consumed_whitespace(seg) or ""):
                # Consumed whitespace case.
                # NOTE: In this situation, we're not looking for
                # separate newline and indent segments, we're
                # making the assumption that they'll be together
                # which I think is a safe one for now.
                return seg
        # i.e. if we never find a newline, it's not an indent.
        return None

    def get_indent(self) -> Optional[str]:
        """Get the current indent (if there)."""
        # If no newlines, it's not an indent. Return None.
        if not self.num_newlines():
            return None
        # If there are newlines but no indent segment. Return "".
        seg = self._get_indent_segment()
        consumed_whitespace = get_consumed_whitespace(seg)
        if consumed_whitespace:  # pragma: no cover
            # Return last bit after newline.
            # NOTE: Not tested, because usually this would happen
            # directly via _get_indent_segment.
            return consumed_whitespace.split("\n")[-1]
        return seg.raw if seg else ""

    def get_indent_segment_vals(self, exclude_block_indents=False) -> list[int]:
        """Iterate through any indent segments and extract their values."""
        values = []
        for seg in self.segments:
            if seg.is_type("indent"):
                indent_seg = cast(Indent, seg)
                if exclude_block_indents and indent_seg.block_uuid:
                    continue
                values.append(indent_seg.indent_val)
        return values

    @staticmethod
    def _generate_indent_stats(
        segments: Sequence[RawSegment],
    ) -> IndentStats:
        """Generate the change in intended indent balance.

        This is the main logic which powers .get_indent_impulse()
        """
        trough = 0
        running_sum = 0
        implicit_indents: list[int] = []
        for seg in segments:
            if seg.is_type("indent"):
                indent_seg = cast(Indent, seg)
                running_sum += indent_seg.indent_val
                # Do we need to add a new implicit indent?
                if indent_seg.is_implicit:
                    implicit_indents.append(running_sum)
                # NOTE: We don't check for removal of implicit indents
                # because it's unlikely that one would be opened, and then
                # closed within the same point. That would probably be the
                # sign of a bug in the dialect.
                if running_sum < trough:
                    trough = running_sum
        if running_sum == 0 and trough == 0 and not implicit_indents:
            return _EMPTY_INDENT_STATS
        return IndentStats(running_sum, trough, tuple(implicit_indents))

    def get_indent_impulse(self) -> IndentStats:
        """Get the change in intended indent balance from this point."""
        stats = self._stats
        if stats is None:
            stats = self._generate_indent_stats(self.segments)
            object.__setattr__(self, "_stats", stats)
        return stats

    def indent_to(
        self,
        desired_indent: str,
        after: Optional[BaseSegment] = None,
        before: Optional[BaseSegment] = None,
        description: Optional[str] = None,
        source: Optional[str] = None,
    ) -> tuple[list[LintResult], "ReflowPoint"]:
        """Coerce a point to have a particular indent.

        If the point currently contains no newlines, one will
        be introduced and any trailing whitespace will be effectively
        removed.

        More specifically, the newline is *inserted before* the existing
        whitespace, with the new indent being a *replacement* for that
        same whitespace.

        For placeholder newlines or indents we generate appropriate
        source fixes.
        """
        assert "\n" not in desired_indent, "Newline found in desired indent."
        # Get the indent (or in the case of no newline, the last whitespace)
        indent_seg = self._get_indent_segment()
        reflow_logger.debug(
            "Coercing indent %s to %r. (newlines: %s)",
            indent_seg,
            desired_indent,
            self.num_newlines(),
        )

        if indent_seg and indent_seg.is_type("placeholder"):
            # Handle the placeholder case.
            indent_seg = cast(TemplateSegment, indent_seg)
            # There should always be a newline, so assert that.
            assert "\n" in indent_seg.source_str
            # We should always replace the section _containing_ the
            # newline, rather than just bluntly inserting. This
            # makes slicing later easier.
            current_indent = indent_seg.source_str.split("\n")[-1]
            source_slice = slice(
                indent_seg.pos_marker.source_slice.stop - len(current_indent),
                indent_seg.pos_marker.source_slice.stop,
            )
            for existing_source_fix in indent_seg.source_fixes:  # pragma: no cover
                if slice_overlaps(existing_source_fix.source_slice, source_slice):
                    reflow_logger.warning(
                        "Creating overlapping source fix. Results may be "
                        "unpredictable and this might be a sign of a bug. "
                        "Please report this along with your query.\n"
                        f"({existing_source_fix.source_slice} overlaps "
                        f"{source_slice})"
                    )

            new_source_fix = SourceFix(
                desired_indent,
                source_slice,
                # The templated slice is going to be a zero slice _anyway_.
                indent_seg.pos_marker.templated_slice,
            )

            if new_source_fix in indent_seg.source_fixes:  # pragma: no cover
                # NOTE: If we're trying to reapply the same fix, don't.
                # Just return an error without the fixes. This is probably
                # a bug if we're taking this route, but this clause will help
                # catch bugs faster if they occur.
                reflow_logger.warning(
                    "Attempted to apply a duplicate source fix to %r. "
                    "Returning this time without fix.",
                    indent_seg.pos_marker.source_str(),
                )
                fixes = []
                new_segments = self.segments
            else:
                if current_indent:
                    new_source_str = (
                        indent_seg.source_str[: -len(current_indent)] + desired_indent
                    )
                else:
                    new_source_str = indent_seg.source_str + desired_indent
                assert "\n" in new_source_str
                new_placeholder = indent_seg.edit(
                    source_fixes=[new_source_fix],
                    source_str=new_source_str,
                )
                fixes = [LintFix.replace(indent_seg, [new_placeholder])]
                new_segments = tuple(
                    new_placeholder if seg is indent_seg else seg
                    for seg in self.segments
                )

            return [
                LintResult(
                    indent_seg,
                    fixes,
                    description=description
                    or f"Expected {_indent_description(desired_indent)}.",
                    source=source,
                )
            ], ReflowPoint(new_segments)

        elif self.num_newlines():
            # There is already a newline. Is there an indent?
            if indent_seg:
                # Coerce existing indent to desired.
                if indent_seg.raw == desired_indent:
                    # Trivial case. Indent already correct
                    return [], self
                elif desired_indent == "":
                    idx = self.segments.index(indent_seg)
                    return [
                        LintResult(
                            indent_seg,
                            # Coerce to no indent. We don't want the indent. Delete it.
                            [LintFix.delete(indent_seg)],
                            description=description or "Line should not be indented.",
                            source=source,
                        )
                    ], ReflowPoint(self.segments[:idx] + self.segments[idx + 1 :])

                # Standard case of an indent change.
                new_indent = indent_seg.edit(desired_indent)
                idx = self.segments.index(indent_seg)
                return [
                    LintResult(
                        indent_seg,
                        [LintFix.replace(indent_seg, [new_indent])],
                        description=description
                        or f"Expected {_indent_description(desired_indent)}.",
                        source=source,
                    )
                ], ReflowPoint(
                    self.segments[:idx] + (new_indent,) + self.segments[idx + 1 :]
                )

            else:
                # There is a newline, but no indent. Make one after the newline
                # Find the index of the last newline (there _will_ be one because
                # we checked self.num_newlines() above).

                # Before going further, check we have a non-zero indent.
                if not desired_indent:
                    # We're trying to coerce a non-existent indent to zero. This
                    # means we're already ok.
                    return [], self

                for idx in range(len(self.segments) - 1, -1, -1):
                    # NOTE: Must be a _literal_ newline, not a templated one.
                    # https://github.com/sqlfluff/sqlfluff/issues/4367
                    if self.segments[idx].is_type("newline"):
                        if self.segments[idx].pos_marker.is_literal():
                            break

                new_indent = WhitespaceSegment(desired_indent)
                return [
                    LintResult(
                        # The anchor for the *result* should be the segment
                        # *after* the newline, otherwise the location of the fix
                        # is confusing.
                        # For this method, `before` is optional, but normally
                        # passed. If it is there, use that as the anchor
                        # instead. We fall back to the last newline if not.
                        before if before else self.segments[idx],
                        # Rather than doing a `create_after` here, we're
                        # going to do a replace. This is effectively to give a hint
                        # to the linter that this is safe to do before a templated
                        # placeholder. This solves some potential bugs - although
                        # it feels a bit like a workaround.
                        [
                            LintFix.replace(
                                self.segments[idx], [self.segments[idx], new_indent]
                            )
                        ],
                        description=description
                        or f"Expected {_indent_description(desired_indent)}.",
                        source=source,
                    )
                ], ReflowPoint(
                    self.segments[: idx + 1] + (new_indent,) + self.segments[idx + 1 :]
                )

        else:
            # There isn't currently a newline.
            new_newline = NewlineSegment()
            new_segs: list[RawSegment]
            # Check for whitespace
            ws_seg = None
            for seg in self.segments[::-1]:
                if seg.is_type("whitespace"):
                    ws_seg = seg
            if not ws_seg:
                # Work out the new segments. Always a newline, only whitespace if
                # there's a non zero indent.
                new_segs = [new_newline] + (
                    [WhitespaceSegment(desired_indent)] if desired_indent else []
                )
                # There isn't a whitespace segment either. We need to insert one.
                # Do we have an anchor?
                if not before and not after:  # pragma: no cover
                    raise NotImplementedError(
                        "Not set up to handle empty points in this "
                        "scenario without provided before/after "
                        f"anchor: {self.segments}"
                    )
                # Otherwise make a new indent, attached to the relevant anchor.
                # Prefer anchoring before because it makes the labelling better.
                elif before:
                    before_raw = (
                        cast(TemplateSegment, before).source_str
                        if before.is_type("placeholder")
                        else before.raw
                    )
                    fix = LintFix.create_before(before, new_segs)
                    description = description or (
                        "Expected line break and "
                        f"{_indent_description(desired_indent)} "
                        f"before {before_raw!r}."
                    )
                else:
                    assert after  # mypy hint
                    after_raw = (
                        cast(TemplateSegment, after).source_str
                        if after.is_type("placeholder")
                        else after.raw
                    )
                    fix = LintFix.create_after(after, new_segs)
                    description = description or (
                        "Expected line break and "
                        f"{_indent_description(desired_indent)} "
                        f"after {after_raw!r}."
                    )
                new_point = ReflowPoint(tuple(new_segs))
                anchor = before
            else:
                # There is whitespace. Coerce it to the right indent and add
                # a newline _before_. In the edge case that we're coercing to
                # _no indent_, edit existing indent to be the newline and leave
                # it there.
                if desired_indent == "":
                    new_segs = [new_newline]
                else:
                    new_segs = [new_newline, ws_seg.edit(desired_indent)]
                idx = self.segments.index(ws_seg)
                if not description:
                    # Prefer before, because it makes the anchoring better.
                    if before:
                        description = (
                            "Expected line break and "
                            f"{_indent_description(desired_indent)} "
                            f"before {before.raw!r}."
                        )
                    elif after:
                        description = (
                            "Expected line break and "
                            f"{_indent_description(desired_indent)} "
                            f"after {after.raw!r}."
                        )
                    else:  # pragma: no cover
                        # NOTE: Doesn't have test coverage because there's
                        # normally an `after` or `before` value, so this
                        # clause is unused.
                        description = (
                            "Expected line break and "
                            f"{_indent_description(desired_indent)}."
                        )
                fix = LintFix.replace(ws_seg, new_segs)
                new_point = ReflowPoint(
                    self.segments[:idx] + tuple(new_segs) + self.segments[idx + 1 :]
                )
                anchor = ws_seg

            return [
                LintResult(anchor, fixes=[fix], description=description, source=source)
            ], new_point

    def respace_point(
        self,
        prev_block: Optional[ReflowBlock],
        next_block: Optional[ReflowBlock],
        root_segment: BaseSegment,
        lint_results: list[LintResult],
        strip_newlines: bool = False,
        anchor_on: str = "before",
        indent_unit: str = "space",
        tab_space_size: int = 4,
    ) -> tuple[list[LintResult], "ReflowPoint"]:
        """Respace a point based on given constraints.

        NB: This effectively includes trailing whitespace fixes.

        Deletion and edit fixes are generated immediately, but creations
        are paused to the end and done in bulk so as not to generate conflicts.

        Note that the `strip_newlines` functionality exists here as a slight
        exception to pure respacing, but as a very simple case of positioning
        line breaks. The default operation of `respace` does not enable it,
        however it exists as a convenience for rules which wish to use it.

        Returns a fresh results list without modifying `lint_results`, and may
        return `self` when the point's segments are unchanged.
        """
        return self._respace_point(
            prev_block=prev_block,
            next_block=next_block,
            root_segment=root_segment,
            lint_results=lint_results,
            strip_newlines=strip_newlines,
            anchor_on=anchor_on,
            indent_unit=indent_unit,
            tab_space_size=tab_space_size,
            mutate_results=False,
        )

    def _respace_point(
        self,
        prev_block: Optional[ReflowBlock],
        next_block: Optional[ReflowBlock],
        root_segment: BaseSegment,
        lint_results: list[LintResult],
        strip_newlines: bool = False,
        anchor_on: str = "before",
        indent_unit: str = "space",
        tab_space_size: int = 4,
        mutate_results: bool = False,
    ) -> tuple[list[LintResult], "ReflowPoint"]:
        """Internal respace implementation with optional in-place result updates."""
        pre_constraint, post_constraint, strip_newlines = determine_constraints(
            prev_block, next_block, strip_newlines
        )

        debug_enabled = reflow_logger.isEnabledFor(logging.DEBUG)
        if debug_enabled:
            reflow_logger.debug("* Respacing: %r @ %s", self.raw, self.pos_marker)

        segs = self.segments
        if next_block is not None:
            next_segs = next_block.segments
            if len(next_segs) == 1:
                is_eof = (
                    not next_segs[0]._raw and "end_of_file" in next_block.class_types
                )
            else:
                is_eof = "end_of_file" in next_block.class_types
        else:
            is_eof = False

        # Fast paths for the two overwhelmingly common unchanged inline cases
        # (empty points and single-space points) when debug logging is off.
        if not debug_enabled:
            if not segs:
                if (
                    is_eof
                    or pre_constraint in ("touch", "any")
                    or post_constraint in ("touch", "any")
                ):
                    return (lint_results if mutate_results else lint_results[:]), self
            elif (
                len(segs) == 1
                and not is_eof
                and "whitespace" in segs[0].class_types
                and segs[0].raw == " "
                and (
                    pre_constraint == "any"
                    or post_constraint == "any"
                    or (pre_constraint == "single" and post_constraint == "single")
                )
            ):
                return (lint_results if mutate_results else lint_results[:]), self

        # The buffer is used to create the new reflow point to return
        segment_buffer, last_whitespace, new_results = process_spacing(
            list(segs), strip_newlines
        )

        # Check for final trailing whitespace (which otherwise looks like an indent).
        if is_eof and last_whitespace:
            new_results.append(
                LintResult(
                    last_whitespace,
                    [LintFix.delete(last_whitespace)],
                    description="Unnecessary trailing whitespace at end of file.",
                )
            )
            segment_buffer.remove(last_whitespace)
            last_whitespace = None

        # Is there a newline?
        # NOTE: We do this based on the segment buffer rather than self.class_types
        # because we may have just removed any present newlines in the buffer.
        has_newline = False
        if not strip_newlines:
            for seg in segment_buffer:
                if "newline" in seg.class_types:
                    has_newline = True
                    break
        if has_newline or is_eof:
            # Most of this section should be handled as _Indentation_.
            # BUT: There is one case we should handle here.
            # If we find that the last whitespace has a newline
            # before it, and the position markers imply there was
            # a removal between them, then remove the whitespace.
            # This ensures a consistent indent.
            existing_results = lint_results
            if last_whitespace:
                ws_idx = segs.index(last_whitespace)
                if ws_idx > 0:
                    # NOTE: Iterate by index so that we don't slice the full range.
                    for prev_seg_idx in range(ws_idx - 1, -1, -1):
                        prev_seg = segs[prev_seg_idx]
                        # Skip past any indents
                        if not prev_seg.is_type("indent"):
                            break

                    if (
                        prev_seg.is_type("newline")
                        # Not just unequal. Must be actively _before_.
                        # NOTE: Based on working locations
                        and prev_seg.get_end_loc() < last_whitespace.get_start_loc()
                    ):  # pragma: no cover
                        # Excluded from coverage: no longer triggered since AL01 rule
                        # was refactored
                        reflow_logger.debug(
                            "    Removing non-contiguous whitespace post removal."
                        )
                        segment_buffer.remove(last_whitespace)
                        # Ideally we should attach to an existing result.
                        # To do that effectively, we should look for the removed
                        # segment in the existing results.
                        temp_idx = last_whitespace.pos_marker.templated_slice.start
                        if not mutate_results:
                            existing_results = lint_results[:]
                        for res in existing_results:
                            if (
                                res.anchor
                                and res.anchor.pos_marker
                                and res.anchor.pos_marker.templated_slice.stop
                                == temp_idx
                            ):
                                break
                        else:  # pragma: no cover
                            raise NotImplementedError("Could not find removal result.")
                        existing_results.remove(res)
                        new_results.append(
                            LintResult(
                                res.anchor,
                                fixes=res.fixes + [LintFix("delete", last_whitespace)],
                                description=res.description,
                            )
                        )
            # Return the results.
            return _finish_respace_point(
                self, segment_buffer, existing_results, new_results, mutate_results
            )

        # Otherwise is this an inline case? (i.e. no newline)
        if debug_enabled:
            reflow_logger.debug(
                "    Inline case. Constraints: %s <-> %s.",
                pre_constraint,
                post_constraint,
            )

        # Do we at least have _some_ whitespace?
        if last_whitespace:
            # We do - is it the right size?
            segment_buffer, results = handle_respace__inline_with_space(
                pre_constraint,
                post_constraint,
                prev_block,
                next_block,
                root_segment,
                segment_buffer,
                last_whitespace,
                indent_unit,
                tab_space_size,
            )
            if results:
                new_results.extend(results)
            if new_results and debug_enabled:
                reflow_logger.debug("    New Results: %s", new_results)
            return _finish_respace_point(
                self, segment_buffer, lint_results, new_results, mutate_results
            )
        else:
            # No. Should we insert some?
            # NOTE: This method operates on the existing fix buffer.
            base_results = lint_results if mutate_results else lint_results[:]
            if new_results:
                if debug_enabled:
                    reflow_logger.debug("    New Results: %s", new_results)
                base_results.extend(new_results)
            segment_buffer, combined_results, edited = (
                handle_respace__inline_without_space(
                    pre_constraint,
                    post_constraint,
                    prev_block,
                    next_block,
                    segment_buffer,
                    base_results,
                    anchor_on=anchor_on,
                    mutate_results=mutate_results,
                )
            )
            if edited and debug_enabled:
                reflow_logger.debug("    Modified result buffer: %s", combined_results)
            if len(segment_buffer) == len(segs) and all(
                a is b for a, b in zip(segment_buffer, segs)
            ):
                return combined_results, self
            return combined_results, ReflowPoint(tuple(segment_buffer))


def _finish_respace_point(
    point: ReflowPoint,
    segment_buffer: list[RawSegment],
    results: list[LintResult],
    extra: list[LintResult],
    mutate_results: bool,
) -> tuple[list[LintResult], ReflowPoint]:
    """Finalize results and reuse `point` when its segments are unchanged."""
    if extra:
        if mutate_results:
            results.extend(extra)
            out_results = results
        else:
            out_results = results + extra
    else:
        out_results = results if mutate_results else results[:]
    segs = point.segments
    if len(segment_buffer) == len(segs) and all(
        a is b for a, b in zip(segment_buffer, segs)
    ):
        return out_results, point
    return out_results, ReflowPoint(tuple(segment_buffer))


ReflowSequenceType = list[Union[ReflowBlock, ReflowPoint]]
