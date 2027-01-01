"""Helper utilities for reflow."""

import logging
from collections.abc import Callable, Iterable
from itertools import chain
from typing import Any, Optional

from sqlfluff.core.parser import (
    BaseSegment,
    NewlineSegment,
    RawSegment,
    WhitespaceSegment,
)
from sqlfluff.core.rules import LintFix, LintResult, RuleContext
from sqlfluff.utils.reflow.config import ReflowConfig

# We're in the utils module, but users will expect reflow
# logs to appear in the context of rules. Hence it's a subset
# of the rules logger.
reflow_logger = logging.getLogger("sqlfluff.rules.reflow")


def fixes_from_results(results: Iterable[LintResult]) -> list[LintFix]:
    """Return a list of fixes from an iterable of LintResult."""
    return list(chain.from_iterable(result.fixes for result in results))


def pretty_segment_name(segment: BaseSegment) -> str:
    """Get a nicely formatted name of the segment."""
    if segment.is_type("symbol"):
        # In a symbol reference, show the raw value and type.
        # (With underscores as spaces)
        return segment.get_type().replace("_", " ") + f" {segment.raw!r}"
    elif segment.is_type("keyword"):
        # Reference keywords as keywords.
        return f"{segment.raw!r} keyword"
    else:
        # Reference other segments just by their type.
        # (With underscores as spaces)
        return segment.get_type().replace("_", " ")


def deduce_line_indent(raw_segment: RawSegment, root_segment: BaseSegment) -> str:
    """Given a raw segment, deduce the indent of its line."""
    seg_idx = root_segment.raw_segment_index_by_id(raw_segment)
    indent_seg = None
    # Use range and a lookup here because it's more efficient than slicing
    # as we only need a subset of the long series.
    for idx in range(seg_idx, -1, -1):
        seg = root_segment.raw_segments[idx]
        if seg.is_code:
            indent_seg = None
        elif seg.is_type("whitespace"):
            indent_seg = seg
        elif seg.is_type("newline"):
            break
    reflow_logger.debug("Deduced indent for %s as %s", raw_segment, indent_seg)
    return indent_seg.raw if indent_seg else ""


_RustReflowResult = tuple[int, str, list[tuple[str, int, list[tuple[str, Any]]]], bool]


def eval_rust_reflow_raw(
    rs_tree: Any,
    config: Any,
    rust_fn: Callable[..., Optional[list[_RustReflowResult]]],
    *extra_args: Any,
) -> Optional[list[_RustReflowResult]]:
    """Run a Rust reflow function on ``rs_tree`` using cached ``ReflowConfig``."""
    reflow_config = ReflowConfig.from_fluff_config(config)
    return rust_fn(rs_tree, reflow_config.get_rust_config(), *extra_args)


def eval_rust_reflow(
    context: RuleContext,
    rust_fn: Callable[..., Optional[list[_RustReflowResult]]],
    *extra_args: Any,
) -> Optional[list[LintResult]]:
    """Run a Rust reflow function on ``context.segment._rs_tree`` and materialize results."""
    rs_tree = getattr(context.segment, "_rs_tree", None)
    if rs_tree is None:
        return None  # pragma: no cover
    found = eval_rust_reflow_raw(rs_tree, context.config, rust_fn, *extra_args)
    if found is None:
        return None
    raws = context.segment.raw_segments
    results: list[LintResult] = []
    for anchor_idx, description, raw_fixes, defer_to_fix in found:
        fixes: list[LintFix] = []
        for kind, fix_idx, edits in raw_fixes:
            target = raws[fix_idx]
            edit_segs: list[RawSegment] = []
            for edit_kind, val in edits:
                if edit_kind == "existing":
                    assert isinstance(val, int)
                    edit_segs.append(raws[val])
                elif edit_kind == "edit_target":
                    assert isinstance(val, str)
                    edit_segs.append(target.edit(val))
                elif edit_kind == "whitespace":
                    assert isinstance(val, str)
                    edit_segs.append(WhitespaceSegment(val))
                elif edit_kind == "newline":
                    edit_segs.append(NewlineSegment())
                else:  # pragma: no cover
                    raise ValueError(f"Unknown Rust reflow edit kind: {edit_kind}")
            fixes.append(LintFix(kind, target, edit_segs or None))
        results.append(
            LintResult(
                raws[anchor_idx],
                fixes,
                description=description,
                defer_to_fix=defer_to_fix,
            )
        )
    return results
