"""Static methods to support ReflowSequence.rebreak()."""

import logging
from dataclasses import dataclass
from typing import cast

from sqlfluff.core.parser import BaseSegment, RawSegment
from sqlfluff.core.rules import LintFix, LintResult
from sqlfluff.utils.reflow.elements import ReflowBlock, ReflowPoint, ReflowSequenceType
from sqlfluff.utils.reflow.helpers import (
    deduce_line_indent,
    fixes_from_results,
    pretty_segment_name,
)

# We're in the utils module, but users will expect reflow
# logs to appear in the context of rules. Hence it's a subset
# of the rules logger.
reflow_logger = logging.getLogger("sqlfluff.rules.reflow")


@dataclass(frozen=True)
class _RebreakSpan:
    """A location within a sequence to consider rebreaking."""

    target: BaseSegment
    start_idx: int
    end_idx: int
    line_position: str
    strict: bool
    attached: bool = False


@dataclass(frozen=True)
class _RebreakIndices:
    """Indices of points for a _RebreakLocation."""

    dir: int
    adj_pt_idx: int
    newline_pt_idx: int
    pre_code_pt_idx: int

    @classmethod
    def from_elements(
        cls: type["_RebreakIndices"],
        elements: ReflowSequenceType,
        start_idx: int,
        dir: int,
    ) -> "_RebreakIndices":
        """Iterate through the elements to deduce important point indices."""
        assert dir in (1, -1), "Direction must be a unit direction (i.e. 1 or -1)."
        # Limit depends on the direction
        limit = 0 if dir == -1 else len(elements)
        # The adjacent point is just the next one.
        adj_point_idx = start_idx + dir
        # The newline point is next. We hop in 2s because we're checking
        # only points, which alternate with blocks.
        for newline_point_idx in range(adj_point_idx, limit, 2 * dir):
            if "newline" in elements[newline_point_idx].class_types or any(
                seg.is_code for seg in elements[newline_point_idx + dir].segments
            ):
                break
        # Finally we look for the point preceding the next code element.
        for pre_code_point_idx in range(newline_point_idx, limit, 2 * dir):
            if any(seg.is_code for seg in elements[pre_code_point_idx + dir].segments):
                break
        return cls(dir, adj_point_idx, newline_point_idx, pre_code_point_idx)


@dataclass(frozen=True)
class _RebreakLocation:
    """A location within a sequence to rebreak, with metadata."""

    target: BaseSegment
    prev: _RebreakIndices
    next: _RebreakIndices
    line_position: str
    strict: bool
    attached: bool = False

    @classmethod
    def from_span(
        cls: type["_RebreakLocation"], span: _RebreakSpan, elements: ReflowSequenceType
    ) -> "_RebreakLocation":
        """Expand a span to a location."""
        return cls(
            span.target,
            _RebreakIndices.from_elements(elements, span.start_idx, -1),
            _RebreakIndices.from_elements(elements, span.end_idx, 1),
            span.line_position,
            span.strict,
            span.attached,
        )

    def pretty_target_name(self) -> str:
        """Get a nicely formatted name of the target."""
        return pretty_segment_name(self.target)

    def has_templated_newline(self, elements: ReflowSequenceType) -> bool:
        """Is either side a templated newline?

        If either side has a templated newline, then that's ok too.
        The intent here is that if the next newline is a _templated_
        one, then in the source there will be a tag ({{ tag }}), which
        acts like _not having a newline_.
        """
        # Check the _last_ newline of the previous point.
        # Slice backward to search in reverse.
        for seg in elements[self.prev.newline_pt_idx].segments[::-1]:
            if seg.is_type("newline"):
                if seg.pos_marker and not seg.pos_marker.is_literal():
                    return True
                break
        # Check the _first_ newline of the next point.
        for seg in elements[self.next.newline_pt_idx].segments:
            if seg.is_type("newline"):
                if seg.pos_marker and not seg.pos_marker.is_literal():
                    return True
                break
        return False

    def has_inappropriate_newlines(
        self, elements: ReflowSequenceType, strict: bool = False
    ) -> bool:
        """Is the span surrounded by one (but not two) line breaks?

        Args:
            elements: The elements of the ReflowSequence this element
               is taken from to allow comparison.
            strict (:obj:`bool`): If set to true, this will not allow
               the case where there aren't newlines on either side.
        """
        # Here we use the newline index, not
        # just the adjacent point, so that we can see past comments.
        n_prev_newlines = elements[self.prev.newline_pt_idx].num_newlines()
        n_next_newlines = elements[self.next.newline_pt_idx].num_newlines()
        newlines_on_neither_side = n_prev_newlines + n_next_newlines == 0
        newlines_on_both_sides = n_prev_newlines > 0 and n_next_newlines > 0

        # For trailing:attached, newlines on both sides means the operator
        # is on its own line and must be moved to be truly trailing.
        # We must NOT skip this case.
        if newlines_on_both_sides and self.attached:
            return False

        return (
            # If there isn't a newline on either side then carry
            # on, unless it's strict.
            (newlines_on_neither_side and not strict)
            # If there is a newline on BOTH sides. That's ok.
            or newlines_on_both_sides
        )


def first_create_anchor(
    elem_buff: ReflowSequenceType, loc_range: range
) -> tuple[RawSegment, ...]:
    """Handle the potential case of an empty point with the next point with segments.

    While a reflow element's segments are empty, search for the next
    available element with segments to anchor new element creation.
    """
    # https://github.com/sqlfluff/sqlfluff/issues/4184
    try:
        create_anchor = next(
            elem_buff[i].segments for i in loc_range if elem_buff[i].segments
        )
    except StopIteration as exc:  # pragma: no cover
        # NOTE: We don't test this because we *should* always find
        # _something_ to anchor the creation on, even if we're
        # unlucky enough not to find it on the first pass.
        raise NotImplementedError("Could not find anchor for creation.") from exc

    return create_anchor


def identify_rebreak_spans(
    element_buffer: ReflowSequenceType, root_segment: BaseSegment
) -> list[_RebreakSpan]:
    """Identify areas in file to rebreak.

    A span here is a block, or group of blocks which have
    explicit configs for their line position, either directly
    as raw segments themselves or by virtue of one of their
    parent segments.
    """
    spans: list[_RebreakSpan] = []
    # We'll need at least two elements each side, so constrain
    # our range accordingly.
    for idx in range(2, len(element_buffer) - 2):
        # Only evaluate blocks:
        elem = element_buffer[idx]
        # Only evaluate blocks
        if not isinstance(elem, ReflowBlock):
            continue
        # Does the element itself have config? (The easy case)
        if elem.line_position:
            # We should check whether this is a valid place to break based
            # on whether it's in a templated tag. If it's not a literal, then skip
            # it.
            # TODO: We probably only care if the side of the element that we would
            # break at (i.e. the start if it's `leading` or the end if it's
            # `trailing`), but we'll go with the blunt logic for simplicity first.
            if not elem.segments[0].pos_marker.is_literal():
                reflow_logger.debug(
                    "        ! Skipping rebreak span on %s because "
                    "non-literal location.",
                    elem.segments[0],
                )
                continue

            # Blocks should only have one segment so it's easy to pick it.
            spans.append(
                _RebreakSpan(
                    elem.segments[0],
                    idx,
                    idx,
                    # NOTE: this isn't pretty but until it needs to be more
                    # complex, this works.
                    elem.line_position.split(":")[0],
                    elem.line_position.endswith("strict"),
                    "attached" in elem.line_position,
                )
            )
        # Do any of its parents have config, and are we at the start
        # of them?
        for key in elem.line_position_configs.keys():
            # If we're not at the start of the segment, then pass.
            if elem.depth_info.stack_positions[key].idx != 0:
                continue
            # Can we find the end?
            # NOTE: It's safe to look right to the end here rather than up to
            # -2 because we're going to end up stepping back by two in the
            # complicated cases.
            for end_idx in range(idx, len(element_buffer)):
                end_elem = element_buffer[end_idx]
                final_idx = None

                if not isinstance(end_elem, ReflowBlock):
                    continue
                elif key not in end_elem.depth_info.stack_positions:
                    # If we get here, it means the last block was the end.
                    # NOTE: This feels a little hacky, but it's because of a limitation
                    # in detecting the "end" and "solo" markers effectively in larger
                    # sections.
                    final_idx = end_idx - 2  # pragma: no cover
                elif end_elem.depth_info.stack_positions[key].type in ("end", "solo"):
                    final_idx = end_idx

                if final_idx is not None:
                    # Found the end. Add it to the stack.
                    # We reference the appropriate element from the parent stack.
                    target_depth = elem.depth_info.stack_hashes.index(key)
                    target = root_segment.path_to(element_buffer[idx].segments[0])[
                        target_depth
                    ].segment
                    spans.append(
                        _RebreakSpan(
                            target,
                            idx,
                            final_idx,
                            # NOTE: this isn't pretty but until it needs to be more
                            # complex, this works.
                            elem.line_position_configs[key].split(":")[0],
                            elem.line_position_configs[key].endswith("strict"),
                            "attached" in elem.line_position_configs[key],
                        )
                    )
                    break

            # If we find the start, but not the end, it's not a problem, but
            # we won't be rebreaking this span. This is important so that we
            # don't rebreak part of something without the context of what's
            # in the rest of it. We continue without adding it to the buffer.
    return spans


def identify_keyword_rebreak_spans(
    element_buffer: ReflowSequenceType,
) -> list[_RebreakSpan]:
    """Identify keyword areas in file to rebreak.

    A span here is a block, or group of blocks which have explicit
    configs for their keyword's line position.
    """
    spans: list[_RebreakSpan] = []
    # We'll need at least two elements each side, so constrain
    # our range accordingly.
    for idx in range(2, len(element_buffer) - 2):
        elem = element_buffer[idx]
        # Only evaluate blocks
        if not isinstance(elem, ReflowBlock):
            continue
        # Do any of its parents have config, and are we at the start
        # of them?
        for key in elem.keyword_line_position_configs.keys():
            # If the element has been unset by using "None" then we want to skip adding
            # it here.
            if elem.keyword_line_position_configs[key].lower() == "none":
                continue

            # If we're not at the start of the segment, then pass. Some keywords might
            # be at an index of 1 due to a leading indent so check for both 0 and 1.
            if elem.depth_info.stack_positions[key].idx > 1:
                continue

            # Next check how deep the current element is with respect to the
            # element which is configured. If we're operating at a deeper depth than
            # the configuration is applied to, then this keyword cannot be the leading
            # keyword for that segment. In that case continue, because we're not
            # looking at the trigger keyword.
            configured_depth = elem.depth_info.stack_hashes.index(key)
            if elem.depth_info.stack_depth > configured_depth + 1:
                continue

            # Then make sure it's actually a keyword.
            if not element_buffer[idx].segments or not element_buffer[idx].segments[
                0
            ].is_type("keyword"):
                continue

            # Can we find the end?
            # NOTE: It's safe to look right to the end here rather than up to
            # -2 because we're going to end up stepping back by two in the
            # complicated cases.
            for end_idx in range(idx, len(element_buffer)):
                end_elem = element_buffer[end_idx]
                final_idx = None

                if not isinstance(end_elem, ReflowBlock):
                    if any(seg.is_type("indent") for seg in end_elem.segments):
                        final_idx = end_idx - 1
                    else:
                        continue
                elif end_elem.depth_info.stack_positions[key].type in ("end", "solo"):
                    final_idx = end_idx

                if final_idx is not None:
                    # Found the end. Add it to the stack.
                    # We reference the appropriate element from the parent stack.
                    target = element_buffer[idx].segments[0]
                    parent_exclusion = (
                        elem.keyword_line_position_exclusions_configs.get(key, [])
                    )
                    if any(
                        t.intersection(parent_exclusion)
                        for t in elem.depth_info.stack_class_types
                    ):
                        # If the keyword is excluded, skip it.
                        reflow_logger.debug(
                            "# Skipping rebreak span on %s because "
                            "excluded by keyword_line_position_exclusions.",
                            elem.segments[0],
                        )
                        break
                    spans.append(
                        _RebreakSpan(
                            target,
                            idx,
                            final_idx,
                            # NOTE: this isn't pretty but until it needs to be more
                            # complex, this works.
                            elem.keyword_line_position_configs[key].split(":")[0],
                            elem.keyword_line_position_configs[key].endswith("strict"),
                            "attached" in elem.keyword_line_position_configs[key],
                        )
                    )
                    break
            # If we find the start, but not the end, it's not a problem, but
            # we won't be rebreaking this span. This is important so that we
            # don't rebreak part of something without the context of what's
            # in the rest of it. We continue without adding it to the buffer.
    return spans


def rebreak_sequence(
    elements: ReflowSequenceType,
    root_segment: BaseSegment,
    indent_unit: str = "space",
    tab_space_size: int = 4,
) -> tuple[ReflowSequenceType, list[LintResult]]:
    """Reflow line breaks within a sequence.

    Initially this only _moves_ existing segments
    around line breaks (e.g. for operators and commas),
    but eventually this method should also handle line
    length considerations too.

    This intentionally does *not* handle indentation,
    as the existing indents are assumed to be correct.
    """
    lint_results: list[LintResult] = []
    fixes: list[LintFix] = []
    elem_buff: ReflowSequenceType = elements.copy()

    # Given a sequence we should identify the objects which
    # make sense to rebreak. That includes any raws with config,
    # but also and parent segments which have config and we can
    # find both ends for. Given those spans, we then need to find
    # the points either side of them and then the blocks either
    # side to respace them at the same time.

    # 1. First find appropriate spans.
    spans = identify_rebreak_spans(elem_buff, root_segment)

    # The spans give us the edges of operators, but for line positioning we need
    # to handle comments differently. There are two other important points:
    # 1. The next newline outward before code (but passing over comments).
    # 2. The point before the next _code_ segment (ditto comments).
    locations: list[_RebreakLocation] = []
    for span in spans:
        try:
            locations.append(_RebreakLocation.from_span(span, elem_buff))
        # If we try and create a location from an incomplete span (i.e. one
        # where we're unable to find the next newline effectively), then
        # we'll get an exception. If we do - skip that one - we won't be
        # able to effectively work with it even if we could construct it.
        except UnboundLocalError:
            pass

    # Handle each span:
    for loc in locations:
        reflow_logger.debug(
            "Handing Rebreak Span (%r: %s): %r",
            loc.line_position,
            loc.target,
            "".join(
                elem.raw
                for elem in elem_buff[
                    loc.prev.pre_code_pt_idx - 1 : loc.next.pre_code_pt_idx + 2
                ]
            ),
        )

        if loc.has_inappropriate_newlines(elem_buff, strict=loc.strict):
            continue

        if loc.has_templated_newline(elem_buff):
            continue

        # Points and blocks either side are just offsets from the indices.
        prev_point = cast(ReflowPoint, elem_buff[loc.prev.adj_pt_idx])
        next_point = cast(ReflowPoint, elem_buff[loc.next.adj_pt_idx])

        # So we know we have a preference, is it ok?
        if loc.line_position == "leading":
            if elem_buff[loc.prev.newline_pt_idx].num_newlines():
                # For leading:attached, also check there's no newline after.
                # An operator on its own line (newlines on both sides) must be
                # moved to be attached to the following token.
                if (
                    not loc.attached
                    or not elem_buff[loc.next.newline_pt_idx].num_newlines()
                ):
                    # We're good. It's already leading.
                    continue

            # Generate the text for any issues.
            pretty_name = loc.pretty_target_name()
            if loc.strict and not elem_buff[loc.next.newline_pt_idx].num_newlines():
                # Strict and mid-line (no newline on either side).
                desc = f"{pretty_name.capitalize()} should always start a new line."
            elif loc.attached and elem_buff[loc.prev.newline_pt_idx].num_newlines():
                # Standalone + leading:attached: operator is on its own line but
                # must be directly attached to the following token.
                desc = (
                    f"Found standalone {pretty_name}. Expected leading and "
                    "attached to the following token."
                )
            else:
                desc = (
                    f"Found trailing {pretty_name}. Expected only leading "
                    "near line breaks."
                )

            # Strict mid-line case: the target has no newline on either side
            # (only reachable when `strict` is set). There's nothing to "move"
            # past, so we simply insert a newline _before_ the target so it
            # leads the following line.
            if not elem_buff[loc.next.newline_pt_idx].num_newlines():
                reflow_logger.debug("  Leading Strict Insert Case")
                new_results, prev_point = prev_point.indent_to(
                    deduce_line_indent(loc.target.raw_segments[0], root_segment),
                    before=loc.target,
                )
                # Update the point in the buffer
                elem_buff[loc.prev.adj_pt_idx] = prev_point
            # Is it the simple case with no comments between the
            # old and new desired locations and only a single following
            # whitespace?
            elif (
                loc.next.adj_pt_idx == loc.next.pre_code_pt_idx
                and elem_buff[loc.next.newline_pt_idx].num_newlines() == 1
            ):
                reflow_logger.debug("  Trailing Easy Case")
                # Simple case. No comments.
                # Strip newlines from the next point. Apply the indent to
                # the previous point.
                new_results, prev_point = prev_point.indent_to(
                    next_point.get_indent() or "", before=loc.target
                )
                new_results, next_point = next_point.respace_point(
                    cast(ReflowBlock, elem_buff[loc.next.adj_pt_idx - 1]),
                    cast(ReflowBlock, elem_buff[loc.next.adj_pt_idx + 1]),
                    root_segment=root_segment,
                    lint_results=new_results,
                    strip_newlines=True,
                    # The target now starts its line.
                    prev_starts_line=True,
                    indent_unit=indent_unit,
                    tab_space_size=tab_space_size,
                )

                # Update the points in the buffer
                elem_buff[loc.prev.adj_pt_idx] = prev_point
                elem_buff[loc.next.adj_pt_idx] = next_point
            else:
                reflow_logger.debug("  Trailing Tricky Case")
                # Otherwise we've got a tricky scenario where there are comments
                # to negotiate around. In this case, we _move the target_
                # rather than just adjusting the whitespace.

                try:
                    # Delete the existing position of the target, and
                    # the _preceding_ point.
                    fixes.append(LintFix.delete(loc.target))
                    for seg in elem_buff[loc.prev.adj_pt_idx].segments:
                        if not seg.is_type("dedent"):
                            fixes.append(LintFix.delete(seg))

                    # We always reinsert after the first point, but respace
                    # the inserted point to ensure it's the right size given
                    # configs.
                    new_results, new_point = ReflowPoint(()).respace_point(
                        cast(ReflowBlock, elem_buff[loc.next.adj_pt_idx - 1]),
                        cast(ReflowBlock, elem_buff[loc.next.pre_code_pt_idx + 1]),
                        root_segment=root_segment,
                        lint_results=[],
                        anchor_on="after",
                        prev_starts_line=True,
                        indent_unit=indent_unit,
                        tab_space_size=tab_space_size,
                    )

                    create_anchor = first_create_anchor(
                        elem_buff,
                        range(loc.next.pre_code_pt_idx, loc.next.adj_pt_idx - 1, -1),
                    )[-1]

                    fixes.append(
                        LintFix.create_after(
                            create_anchor,
                            [loc.target],
                        )
                    )

                    elem_buff = (
                        elem_buff[: loc.prev.adj_pt_idx]
                        + elem_buff[loc.next.adj_pt_idx : loc.next.pre_code_pt_idx + 1]
                        + elem_buff[
                            loc.prev.adj_pt_idx + 1 : loc.next.adj_pt_idx
                        ]  # the target
                        + [new_point]
                        + elem_buff[loc.next.pre_code_pt_idx + 1 :]
                    )
                except NotImplementedError:  # pragma: no cover
                    # If we can't find an anchor for creation, skip this location.
                    # This can happen in edge cases where the element buffer doesn't
                    # contain suitable segments to anchor against.
                    reflow_logger.debug(
                        "    ! Skipping trailing tricky case - cannot find anchor."
                    )
                    continue

        elif loc.line_position == "trailing":
            if elem_buff[loc.next.newline_pt_idx].num_newlines():
                # For trailing:attached, also check there's no newline before.
                # An operator on its own line (newlines on both sides) must be
                # moved to the end of the previous line.
                if (
                    not loc.attached
                    or not elem_buff[loc.prev.newline_pt_idx].num_newlines()
                ):
                    # We're good, it's already trailing.
                    continue

            # Generate the text for any issues.
            pretty_name = loc.pretty_target_name()
            if loc.strict and not elem_buff[loc.prev.newline_pt_idx].num_newlines():
                # Strict and mid-line (no newline on either side).
                desc = (
                    f"{pretty_name.capitalize()} should always be at the end of a line."
                )
            elif loc.attached and elem_buff[loc.next.newline_pt_idx].num_newlines():
                # Standalone + trailing:attached: operator is on its own line but
                # must be directly attached to the preceding token.
                desc = (
                    f"Found standalone {pretty_name}. Expected trailing and "
                    "attached to the preceding token."
                )
            else:
                desc = (
                    f"Found leading {pretty_name}. Expected only trailing "
                    "near line breaks."
                )

            # Strict mid-line case: the target has no newline on either side
            # (only reachable when `strict` is set). There's nothing to "move"
            # past, so we simply insert a newline _after_ the target so it
            # trails the current line.
            if not elem_buff[loc.prev.newline_pt_idx].num_newlines():
                reflow_logger.debug("  Trailing Strict Insert Case")
                new_results, next_point = next_point.indent_to(
                    deduce_line_indent(loc.target.raw_segments[-1], root_segment),
                    after=loc.target,
                )
                # Update the point in the buffer
                elem_buff[loc.next.adj_pt_idx] = next_point
            # Is it the simple case with no comments between the
            # old and new desired locations and only one previous newline?
            elif (
                loc.prev.adj_pt_idx == loc.prev.pre_code_pt_idx
                and elem_buff[loc.prev.newline_pt_idx].num_newlines() == 1
            ):
                reflow_logger.debug("  Leading Easy Case")
                # Transfer the indent only when inserting a line break.
                # After a standalone target the next line has its own indent.
                new_results = []
                if not next_point.num_newlines():
                    new_results, next_point = next_point.indent_to(
                        prev_point.get_indent() or "", after=loc.target
                    )
                new_results, prev_point = prev_point.respace_point(
                    cast(ReflowBlock, elem_buff[loc.prev.adj_pt_idx - 1]),
                    cast(ReflowBlock, elem_buff[loc.prev.adj_pt_idx + 1]),
                    root_segment=root_segment,
                    lint_results=new_results,
                    strip_newlines=True,
                    indent_unit=indent_unit,
                    tab_space_size=tab_space_size,
                )

                # Update the points in the buffer
                elem_buff[loc.prev.adj_pt_idx] = prev_point
                elem_buff[loc.next.adj_pt_idx] = next_point
            else:
                reflow_logger.debug("  Leading Tricky Case")
                # Otherwise we've got a tricky scenario where there are comments
                # to negotiate around. In this case, we _move the target_
                # rather than just adjusting the whitespace.

                try:
                    # Delete the existing position of the target, and
                    # the _following_ point.
                    fixes.append(LintFix.delete(loc.target))
                    for seg in elem_buff[loc.next.adj_pt_idx].segments:
                        fixes.append(LintFix.delete(seg))

                    # We always reinsert before the first point, but respace
                    # the inserted point to ensure it's the right size given
                    # configs.
                    new_results, new_point = ReflowPoint(()).respace_point(
                        cast(ReflowBlock, elem_buff[loc.prev.pre_code_pt_idx - 1]),
                        cast(ReflowBlock, elem_buff[loc.prev.adj_pt_idx + 1]),
                        root_segment=root_segment,
                        lint_results=[],
                        anchor_on="before",
                        indent_unit=indent_unit,
                        tab_space_size=tab_space_size,
                    )

                    lead_create_anchor = first_create_anchor(
                        elem_buff,
                        range(loc.prev.pre_code_pt_idx, loc.prev.adj_pt_idx + 1),
                    )

                    # Attempt to skip dedent elements on reinsertion.
                    # These are typically found at the end of segments, but we
                    # don't want to include the reinserted segment as part of
                    # prior code segment's parent segment.
                    prev_code_anchor = next(
                        (
                            prev_code_segment
                            for prev_code_segment in lead_create_anchor
                            if not prev_code_segment.is_type("dedent")
                        ),
                        None,
                    )

                    if prev_code_anchor:
                        fixes.append(
                            LintFix.create_before(
                                prev_code_anchor,
                                [loc.target],
                            )
                        )
                    else:
                        # All segments were dedents, append to the end instead.
                        fixes.append(
                            LintFix.create_after(
                                lead_create_anchor[-1],
                                [loc.target],
                            )
                        )

                    elem_buff = (
                        elem_buff[: loc.prev.pre_code_pt_idx]
                        + [new_point]
                        + elem_buff[
                            loc.prev.adj_pt_idx + 1 : loc.next.adj_pt_idx
                        ]  # the target
                        + elem_buff[loc.prev.pre_code_pt_idx : loc.prev.adj_pt_idx + 1]
                        + elem_buff[loc.next.adj_pt_idx + 1 :]
                    )
                except NotImplementedError:  # pragma: no cover
                    # If we can't find an anchor for creation, skip this location.
                    # This can happen in edge cases where the element buffer doesn't
                    # contain suitable segments to anchor against.
                    reflow_logger.debug(
                        "    ! Skipping leading tricky case - cannot find anchor."
                    )
                    continue

        elif loc.line_position == "alone":
            # If we get here we can assume that the element is currently
            # either leading or trailing and needs to be moved onto its
            # own line.

            # Generate the text for any issues.
            pretty_name = loc.pretty_target_name()
            desc = (
                f"{pretty_name.capitalize()}s should always have a line break "
                "both before and after."
            )

            # First handle the following newlines first (easy).
            if not elem_buff[loc.next.newline_pt_idx].num_newlines():
                reflow_logger.debug("  Found missing newline after in alone case")
                new_results, next_point = next_point.indent_to(
                    deduce_line_indent(loc.target.raw_segments[-1], root_segment),
                    after=loc.target,
                )
                # Update the point in the buffer
                elem_buff[loc.next.adj_pt_idx] = next_point

            # Then handle newlines before. (hoisting past comments if needed).
            if not elem_buff[loc.prev.adj_pt_idx].num_newlines():
                reflow_logger.debug("  Found missing newline before in alone case")
                # NOTE: In the case that there are comments _after_ the
                # target, they will be moved with it. This might break things
                # but there isn't an unambiguous way to do this, because we
                # can't be sure what the comments are referring to.
                # Given that, we take the simple option.
                new_results, prev_point = prev_point.indent_to(
                    deduce_line_indent(loc.target.raw_segments[0], root_segment),
                    before=loc.target,
                )
                # Update the point in the buffer
                elem_buff[loc.prev.adj_pt_idx] = prev_point

        else:
            raise NotImplementedError(  # pragma: no cover
                f"Unexpected line_position config: {loc.line_position}"
            )

        # Consolidate results and consume fix buffer
        lint_results.append(
            LintResult(
                loc.target,
                fixes=fixes_from_results(new_results) + fixes,
                description=desc,
            )
        )
        fixes = []

    return elem_buff, lint_results


def rebreak_keywords_sequence(
    elements: ReflowSequenceType,
    root_segment: BaseSegment,
    indent_unit: str = "space",
    tab_space_size: int = 4,
) -> tuple[ReflowSequenceType, list[LintResult]]:
    """Reflow line breaks within a sequence.

    Initially this only _moves_ existing segments
    around line breaks (e.g. for operators and commas),
    but eventually this method should also handle line
    length considerations too.

    This intentionally does *not* handle indentation,
    as the existing indents are assumed to be correct.
    """
    lint_results: list[LintResult] = []
    fixes: list[LintFix] = []
    elem_buff: ReflowSequenceType = elements.copy()

    # Given a sequence we should identify the objects which
    # make sense to rebreak. That includes any raws with config,
    # but also and parent segments which have config and we can
    # find both ends for. Given those spans, we then need to find
    # the points either side of them and then the blocks either
    # side to respace them at the same time.

    # 1. First find appropriate spans.
    spans = identify_keyword_rebreak_spans(elem_buff)

    # The spans give us the edges of operators, but for line positioning we need
    # to handle comments differently. There are two other important points:
    # 1. The next newline outward before code (but passing over comments).
    # 2. The point before the next _code_ segment (ditto comments).
    locations: list[_RebreakLocation] = []
    for span in spans:
        try:
            locations.append(_RebreakLocation.from_span(span, elem_buff))
        # If we try and create a location from an incomplete span (i.e. one
        # where we're unable to find the next newline effectively), then
        # we'll get an exception. If we do - skip that one - we won't be
        # able to effectively work with it even if we could construct it.
        # This would be unlikely to happen when breaking on only keywords,
        # but was left in that unlikely event.
        except UnboundLocalError:  # pragma: no cover
            pass

    # Handle each span:
    for loc in locations:
        reflow_logger.debug(
            "Handing Rebreak Span (%r: %s): %r",
            loc.line_position,
            loc.target,
            "".join(
                elem.raw
                for elem in elem_buff[
                    loc.prev.pre_code_pt_idx - 1 : loc.next.pre_code_pt_idx + 2
                ]
            ),
        )

        if loc.has_inappropriate_newlines(elem_buff, True):
            continue

        if loc.has_templated_newline(elem_buff):
            continue

        # Points and blocks either side are just offsets from the indices.
        prev_point = cast(ReflowPoint, elem_buff[loc.prev.adj_pt_idx])
        next_point = cast(ReflowPoint, elem_buff[loc.next.adj_pt_idx])

        # So we know we have a preference, is it ok?
        if loc.line_position == "leading":
            if elem_buff[loc.prev.newline_pt_idx].num_newlines():
                # For leading:attached, also check there's no newline after.
                if (
                    not loc.attached
                    or not elem_buff[loc.next.newline_pt_idx].num_newlines()
                ):
                    # We're good. It's already leading.
                    continue

            # Generate the text for any issues.
            pretty_name = loc.pretty_target_name()
            desc = f"The {pretty_name} should always start a new line."

            # Is it the simple case with no comments between the
            # old and new desired locations and only a single following
            # whitespace?
            reflow_logger.debug("  Trailing Easy Case")
            # Strip newlines from the next point. Apply the indent to
            # the previous point.
            new_results, prev_point = prev_point.indent_to(
                next_point.get_indent() or "",
                before=elem_buff[loc.prev.adj_pt_idx + 1].segments[0],
            )
            new_results, next_point = next_point.respace_point(
                cast(ReflowBlock, elem_buff[loc.next.adj_pt_idx - 1]),
                cast(ReflowBlock, elem_buff[loc.next.adj_pt_idx + 1]),
                root_segment=root_segment,
                lint_results=new_results,
                strip_newlines=True,
                indent_unit=indent_unit,
                tab_space_size=tab_space_size,
            )

            # Update the points in the buffer
            elem_buff[loc.prev.adj_pt_idx] = prev_point
            elem_buff[loc.next.adj_pt_idx] = next_point

        elif loc.line_position == "trailing":
            if elem_buff[loc.next.newline_pt_idx].num_newlines():
                # For trailing:attached, also check there's no newline before.
                if (
                    not loc.attached
                    or not elem_buff[loc.prev.newline_pt_idx].num_newlines()
                ):
                    # We're good, it's already trailing.
                    continue

            # Generate the text for any issues.
            pretty_name = loc.pretty_target_name()
            desc = f"The {pretty_name} should always be at the end of a line."

            # Is it the simple case with no comments between the
            # old and new desired locations and only one previous newline?
            reflow_logger.debug("  Leading Easy Case")
            # Simple case. No comments.
            # Strip newlines from the previous point. Apply the indent
            # to the next point.
            new_results, next_point = next_point.indent_to(
                prev_point.get_indent() or "",
                after=elem_buff[loc.next.adj_pt_idx - 1].segments[-1],
            )
            new_results, prev_point = prev_point.respace_point(
                cast(ReflowBlock, elem_buff[loc.prev.adj_pt_idx - 1]),
                cast(ReflowBlock, elem_buff[loc.prev.adj_pt_idx + 1]),
                root_segment=root_segment,
                lint_results=new_results,
                strip_newlines=True,
                indent_unit=indent_unit,
                tab_space_size=tab_space_size,
            )

            # Update the points in the buffer
            elem_buff[loc.prev.adj_pt_idx] = prev_point
            elem_buff[loc.next.adj_pt_idx] = next_point

        elif loc.line_position == "alone":
            # If we get here we can assume that the element is currently
            # either leading or trailing and needs to be moved onto its
            # own line.

            # Generate the text for any issues.
            pretty_name = loc.pretty_target_name()
            desc = (
                f"The {pretty_name} should always have a line break "
                "both before and after."
            )

            # First handle the following newlines first (easy).
            if not elem_buff[loc.next.newline_pt_idx].num_newlines():
                reflow_logger.debug("  Found missing newline after in alone case")
                new_results, next_point = next_point.indent_to(
                    prev_point.get_indent() or "",
                    after=elem_buff[loc.next.adj_pt_idx - 1].segments[-1],
                )
                # Update the point in the buffer
                elem_buff[loc.next.adj_pt_idx] = next_point

            # Then handle newlines before. (hoisting past comments if needed).
            if not elem_buff[loc.prev.adj_pt_idx].num_newlines():
                reflow_logger.debug("  Found missing newline before in alone case")
                # NOTE: In the case that there are comments _after_ the
                # target, they will be moved with it. This might break things
                # but there isn't an unambiguous way to do this, because we
                # can't be sure what the comments are referring to.
                # Given that, we take the simple option.
                new_results, prev_point = prev_point.indent_to(
                    next_point.get_indent() or "",
                    before=elem_buff[loc.prev.adj_pt_idx + 1].segments[0],
                )
                # Update the point in the buffer
                elem_buff[loc.prev.adj_pt_idx] = prev_point

        else:
            raise NotImplementedError(  # pragma: no cover
                f"Unexpected line_position config: {loc.line_position}"
            )

        # Consolidate results and consume fix buffer
        lint_results.append(
            LintResult(
                loc.target,
                fixes=fixes_from_results(new_results) + fixes,
                description=desc,
            )
        )
        fixes = []

    return elem_buff, lint_results
