"""Optional indent markers for wrapped SELECT column expressions."""

from typing import Optional, TypeVar, cast

from sqlfluff.core.parser.segments import BaseSegment, Dedent, ImplicitIndent

SegmentT = TypeVar("SegmentT", bound=BaseSegment)


def apply_select_contents_indent(
    root: Optional[SegmentT], enabled: bool
) -> Optional[SegmentT]:
    """Insert implicit indents into wrapped select-list expressions.

    The indent is placed after the first code child of the column expression
    so a line-leading marker does not shift the whole column. Alias segments
    keep their own indent.
    """
    if root is None or not enabled:
        return root
    return cast(SegmentT, _rewrite(root))


def _rewrite(segment: BaseSegment) -> BaseSegment:
    """Recursively rewrite select-list elements in ``segment``."""
    if not segment.segments:
        return segment

    new_children = tuple(_rewrite(child) for child in segment.segments)
    if segment.is_type("select_clause_element"):
        new_children = _indent_select_element(new_children)

    # Segment equality ignores inserted meta markers, so compare identity.
    if len(new_children) == len(segment.segments) and all(
        new is old for new, old in zip(new_children, segment.segments)
    ):
        return segment
    rewritten = segment.copy(segments=new_children)
    # The Rust arena still describes the pre-indent tree.
    rewritten._rs_tree = None
    return rewritten


def _indent_select_element(
    children: tuple[BaseSegment, ...],
) -> tuple[BaseSegment, ...]:
    """Add contents indent markers around a non-wildcard select element."""
    content_idx = next(
        (
            idx
            for idx, child in enumerate(children)
            if child.is_code and not child.is_type("alias_expression")
        ),
        None,
    )
    if content_idx is None:
        return children

    content = children[content_idx]
    if content.is_type("wildcard_expression", "wildcard_identifier"):
        return children

    indented = _indent_after_first_code(content)
    if indented is content:
        return children
    return children[:content_idx] + (indented,) + children[content_idx + 1 :]


def _indent_after_first_code(segment: BaseSegment) -> BaseSegment:
    """Wrap ``segment`` so later lines indent relative to its first code child."""
    if not segment.segments:
        return segment

    first_code_idx = next(
        (idx for idx, child in enumerate(segment.segments) if child.is_code),
        None,
    )
    if first_code_idx is None:
        return segment

    first_code = segment.segments[first_code_idx]
    last = segment.segments[-1]
    indent_pos = (
        first_code.pos_marker.end_point_marker() if first_code.pos_marker else None
    )
    dedent_pos = last.pos_marker.end_point_marker() if last.pos_marker else None
    new_children = (
        segment.segments[: first_code_idx + 1]
        + (ImplicitIndent(pos_marker=indent_pos),)
        + segment.segments[first_code_idx + 1 :]
        + (Dedent(pos_marker=dedent_pos),)
    )
    return segment.copy(segments=new_children)
