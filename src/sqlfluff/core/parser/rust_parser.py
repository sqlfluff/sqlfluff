"""Python wrapper for Rust parser that returns BaseSegment trees.

This module provides RustParser, a drop-in replacement for the Python Parser
that uses the Rust implementation under the hood but returns Python BaseSegment
objects for compatibility with the linter infrastructure.

The Rust parser returns a MatchResult that describes what was matched (slices,
classes, inserts) without building the AST. By default,
RsMatchResult.apply_to_python() materializes the Python BaseSegment tree in a
single Rust-driven pass (with SQLFLUFF_RS_NATIVE_AST=0 preserving the legacy
Python convert + MatchResult.apply() path).
"""

import functools
import logging
import os
import time
import weakref
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Optional
from uuid import UUID

from sqlfluff.core.config import FluffConfig
from sqlfluff.core.errors import SQLParseBudgetError, SQLParseError
from sqlfluff.core.parser.context import ParseContext
from sqlfluff.core.parser.markers import PositionMarker
from sqlfluff.core.parser.match_result import MatchResult, _get_point_pos_at_idx
from sqlfluff.core.parser.segments import (
    BaseFileSegment,
    BaseSegment,
    BracketedSegment,
    Dedent,
    EndOfFile,
    ImplicitIndent,
    Indent,
    RawSegment,
    TemplateLoop,
    TemplateSegment,
    UnparsableSegment,
)

if TYPE_CHECKING:  # pragma: no cover
    from sqlfluff.core.dialects.base import Dialect

# Instantiate the parser logger
parser_logger = logging.getLogger("sqlfluff.parser")


@dataclass(slots=True)
class _OpenContainer:
    """In-progress container frame used while replaying an ``RsFixPlan``."""

    old_segment: BaseSegment
    line_no: int
    line_pos: int
    remaining: int
    children: list[BaseSegment] = field(default_factory=list)
    pos_marker: Optional[PositionMarker] = None


def _is_unmodified_copy(edit_seg: BaseSegment, existing_seg: BaseSegment) -> bool:
    """Return True if ``edit_seg`` is an unmodified structural copy of ``existing_seg``.

    ``LintFix.__init__`` recursively calls ``BaseSegment.copy()`` (preserving
    ``uuid``s), while rules like TQ02/TQ04 call ``seg.copy(segments=...)``
    (keeping the parent ``uuid`` with modified descendants). Comparing with
    ``BaseSegment.__eq__`` would short-circuit on matching child ``uuid``s,
    so walk the subtree and verify ``type``, ``uuid``, ``raw``, and structure.
    """
    stack: list[tuple[BaseSegment, BaseSegment]] = [(edit_seg, existing_seg)]
    while stack:
        a, b = stack.pop()
        if a is b:
            continue
        if (
            type(a) is not type(b)
            or a.uuid != b.uuid
            or a.raw != b.raw
            or len(a.segments) != len(b.segments)
        ):
            return False
        if a.segments:
            stack.extend(zip(a.segments, b.segments))
    return True


def _can_edit_anchor(anchor_seg: BaseSegment, edit_seg: BaseSegment) -> bool:
    """Return True if ``edit_seg`` can be materialized via ``anchor_seg.edit(raw)``."""
    if type(edit_seg) is not type(anchor_seg):
        return False
    if edit_seg.class_types != anchor_seg.class_types:
        return False
    if isinstance(anchor_seg, RawSegment) and isinstance(edit_seg, RawSegment):
        return (
            edit_seg.instance_types == anchor_seg.instance_types
            and edit_seg.trim_start == anchor_seg.trim_start
            and edit_seg.trim_chars == anchor_seg.trim_chars
            and edit_seg.quoted_value == anchor_seg.quoted_value
            and edit_seg.escape_replacements == anchor_seg.escape_replacements
            and edit_seg.casefold == anchor_seg.casefold
        )
    return True


_DIALECT_FIX_META_CACHE: "weakref.WeakKeyDictionary[Any, tuple[list[str], list[str]]]" = weakref.WeakKeyDictionary()


def _dialect_fix_metadata(dialect: "Dialect") -> tuple[list[str], list[str]]:
    """Return cached ``(loose_ends, no_match_grammar)`` segment class names."""
    cached = _DIALECT_FIX_META_CACHE.get(dialect)
    if cached is not None:
        return cached
    loose_ends: set[str] = set()
    no_match_grammar: set[str] = set()
    root_cls = dialect.get_root_segment()
    items: list[Any] = [
        *dialect._library.values(),
        root_cls,
        BracketedSegment,
        UnparsableSegment,
    ]
    for item in items:
        if isinstance(item, type) and issubclass(item, BaseSegment):
            if item.can_start_end_non_code:
                loose_ends.add(item.__name__)
            if not hasattr(item, "match_grammar"):
                no_match_grammar.add(item.__name__)
    if isinstance(root_cls, type) and issubclass(root_cls, BaseSegment):
        if root_cls.can_start_end_non_code:
            loose_ends.add("Root")
        if not hasattr(root_cls, "match_grammar"):
            no_match_grammar.add("Root")
    result = (list(loose_ends), list(no_match_grammar))
    _DIALECT_FIX_META_CACHE[dialect] = result
    return result


@dataclass(frozen=True, slots=True)
class ArenaNewLeafMeta:
    """Typed, hashable metadata for inserting a new raw leaf on an unmaterialized arena."""

    segment_class: str
    segment_type: str
    class_type: str
    raw: str
    instance_types: tuple[str, ...]
    class_types: tuple[str, ...]
    is_code: bool
    is_whitespace: bool
    is_comment: bool
    casefold_code: int = 0

    @classmethod
    def from_raw_segment(cls, seg: RawSegment) -> "ArenaNewLeafMeta":
        """Build metadata directly from a template ``RawSegment`` instance."""
        if (
            seg.is_meta
            or seg.source_fixes
            or seg.quoted_value is not None
            or seg.escape_replacements is not None
            or seg.trim_start is not None
            or seg.trim_chars is not None
        ):
            raise ValueError(
                f"Unsupported RawSegment metadata for ArenaNewLeafMeta: {seg!r}"
            )
        if seg.casefold is None:
            cf_code = 0
        elif seg.casefold is str.upper:
            cf_code = 1
        elif seg.casefold is str.lower:
            cf_code = 2
        else:  # pragma: no cover
            raise ValueError(
                f"Unsupported casefold for ArenaNewLeafMeta: {seg.casefold}"
            )
        return cls(
            segment_class=type(seg).__name__,
            segment_type=seg.get_type(),
            class_type=seg.type,
            raw=seg.raw,
            instance_types=tuple(seg.instance_types),
            class_types=tuple(sorted(seg.class_types)),
            is_code=seg.is_code,
            is_whitespace=seg.is_whitespace,
            is_comment=seg.is_comment,
            casefold_code=cf_code,
        )

    def to_wire_tuple(
        self,
    ) -> tuple[str, str, str, str, list[str], list[str], bool, bool, bool, int]:
        """Encode to the Rust ``RsParser.apply_arena_fixes`` new-leaf wire tuple."""
        return (
            self.segment_class,
            self.segment_type,
            self.class_type,
            self.raw,
            list(self.instance_types),
            list(self.class_types),
            self.is_code,
            self.is_whitespace,
            self.is_comment,
            self.casefold_code,
        )


def apply_arena_fixes_rust(
    rs_tree: Any,
    raw_fixes: list[tuple[str, int, list[tuple[str, Any]]]],
    adjust_anchors: bool,
    templated_file: Any,
    config: FluffConfig,
) -> Optional[tuple[Any, str]]:
    """Apply leaf-indexed fixes directly on an unmaterialized ``RsTree``.

    Skips Python ``BaseSegment`` traversal and ``RsFixPlan`` recording,
    returning ``(new_rs_tree, new_raw)`` on success or ``None`` if any fix
    cannot be applied on the arena (caller should fall back to materialized
    fixing).
    """
    if (
        rs_tree is None
        or not raw_fixes
        or not config.rust_parser_enabled()
        or templated_file is None
    ):
        return None
    try:
        from sqlfluffrs import RsFixPlan, RsParser
    except ImportError:  # pragma: no cover
        return None
    if not hasattr(RsParser, "apply_arena_fixes"):
        return None  # pragma: no cover

    from sqlfluff.core.parser.segments import NewlineSegment, WhitespaceSegment

    edit_type_codes = {
        "delete": RsFixPlan.EDIT_TYPE_DELETE,
        "replace": RsFixPlan.EDIT_TYPE_REPLACE,
        "create_before": RsFixPlan.EDIT_TYPE_CREATE_BEFORE,
        "create_after": RsFixPlan.EDIT_TYPE_CREATE_AFTER,
    }

    wire_fixes: list[tuple[int, int, list[tuple[int, int, str]]]] = []
    wire_new_leaves: list[
        tuple[str, str, str, str, list[str], list[str], bool, bool, bool, int]
    ] = []
    new_leaf_indices: dict[ArenaNewLeafMeta, int] = {}

    for edit_type, fix_leaf_idx, edits in raw_fixes:
        edit_code = edit_type_codes.get(edit_type)
        if edit_code is None:
            return None
        specs: list[tuple[int, int, str]] = []
        if edit_type != "delete":
            if not edits:
                return None
            for edit_kind, val in edits:
                if edit_kind == "whitespace":
                    specs.append((RsFixPlan.LEAF_SPEC_WHITESPACE, 0, val))
                elif edit_kind == "newline":
                    specs.append((RsFixPlan.LEAF_SPEC_NEWLINE, 0, ""))
                elif edit_kind == "edit_target":
                    specs.append((RsFixPlan.LEAF_SPEC_EDIT_ANCHOR, fix_leaf_idx, val))
                elif edit_kind == "existing":
                    specs.append((RsFixPlan.LEAF_SPEC_COPY_NODE, val, ""))
                elif edit_kind == "new_leaf":
                    if not isinstance(val, ArenaNewLeafMeta):
                        return None
                    nl_idx = new_leaf_indices.get(val)
                    if nl_idx is None:
                        nl_idx = len(wire_new_leaves)
                        wire_new_leaves.append(val.to_wire_tuple())
                        new_leaf_indices[val] = nl_idx
                    specs.append((RsFixPlan.LEAF_SPEC_NEW_LEAF, nl_idx, ""))
                else:
                    return None
        wire_fixes.append((fix_leaf_idx, edit_code, specs))

    dialect_obj = config.get("dialect_obj")
    loose_ends, no_match_grammar = _dialect_fix_metadata(dialect_obj)
    ws_cls = (
        WhitespaceSegment.__name__,
        WhitespaceSegment.type,
        list(WhitespaceSegment._class_types),
    )
    nl_cls = (
        NewlineSegment.__name__,
        NewlineSegment.type,
        list(NewlineSegment._class_types),
    )
    raw_indent_config = config.get_section("indentation") or {}
    indent_config = (
        {k: bool(v) for k, v in raw_indent_config.items()}
        if raw_indent_config
        else None
    )
    try:
        return RsParser.apply_arena_fixes(
            rs_tree,
            dialect_obj.name,
            templated_file,
            wire_fixes,
            wire_new_leaves,
            adjust_anchors,
            loose_ends,
            no_match_grammar,
            ws_cls,
            nl_cls,
            config.get("max_parse_depth"),
            config.get("max_parse_nodes"),
            indent_config,
        )
    except Exception:
        # Fall back to materialized path on parse-limit RsParseError (so
        # SQLParseError carries the root BaseSegment anchor) or any other
        # unexpected arena-fix error.
        return None


def apply_fixes_rust(
    tree: BaseSegment,
    anchor_info: dict[int, Any],
    templated_file: Any,
    config: FluffConfig,
) -> Optional[tuple[str, Callable[[], BaseSegment]]]:
    """Apply leaf-anchored fixes on ``tree._rs_tree`` in Rust.

    Returns ``(new_raw, materialize)`` on success, where ``materialize()``
    builds the new Python ``BaseSegment`` tree (reusing unchanged subtrees
    and attaching the new ``_rs_tree``). Returns ``None`` if any fix is
    outside the supported leaf-edit subset, fails validation, or ``tree`` has
    no Rust arena — callers should fall back to Python ``apply_fixes()``.
    """
    rs_tree = tree._rs_tree
    if rs_tree is None or not config.rust_parser_enabled() or templated_file is None:
        return None
    try:
        from sqlfluffrs import RsFixPlan, RsParseError, RsParser
    except ImportError:  # pragma: no cover
        return None
    if not hasattr(RsParser, "apply_leaf_fixes"):
        return None  # pragma: no cover

    from sqlfluff.core.parser.segments import NewlineSegment, WhitespaceSegment

    edit_type_codes = {
        "delete": RsFixPlan.EDIT_TYPE_DELETE,
        "replace": RsFixPlan.EDIT_TYPE_REPLACE,
        "create_before": RsFixPlan.EDIT_TYPE_CREATE_BEFORE,
        "create_after": RsFixPlan.EDIT_TYPE_CREATE_AFTER,
    }

    # Index the Python tree in pre-order (matching Arena NodeId indices 1:1).
    segs: list[BaseSegment] = []
    uuid_to_idx: dict[int, int] = {}
    loose_ends: set[str] = set()
    no_match_grammar: set[str] = set()
    seen_classes: set[type[BaseSegment]] = set()
    stack: list[BaseSegment] = [tree]
    while stack:
        seg = stack.pop()
        idx = len(segs)
        segs.append(seg)
        uuid_to_idx[seg.uuid] = idx
        seg_cls = type(seg)
        if seg_cls not in seen_classes:
            seen_classes.add(seg_cls)
            if seg_cls.can_start_end_non_code:
                loose_ends.add(seg_cls.__name__)
            if seg.segments and not hasattr(seg_cls, "match_grammar"):
                no_match_grammar.add(seg_cls.__name__)
        if seg.segments:
            stack.extend(reversed(seg.segments))

    if len(segs) != len(rs_tree):
        return None
    # The Rust arena's root node uses `segment_class = "Root"` (MatchedClass::root).
    if tree.can_start_end_non_code:
        loose_ends.add("Root")

    # Translate standard AnchorEditInfo / LintFix objects into the wire format.
    wire_fixes: list[tuple[int, int, list[tuple[int, int, str]]]] = []
    new_leaves: list[RawSegment] = []
    wire_new_leaves: list[
        tuple[str, str, str, str, list[str], list[str], bool, bool, bool, int]
    ] = []
    for anchor_uuid, info in anchor_info.items():
        anchor_idx = uuid_to_idx.get(anchor_uuid)
        if anchor_idx is None:
            return None
        anchor_seg = segs[anchor_idx]
        for fix in info.fixes:
            if fix.is_just_source_edit():
                return None
            edit_code = edit_type_codes.get(fix.edit_type)
            if edit_code is None:
                return None
            specs: list[tuple[int, int, str]] = []
            if fix.edit_type != "delete":
                if not fix.edit:
                    return None
                for edit_seg in fix.edit:
                    if edit_seg.source_fixes:
                        return None
                    edit_cls = type(edit_seg)
                    if not edit_seg.segments:
                        if edit_cls is WhitespaceSegment:
                            specs.append(
                                (RsFixPlan.LEAF_SPEC_WHITESPACE, 0, edit_seg.raw)
                            )
                            continue
                        if edit_cls is NewlineSegment and edit_seg.raw == "\n":
                            specs.append((RsFixPlan.LEAF_SPEC_NEWLINE, 0, ""))
                            continue
                    existing_idx = uuid_to_idx.get(edit_seg.uuid)
                    if existing_idx is not None:
                        existing_seg = segs[existing_idx]
                        # Existing unmodified leaf or container subtree from the source tree.
                        # `seg.copy()` (ST06/ST09) preserves `uuid` and subtree;
                        # `seg.copy(segments=...)` (TQ02/TQ04) preserves `uuid` but
                        # replaces descendants, so verify recursively.
                        if _is_unmodified_copy(edit_seg, existing_seg):
                            specs.append(
                                (
                                    RsFixPlan.LEAF_SPEC_COPY_NODE,
                                    existing_idx,
                                    "",
                                )
                            )
                            continue
                    if edit_seg.segments:
                        # Brand-new container ASTs fall back to Python.
                        return None
                    if not anchor_seg.segments and _can_edit_anchor(
                        anchor_seg, edit_seg
                    ):
                        specs.append(
                            (RsFixPlan.LEAF_SPEC_EDIT_ANCHOR, anchor_idx, edit_seg.raw)
                        )
                    elif isinstance(edit_seg, RawSegment) and not edit_seg.is_meta:
                        # Any other freshly constructed RawSegment (e.g.
                        # KeywordSegment, IdentifierSegment, LiteralSegment,
                        # SymbolSegment).
                        if (
                            edit_seg.quoted_value is not None
                            or edit_seg.escape_replacements is not None
                            or edit_seg.trim_start is not None
                            or edit_seg.trim_chars is not None
                        ):
                            return None
                        if edit_seg.casefold is None:
                            cf_code = 0
                        elif edit_seg.casefold is str.upper:
                            cf_code = 1
                        elif edit_seg.casefold is str.lower:
                            cf_code = 2
                        else:
                            return None
                        leaf_idx = len(new_leaves)
                        new_leaves.append(edit_seg)
                        wire_new_leaves.append(
                            (
                                edit_cls.__name__,
                                edit_seg.get_type(),
                                edit_seg.type,
                                edit_seg.raw,
                                list(edit_seg.instance_types),
                                list(edit_seg.class_types),
                                edit_seg.is_code,
                                edit_seg.is_whitespace,
                                edit_seg.is_comment,
                                cf_code,
                            )
                        )
                        specs.append((RsFixPlan.LEAF_SPEC_NEW_LEAF, leaf_idx, ""))
                    else:
                        return None
            wire_fixes.append((anchor_idx, edit_code, specs))

    if not wire_fixes:
        return None

    ws_cls = (
        WhitespaceSegment.__name__,
        WhitespaceSegment.type,
        list(WhitespaceSegment._class_types),
    )
    nl_cls = (
        NewlineSegment.__name__,
        NewlineSegment.type,
        list(NewlineSegment._class_types),
    )
    dialect_name = config.get("dialect_obj").name
    raw_indent_config = config.get_section("indentation") or {}
    indent_config = (
        {k: bool(v) for k, v in raw_indent_config.items()}
        if raw_indent_config
        else None
    )
    try:
        plan = RsParser.apply_leaf_fixes(
            rs_tree,
            dialect_name,
            templated_file,
            wire_fixes,
            wire_new_leaves,
            list(loose_ends),
            list(no_match_grammar),
            ws_cls,
            nl_cls,
            config.get("max_parse_depth"),
            config.get("max_parse_nodes"),
            indent_config,
        )
    except RsParseError as err:
        if SQLParseBudgetError.matches(str(err)):
            raise SQLParseBudgetError(str(err), segment=tree) from err
        return None
    if plan is None:
        return None

    new_arena = plan.tree
    new_raw = plan.raw
    ops = plan.ops
    texts = plan.texts
    slices = plan.slices
    marker_file = tree.pos_marker.templated_file if tree.pos_marker else templated_file

    op_reuse_subtree = RsFixPlan.PLAN_OP_REUSE_SUBTREE
    op_reposition_leaf = RsFixPlan.PLAN_OP_REPOSITION_LEAF
    op_edit_leaf = RsFixPlan.PLAN_OP_EDIT_LEAF
    op_new_whitespace = RsFixPlan.PLAN_OP_NEW_WHITESPACE
    op_new_newline = RsFixPlan.PLAN_OP_NEW_NEWLINE
    op_rebuild_container = RsFixPlan.PLAN_OP_REBUILD_CONTAINER
    op_copy_leaf = RsFixPlan.PLAN_OP_COPY_LEAF
    op_new_leaf = RsFixPlan.PLAN_OP_NEW_LEAF
    op_copy_container = RsFixPlan.PLAN_OP_COPY_CONTAINER

    def materialize() -> BaseSegment:
        open_containers: list[_OpenContainer] = []
        result: Optional[BaseSegment] = None
        text_idx = 0
        slice_idx = 0
        ops_it = iter(ops)

        for op, node_idx, child_count, line_no, line_pos in zip(
            ops_it, ops_it, ops_it, ops_it, ops_it
        ):
            if op == op_reuse_subtree:
                new: BaseSegment = segs[node_idx]
            elif op == op_rebuild_container:
                open_containers.append(
                    _OpenContainer(
                        old_segment=segs[node_idx],
                        line_no=line_no,
                        line_pos=line_pos,
                        remaining=child_count,
                    )
                )
                continue
            elif op == op_reposition_leaf:
                old = segs[node_idx]
                assert old.pos_marker
                new = old.copy()
                # Only working_line_no/working_line_pos changed (source and
                # templated slices are unchanged), so bypass RawSegment.__setattr__
                # cache invalidation.
                new.__dict__["pos_marker"] = old.pos_marker.with_working_position(
                    line_no, line_pos
                )
            else:
                pos = PositionMarker(
                    slice(slices[slice_idx], slices[slice_idx + 1]),
                    slice(slices[slice_idx + 2], slices[slice_idx + 3]),
                    marker_file,
                    line_no,
                    line_pos,
                )
                slice_idx += 4
                if op == op_copy_container:
                    open_containers.append(
                        _OpenContainer(
                            old_segment=segs[node_idx],
                            line_no=line_no,
                            line_pos=line_pos,
                            remaining=child_count,
                            pos_marker=pos,
                        )
                    )
                    continue
                if op == op_new_whitespace:
                    new = WhitespaceSegment(texts[text_idx], pos_marker=pos)
                    text_idx += 1
                elif op == op_new_newline:
                    new = NewlineSegment(pos_marker=pos)
                elif op == op_edit_leaf:
                    new = segs[node_idx].edit(texts[text_idx])
                    text_idx += 1
                    new.pos_marker = pos
                elif op == op_copy_leaf:
                    new = segs[node_idx].copy()
                    new.pos_marker = pos
                elif op == op_new_leaf:
                    new = new_leaves[node_idx].copy()
                    new.pos_marker = pos
                else:  # pragma: no cover
                    raise ValueError(f"Unknown arena fix plan opcode: {op}")

            while open_containers:
                top = open_containers[-1]
                top.children.append(new)
                top.remaining -= 1
                if top.remaining:
                    break
                open_containers.pop()
                old_cont = top.old_segment
                if top.pos_marker is not None:
                    new_pos = top.pos_marker
                else:
                    assert old_cont.pos_marker
                    new_pos = old_cont.pos_marker.with_working_position(
                        top.line_no, top.line_pos
                    )
                extra_keys = old_cont.additional_kwargs
                if extra_keys:
                    new = old_cont.__class__(
                        segments=tuple(top.children),
                        pos_marker=new_pos,
                        **{k: getattr(old_cont, k) for k in extra_keys},
                    )
                else:
                    new = old_cont.__class__(
                        segments=tuple(top.children),
                        pos_marker=new_pos,
                    )
            else:
                result = new

        assert result is not None
        result._rs_tree = new_arena
        return result

    return new_raw, materialize


_NO_POSITION = (-1, -1, -1, -1, -1, -1)
# Wire kind codes mirrored by `Arena::from_flat_segments` in `arena.rs`.
_FLAT_KIND_SEGMENT = 0
_FLAT_KIND_RAW = 1
_FLAT_KIND_INDENT = 2
_FLAT_KIND_DEDENT = 3
_FLAT_KIND_PLACEHOLDER = 4
_FLAT_KIND_TEMPLATE_LOOP = 5
_FLAT_KIND_END_OF_FILE = 6
_FLAT_KIND_UNPARSABLE = 7
_META_KINDS = {
    "indent": _FLAT_KIND_INDENT,
    "dedent": _FLAT_KIND_DEDENT,
    "placeholder": _FLAT_KIND_PLACEHOLDER,
    "template_loop": _FLAT_KIND_TEMPLATE_LOOP,
}


def rebuild_rs_tree(tree: BaseSegment, templated_file: Any) -> Any:
    """Build a Rust arena (``RsTree``) from a Python segment tree.

    The Rust parser attaches an arena to the tree it builds, but applying a fix
    replaces that tree with a new Python ``BaseSegment`` tree that has none.
    This flattens ``tree`` in pre-order (with leaves in the exact order of
    ``raw_segments``) and has Rust rebuild an arena directly from it.

    Note: ``RawSegmentKwargs`` (trim/quote/casefold metadata) and
    ``Meta::block_uuid`` are defaulted on rebuilt arenas since current
    Rust-native rules do not read them.

    Returns ``None`` if ``sqlfluffrs`` is unavailable or the tree contains a
    node shape that cannot be represented faithfully.
    """
    try:
        from sqlfluffrs import RsTree
    except ImportError:  # pragma: no cover
        return None
    if not hasattr(RsTree, "from_segments"):
        return None  # pragma: no cover

    kinds: list[int] = []
    # Per node: class table index for container/raw, is_implicit (0/1) for
    # indent/dedent, 0 otherwise.
    class_or_flag: list[int] = []
    # Per node: child count for container/unparsable, instance_types table
    # index for raw, 0 otherwise.
    count_or_instance_idx: list[int] = []
    classes: list[tuple[str, str, list[str]]] = []
    class_idx: dict[type, int] = {}
    instance_types: list[list[str]] = [[]]
    instance_idx: dict[tuple[str, ...], int] = {(): 0}
    texts: list[str] = []
    positions: list[int] = []
    stack: list[BaseSegment] = [tree]

    while stack:
        seg = stack.pop()
        children = seg.segments
        cls = type(seg)
        pos_marker = seg.pos_marker
        if pos_marker is None:
            positions.extend(_NO_POSITION)
        else:
            source, templated = pos_marker.source_slice, pos_marker.templated_slice
            positions.extend(
                (
                    source.start,
                    source.stop,
                    templated.start,
                    templated.stop,
                    pos_marker.working_line_no,
                    pos_marker.working_line_pos,
                )
            )
        if children:
            if isinstance(seg, UnparsableSegment):
                kinds.append(_FLAT_KIND_UNPARSABLE)
                class_or_flag.append(0)
                count_or_instance_idx.append(len(children))
                texts.append(seg._expected)
            else:
                idx = class_idx.get(cls)
                if idx is None:
                    idx = class_idx[cls] = len(classes)
                    classes.append((cls.__name__, cls.type, list(cls._class_types)))
                kinds.append(_FLAT_KIND_SEGMENT)
                class_or_flag.append(idx)
                count_or_instance_idx.append(len(children))
            stack.extend(reversed(children))
            continue
        if seg.is_meta:
            seg_type = seg.type
            if seg_type == "end_of_file":
                kinds.append(_FLAT_KIND_END_OF_FILE)
                class_or_flag.append(0)
            elif seg_type in _META_KINDS:
                kinds.append(_META_KINDS[seg_type])
                class_or_flag.append(1 if getattr(seg, "is_implicit", False) else 0)
                if seg_type == "placeholder":
                    texts.append(seg.source_str)  # type: ignore[attr-defined]
                    texts.append(seg.block_type)  # type: ignore[attr-defined]
            else:
                return None
            count_or_instance_idx.append(0)
        elif not seg.is_type("raw"):
            # A container with no children isn't in `raw_segments`, so the
            # arena's leaves would no longer align 1:1 with Python's.
            return None
        else:
            idx = class_idx.get(cls)
            if idx is None:
                idx = class_idx[cls] = len(classes)
                classes.append((cls.__name__, cls.type, list(cls._class_types)))
            types = tuple(seg.instance_types)  # type: ignore[attr-defined]
            type_idx = instance_idx.get(types)
            if type_idx is None:
                type_idx = instance_idx[types] = len(instance_types)
                instance_types.append(list(types))
            kinds.append(_FLAT_KIND_RAW)
            class_or_flag.append(idx)
            count_or_instance_idx.append(type_idx)
            texts.append(seg.raw)

    try:
        return RsTree.from_segments(
            templated_file,
            kinds,
            class_or_flag,
            count_or_instance_idx,
            classes,
            instance_types,
            texts,
            positions,
        )
    except (TypeError, ValueError):  # pragma: no cover
        return None


# --- Sub-stage parse profiling -------------------------------------------------
# RustParser.parse() is a fast Rust core wrapped in O(nodes) Python work. To find
# out where the time actually goes (Rust parse vs. the Python re-conversion vs.
# building the BaseSegment tree vs. building the Rust arena tree (_rs_tree)),
# the internal stages can be timed individually. The arena is only built,
# and so only timed, when core.use_rust_rules is enabled.
#
# This is OFF by default (zero overhead). Enable it either by setting the
# SQLFLUFF_RS_PROFILE environment variable, or by calling set_profiling(True)
# from tooling (e.g. utils/benchmark_parsing.py). When enabled, the most recent
# parse() call records per-stage wall-clock seconds into _PARSE_PROFILE, readable
# via get_parse_profile().
_PROFILE_ENABLED = bool(os.environ.get("SQLFLUFF_RS_PROFILE"))
_PARSE_PROFILE: dict[str, float] = {}


def set_profiling(enabled: bool) -> None:
    """Enable or disable per-stage parse profiling at runtime."""
    global _PROFILE_ENABLED
    _PROFILE_ENABLED = enabled


def reset_parse_profile() -> None:
    """Clear the accumulated per-stage profile.

    parse() accumulates timings (across rendered variants), so callers reset
    between top-level parses to scope the profile to a single source. The
    benchmark calls this before each timed iteration.
    """
    _PARSE_PROFILE.clear()


def get_parse_profile() -> dict[str, float]:
    """Return per-stage timings (seconds) accumulated since the last reset.

    parse() *accumulates* into this profile (summing across rendered variants,
    e.g. branching Jinja), so it reflects all parse() calls since the last
    reset_parse_profile() rather than just the final one. Only populated when
    profiling is enabled (see set_profiling / the SQLFLUFF_RS_PROFILE env var).
    Keys, in execution order:
        rust_core      - the Rust parse (parse_match_result_from_tokens)
        meta_policy    - selecting optional grammar indentation inserts
        convert        - Python rebuild of the tree as a MatchResult (only
                         present when native AST construction is disabled)
        apply          - building the BaseSegment tree (apply_to_python or
                         MatchResult.apply)
        apply_as_tree  - building the Rust arena tree (_rs_tree); only built (and
                         timed) when core.use_rust_rules is enabled
    """
    return dict(_PARSE_PROFILE)


_KIND_BASE = 0
_KIND_RAW = 1
_KIND_BRACKETED = 2
_KIND_UNPARSABLE = 3
_KIND_CUSTOM = 4

_BASE_FROM_RESULT_FN: Any = getattr(BaseSegment.from_result_segments, "__func__")
_RAW_FROM_RESULT_FN: Any = getattr(RawSegment.from_result_segments, "__func__")
_BRACKETED_FROM_RESULT_FN: Any = getattr(
    BracketedSegment.from_result_segments, "__func__"
)
_BASE_INIT_FN: Any = BaseSegment.__init__
_RAW_INIT_FN: Any = RawSegment.__init__
_BRACKETED_INIT_FN: Any = BracketedSegment.__init__
_OBJ_NEW = object.__new__


_RS_RAW_SEGMENT_KWARGS: frozenset[str] = frozenset(
    (
        "instance_types",
        "trim_chars",
        "casefold",
        "quoted_value",
        "escape_replacements",
    )
)


def _classify_segment_class(cls: type[BaseSegment]) -> int:
    """Classify a segment class for Rust apply_to_python dispatch."""
    if cls is UnparsableSegment:
        return _KIND_UNPARSABLE
    if cls.__new__ is not _OBJ_NEW:
        return _KIND_CUSTOM
    from_res: Any = getattr(cls.from_result_segments, "__func__", None)
    init_fn: Any = cls.__init__
    if (
        from_res is _BRACKETED_FROM_RESULT_FN
        and init_fn is _BRACKETED_INIT_FN
        and cls.__setattr__ is BaseSegment.__setattr__
        and cls.validate_non_code_ends is BaseSegment.validate_non_code_ends
        and cls.set_as_parent is BaseSegment.set_as_parent
        and cls.is_code is BaseSegment.is_code
        and cls._is_code_or_meta is BaseSegment._is_code_or_meta
        and not hasattr(cls, "parse_grammar")
    ):
        return _KIND_BRACKETED
    if (
        from_res is _RAW_FROM_RESULT_FN
        and (
            init_fn is _RAW_INIT_FN
            or (
                init_fn is getattr(cls, "_base_raw_init_fn", None)
                and _RS_RAW_SEGMENT_KWARGS
                <= getattr(cls, "_base_raw_init_kwargs", frozenset())
            )
        )
        and cls.__setattr__ is RawSegment.__setattr__
        and cls.is_code is RawSegment.is_code
        and getattr(cls, "normalize", None) is RawSegment.normalize
        and getattr(cls, "raw", None) is RawSegment.raw
        and getattr(cls, "_get_raw_segment_kwargs", None)
        is RawSegment._get_raw_segment_kwargs
    ):
        return _KIND_RAW
    if (
        from_res is _BASE_FROM_RESULT_FN
        and init_fn is _BASE_INIT_FN
        and cls.__setattr__ is BaseSegment.__setattr__
        and cls.validate_non_code_ends is BaseSegment.validate_non_code_ends
        and cls.set_as_parent is BaseSegment.set_as_parent
        and cls.is_code is BaseSegment.is_code
        and cls._is_code_or_meta is BaseSegment._is_code_or_meta
        and not hasattr(cls, "parse_grammar")
    ):
        return _KIND_BASE
    return _KIND_CUSTOM


# --- Native AST construction --------------------------------------------------
# Materialize BaseSegments directly from RsMatchResult in a single Rust-driven
# pass (RsMatchResult.apply_to_python), skipping the throwaway Python
# MatchResult tree and per-node PyO3 getter crossings.
#
# ON by default. Opt out via SQLFLUFF_RS_NATIVE_AST=0 or set_native_ast(False)
# to fall back to the legacy Python convert + MatchResult.apply path.
_NATIVE_AST_ENABLED = os.environ.get(
    "SQLFLUFF_RS_NATIVE_AST", "1"
).strip().lower() not in (
    "0",
    "false",
    "no",
    "off",
    "",
)


def set_native_ast(enabled: bool) -> None:
    """Enable or disable the fused (native) BaseSegment builder at runtime."""
    global _NATIVE_AST_ENABLED
    _NATIVE_AST_ENABLED = enabled


def get_native_ast() -> bool:
    """Return whether the fused (native) BaseSegment builder is enabled."""
    return _NATIVE_AST_ENABLED


try:
    from sqlfluffrs import (
        MISSING_REF_PREFIX,
        RsMatchResult,
        RsParseError,
        RsParser,
        RsToken,
    )

    _HAS_RUST_PARSER = True

    class RustParser:
        """Parser wrapper that uses Rust implementation but returns BaseSegment.

        This is designed to be a drop-in replacement for the Python Parser class,
        with the same interface but using the faster Rust parser internally.

        Example:
            >>> from sqlfluff.core.parser import RustParser
            >>> parser = RustParser(dialect="ansi")
            >>> segment = parser.parse(tokens, fname="test.sql")
        """

        def __init__(
            self,
            config: Optional["FluffConfig"] = None,
            dialect: Optional[str] = None,
        ) -> None:
            """Initialize the Rust parser with config or dialect.

            Args:
                config: FluffConfig instance (takes precedence over dialect)
                dialect: Dialect name (used if config not provided)

            Raises:
                ValueError: If both config and dialect are provided
            """
            if config and dialect:
                raise ValueError(  # pragma: no cover
                    "RustParser does not support setting both `config` and `dialect`."
                )

            # Use the provided config or create one from the dialect.
            self.config = config or FluffConfig.from_kwargs(dialect=dialect)
            self.RootSegment: type[BaseFileSegment] = self.config.get(
                "dialect_obj"
            ).get_root_segment()

            # Extract indentation config for Conditional grammar evaluation.
            # PYTHON PARITY: ParseContext.from_config coerces every value here
            # with bool(), not just ones already typed as bool - the ini
            # config layer can produce int 1 for a truthy setting like
            # `indented_joins = 1`, and filtering by isinstance(v, bool)
            # would silently drop it instead of coercing it.
            indent_config = self.RootSegment.get_indentation_config(self.config)
            if indent_config:
                indent_config = {k: bool(v) for k, v in indent_config.items()}

            # Max parse depth (DoS mitigation); 0 disables the limit
            max_parse_depth = self.config.get("max_parse_depth")
            max_parse_nodes = self.config.get("max_parse_nodes")
            assert isinstance(max_parse_depth, int)
            assert isinstance(max_parse_nodes, int)
            assert max_parse_depth >= 0
            assert max_parse_nodes >= 0

            # Create the Rust parser
            self._rs_parser = RsParser(
                dialect=self.config.get("dialect"),
                indent_config=indent_config,
                max_parser_iterations=self.config.get("rust_parser_max_iterations")
                or None,
                parser_warn_threshold=self.config.get("rust_parser_warn_threshold")
                or None,
                max_parse_depth=max_parse_depth,
                max_parse_nodes=max_parse_nodes,
            )
            self._segment_class_cache: dict[
                str, Optional[tuple[type[BaseSegment], int, bool, bool, bool]]
            ] = {}

        def parse(
            self,
            segments: tuple["BaseSegment", ...],
            fname: Optional[str] = None,
            parse_statistics: bool = False,
        ) -> Optional["BaseSegment"]:
            """Parse a series of lexed tokens using the Rust parser.

            Materializes the Rust MatchResult tree directly into Python
            BaseSegment instances via apply_to_python() by default, with the
            legacy MatchResult.apply() path available via SQLFLUFF_RS_NATIVE_AST=0.

            Args:
                segments: Tuple of RawSegment objects from the lexer
                fname: Optional filename for error reporting
                parse_statistics: Whether to log parse statistics (not yet implemented)

            Returns:
                BaseSegment tree representing the parsed SQL, or None if empty

            Note:
                The segments parameter contains RawSegment objects that were created
                from RsToken objects using RawSegment.from_rstoken(). To optimize,
                we need to extract the original RsToken objects to pass to the Rust
                parser directly.
            """
            try:
                if not segments:  # pragma: no cover
                    return None

                parse_context = ParseContext.from_config(config=self.config)
                parse_context.seed_parse_nodes(len(segments))

                # Per-stage profiling (no-op unless profiling is enabled).
                # NOTE: parse() runs once per rendered variant, so timings are
                # *accumulated* into _PARSE_PROFILE (see the publish step below)
                # rather than overwritten — branching templates (e.g. Jinja
                # `{% if %}`) parse multiple variants and we want their combined
                # cost, consistent with the linter's total parse time. Callers
                # reset between top-level parses via reset_parse_profile()
                # (the benchmark does this per timed iteration).
                _prof: Optional[dict[str, float]] = {} if _PROFILE_ENABLED else None
                _ts = 0.0

                # PYTHON PARITY: Trim non-code from start (like root_parse)
                _start_idx = 0
                for _start_idx in range(len(segments)):
                    if segments[_start_idx].is_code:
                        break

                # PYTHON PARITY: Trim non-code from end (like root_parse)
                _end_idx = len(segments)
                for _end_idx in range(len(segments), _start_idx - 1, -1):
                    if segments[_end_idx - 1].is_code:
                        break

                if _start_idx == _end_idx:
                    # No code segments - return FileSegment with just non-code
                    parse_context.increment_parse_nodes()
                    return self.RootSegment(segments=segments, fname=fname)

                # Extract the original RsToken objects from the RawSegments
                # PYTHON PARITY: Only parse the code portion (segments[_start_idx:_end_idx])
                # Just like Python's match(segments[:_end_idx], _start_idx, ...)
                tokens = self._extract_tokens_from_segments(
                    segments[_start_idx:_end_idx]
                )

                rs_match = self._parse_match_result(
                    tokens, segments, _start_idx, _end_idx, _prof
                )

                return self._build_eager_tree_from_match(
                    rs_match=rs_match,
                    segments=segments,
                    tokens=tokens,
                    start_idx=_start_idx,
                    end_idx=_end_idx,
                    parse_context=parse_context,
                    fname=fname,
                    parse_statistics=parse_statistics,
                    prof=_prof,
                )
            except SQLParseError as err:
                if err.segment is None:
                    anchor = next((seg for seg in segments if seg.is_code), None)
                    if anchor is not None:
                        err = type(err)(
                            description=err.description,
                            segment=anchor,
                            ignore=err.ignore,
                            fatal=err.fatal,
                            warning=err.warning,
                        )
                raise err

        def _parse_match_result(
            self,
            tokens: list[Any],
            segments: tuple[BaseSegment, ...],
            start_idx: int,
            end_idx: int,
            prof: Optional[dict[str, float]],
        ) -> Any:
            """Run the Rust parser and resolve optional grammar metadata."""
            _ts = 0.0
            panic: Optional[str] = None
            try:
                if prof is not None:
                    _ts = time.perf_counter()
                rs_match = self._rs_parser.parse_match_result_from_tokens(tokens)
            except RsParseError as e:
                # A dangling grammar ref surfaces with the MISSING_REF_PREFIX
                # sentinel. Re-raise via the dialect's own ref() so both
                # engines fail with the same RuntimeError.
                _rs_desc = str(e)
                if _rs_desc.startswith(MISSING_REF_PREFIX):
                    ref_name = _rs_desc[len(MISSING_REF_PREFIX) :]
                    dialect_obj = self.config.get("dialect_obj")
                    # If ref() doesn't raise, the name exists in Python but
                    # was dropped from Rust's codegen tables - a bug.
                    dialect_obj.ref(ref_name)
                    raise RuntimeError(  # pragma: no cover
                        "Grammar refers to {!r} which is registered in "
                        "the {} dialect's Python library but missing "
                        "from its Rust parser tables. This is an "
                        "internal sqlfluff bug; please raise an issue "
                        "on GitHub.".format(ref_name, dialect_obj.name)
                    ) from e
                # Convert Rust parse error to SQLParseError (or SQLParseBudgetError
                # if a parse budget limit was exceeded) with position info.
                err_cls = (
                    SQLParseBudgetError
                    if SQLParseBudgetError.matches(_rs_desc)
                    else SQLParseError
                )
                raise err_cls.from_rs_parse_error(e, segments[start_idx:end_idx]) from e
            # Any other Exception is a bug in sqlfluff, not in the user's SQL.
            except (Exception, KeyboardInterrupt, SystemExit):
                raise
            except BaseException as e:  # noqa: BLE001
                # A Rust panic, e.g. from going over rust_parser_max_iterations,
                # isn't an Exception, so we report it as a parse error. We raise
                # it outside this block so that the panic isn't its __context__:
                # the panic can't be pickled, so the error couldn't leave a
                # worker process.
                panic = str(e)
            else:
                if prof is not None:
                    prof["rust_core"] = time.perf_counter() - _ts
                    _ts = time.perf_counter()
                exclusions = self.RootSegment.get_meta_exclusions(
                    rs_match, segments, self.config, offset=start_idx
                )
                if exclusions:
                    rs_match = rs_match.without_meta_inserts(exclusions)
                if prof is not None:
                    prof["meta_policy"] = time.perf_counter() - _ts
                return rs_match
            if SQLParseBudgetError.matches(panic):
                raise SQLParseBudgetError(panic)
            raise SQLParseError(panic)

        def _build_eager_tree_from_match(
            self,
            rs_match: Any,
            segments: tuple[BaseSegment, ...],
            tokens: list[Any],
            start_idx: int,
            end_idx: int,
            parse_context: ParseContext,
            fname: Optional[str] = None,
            parse_statistics: bool = False,
            prof: Optional[dict[str, float]] = None,
            prebuilt_rs_tree: Optional[Any] = None,
        ) -> BaseSegment:
            """Build an eager Python ``BaseSegment`` tree from an existing ``rs_match``."""
            _ts = 0.0
            code_segments = segments[start_idx:end_idx]
            if _NATIVE_AST_ENABLED:
                if prof is not None:
                    _ts = time.perf_counter()
                _first_pm = code_segments[0].pos_marker if code_segments else None
                _py_template = (
                    _first_pm.templated_file if _first_pm is not None else None
                )
                _matched, _nodes_added = rs_match.apply_to_python(
                    code_segments,
                    tokens,
                    _py_template,
                    PositionMarker,
                    _OBJ_NEW,
                    self._segment_class_cache,
                    self._resolve_segment_class,
                    Indent,
                    ImplicitIndent,
                    Dedent,
                    _get_point_pos_at_idx,
                    SQLParseBudgetError,
                    str.upper,
                    str.lower,
                    parse_context.max_parse_nodes,
                    parse_context.current_parse_nodes,
                )
                if _nodes_added:
                    parse_context.current_parse_nodes += _nodes_added
                if prof is not None:
                    prof["apply"] = time.perf_counter() - _ts
            else:
                if prof is not None:
                    _ts = time.perf_counter()
                match = self._convert_rs_match_result(rs_match, code_segments)
                if prof is not None:
                    prof["convert"] = time.perf_counter() - _ts
                parser_logger.info("Root Match:\n%s", match)

                if prof is not None:
                    _ts = time.perf_counter()
                _matched = match.apply(code_segments, parse_context=parse_context)
                if prof is not None:
                    prof["apply"] = time.perf_counter() - _ts

            _m_start, _m_stop = rs_match.matched_slice
            _match_truthy = _m_stop > _m_start or bool(rs_match.insert_segments)
            matched_stop = start_idx + _m_stop
            _unmatched = segments[matched_stop:end_idx]

            content: tuple[BaseSegment, ...]
            if not _match_truthy:
                parse_context.increment_parse_nodes()
                content = (
                    UnparsableSegment(
                        segments[start_idx:end_idx],
                        expected=str(self.RootSegment.match_grammar),
                    ),
                )
            elif _unmatched:
                _idx = 0
                for idx, seg in enumerate(_unmatched):
                    if seg.is_code:
                        _idx = idx
                        break
                else:  # pragma: no cover
                    _idx = len(_unmatched)
                parse_context.increment_parse_nodes()
                content = (
                    _matched
                    + _unmatched[:_idx]
                    + (
                        UnparsableSegment(
                            _unmatched[_idx:],
                            expected="Nothing else in FileSegment.",
                        ),
                    )
                )
            else:
                content = _matched + _unmatched

            parse_context.increment_parse_nodes()
            result = self.RootSegment(
                segments[:start_idx] + content + segments[end_idx:], fname=fname
            )

            if prebuilt_rs_tree is not None:
                result._rs_tree = prebuilt_rs_tree
            elif self.config.rust_rules_enabled():
                try:
                    leading_tokens = (
                        self._extract_tokens_from_segments(segments[:start_idx])
                        if start_idx
                        else []
                    )
                    trailing_tokens = (
                        self._extract_tokens_from_segments(segments[end_idx:])
                        if end_idx < len(segments)
                        else []
                    )
                    if prof is not None:
                        _ts = time.perf_counter()
                    result._rs_tree = rs_match.apply_as_tree(
                        tokens,
                        leading=leading_tokens,
                        trailing=trailing_tokens,
                    )
                    if prof is not None:
                        prof["apply_as_tree"] = time.perf_counter() - _ts
                except (KeyboardInterrupt, SystemExit):  # pragma: no cover
                    raise
                except BaseException:  # noqa: BLE001  # pragma: no cover
                    parser_logger.warning(
                        f"Unable to apply match result in parse tree for {fname}, falling"
                        " back to Python. Please report this as a bug with the SQL that"
                        " caused it."
                    )
                    result._rs_tree = None
            else:
                result._rs_tree = None

            if prof is not None:
                for _stage, _dur in prof.items():
                    _PARSE_PROFILE[_stage] = _PARSE_PROFILE.get(_stage, 0.0) + _dur

            if parse_statistics:  # pragma: no cover
                print("Warning: parse_statistics not yet implemented for Rust parser")

            return result

        def materialize_rs_tree(
            self,
            rs_tree: Any,
            py_template: Optional[Any],
            fname: Optional[str] = None,
        ) -> BaseSegment:
            """Materialize a full Python ``BaseSegment`` tree from an ``RsTree``."""
            tree: BaseSegment = rs_tree.to_python_segments(
                py_template,
                PositionMarker,
                _OBJ_NEW,
                self._segment_class_cache,
                self._resolve_segment_class,
                Indent,
                ImplicitIndent,
                Dedent,
                EndOfFile,
                TemplateSegment,
                TemplateLoop,
                UnparsableSegment,
                UUID,
                str.upper,
                str.lower,
                fname,
            )
            tree._rs_tree = rs_tree
            return tree

        def parse_lazy(
            self,
            segments: tuple[BaseSegment, ...],
            fname: Optional[str] = None,
            parse_statistics: bool = False,
        ) -> tuple[
            Optional[BaseSegment],
            Optional[Any],
            Optional[Callable[[Any], BaseSegment]],
        ]:
            """Parse into an ``RsTree``, deferring Python ``BaseSegment`` creation.

            When ``core.use_rust_rules`` is enabled and the parse succeeds cleanly
            with no unmatched/unparsable segments, returns
            ``(None, rs_tree, materializer)`` so pure-Rust rules can run without
            paying the Python ``BaseSegment`` construction cost. Otherwise falls
            back to eager materialization (via :meth:`parse` before matching, or
            :meth:`_build_eager_tree_from_match` reusing the computed match) and
            returns ``(tree, tree._rs_tree, None)``.
            """
            if (
                not segments
                or not self.config.rust_rules_enabled()
                or not _NATIVE_AST_ENABLED
                or parse_statistics
            ):
                tree = self.parse(
                    segments, fname=fname, parse_statistics=parse_statistics
                )
                rs_tree = getattr(tree, "_rs_tree", None) if tree is not None else None
                return tree, rs_tree, None

            parse_context = ParseContext.from_config(config=self.config)
            parse_context.seed_parse_nodes(len(segments))
            _prof: Optional[dict[str, float]] = {} if _PROFILE_ENABLED else None
            _ts = 0.0

            _start_idx = 0
            for _start_idx in range(len(segments)):
                if segments[_start_idx].is_code:
                    break

            _end_idx = len(segments)
            for _end_idx in range(len(segments), _start_idx - 1, -1):
                if segments[_end_idx - 1].is_code:
                    break

            if _start_idx == _end_idx:
                parse_context.increment_parse_nodes()
                tree = self.RootSegment(segments=segments, fname=fname)
                tree._rs_tree = None
                return tree, None, None

            tokens = self._extract_tokens_from_segments(segments[_start_idx:_end_idx])
            rs_match = self._parse_match_result(
                tokens, segments, _start_idx, _end_idx, _prof
            )

            _m_start, _m_stop = rs_match.matched_slice
            _match_truthy = _m_stop > _m_start or bool(rs_match.insert_segments)
            matched_stop = _start_idx + _m_stop

            # Only defer BaseSegment construction on clean full-file parses.
            rs_tree = None
            if _match_truthy and _m_start == 0 and matched_stop == _end_idx:
                leading_tokens = (
                    self._extract_tokens_from_segments(segments[:_start_idx])
                    if _start_idx
                    else []
                )
                trailing_tokens = (
                    self._extract_tokens_from_segments(segments[_end_idx:])
                    if _end_idx < len(segments)
                    else []
                )
                try:
                    if _prof is not None:
                        _ts = time.perf_counter()
                    rs_tree = rs_match.apply_as_tree(
                        tokens,
                        leading=leading_tokens,
                        trailing=trailing_tokens,
                    )
                    if _prof is not None:
                        _prof["apply_as_tree"] = time.perf_counter() - _ts
                except (KeyboardInterrupt, SystemExit):  # pragma: no cover
                    raise
                except BaseException:  # noqa: BLE001  # pragma: no cover
                    rs_tree = None

                if rs_tree is not None and not rs_tree.has_unparsable:
                    max_nodes = parse_context.max_parse_nodes
                    if max_nodes > 0 and len(rs_tree) > max_nodes:
                        anchor = next((seg for seg in segments if seg.is_code), None)
                        raise SQLParseBudgetError(
                            f"Maximum parse node count exceeded (limit {max_nodes}). "
                            "This may indicate unusually large SQL or a malicious input.",
                            segment=anchor,
                        )
                    if _prof is not None:
                        for _stage, _dur in _prof.items():
                            _PARSE_PROFILE[_stage] = (
                                _PARSE_PROFILE.get(_stage, 0.0) + _dur
                            )
                    _first_pm = segments[0].pos_marker if segments else None
                    _py_template = (
                        _first_pm.templated_file if _first_pm is not None else None
                    )

                    def _materialize(cur_rs_tree: Any) -> BaseSegment:
                        return self.materialize_rs_tree(
                            cur_rs_tree, _py_template, fname=fname
                        )

                    return None, rs_tree, _materialize

            # Fallback to eager Python materialization, reusing rs_match
            # (and rs_tree if already built) without re-running the Rust parse.
            tree = self._build_eager_tree_from_match(
                rs_match=rs_match,
                segments=segments,
                tokens=tokens,
                start_idx=_start_idx,
                end_idx=_end_idx,
                parse_context=parse_context,
                fname=fname,
                parse_statistics=parse_statistics,
                prof=_prof,
                prebuilt_rs_tree=rs_tree,
            )
            return tree, getattr(tree, "_rs_tree", None), None

        def _resolve_segment_class(
            self, segment_name: str
        ) -> Optional[tuple[type[BaseSegment], int, bool, bool, bool]]:
            """Resolve and classify a segment class by name, caching in dict."""
            cls = self._get_segment_class_by_name(segment_name)
            entry = (
                (
                    cls,
                    _classify_segment_class(cls),
                    bool(cls.can_start_end_non_code),
                    bool(getattr(cls, "_is_code", True)),
                    bool(getattr(cls, "is_meta", False)),
                )
                if cls is not None
                else None
            )
            self._segment_class_cache[segment_name] = entry
            return entry

        @functools.lru_cache(maxsize=128)
        def _get_segment_class_by_name(
            self, segment_name: str
        ) -> Optional[type[BaseSegment]]:
            """Get a segment class by its exact class name from the dialect.

            Args:
                segment_name: The segment CLASS name (e.g., "AsAliasOperatorSegment")

            Returns:
                The segment class, or None if not found or is a grammar

            Note:
                Results are cached per parser instance since dialect is fixed.
            """
            if segment_name == "Root":
                return self.RootSegment
            if segment_name == "UnparsableSegment":
                return UnparsableSegment

            # Get the item from the dialect library
            dialect: Dialect = self.config.get("dialect_obj")
            item = dialect.get_segment(segment_name)

            # Verify it's a valid segment class (not a grammar element)
            if (
                item is not None
                and isinstance(item, type)
                and issubclass(item, BaseSegment)
            ):
                return item

            # Not a valid segment class - return None for grammar names
            return None  # pragma: no cover

        def _rs_match_fields(
            self, rs_match: "RsMatchResult"
        ) -> tuple[
            Optional[type["BaseSegment"]],
            dict[str, Any],
            tuple[tuple[int, type], ...],
        ]:
            """Extract (matched_class, segment_kwargs, insert_segments) from a match.

            Used by the legacy _convert_rs_match_result (MatchResult) path.
            """
            # Determine matched_class. The Rust parser includes the actual Python
            # class names (from codegen) in matched_class, so we use them directly.
            matched_class: Optional[type["BaseSegment"]] = (
                self._get_segment_class_by_name(rs_match.matched_class)
                if rs_match.matched_class
                else None
            )

            # Build segment_kwargs - optimize by checking first if we need any
            segment_kwargs: dict[str, Any] = {}
            if rs_match.instance_types:
                segment_kwargs["instance_types"] = tuple(rs_match.instance_types)

            # Copy over any segment_kwargs from Rust
            # (e.g., "expected" for UnparsableSegment)
            if rs_match.segment_kwargs:
                segment_kwargs.update(rs_match.segment_kwargs)

            # Set trim_chars from the match result if available
            if rs_match.trim_chars:
                segment_kwargs["trim_chars"] = tuple(rs_match.trim_chars)

            # Set casefold from the match result if available
            if rs_match.casefold:
                if rs_match.casefold == "upper":
                    segment_kwargs["casefold"] = str.upper
                elif rs_match.casefold == "lower":
                    segment_kwargs["casefold"] = str.lower

            # Set quoted_value and escape_replacements for normalization
            if rs_match.quoted_value:  # pragma: no cover
                segment_kwargs["quoted_value"] = rs_match.quoted_value
            if rs_match.escape_replacements:  # pragma: no cover
                segment_kwargs["escape_replacements"] = rs_match.escape_replacements

            # Extract insert_segments (Indent/Dedent meta segments).
            # rs_match.insert_segments contains (idx, seg_type, is_implicit) tuples;
            # these are pre-flattened on the Rust side.
            insert_segments: tuple[tuple[int, type], ...] = ()
            if rs_match.insert_segments:
                insert_segments = tuple(
                    (
                        idx,
                        (
                            ImplicitIndent
                            if (seg_type == "indent" and is_implicit)
                            else (Indent if seg_type == "indent" else Dedent)
                        ),
                    )
                    for idx, seg_type, is_implicit in rs_match.insert_segments
                )

            return matched_class, segment_kwargs, insert_segments

        def _convert_rs_match_result(
            self,
            rs_match: "RsMatchResult",
            segments: tuple["BaseSegment", ...],
            depth: int = 0,
        ) -> MatchResult:
            """Convert Rust MatchResult to Python MatchResult.

            Args:
                rs_match: RsMatchResult from Rust parser
                segments: Segment array for error reporting
                depth: Current recursion depth for debugging

            Returns:
                Python MatchResult with equivalent structure

            """
            start, stop = rs_match.matched_slice
            matched_class, segment_kwargs, insert_segments = self._rs_match_fields(
                rs_match
            )

            # Convert child matches recursively
            # Note: Transparent grammar nodes are now flattened on the Rust side,
            # so we don't need to do it here anymore
            #
            # NOTE: Keep this a plain loop rather than a generator expression:
            # a genexpr would add its own stack frame per nesting level on top
            # of this recursive call, which halves the safe recursion depth.
            child_matches_list = []
            for child in rs_match.child_matches:
                child_matches_list.append(
                    self._convert_rs_match_result(child, segments, depth + 1)
                )
            child_matches = tuple(child_matches_list)

            return MatchResult(
                matched_slice=slice(start, stop),
                matched_class=matched_class,
                child_matches=child_matches,
                segment_kwargs=segment_kwargs,
                insert_segments=insert_segments,
            )

        @staticmethod
        def _template_segment_to_rstoken(segment: TemplateSegment) -> "RsToken":
            """Convert a Python TemplateSegment to a Rust RsToken.

            Creates a template placeholder token with the segment's metadata.
            This allows the Rust parser to handle templated SQL (Jinja, dbt, etc.).

            Args:
                segment: Python TemplateSegment from the lexer

            Returns:
                RsToken representing a template placeholder
            """
            # Extract position marker data
            pm = segment.pos_marker
            source_slice = (pm.source_slice.start, pm.source_slice.stop)
            templated_slice = (pm.templated_slice.start, pm.templated_slice.stop)
            templated_file = pm.templated_file

            # Convert block_uuid to hex string if present
            block_uuid_str = segment.block_uuid.hex if segment.block_uuid else None

            # Create template placeholder token using Rust constructor
            return RsToken.template_placeholder_from_slice(
                source_slice=source_slice,
                templated_slice=templated_slice,
                block_type=segment.block_type,
                _source_str=segment.source_str,  # Passed for API compatibility
                block_uuid=block_uuid_str,
                templated_file=templated_file,
            )

        def _extract_tokens_from_segments(
            self, segments: tuple["BaseSegment", ...]
        ) -> list["RsToken"]:
            """Extract RsToken objects from RawSegments.

            This extracts the cached _rstoken attribute from segments that came from
            the Rust lexer, or converts TemplateSegments to template placeholder tokens.

            Args:
                segments: Tuple of BaseSegment objects

            Returns:
                List of RsToken objects (or compatible token objects)
            """
            tokens = []
            for segment in segments:
                # Check if segment has _rstoken attribute (cached original token)
                if hasattr(segment, "_rstoken"):
                    tokens.append(segment._rstoken)
                elif isinstance(segment, TemplateSegment):
                    # Template segment - create template placeholder token
                    tokens.append(self._template_segment_to_rstoken(segment))
                else:  # pragma: no cover
                    # Cannot reconstruct RsToken from Python segment
                    raise ValueError(
                        f"Cannot extract RsToken from segment {segment!r}. "
                        f"Unsupported segment type: {type(segment).__name__}."
                    )

            return tokens

except ImportError:
    RustParser = None  # type: ignore[assignment, misc]
    _HAS_RUST_PARSER = False
