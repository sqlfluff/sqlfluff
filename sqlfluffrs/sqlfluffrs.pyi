from typing import TYPE_CHECKING, Any, Dict, List, Optional, Tuple, Union
from uuid import UUID

if TYPE_CHECKING:
    from sqlfluff.core.config import FluffConfig
    from sqlfluff.core.parser.lexer import StringLexer
    from sqlfluff.core.parser.segments import SourceFix
    from sqlfluff.core.templaters import TemplatedFile

SerializedObject = dict[str, Union[str, int, bool, list["SerializedObject"]]]
TupleSerialisedSegment = tuple[str, Union[str, tuple["TupleSerialisedSegment", ...]]]

class Slice: ...

class RsRawFileSlice:
    raw: str
    slice_type: str
    source_idx: int
    block_idx: int
    tag: Optional[str]

class RsTemplatedFileSlice:
    slice_type: str
    source_slice: Slice
    templated_slice: Slice

class RsTemplatedFile:
    source_str: str
    fname: str
    templated_str: str
    sliced_file: List[RsTemplatedFileSlice]
    raw_sliced: List[RsRawFileSlice]

class RsPositionMarker:
    source_slice: slice
    templated_slice: slice
    templated_file: RsTemplatedFile
    working_line_no: int
    working_line_pos: int

    def working_visual_column(self, tab_space_size: int = 4) -> int: ...
    def working_loc_after(self, raw: str) -> tuple[int, int]: ...

class RsToken:
    raw: str
    pos_marker: RsPositionMarker
    type: str
    uuid: Optional[int]
    source_fixes: Optional[list["SourceFix"]]

    def raw_trimmed(self) -> str: ...
    @property
    def is_templated(self) -> bool: ...
    @property
    def is_code(self) -> bool: ...
    @property
    def is_meta(self) -> bool: ...
    @property
    def source_str(self) -> str: ...
    @property
    def block_type(self) -> str: ...
    @property
    def block_uuid(self) -> Optional[UUID]: ...
    @property
    def cache_key(self) -> str: ...
    @property
    def trim_start(self) -> Optional[tuple[str]]: ...
    @property
    def trim_chars(self) -> Optional[tuple[str]]: ...
    @property
    def quoted_value(self) -> Optional[tuple[str, int | str]]: ...
    @property
    def escape_replacements(self) -> Optional[list[tuple[str, str]]]: ...
    def count_segments(self, raw_only: bool = False) -> int: ...
    def get_type(self) -> str: ...
    def recursive_crawl(
        self,
        seg_type: Tuple[str, ...],
        recurse_into: bool,
        no_recursive_seg_type: Optional[Union[str, List[str]]] = None,
        allow_self: bool = True,
    ) -> List["RsToken"]: ...
    def recursive_crawl_all(self, reverse: bool) -> List["RsToken"]: ...
    @property
    def segments(self) -> List["RsToken"]: ...
    def path_to(self, other: "RsToken") -> List[Any]: ...
    def get_start_loc(self) -> Tuple[int, int]: ...
    def get_end_loc(self) -> Tuple[int, int]: ...
    @property
    def raw_segments(self) -> List["RsToken"]: ...
    def copy(
        self,
        segments: Optional[List["RsToken"]] = None,
        parent: Optional[Any] = None,
        parent_idx: Optional[int] = None,
    ) -> "RsToken": ...
    def edit(
        self,
        raw: Optional[str] = None,
        source_fixes: Optional[List[Any]] = None,
    ) -> "RsToken": ...
    def to_tuple(
        self,
        code_only: Optional[bool] = None,
        show_raw: Optional[bool] = None,
        include_meta: Optional[bool] = None,
    ) -> TupleSerialisedSegment: ...
    def __repr__(self) -> str: ...
    @property
    def instance_types(self) -> List[str]: ...
    @staticmethod
    def template_placeholder_from_slice(
        source_slice: tuple[int, int],
        templated_slice: tuple[int, int],
        block_type: str,
        _source_str: str,
        block_uuid: Optional[str],
        templated_file: "TemplatedFile",
    ) -> "RsToken": ...

class RsNode: ...

class RsSQLLexerError:
    desc: str
    line_no: int
    line_pos: int
    ignore: bool
    warning: bool
    fatal: bool

    def __init__(
        self,
        msg: Optional[str] = None,
        pos: Optional[RsPositionMarker] = None,
        line_no: int = 0,
        line_pos: int = 0,
        ignore: bool = False,
        warning: bool = False,
        fatal: bool = False,
    ) -> None: ...
    def rule_code(self) -> str: ...
    def rule_name(self) -> str: ...
    def source_signature(self) -> Tuple[Tuple[str, int, int], str]: ...
    def to_dict(self) -> SerializedObject: ...
    def ignore_if_in(self, ignore_iterable: list[str]) -> None: ...
    def warning_if_in(self, ignore_iterable: list[str]) -> None: ...

class RsLexer:
    def __init__(
        self,
        config: Optional["FluffConfig"] = None,
        last_resort_lexer: Optional["StringLexer"] = None,
        dialect: Optional[str] = None,
    ): ...
    def _lex(
        self, lex_input: Union[str, "TemplatedFile"]
    ) -> Tuple[List[RsToken], List[Any]]: ...
    @staticmethod
    def tokens_to_segments(
        tokens: Any,
        py_template: "TemplatedFile",
        segment_type_entries: dict[str, tuple[Any, int]],
        default_raw_cls: Any,
        pos_marker_cls: Any,
        obj_new: Any,
    ) -> tuple[Any, ...]: ...

class RsMatchResult:
    """Result of a Rust parser match operation."""

    matched_slice: tuple[int, int]
    matched_class: Optional[str]
    child_matches: List["RsMatchResult"]
    parse_error: Optional[tuple[str, int]]
    instance_types: Optional[List[str]]
    segment_kwargs: Optional[dict[str, Any]]
    trim_chars: Optional[List[str]]
    casefold: Optional[str]
    quoted_value: Optional[str]
    escape_replacements: Optional[List[tuple[str, str]]]
    insert_segments: Optional[List[tuple[int, str, bool]]]

    def matches_with_child_class(self, name: str) -> List["RsMatchResult"]: ...
    def without_meta_inserts(
        self, exclusions: dict[tuple[str, int, int], tuple[tuple[int, str], ...]]
    ) -> "RsMatchResult": ...
    def apply_as_tree(
        self,
        tokens: List[RsToken],
        leading: Optional[List[RsToken]] = None,
        trailing: Optional[List[RsToken]] = None,
    ) -> "RsTree": ...
    def apply_to_python(
        self,
        segments: Tuple[Any, ...],
        tokens: List[RsToken],
        py_template: Optional[Any],
        pos_marker_cls: Any,
        obj_new: Any,
        class_cache: dict[str, Any],
        resolve_class: Any,
        indent_cls: Any,
        implicit_indent_cls: Any,
        dedent_cls: Any,
        point_pos_fn: Any,
        sql_parse_error_cls: Any,
        str_upper: Any,
        str_lower: Any,
        max_parse_nodes: int = 0,
        current_parse_nodes: int = 0,
    ) -> Tuple[Tuple[Any, ...], int]: ...

class RsTree:
    """Owner of an immutable, lock-free arena parse tree."""

    @property
    def raw(self) -> str: ...
    @property
    def has_unparsable(self) -> bool: ...
    @property
    def has_comments(self) -> bool: ...
    @property
    def has_noqa_comment(self) -> bool: ...
    @property
    def has_full_metadata(self) -> bool: ...
    def noqa_comment_leaves(
        self,
    ) -> List[Tuple[str, str, int, int, int, int, int, int]]: ...
    def noqa_placeholder_leaves(
        self,
    ) -> List[Tuple[int, int, int, int, int, int]]: ...
    @property
    def segment_counts(self) -> Tuple[int, int]:
        """``(total_segments, raw_segments)``, matching ``BaseSegment.count_segments``."""
        ...

    @staticmethod
    def from_segments(
        templated_file: "TemplatedFile",
        kinds: List[int],
        class_or_flag: List[int],
        count_or_instance_idx: List[int],
        classes: List[Tuple[str, str, List[str]]],
        instance_types: List[List[str]],
        texts: List[str],
        positions: List[int],
    ) -> Optional[RsTree]: ...
    def __len__(self) -> int: ...
    def _debug_leaves(
        self,
    ) -> List[
        Tuple[
            str,
            str,
            str,
            List[str],
            bool,
            bool,
            bool,
            Optional[Tuple[int, int, int, int, int, int]],
        ]
    ]: ...
    def leaf_anchors_at(
        self, indices: List[int]
    ) -> Optional[List[Tuple[int, int, int, int, int, int, str]]]: ...
    def leaf_raws_at(self, indices: List[int]) -> Optional[List[str]]: ...
    def iter_templated_patches(
        self, templated_file: "TemplatedFile"
    ) -> List[Tuple[Optional[Tuple[int, int]], int, int, str, str]]: ...
    def start_leaf_edit_batch(
        self, edits: List[Tuple[int, str]]
    ) -> Optional[Tuple["RsLeafEditBatch", str]]: ...
    def to_python_segments(
        self,
        py_template: Optional[Any],
        pos_marker_cls: Any,
        obj_new: Any,
        class_cache: Dict[str, Any],
        resolve_class: Any,
        indent_cls: Any,
        implicit_indent_cls: Any,
        dedent_cls: Any,
        end_of_file_cls: Any,
        template_seg_cls: Any,
        template_loop_cls: Any,
        unparsable_cls: Any,
        uuid_cls: Any,
        str_upper: Any,
        str_lower: Any,
        fname: Optional[str] = None,
    ) -> Any: ...

class RsLeafEditBatch:
    """Mutable transaction over a single cloned arena for leaf text edits."""

    @property
    def tree(self) -> RsTree:
        """Immutable ``RsTree`` snapshot of this batch's current arena state."""
        ...
    def apply(self, edits: List[Tuple[int, str]]) -> Optional[str]: ...
    def rollback(self) -> None: ...
    def finish(self) -> RsTree: ...

class RsParseError(Exception):
    """Exception raised by Rust parser when parsing fails.

    Attributes:
        pos: Position index in the segments array where the error occurred
    """

    pos: int

class RsReflowConfig:
    """Reusable Rust-native reflow layout configuration."""

    def __init__(self, config: Any) -> None: ...

class RsRuleSpec:
    """Pre-parsed specification for one Rust-native lint rule."""

    @staticmethod
    def cp01(
        policy: str,
        ignore_words: List[str] = ...,
        ignore_templated: bool = ...,
    ) -> "RsRuleSpec": ...
    @staticmethod
    def cp02(
        policy: str,
        unquoted_identifiers_policy: str = ...,
        dialect: str = ...,
        ignore_words: List[str] = ...,
    ) -> "RsRuleSpec": ...
    @staticmethod
    def cp03(
        policy: str,
        dialect: str = ...,
        ignore_words: List[str] = ...,
        ignore_templated: bool = ...,
    ) -> "RsRuleSpec": ...
    @staticmethod
    def cp04(
        policy: str,
        ignore_words: List[str] = ...,
        ignore_templated: bool = ...,
    ) -> "RsRuleSpec": ...
    @staticmethod
    def cp05(
        policy: str,
        dialect: str = ...,
        ignore_words: List[str] = ...,
        ignore_templated: bool = ...,
    ) -> "RsRuleSpec": ...
    @staticmethod
    def cv02() -> "RsRuleSpec": ...
    @staticmethod
    def lt01(reflow_config: Optional[RsReflowConfig] = ...) -> "RsRuleSpec": ...
    @staticmethod
    def lt02(reflow_config: Optional[RsReflowConfig] = ...) -> "RsRuleSpec": ...
    @staticmethod
    def lt05(
        ignore_comment_lines: bool = ...,
        ignore_comment_clauses: bool = ...,
        ignore_url_comment_lines: bool = ...,
        reflow_config: Optional[RsReflowConfig] = ...,
    ) -> "RsRuleSpec": ...
    @property
    def code(self) -> str: ...
    @property
    def needs_reflow(self) -> bool: ...

class RsRuleBatch:
    """Frozen, reusable batch of compiled Rust rule specs."""

    def __init__(
        self,
        specs: List[RsRuleSpec],
        reflow_config: Optional[RsReflowConfig] = ...,
    ) -> None: ...
    def __len__(self) -> int: ...
    @property
    def codes(self) -> List[str]: ...

def eval_rust_rule_batch(
    tree: RsTree,
    batch: RsRuleBatch,
    start_idx: int = ...,
    stop_on_non_empty: bool = ...,
) -> List[Tuple[int, int, Any, float]]:
    """Evaluate a frozen ``RsRuleBatch`` against ``tree`` in a single FFI call."""
    ...

MISSING_REF_PREFIX: str
"""Sentinel prefix on an ``RsParseError`` message for an unresolvable Ref.

Shared with the Rust side (``ref_grammar.rs``) so both sides of the pyo3
boundary read the same constant instead of duplicating the literal.
"""

class RsFixPlan:
    EDIT_TYPE_DELETE: int
    EDIT_TYPE_REPLACE: int
    EDIT_TYPE_CREATE_BEFORE: int
    EDIT_TYPE_CREATE_AFTER: int
    LEAF_SPEC_WHITESPACE: int
    LEAF_SPEC_NEWLINE: int
    LEAF_SPEC_EDIT_ANCHOR: int
    LEAF_SPEC_COPY_NODE: int
    LEAF_SPEC_NEW_LEAF: int
    PLAN_OP_REUSE_SUBTREE: int
    PLAN_OP_REPOSITION_LEAF: int
    PLAN_OP_EDIT_LEAF: int
    PLAN_OP_NEW_WHITESPACE: int
    PLAN_OP_NEW_NEWLINE: int
    PLAN_OP_REBUILD_CONTAINER: int
    PLAN_OP_COPY_LEAF: int
    PLAN_OP_NEW_LEAF: int
    PLAN_OP_COPY_CONTAINER: int
    @property
    def tree(self) -> RsTree: ...
    @property
    def raw(self) -> str: ...
    @property
    def ops(self) -> List[int]: ...
    @property
    def texts(self) -> List[str]: ...
    @property
    def slices(self) -> List[int]: ...

class RsParser:
    """Rust-based SQL parser."""

    def __init__(
        self,
        dialect: str,
        indent_config: Optional[dict[str, bool]] = None,
        max_parser_iterations: Optional[int] = None,
        parser_warn_threshold: Optional[int] = None,
        max_parse_depth: int = 0,
        max_parse_nodes: int = 0,
    ): ...
    def parse_match_result_from_tokens(
        self, tokens: List[RsToken]
    ) -> RsMatchResult: ...
    @staticmethod
    def validate_segment_with_reparse(
        dialect_name: str,
        segment_name: str,
        segments: Tuple[Any, ...],
        max_parse_depth: int = ...,
        max_parse_nodes: int = ...,
        has_opening_unparsables: bool = ...,
    ) -> Optional[bool]: ...
    @staticmethod
    def apply_leaf_fixes(
        tree: RsTree,
        dialect_name: str,
        templated_file: "TemplatedFile",
        fixes: List[Tuple[int, int, List[Tuple[int, int, str]]]],
        new_leaves: List[
            Tuple[
                str,
                str,
                str,
                str,
                List[str],
                List[str],
                bool,
                bool,
                bool,
                int,
            ]
        ],
        loose_ends: List[str],
        no_match_grammar: List[str],
        whitespace_class: Tuple[str, str, List[str]],
        newline_class: Tuple[str, str, List[str]],
        max_parse_depth: int,
        max_parse_nodes: int,
        indent_config: Optional[Dict[str, bool]] = None,
    ) -> Optional[RsFixPlan]: ...
    @staticmethod
    def apply_arena_fixes(
        tree: RsTree,
        dialect_name: str,
        templated_file: "TemplatedFile",
        leaf_fixes: List[Tuple[int, int, List[Tuple[int, int, str]]]],
        new_leaves: List[
            Tuple[
                str,
                str,
                str,
                str,
                List[str],
                List[str],
                bool,
                bool,
                bool,
                int,
            ]
        ],
        adjust_anchors: bool,
        loose_ends: List[str],
        no_match_grammar: List[str],
        whitespace_class: Tuple[str, str, List[str]],
        newline_class: Tuple[str, str, List[str]],
        max_parse_depth: int,
        max_parse_nodes: int,
        indent_config: Optional[Dict[str, bool]] = None,
    ) -> Optional[Tuple[RsTree, str]]: ...

def cp01_violations(
    tree: RsTree,
    policy: str,
    ignore_words: List[str] = ...,
    ignore_templated: bool = ...,
) -> List[Tuple[int, str, str]]:
    """Detect CP01 (keyword capitalisation) violations natively over the arena.

    Returns ``(leaf_index, fixed_raw, concrete_policy)``; ``leaf_index`` is 1:1
    with the parse tree's ``raw_segments`` order, ``concrete_policy`` is what
    ``consistent`` resolved to (else the policy itself).
    """
    ...

def cp02_violations(
    tree: RsTree,
    policy: str,
    unquoted_identifiers_policy: str = ...,
    dialect: str = ...,
    ignore_words: List[str] = ...,
) -> Optional[List[Tuple[int, str, str]]]:
    """Detect CP02 (unquoted identifier capitalisation) violations natively over the arena.

    Same contract as ``cp01_violations``; ``policy`` additionally accepts
    ``pascal``/``camel``/``snake``. Returns ``None`` when an applicable target
    identifier is templated so Python's ``_literal_spans`` / ``SourceFix``
    logic handles it.
    """
    ...

def cp03_violations(
    tree: RsTree,
    policy: str,
    ignore_words: List[str] = ...,
    ignore_templated: bool = ...,
) -> List[Tuple[int, str, str]]:
    """Detect CP03 (function-name capitalisation) violations natively over the arena.

    Same contract as ``cp01_violations``; ``policy`` additionally accepts
    ``pascal``/``camel``/``snake``.
    """
    ...

def cp04_violations(
    tree: RsTree,
    policy: str,
    ignore_words: List[str] = ...,
    ignore_templated: bool = ...,
) -> List[Tuple[int, str, str]]:
    """Detect CP04 (boolean/null literal capitalisation) violations natively over the arena.

    Same contract as ``cp01_violations``.
    """
    ...

def cp05_violations(
    tree: RsTree,
    policy: str,
    ignore_words: List[str] = ...,
    ignore_templated: bool = ...,
) -> List[Tuple[int, str, str]]:
    """Detect CP05 (datatype capitalisation) violations natively over the arena.

    Same contract as ``cp01_violations``; ``policy`` additionally accepts
    ``pascal``/``camel``/``snake``.
    """
    ...

def cv02_violations(tree: RsTree) -> Optional[List[int]]:
    """Detect CV02 (``convention.coalesce``) violations natively over the arena.

    Returns leaf indices into ``raw_segments`` for each unqualified ``IFNULL``
    or ``NVL`` function call, or ``None`` to fall back to Python.
    """
    ...

def reflow_respace(
    tree: RsTree,
    config: RsReflowConfig,
) -> Optional[
    list[tuple[int, str, list[tuple[str, int, list[tuple[str, object]]]], bool]]
]: ...
def reflow_reindent(
    tree: RsTree,
    config: RsReflowConfig,
) -> Optional[
    list[tuple[int, str, list[tuple[str, int, list[tuple[str, object]]]], bool]]
]: ...
def reflow_break_long_lines(
    tree: RsTree,
    config: RsReflowConfig,
    ignore_comment_lines: bool = ...,
    ignore_url_comment_lines: bool = ...,
    ignore_comment_clauses: bool = ...,
) -> Optional[
    list[tuple[int, str, list[tuple[str, int, list[tuple[str, object]]]], bool]]
]: ...
def reflow_sequence(
    tree: RsTree,
    config: RsReflowConfig,
) -> List[Dict[str, Any]]:
    """Build the reflow sequence natively; one dict per block or point.

    Segments are indices into ``raw_segments``; ancestor configs are lists of
    ``(stack_index, value)`` pairs.
    """
    ...

def engine_parse_paths(
    paths: list[str],
    config: "FluffConfig",
    formatter: Any = None,
    *,
    stdin_content: Optional[str] = None,
    stdin_filename: Optional[str] = None,
    code_only: bool = False,
    include_meta: bool = False,
) -> list[dict[str, Any]]:
    """Rust-driven discover->render->lex->parse for the `parse` command.

    Returns one dict per file: `{fname, segments, templater_violations,
    lex_errors, parse_errors}`. Violations/errors are pre-filtered against
    the config's `ignore`/`warnings` settings (inline `noqa` comments are
    not yet honored), so raw counts can drive the exit code.
    """
    ...

def engine_render_string(
    raw_sql: str,
    fname: str,
    config: "FluffConfig",
    formatter: Any = None,
) -> dict[str, Any]:
    """Rust-driven render for the `render` command.

    Returns `{templated_variants, templater_violations}`.
    """
    ...
