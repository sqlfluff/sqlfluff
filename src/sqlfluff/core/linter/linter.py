"""Defines the linter class."""

import bdb
import fnmatch
import logging
import os
import time
from collections.abc import Callable, Iterable, Iterator, Sequence
from dataclasses import dataclass
from types import TracebackType
from typing import TYPE_CHECKING, Any, Literal, Optional, Union, cast

import regex
from tqdm import tqdm

from sqlfluff.core.config import (
    FluffConfig,
    load_config_at_path,
    progress_bar_configuration,
)
from sqlfluff.core.errors import (
    SQLBaseError,
    SQLFluffSkipFile,
    SQLFluffUserError,
    SQLLexError,
    SQLLintError,
    SQLParseBudgetError,
    SQLParseError,
    SQLTemplaterError,
    _ArenaAnchor,
    _ArenaLintFix,
    _SQLRuleError,
)
from sqlfluff.core.formatter import FormatterInterface
from sqlfluff.core.helpers.file import get_encoding
from sqlfluff.core.helpers.string import curtail_string
from sqlfluff.core.linter.common import (
    ParsedString,
    ParsedVariant,
    RenderedFile,
    RuleTuple,
)
from sqlfluff.core.linter.discovery import paths_from_path
from sqlfluff.core.linter.fix import apply_fixes, compute_anchor_edit_info
from sqlfluff.core.linter.linted_dir import LintedDir
from sqlfluff.core.linter.linted_file import (
    TMP_PRS_ERROR_TYPES,
    FileTimings,
    LintedFile,
)
from sqlfluff.core.linter.linting_result import LintingResult
from sqlfluff.core.linter.patch import (
    FixPatch,
    generate_source_patches,
    generate_source_patches_from_rs_tree,
    merge_source_patches,
)
from sqlfluff.core.parser import Lexer, Parser
from sqlfluff.core.parser.markers import PositionMarker
from sqlfluff.core.parser.segments.base import BaseSegment, SourceFix
from sqlfluff.core.plugin.host import is_main_process
from sqlfluff.core.rules import BaseRule, RulePack, get_ruleset
from sqlfluff.core.rules.crawlers import forget_walk_index
from sqlfluff.core.rules.fix import LintFix, arena_fixes_unsafe_for_template
from sqlfluff.core.rules.noqa import IgnoreMask

if TYPE_CHECKING:  # pragma: no cover
    from sqlfluff.core.dialects import Dialect
    from sqlfluff.core.parser.segments.meta import MetaSegment
    from sqlfluff.core.templaters import RawTemplater, TemplatedFile
    from sqlfluffrs import RsLeafEditBatch

try:
    import sqlfluffrs as _sqlfluffrs_mod

    _HAS_RUST_RULE_BATCH = hasattr(_sqlfluffrs_mod, "eval_rust_rule_batch")
except ImportError:  # pragma: no cover
    _sqlfluffrs_mod = None  # type: ignore[assignment]
    _HAS_RUST_RULE_BATCH = False

_RUST_BATCH_DECLINED = 0
_RUST_BATCH_LEAF_EDITS = 1
_RUST_BATCH_VIOLATIONS = 2


@dataclass(frozen=True, slots=True)
class _RustLintBatchPlan:
    """Compiled single-FFI Rust batch plan for ``fix=False`` evaluation."""

    batch: Optional[Any]
    slot_to_rule_idx: tuple[int, ...]
    batched_crawlers: tuple[BaseRule, ...]


_EMPTY_LINT_BATCH_PLAN = _RustLintBatchPlan(None, (), ())
_MAX_BATCH_CACHE_ENTRIES_PER_RULEPACK = 16


def _rulepack_batch_cache(rule_pack: RulePack) -> dict[int, _RustLintBatchPlan]:
    """Return the per-RulePack compiled Rust batch cache (stripped on pickle)."""
    cache: Optional[dict[int, _RustLintBatchPlan]] = rule_pack.__dict__.get(
        "_rust_batch_cache"
    )
    if cache is None:
        cache = {}
        rule_pack.__dict__["_rust_batch_cache"] = cache
    return cache


def _get_rust_lint_batch_plan(
    rule_pack: RulePack,
    config: FluffConfig,
) -> _RustLintBatchPlan:
    """Return a cached compiled ``RsRuleBatch`` covering all Rust rules in ``rule_pack``."""
    if not _HAS_RUST_RULE_BATCH:
        return _EMPTY_LINT_BATCH_PLAN  # pragma: no cover

    cache_key = config._cache_token
    pack_cache = _rulepack_batch_cache(rule_pack)
    cached: Optional[_RustLintBatchPlan] = pack_cache.get(cache_key)
    if cached is not None and all(
        crawler._is_rust_batch_unpatched() for crawler in cached.batched_crawlers
    ):
        return cached

    dialect_obj = config.get("dialect_obj")
    specs: list[Any] = []
    slot_to_rule_idx: list[int] = []
    batched_crawlers: list[BaseRule] = []
    all_unpatched = True
    for idx, crawler in enumerate(rule_pack.rules):
        if not crawler._is_rust_batch_unpatched():
            all_unpatched = False
        spec = crawler._rust_rule_spec(dialect_obj, config)
        if spec is not None:
            specs.append(spec)
            slot_to_rule_idx.append(idx)
            batched_crawlers.append(crawler)

    plan = (
        _RustLintBatchPlan(
            batch=_sqlfluffrs_mod.RsRuleBatch(specs),
            slot_to_rule_idx=tuple(slot_to_rule_idx),
            batched_crawlers=tuple(batched_crawlers),
        )
        if specs
        else _EMPTY_LINT_BATCH_PLAN
    )
    if all_unpatched:
        if len(pack_cache) >= _MAX_BATCH_CACHE_ENTRIES_PER_RULEPACK:
            pack_cache.clear()
        pack_cache[cache_key] = plan
    return plan


RuleTimingsType = list[tuple[str, str, float]]

# Instantiate the linter logger
linter_logger: logging.Logger = logging.getLogger("sqlfluff.linter")


def _apply_leaf_text_edits(
    tree: BaseSegment,
    edits_by_uuid: dict[int, str],
) -> BaseSegment:
    """Apply same-length, single-line raw text edits in place, reusing subtrees.

    Mirrors ``BaseSegment._position_segments`` / ``arena_fix::position_new`` for
    edited leaves on untemplated literal files: working line/column positions
    are invariant, while an edited leaf's source/templated slice spans from its
    previous sibling's end (or parent's start) to the next unedited sibling's
    first leaf start, collapsing to a zero-width point marker when no unedited
    forward sibling exists in the same container.
    """

    def _rebuild(seg: BaseSegment) -> tuple[BaseSegment, bool]:
        children = seg.segments
        # Identify directly edited leaf children so we can match
        # BaseSegment._position_segments slice inference exactly.
        edited_leaf_idxs: Optional[set[int]] = None
        new_children: Optional[list[BaseSegment]] = None
        for i, child in enumerate(children):
            if not child.segments:
                new_raw = edits_by_uuid.get(child.uuid)
                if new_raw is not None and new_raw != child.raw:
                    if new_children is None:
                        new_children = list(children[:i])
                    if edited_leaf_idxs is None:
                        edited_leaf_idxs = set()
                    edited_leaf_idxs.add(i)
                    new_children.append(child.edit(new_raw))
                elif new_children is not None:
                    new_children.append(child)
            else:
                rebuilt, changed = _rebuild(child)
                if changed:
                    if new_children is None:
                        new_children = list(children[:i])
                    new_children.append(rebuilt)
                elif new_children is not None:
                    new_children.append(child)

        if new_children is None:
            return seg, False

        if edited_leaf_idxs is not None:
            n_children = len(new_children)
            for idx in sorted(edited_leaf_idxs):
                edited = new_children[idx]
                orig_pm = edited.pos_marker
                assert orig_pm is not None
                if idx > 0:
                    prev_pm = new_children[idx - 1].pos_marker
                    assert prev_pm is not None
                    start_src = prev_pm.source_slice.stop
                    start_tmpl = prev_pm.templated_slice.stop
                    start_loc = prev_pm.end_point_marker().working_loc
                else:
                    parent_pm = seg.pos_marker
                    assert parent_pm is not None
                    start_src = parent_pm.source_slice.start
                    start_tmpl = parent_pm.templated_slice.start
                    start_loc = parent_pm.working_loc

                end_src: Optional[int] = None
                end_tmpl: Optional[int] = None
                end_loc: Optional[tuple[int, int]] = None
                for fwd in range(idx + 1, n_children):
                    if fwd in edited_leaf_idxs:
                        continue
                    fwd_seg = new_children[fwd]
                    fwd_pm = (
                        fwd_seg.pos_marker
                        if not fwd_seg.segments
                        else fwd_seg.raw_segments[0].pos_marker
                    )
                    assert fwd_pm is not None
                    end_src = fwd_pm.source_slice.start
                    end_tmpl = fwd_pm.templated_slice.start
                    end_loc = fwd_pm.working_loc
                    break

                if (
                    end_src is not None
                    and end_tmpl is not None
                    and start_loc != end_loc
                ):
                    new_pm = PositionMarker(
                        slice(start_src, end_src),
                        slice(start_tmpl, end_tmpl),
                        orig_pm.templated_file,
                        orig_pm.working_line_no,
                        orig_pm.working_line_pos,
                    )
                else:
                    new_pm = PositionMarker(
                        slice(start_src, start_src),
                        slice(start_tmpl, start_tmpl),
                        orig_pm.templated_file,
                        orig_pm.working_line_no,
                        orig_pm.working_line_pos,
                    )
                edited.pos_marker = new_pm

        extra_keys = seg.additional_kwargs
        if extra_keys:
            return (
                seg.__class__(
                    segments=tuple(new_children),
                    pos_marker=seg.pos_marker,
                    **{k: getattr(seg, k) for k in extra_keys},
                ),
                True,
            )
        return (
            seg.__class__(
                segments=tuple(new_children),
                pos_marker=seg.pos_marker,
            ),
            True,
        )

    new_tree, _ = _rebuild(tree)
    return new_tree


class _RustArenaSession:
    """Deferred Arena -> Arena session for consecutive Rust rules in hybrid mode.

    Chains consecutive rules supporting ``_eval_rust_leaf_edits`` (e.g.
    ``CP01``–``CP05``) and ``_eval_rust_arena`` (e.g. ``CV02``, ``LT01``,
    ``LT02``, ``LT05``) directly on the Rust arena inside
    :meth:`Linter._lint_fix_parsed`, supporting both plain and templated SQL
    as well as ``IgnoreMask`` (``noqa``) filtering:

    - In lint mode (``fix=False``), Rust rules evaluate directly on ``rs_tree``
      without constructing Python ``LintResult`` / ``LintFix`` objects or
      running ``BaseSegment.path_to()``.
    - In fix mode (``fix=True``), consecutive same-length leaf edits stay in
      ``"leaf_edits"`` mode (flushing via fast subtree-reusing
      :func:`_apply_leaf_text_edits`), while structural arena edits advance
      ``rs_tree`` via :func:`apply_arena_fixes_rust` in ``"arena"`` mode and
      materialize Python ``BaseSegment``s once via
      :meth:`RustParser.materialize_rs_tree` only when a Python/plugin rule
      runs or the phase finishes.
    """

    def __init__(
        self,
        config: FluffConfig,
        templated_file: Optional["TemplatedFile"],
        ignore_mask: Optional[IgnoreMask],
    ) -> None:
        self._config = config
        self._dialect_obj = config.get("dialect_obj")
        self._templated_file = templated_file
        self._enabled = config.rust_rules_enabled() and templated_file is not None
        self._is_plain_literal = Linter._is_plain_literal_file(templated_file)
        self._ignore_mask = ignore_mask
        self._dirty_mode: Literal["clean", "leaf_edits", "arena"] = "clean"
        self._rs_tree: Optional[Any] = None
        self._leaf_batch: Optional["RsLeafEditBatch"] = None
        self._pending_leaf_edits: dict[int, str] = {}
        self._cur_raw: Optional[str] = None
        self._last_arena_fixes_sig: Optional[tuple[Any, ...]] = None
        self._parser_cache: Optional[Any] = None

    def on_python_tree_changed(self) -> None:
        """Reset cached arena state after a Python rule replaces ``tree``."""
        self._rs_tree = None
        self._cur_raw = None
        self._last_arena_fixes_sig = None

    @staticmethod
    def _record_rule_exception(
        crawler: BaseRule,
        err: Exception,
        tree: BaseSegment,
        fname: Optional[str],
        is_first_pass: bool,
        initial_linting_errors: list[SQLBaseError],
    ) -> None:  # pragma: no cover
        crawler.logger.critical(
            (
                f"Applying rule {crawler.code} (rust) to {fname!r} "
                f"threw an Exception: {err}"
                if fname
                else f"Applying rule {crawler.code} (rust) threw an Exception: {err}"
            ),
            exc_info=True,
        )
        assert tree.pos_marker
        exception_line, _ = tree.pos_marker.source_position()
        crawler._log_critical_errors(err)
        if is_first_pass:
            initial_linting_errors.append(
                _SQLRuleError(
                    rule=crawler,
                    segment=tree,
                    fixes=[],
                    description=(
                        f"Unexpected exception: {str(err)};\n"
                        "Could you open an issue at "
                        "https://github.com/sqlfluff/sqlfluff/issues ?\n"
                        "You can ignore this exception for now, by adding "
                        f"'-- noqa: {crawler.code}' at the end\n"
                        f"of line {exception_line}\n"
                    ),
                )
            )

    def _apply_arena_raw_fixes(
        self,
        active_rs_tree: Any,
        crawler: BaseRule,
        tree: BaseSegment,
        all_raw_fixes: list[tuple[str, int, list[tuple[str, Any]]]],
        is_first_pass: bool,
        first_pass_errors: list[SQLBaseError],
        previous_versions: set[tuple[str, tuple["SourceFix", ...]]],
        initial_linting_errors: list[SQLBaseError],
        warn_unfixable: Callable[[str], None],
    ) -> Optional[tuple[bool, bool]]:
        """Apply structural arena fixes, transitioning session into ``"arena"`` mode."""
        assert self._templated_file is not None
        if not active_rs_tree.has_full_metadata:
            return None

        cur_raw = self._cur_raw if self._cur_raw is not None else tree.raw
        fixes_sig = Linter._raw_fixes_signature(cur_raw, crawler.code, all_raw_fixes)
        if fixes_sig == self._last_arena_fixes_sig:
            linter_logger.debug(
                f"Fixes generated for {crawler.code} are the same as "
                "the previous pass. Assuming that we cannot apply them "
                "safely. Passing gracefully."
            )
            return (True, False)

        from sqlfluff.core.parser.rust_parser import apply_arena_fixes_rust

        applied = apply_arena_fixes_rust(
            active_rs_tree,
            all_raw_fixes,
            bool(crawler._adjust_anchors),
            self._templated_file,
            self._config,
        )
        if applied is None:
            return None

        new_rs_tree, new_raw = applied
        self._last_arena_fixes_sig = fixes_sig
        if is_first_pass and first_pass_errors:
            initial_linting_errors.extend(first_pass_errors)

        rs_loop_check = (new_raw, ())
        if new_raw == cur_raw:
            linter_logger.debug(
                f"Fixes for {crawler.code} could not be safely be "
                "applied. Likely due to initially unparsable file."
            )
            return (True, False)
        if rs_loop_check not in previous_versions:
            self._dirty_mode = "arena"
            self._rs_tree = new_rs_tree
            self._leaf_batch = None
            self._pending_leaf_edits = {}
            self._cur_raw = new_raw
            previous_versions.add(rs_loop_check)
            return (True, True)
        warn_unfixable(crawler.code)
        return (True, False)

    def _try_apply_leaf_edits(
        self,
        active_rs_tree: Any,
        crawler: BaseRule,
        tree: BaseSegment,
        kept_edits: list[tuple[int, str]],
        is_first_pass: bool,
        first_pass_errors: list[SQLBaseError],
        previous_versions: set[tuple[str, tuple["SourceFix", ...]]],
        initial_linting_errors: list[SQLBaseError],
        warn_unfixable: Callable[[str], None],
    ) -> Optional[tuple[bool, bool]]:
        """Apply leaf text edits via same-length batching or ``arena_fix`` fallback."""
        if self._is_plain_literal:
            new_batch: Optional["RsLeafEditBatch"] = None
            if self._leaf_batch is None:
                started = active_rs_tree.start_leaf_edit_batch(kept_edits)
                new_batch, new_raw = started if started is not None else (None, None)
            else:
                # Drop the temporary RsTree snapshot so Arc::make_mut inside
                # RsLeafEditBatch.apply() mutates the arena in place without cloning.
                del active_rs_tree
                new_raw = self._leaf_batch.apply(kept_edits)

            if new_raw is not None:
                if is_first_pass and first_pass_errors:
                    initial_linting_errors.extend(first_pass_errors)
                cur_raw = self._cur_raw if self._cur_raw is not None else tree.raw
                rs_loop_check = (new_raw, ())
                if (
                    rs_loop_check != (cur_raw, ())
                    and rs_loop_check not in previous_versions
                ):
                    if self._dirty_mode != "arena":
                        self._dirty_mode = "leaf_edits"
                        for leaf_idx, fixed_raw in kept_edits:
                            self._pending_leaf_edits[leaf_idx] = fixed_raw
                    if new_batch is not None:
                        self._leaf_batch = new_batch
                    self._cur_raw = new_raw
                    self._last_arena_fixes_sig = None
                    previous_versions.add(rs_loop_check)
                    return (True, True)
                if self._leaf_batch is not None:
                    self._leaf_batch.rollback()
                if rs_loop_check == (cur_raw, ()):
                    linter_logger.debug(
                        f"Fixes for {crawler.code} could not be safely "
                        "be applied. Likely due to initially "
                        "unparsable file."
                    )
                else:
                    warn_unfixable(crawler.code)
                return (True, False)

            # Same-length batch declined (e.g. snake_case length change);
            # re-acquire snapshot and try general arena_fix below.
            active_rs_tree = (
                self._leaf_batch.tree if self._leaf_batch is not None else self._rs_tree
            )
            assert active_rs_tree is not None

        all_raw_fixes: list[tuple[str, int, list[tuple[str, Any]]]] = [
            ("replace", idx, [("edit_target", fixed_raw)])
            for idx, fixed_raw in kept_edits
        ]
        return self._apply_arena_raw_fixes(
            active_rs_tree,
            crawler,
            tree,
            all_raw_fixes,
            is_first_pass,
            first_pass_errors,
            previous_versions,
            initial_linting_errors,
            warn_unfixable,
        )

    def try_run_rule(
        self,
        crawler: BaseRule,
        tree: BaseSegment,
        fix: bool,
        fname: Optional[str],
        is_first_pass: bool,
        previous_versions: set[tuple[str, tuple["SourceFix", ...]]],
        initial_linting_errors: list[SQLBaseError],
        warn_unfixable: Callable[[str], None],
    ) -> Optional[tuple[bool, bool]]:
        """Try running ``crawler`` directly on the Rust arena session.

        Returns ``None`` if the caller should flush and fall back to
        ``crawler.crawl()``, otherwise ``(fixes_returned, changed)``.
        """
        if not self._enabled or tree.source_fixes or not crawler._supports_rust_arena():
            return None
        assert self._templated_file is not None

        if self._leaf_batch is not None:
            active_rs_tree: Any = self._leaf_batch.tree
        elif self._rs_tree is not None:
            active_rs_tree = self._rs_tree
        else:
            active_rs_tree = crawler._get_or_rebuild_rust_tree(
                tree, self._templated_file, self._config
            )
            if active_rs_tree is None:
                return None
            self._rs_tree = active_rs_tree

        if active_rs_tree.has_unparsable:
            return None

        is_leaf_edit = (
            type(crawler)._eval_rust_leaf_edits is not BaseRule._eval_rust_leaf_edits
        )
        if (
            fix
            and not active_rs_tree.has_full_metadata
            and (not is_leaf_edit or not self._is_plain_literal)
        ):
            return None

        try:
            if is_leaf_edit:
                raw_outcome: Optional[list[Any]] = crawler._eval_rust_leaf_edits(
                    active_rs_tree, self._dialect_obj, self._config
                )
            else:
                raw_outcome = crawler._eval_rust_arena(
                    active_rs_tree, self._dialect_obj, self._config
                )
        except (bdb.BdbQuit, KeyboardInterrupt):  # pragma: no cover
            raise
        except Exception as err:  # pragma: no cover
            self._record_rule_exception(
                crawler, err, tree, fname, is_first_pass, initial_linting_errors
            )
            return (False, False)

        if raw_outcome is None:
            return None
        if not raw_outcome:
            del active_rs_tree
            return (False, False)

        need_errors = not fix or is_first_pass
        if is_leaf_edit:
            filtered: Optional[tuple[list[SQLBaseError], list[Any]]] = (
                Linter._filter_arena_leaf_edits(
                    active_rs_tree,
                    self._templated_file,
                    self._is_plain_literal,
                    crawler,
                    raw_outcome,
                    self._ignore_mask,
                    need_errors=need_errors,
                )
            )
        else:
            filtered = Linter._filter_arena_results(
                active_rs_tree,
                self._templated_file,
                self._is_plain_literal,
                crawler,
                raw_outcome,
                self._ignore_mask,
                need_errors=need_errors,
            )
        if filtered is None:
            return None
        first_pass_errors, kept_fixes = filtered

        if not fix or not kept_fixes:
            if need_errors and first_pass_errors:
                initial_linting_errors.extend(first_pass_errors)
            del active_rs_tree
            return (False, False)

        if is_leaf_edit:
            return self._try_apply_leaf_edits(
                active_rs_tree,
                crawler,
                tree,
                kept_fixes,
                is_first_pass,
                first_pass_errors,
                previous_versions,
                initial_linting_errors,
                warn_unfixable,
            )

        return self._apply_arena_raw_fixes(
            active_rs_tree,
            crawler,
            tree,
            kept_fixes,
            is_first_pass,
            first_pass_errors,
            previous_versions,
            initial_linting_errors,
            warn_unfixable,
        )

    def flush(self, tree: BaseSegment, fname: Optional[str] = None) -> BaseSegment:
        """Materialize any pending arena edits onto ``tree`` and reset state."""
        if self._dirty_mode == "clean":
            self._rs_tree = None
            self._cur_raw = None
            return tree
        if self._dirty_mode == "leaf_edits":
            assert self._leaf_batch is not None
            raw_segs = tree.raw_segments
            edits_by_uuid = {
                raw_segs[idx].uuid: new_raw
                for idx, new_raw in self._pending_leaf_edits.items()
            }
            tree = _apply_leaf_text_edits(tree, edits_by_uuid)
            tree._rs_tree = self._leaf_batch.finish()
        else:
            if self._leaf_batch is not None:
                self._rs_tree = self._leaf_batch.finish()
            assert self._rs_tree is not None
            if self._parser_cache is None:
                from sqlfluff.core.parser.rust_parser import RustParser

                assert RustParser is not None
                self._parser_cache = RustParser(config=self._config)
            tree = self._parser_cache.materialize_rs_tree(
                self._rs_tree, self._templated_file, fname=fname
            )
        self._dirty_mode = "clean"
        self._leaf_batch = None
        self._pending_leaf_edits = {}
        self._rs_tree = None
        self._cur_raw = None
        return tree


class Linter:
    """The interface class to interact with the linter."""

    # Default to allowing process parallelism
    allow_process_parallelism = True

    def __init__(
        self,
        config: Optional[FluffConfig] = None,
        formatter: Optional[FormatterInterface] = None,
        dialect: Optional[str] = None,
        rules: Optional[list[str]] = None,
        user_rules: Optional[list[type[BaseRule]]] = None,
        exclude_rules: Optional[list[str]] = None,
    ) -> None:
        has_convenience_kwargs = bool(dialect or rules or exclude_rules)
        if config and has_convenience_kwargs:
            raise ValueError(  # pragma: no cover
                "Linter does not support setting both `config` and any of "
                "`dialect`, `rules` or `exclude_rules`. The latter are "
                "provided as convenience methods to avoid needing to "
                "set the `config` object. If using `config`, please "
                "provide all the other values within that object."
            )
        # Use the provided config or create one from the kwargs.
        self.config = config or FluffConfig.from_kwargs(
            dialect=dialect,
            rules=rules,
            exclude_rules=exclude_rules,
            # Don't require a dialect to be provided yet. Defer this until we
            # are actually linting something, since the directory we are linting
            # from may provide additional configuration, including a dialect.
            require_dialect=False,
        )
        # Get the dialect and templater
        self.dialect: "Dialect" = cast("Dialect", self.config.get("dialect_obj"))
        self.templater: "RawTemplater" = cast(
            "RawTemplater", self.config.get("templater_obj")
        )
        # Store the formatter for output
        self.formatter = formatter
        # Store references to user rule classes
        self.user_rules = user_rules or []
        # directory (or "" for ignore_local_config) ->
        # (root config, cwd, home, shared file config)
        self._dir_configs: dict[str, tuple[FluffConfig, str, str, FluffConfig]] = {}
        # The last rule pack built, and the config it was built from.
        self._rulepack_cache: Optional[tuple[tuple[str, str, str], RulePack]] = None

    def close(self) -> None:
        """Release resources held by the linter, such as warm worker pools.

        Safe to call multiple times. After closing, the linter can still be
        used; subsequent parallel calls will start a fresh worker pool if
        needed.
        """
        from sqlfluff.core.templaters.base import RawTemplater

        if self.templater is not None:
            RawTemplater._shutdown_warm_workers(self.templater)

    def __enter__(self) -> "Linter":
        """Enter context manager."""
        return self

    def __exit__(
        self,
        exc_type: Optional[type[BaseException]],
        exc_val: Optional[BaseException],
        exc_tb: Optional[TracebackType],
    ) -> None:
        """Exit context manager and release resources."""
        self.close()

    def get_rulepack(self, config: Optional[FluffConfig] = None) -> RulePack:
        """Get hold of a set of rules."""
        cfg = config or self.config
        # A pack depends only on these parts of the config, so the one built
        # for the last file serves the next unless they differ.
        key = (
            repr(cfg.get_section("rules")),
            repr(cfg.get("rule_allowlist")),
            repr(cfg.get("rule_denylist")),
        )
        if self._rulepack_cache and self._rulepack_cache[0] == key:
            return self._rulepack_cache[1]
        rs = get_ruleset()
        # Register any user rules
        for rule in self.user_rules:
            rs.register(rule)
        pack = rs.get_rulepack(config=cfg)
        self._rulepack_cache = (key, pack)
        return pack

    def _dir_config(self, fname: str, root_config: FluffConfig) -> FluffConfig:
        """Get the file config shared by the directory of `fname`.

        It is shared, so it must not be changed.
        """
        cwd = os.getcwd()
        home = os.path.abspath(os.path.expanduser("~"))
        if root_config._ignore_local_config:
            shared = self._dir_configs.get("")
            if (
                shared is not None
                and shared[0] is root_config
                and shared[1] == cwd
                and shared[2] == home
            ):
                return shared[3]
            file_config = root_config.make_child_from_path(fname, require_dialect=False)
            self._dir_configs[""] = (root_config, cwd, home, file_config)
            return file_config

        directory = os.path.dirname(os.path.abspath(fname))
        cached = self._dir_configs.get(directory)
        if (
            cached is not None
            and cached[0] is root_config
            and cached[1] == cwd
            and cached[2] == home
        ):
            return cached[3]

        return self._resolve_dir_config(
            directory, fname, root_config, cwd=cwd, home=home
        )

    def _resolve_dir_config(
        self,
        directory: str,
        fname: str,
        root_config: FluffConfig,
        *,
        cwd: str,
        home: str,
    ) -> FluffConfig:
        """Resolve and cache a directory's config, reusing parent configs when empty."""
        norm_cwd = os.path.normcase(cwd)
        norm_home = os.path.normcase(home)
        same_drive = (
            os.path.splitdrive(os.path.normcase(directory))[0]
            == os.path.splitdrive(norm_cwd)[0]
        )
        chain: list[str] = []
        current = directory
        file_config: Optional[FluffConfig] = None

        while True:
            if chain:
                cached = self._dir_configs.get(current)
                if (
                    cached is not None
                    and cached[0] is root_config
                    and cached[1] == cwd
                    and cached[2] == home
                ):
                    file_config = cached[3]
                    break

            parent = os.path.dirname(current)
            norm_cur = os.path.normcase(current)
            # Stop climbing across Windows drives/UNC shares (where
            # iter_intermediate_paths skips intermediate parents), at filesystem
            # root, missing paths, symlinks, ancestors of cwd/home, or
            # directories that define local config files.
            can_inherit = (
                same_drive
                and parent != current
                and os.path.isdir(current)
                and not os.path.islink(current)
                and norm_cur != norm_cwd
                and norm_cur != norm_home
                and not norm_cwd.startswith(norm_cur + os.sep)
                and not norm_home.startswith(norm_cur + os.sep)
                and not load_config_at_path(os.path.realpath(current))
            )
            chain.append(current)
            if not can_inherit:
                target = fname if current == directory else current
                file_config = root_config.make_child_from_path(
                    target, require_dialect=False
                )
                break
            current = parent

        assert file_config is not None
        for d in chain:
            self._dir_configs[d] = (root_config, cwd, home, file_config)
        return file_config

    def rule_tuples(self) -> list[RuleTuple]:
        """A simple pass through to access the rule tuples of the rule set."""
        rs = self.get_rulepack()
        return [
            RuleTuple(rule.code, rule.name, rule.description, rule.groups, rule.aliases)
            for rule in rs.rules
        ]

    # #### Static methods
    # These are the building blocks of the linting process.

    @staticmethod
    def load_raw_file_and_config(
        fname: str,
        root_config: FluffConfig,
        dir_config: Optional[FluffConfig] = None,
    ) -> tuple[str, FluffConfig, str]:
        """Load a raw file and the associated config.

        `dir_config` is the shared config for the file's directory. It is
        copied if the file has inline config.
        """
        # The file may supply its dialect via an inline config directive.
        # Dialect validation happens in render_string() after those are processed.
        file_config = dir_config
        if file_config is None:
            file_config = root_config.make_child_from_path(fname, require_dialect=False)
        config_encoding: str = file_config.get("encoding", default="autodetect")
        encoding = get_encoding(fname=fname, config_encoding=config_encoding)
        # Check file size before loading.
        limit = file_config.get("large_file_skip_byte_limit")

        if limit is not None:
            # make sure the limit becomes an integer
            try:
                limit = int(limit)
            except (ValueError, TypeError, OverflowError):
                # A value which can't be converted is a problem with the user's
                # config. Report it as a user error rather than letting a raw
                # exception escape as a traceback.
                raise SQLFluffUserError(
                    "Config value 'large_file_skip_byte_limit' must be an "
                    f"integer, but was {limit!r}."
                ) from None
        if limit:
            # Get the file size
            file_size = os.path.getsize(fname)
            if file_size > limit:
                raise SQLFluffSkipFile(
                    f"Length of file {fname!r} is {file_size} bytes which is over "
                    f"the limit of {limit} bytes. Skipping to avoid parser lock. "
                    "Users can increase this limit in their config by setting the "
                    "'large_file_skip_byte_limit' value, or disable by setting it "
                    "to zero.",
                    warn=file_config.get("large_file_skip_warn", default=True),
                )
        with open(fname, encoding=encoding, errors="backslashreplace") as target_file:
            raw_file = target_file.read()
        if dir_config is not None:
            # No inline config, nothing to process. Over-matching costs a copy.
            if "sqlfluff" not in raw_file:
                return raw_file, file_config, encoding
            file_config = file_config.copy()
        # Scan the raw file for config commands.
        file_config.process_raw_file_for_config(raw_file, fname)
        # Return the raw file and config
        return raw_file, file_config, encoding

    @staticmethod
    def _normalise_newlines(string: str) -> str:
        """Normalise newlines to unix-style line endings."""
        return regex.sub(r"\r\n|\r", "\n", string)

    @staticmethod
    def _lex_templated_file(
        templated_file: "TemplatedFile", config: FluffConfig
    ) -> tuple[Optional[Sequence[BaseSegment]], list[SQLLexError]]:
        """Lex a templated file."""
        violations = []
        linter_logger.info("LEXING RAW (%s)", templated_file.fname)
        # Get the lexer
        lexer = Lexer(config=config)
        # Lex the file and log any problems
        try:
            segments, lex_vs = lexer.lex(templated_file)
            # NOTE: There will always be segments, even if it's
            # just an end of file marker.
            assert segments, "The token sequence should never be empty."
            # We might just get the violations as a list
            violations += lex_vs
            linter_logger.info("Lexed segments: %s", [seg.raw for seg in segments])
        except SQLLexError as err:  # pragma: no cover
            linter_logger.info("LEXING FAILED! (%s): %s", templated_file.fname, err)
            violations.append(err)
            return None, violations

        # Check that we've got sensible indentation from the lexer.
        # We might need to suppress if it's a complicated file.
        templating_blocks_indent = config.get("template_blocks_indent", "indentation")
        if isinstance(templating_blocks_indent, str):
            force_block_indent = templating_blocks_indent.lower().strip() == "force"
        else:
            force_block_indent = False
        templating_blocks_indent = bool(templating_blocks_indent)
        # If we're forcing it through we don't check.
        if templating_blocks_indent and not force_block_indent:
            indent_balance = sum(getattr(elem, "indent_val", 0) for elem in segments)
            if indent_balance != 0:  # pragma: no cover
                linter_logger.debug(
                    "Indent balance test failed for %r. Template indents will not be "
                    "linted for this file.",
                    templated_file.fname,
                )
                # Don't enable the templating blocks.
                templating_blocks_indent = False

        # The file will have been lexed without config, so check all indents
        # are enabled.
        new_segments = []
        for segment in segments:
            if segment.is_meta:
                meta_segment = cast("MetaSegment", segment)
                if meta_segment.indent_val != 0:
                    # Don't allow it if we're not linting templating block indents.
                    if not templating_blocks_indent:
                        continue  # pragma: no cover
            new_segments.append(segment)

        # Return new buffer
        return new_segments, violations

    @staticmethod
    def _check_max_parse_nodes(
        tokens: Sequence[BaseSegment], config: FluffConfig
    ) -> Optional[SQLParseError]:
        """Return a ``SQLParseError`` if ``tokens`` exceeds ``max_parse_nodes``."""
        max_parse_nodes = config.get("max_parse_nodes")
        assert isinstance(max_parse_nodes, int)
        if max_parse_nodes > 0 and len(tokens) > max_parse_nodes:
            anchor = next((seg for seg in tokens if seg.is_code), None)
            err = SQLParseBudgetError(
                description=(
                    f"Maximum parse node count exceeded (limit {max_parse_nodes}). "
                    "This may indicate unusually large SQL or a malicious input."
                ),
                segment=anchor,
            )
            linter_logger.info("PARSING SKIPPED! : %s", err)
            return err
        return None

    @staticmethod
    def _anchor_parse_error(
        err: SQLParseError, tokens: Sequence[BaseSegment]
    ) -> SQLParseError:
        """Attach the first code token as anchor if ``err`` has no segment."""
        if err.segment is None:
            anchor = next((seg for seg in tokens if seg.is_code), None)
            if anchor is not None:
                return type(err)(
                    description=err.description,
                    segment=anchor,
                    ignore=err.ignore,
                    fatal=err.fatal,
                    warning=err.warning,
                )
        return err

    @staticmethod
    def _extract_unparsable_violations(parsed: BaseSegment) -> list[SQLParseError]:
        """Extract ``SQLParseError`` violations for any unparsable segments."""
        violations: list[SQLParseError] = []
        for unparsable in parsed.iter_unparsables():
            # No exception has been raised explicitly, but we still create one here
            # so that we can use the common interface
            assert unparsable.pos_marker
            _raw = unparsable.raw
            if len(_raw) > 80:
                _raw = _raw[:80] + "..."
            _description = (
                "Line {0[0]}, Position {0[1]}: Found unparsable section: {1!r}".format(
                    unparsable.pos_marker.working_loc, _raw
                )
            )
            if unparsable._expected:
                _description += ". Expected: {0}".format(
                    curtail_string(unparsable._expected, 80)
                )
            violations.append(SQLParseError(_description, segment=unparsable))
            if linter_logger.isEnabledFor(logging.INFO):
                linter_logger.info("Found unparsable segment...")
                linter_logger.info(unparsable.stringify())
        return violations

    @staticmethod
    def _parse_tokens(
        tokens: Sequence[BaseSegment],
        config: FluffConfig,
        fname: Optional[str] = None,
        parse_statistics: bool = False,
    ) -> tuple[Optional[BaseSegment], list[SQLParseError]]:
        limit_err = Linter._check_max_parse_nodes(tokens, config)
        if limit_err is not None:
            return None, [limit_err]

        # Use Rust parser if configured (experimental)
        use_rust = config.get_section(["core", "use_rust_parser"])

        # Determine whether to use Rust parser
        # - "auto": Use if available, fall back silently if not
        # - True/"True"/"true"/1: Force usage, warn if unavailable
        # - False/"False"/"false"/0: Never use
        use_rust_parser = False
        warn_if_unavailable = False

        if use_rust in ("auto", "Auto", "AUTO"):
            # Auto mode: try to use Rust, but don't warn if unavailable
            use_rust_parser = True
            warn_if_unavailable = False
        elif use_rust in (True, "True", "true", 1):
            # Explicit True: use Rust and warn if unavailable
            use_rust_parser = True
            warn_if_unavailable = True

        if use_rust_parser:
            from sqlfluff.core.parser.rust_parser import RustParser

            if RustParser is not None:
                parser: Union[Parser, "RustParser"] = RustParser(config=config)
                linter_logger.info("Using Rust parser (experimental)")
            else:
                if warn_if_unavailable:
                    linter_logger.warning(
                        "use_rust_parser=True but sqlfluffrs not available. "
                        "Falling back to Python parser. Build with: "
                        "cd sqlfluffrs && maturin develop --features python"
                    )
                parser = Parser(config=config)
        else:
            parser = Parser(config=config)
        violations = []
        # Parse the file and log any problems
        try:
            parsed: Optional[BaseSegment] = parser.parse(
                # Regardless of how the sequence was passed in, we should
                # coerce it to a tuple here, before we head deeper into
                # the parsing process.
                tuple(tokens),
                fname=fname,
                parse_statistics=parse_statistics,
            )
        except SQLParseError as err:
            err = Linter._anchor_parse_error(err, tokens)
            linter_logger.info("PARSING FAILED! : %s", err)
            violations.append(err)
            return None, violations

        if parsed is None:  # pragma: no cover
            return None, violations

        if linter_logger.isEnabledFor(logging.INFO):
            linter_logger.info("\n###\n#\n# {}\n#\n###".format("Parsed Tree:"))
            linter_logger.info("\n" + parsed.stringify())
        # We may succeed parsing, but still have unparsable segments. Extract them
        # here.
        violations.extend(Linter._extract_unparsable_violations(parsed))
        return parsed, violations

    @staticmethod
    def remove_templated_errors(
        linting_errors: list[SQLBaseError],
    ) -> list[SQLBaseError]:
        """Filter a list of lint errors, removing those from the templated slices."""
        # Filter out any linting errors in templated sections if relevant.
        result: list[SQLBaseError] = []
        for e in linting_errors:
            if isinstance(e, SQLLintError) and not isinstance(e, _SQLRuleError):
                assert e.segment.pos_marker
                if (
                    # Is it in a literal section?
                    e.segment.pos_marker.is_literal()
                    # Is it in placeholder-tagged template slices that are
                    # semantically literal SQL (e.g. ${catalog})?
                    or e.segment.pos_marker.is_semantically_literal_templated()
                    # Is it a rule that is designed to work on templated sections?
                    or e.rule.targets_templated
                ):
                    result.append(e)
            else:
                # If it's another type, just keep it. (E.g. SQLParseError from
                # malformed "noqa" comment).
                result.append(e)
        return result

    @staticmethod
    def _report_conflicting_fixes_same_anchor(message: str) -> None:  # pragma: no cover
        # This function exists primarily in order to let us monkeypatch it at
        # runtime (replacing it with a function that raises an exception).
        linter_logger.critical(message)

    @staticmethod
    def _warn_unfixable(code: str) -> None:
        linter_logger.warning(
            f"One fix for {code} not applied, it would re-cause the same error."
        )

    # ### Class Methods
    # These compose the base static methods into useful recipes.

    @classmethod
    def _parse_tokens_lazy(
        cls,
        tokens: Sequence[BaseSegment],
        config: FluffConfig,
        fname: Optional[str] = None,
        parse_statistics: bool = False,
    ) -> tuple[
        Optional[BaseSegment],
        list[SQLParseError],
        Optional[Any],
        Optional[Callable[[Any], BaseSegment]],
    ]:
        """Parse tokens, deferring Python ``BaseSegment`` creation when possible."""
        if (
            config.rust_rules_enabled()
            and config.rust_parser_enabled()
            and not parse_statistics
            and not linter_logger.isEnabledFor(logging.INFO)
        ):
            limit_err = cls._check_max_parse_nodes(tokens, config)
            if limit_err is not None:
                return None, [limit_err], None, None

            from sqlfluff.core.parser.rust_parser import RustParser

            if RustParser is not None:
                parser = RustParser(config=config)
                try:
                    tree, rs_tree, materializer = parser.parse_lazy(
                        tuple(tokens), fname=fname, parse_statistics=parse_statistics
                    )
                except SQLParseError as err:
                    err = cls._anchor_parse_error(err, tokens)
                    linter_logger.info("PARSING FAILED! : %s", err)
                    return None, [err], None, None
                if tree is None and rs_tree is not None and materializer is not None:
                    return None, [], rs_tree, materializer
                if tree is not None:
                    return (
                        tree,
                        cls._extract_unparsable_violations(tree),
                        rs_tree,
                        None,
                    )
                return None, [], None, None

        parsed, parse_errors = cls._parse_tokens(
            tokens, config, fname=fname, parse_statistics=parse_statistics
        )
        return parsed, parse_errors, None, None

    @classmethod
    def parse_rendered(
        cls,
        rendered: RenderedFile,
        parse_statistics: bool = False,
    ) -> ParsedString:
        """Parse a rendered file."""
        tokens: Optional[Sequence[BaseSegment]]
        parsed_variants: list[ParsedVariant] = []
        _lexing_time = 0.0
        _parsing_time = 0.0

        for idx, variant in enumerate(rendered.templated_variants):
            t0 = time.monotonic()
            linter_logger.info("Parse Rendered. Lexing Variant %s", idx)
            tokens, lex_errors = cls._lex_templated_file(variant, rendered.config)
            t1 = time.monotonic()
            linter_logger.info("Parse Rendered. Parsing Variant %s", idx)
            rs_tree: Optional[Any] = None
            materialize_tree: Optional[Callable[[Any], BaseSegment]] = None
            if tokens:
                parsed, parse_errors, rs_tree, materialize_tree = (
                    cls._parse_tokens_lazy(
                        tokens,
                        rendered.config,
                        fname=rendered.fname,
                        parse_statistics=parse_statistics,
                    )
                )
            else:  # pragma: no cover
                parsed = None
                parse_errors = []
            _lt = t1 - t0
            _pt = time.monotonic() - t1
            linter_logger.info(
                "Parse Rendered. Variant %s. Lex in %s. Parse in %s.", idx, _lt, _pt
            )
            parsed_variants.append(
                ParsedVariant(
                    variant,
                    parsed,
                    lex_errors,
                    parse_errors,
                    rs_tree=rs_tree,
                    materialize_tree=materialize_tree,
                )
            )
            _lexing_time += _lt
            _parsing_time += _pt

        time_dict = {
            **rendered.time_dict,
            "lexing": _lexing_time,
            "parsing": _parsing_time,
        }
        return ParsedString(
            parsed_variants=parsed_variants,
            templating_violations=rendered.templater_violations,
            time_dict=time_dict,
            config=rendered.config,
            fname=rendered.fname,
            source_str=rendered.source_str,
        )

    @classmethod
    def lint_fix_parsed(
        cls,
        tree: BaseSegment,
        config: FluffConfig,
        rule_pack: RulePack,
        fix: bool = False,
        fname: Optional[str] = None,
        templated_file: Optional["TemplatedFile"] = None,
        formatter: Optional[FormatterInterface] = None,
    ) -> tuple[BaseSegment, list[SQLBaseError], Optional[IgnoreMask], RuleTimingsType]:
        """Lint and optionally fix a tree object."""
        try:
            return cls._lint_fix_parsed(
                tree, config, rule_pack, fix, fname, templated_file, formatter
            )
        finally:
            # Drop the crawlers' walk index on every exit (loop limit, errors
            # too), so it doesn't hold this tree alive into the next file.
            forget_walk_index()

    @classmethod
    def _lint_fix_parsed(
        cls,
        tree: BaseSegment,
        config: FluffConfig,
        rule_pack: RulePack,
        fix: bool = False,
        fname: Optional[str] = None,
        templated_file: Optional["TemplatedFile"] = None,
        formatter: Optional[FormatterInterface] = None,
    ) -> tuple[BaseSegment, list[SQLBaseError], Optional[IgnoreMask], RuleTimingsType]:
        # Keep track of the linting errors on the very first linter pass. The
        # list of issues output by "lint" and "fix" only includes issues present
        # in the initial SQL code, EXCLUDING any issues that may be created by
        # the fixes themselves.
        initial_linting_errors = []
        # A placeholder for the fixes we had on the previous loop
        last_fixes: Optional[list[LintFix]] = None
        # Keep a set of previous versions to catch infinite loops.
        previous_versions: set[tuple[str, tuple["SourceFix", ...]]] = {(tree.raw, ())}
        # Keep a buffer for recording rule timings.
        rule_timings: RuleTimingsType = []

        # If we are fixing then we want to loop up to the runaway_limit, otherwise just
        # once for linting.
        loop_limit = config.get("runaway_limit") if fix else 1

        # Dispatch the output for the lint header
        if formatter:
            formatter.dispatch_lint_header(
                fname or "<filename>", sorted(rule_pack.codes())
            )

        # Look for comment segments which might indicate lines to ignore.
        disable_noqa_except: Optional[str] = config.get("disable_noqa_except")
        if not config.get("disable_noqa") or disable_noqa_except:
            allowed_rules_ref_map = cls.allowed_rule_ref_map(
                rule_pack.reference_map, disable_noqa_except
            )
            ignore_mask, ivs = IgnoreMask.from_tree(
                tree, allowed_rules_ref_map, dialect=config.get("dialect_obj")
            )
            initial_linting_errors += ivs
        else:
            ignore_mask = None

        save_tree = tree
        # There are two phases of rule running.
        # 1. The main loop is for most rules. These rules are assumed to
        # interact and cause a cascade of fixes requiring multiple passes.
        # These are run the `runaway_limit` number of times (default 10).
        # 2. The post loop is for post-processing rules, not expected to trigger
        # any downstream rules, e.g. capitalization fixes.
        # After the first pass `rules_this_phase` keeps the full rule list, so
        # the main loops also run the post rules. The post phase then runs them
        # again (up to twice, once to fix and once to check the result), unless
        # it is skipped as described below.
        phases = ["main"]
        if fix:
            phases.append("post")
        post_rules = (
            [rule for rule in rule_pack.rules if rule.lint_phase == "post"]
            if fix
            else []
        )
        # Set when the main phase ends stable, no rule returned fixes in its
        # final loop, and that loop's rule list included every post-phase rule.
        # Rules are assumed to give the same result on an unchanged tree, so the
        # post phase would return no fixes. The rule list check always passes
        # today. It keeps the post phase running if the main loops ever stop
        # including the post rules.
        skip_post_phase = False
        arena_session = _RustArenaSession(config, templated_file, ignore_mask)
        # In fix=False mode, the tree is never mutated: pre-evaluate ALL
        # Rust-batch rules in 1 single FFI call (sharing 1 ReflowSequence
        # across LT01, LT02, LT05 even when Python rules sit between them).
        precomputed_lint: dict[int, tuple[int, Any, float]] = {}
        precomputed_rs_tree: Optional[Any] = None
        is_plain_literal = cls._is_plain_literal_file(templated_file)
        if (
            not fix
            and config.rust_rules_enabled()
            and templated_file is not None
            and not tree.source_fixes
        ):
            lint_plan = _get_rust_lint_batch_plan(rule_pack, config)
            if lint_plan.batch is not None:
                cand_rs_tree = lint_plan.batched_crawlers[0]._get_or_rebuild_rust_tree(
                    tree, templated_file, config
                )
                if cand_rs_tree is not None and not cand_rs_tree.has_unparsable:
                    try:
                        batch_results = _sqlfluffrs_mod.eval_rust_rule_batch(
                            cand_rs_tree, lint_plan.batch, 0, False
                        )
                    except (bdb.BdbQuit, KeyboardInterrupt):  # pragma: no cover
                        raise
                    except Exception:
                        batch_results = []
                    if batch_results:
                        precomputed_rs_tree = cand_rs_tree
                        for b_slot, kind_tag, payload, elapsed in batch_results:
                            precomputed_lint[lint_plan.slot_to_rule_idx[b_slot]] = (
                                kind_tag,
                                payload,
                                elapsed,
                            )

        for phase in phases:
            if phase == "post" and skip_post_phase:
                linter_logger.info(
                    "Skipping post phase, the final main loop returned no fixes."
                )
                continue
            if len(phases) > 1:
                rules_this_phase = [
                    rule for rule in rule_pack.rules if rule.lint_phase == phase
                ]
            else:
                rules_this_phase = rule_pack.rules

            for loop in range(loop_limit if phase == "main" else 2):

                def is_first_linter_pass() -> bool:
                    return phase == phases[0] and loop == 0

                # Additional newlines are to assist in scanning linting loops
                # during debugging.
                linter_logger.info(
                    f"\n\nEntering linter phase {phase}, loop {loop + 1}/{loop_limit}\n"
                )
                changed = False
                fixes_returned = False

                if is_first_linter_pass():
                    # In order to compute initial_linting_errors correctly, need
                    # to run all rules on the first loop of the main phase.
                    rules_this_phase = rule_pack.rules
                progress_bar_crawler, crawlers = cls._make_rule_progress_bar(
                    rules_this_phase
                )

                for rule_idx, crawler in enumerate(crawlers):
                    # Performance: After first loop pass, skip rules that don't
                    # do fixes. Any results returned won't be seen by the user
                    # anyway (linting errors ADDED by rules changing SQL, are
                    # not reported back to the user - only initial linting errors),
                    # so there's absolutely no reason to run them.
                    if (
                        fix
                        and not is_first_linter_pass()
                        and not crawler.is_fix_compatible
                    ):
                        continue

                    if progress_bar_crawler is not None:
                        progress_bar_crawler.set_description(f"rule {crawler.code}")

                    if not fix and rule_idx in precomputed_lint:
                        kind_tag, payload, batch_elapsed = precomputed_lint[rule_idx]
                        if kind_tag != _RUST_BATCH_DECLINED:
                            if not payload:
                                rule_timings.append(
                                    (crawler.code, crawler.name, batch_elapsed)
                                )
                                continue
                            assert templated_file is not None
                            if kind_tag == _RUST_BATCH_LEAF_EDITS:
                                filtered_leaf = cls._filter_arena_leaf_edits(
                                    precomputed_rs_tree,
                                    templated_file,
                                    is_plain_literal,
                                    crawler,
                                    payload,
                                    ignore_mask,
                                    need_errors=True,
                                )
                                if filtered_leaf is not None:
                                    initial_linting_errors.extend(filtered_leaf[0])
                                    rule_timings.append(
                                        (crawler.code, crawler.name, batch_elapsed)
                                    )
                                    continue
                            else:
                                filtered_arena = cls._filter_arena_results(
                                    precomputed_rs_tree,
                                    templated_file,
                                    is_plain_literal,
                                    crawler,
                                    payload,
                                    ignore_mask,
                                    need_errors=True,
                                )
                                if filtered_arena is not None:
                                    initial_linting_errors.extend(filtered_arena[0])
                                    rule_timings.append(
                                        (crawler.code, crawler.name, batch_elapsed)
                                    )
                                    continue

                    t0 = time.monotonic()

                    arena_outcome = arena_session.try_run_rule(
                        crawler=crawler,
                        tree=tree,
                        fix=fix,
                        fname=fname,
                        is_first_pass=is_first_linter_pass(),
                        previous_versions=previous_versions,
                        initial_linting_errors=initial_linting_errors,
                        warn_unfixable=cls._warn_unfixable,
                    )
                    if arena_outcome is not None:
                        arena_fixes, arena_changed = arena_outcome
                        fixes_returned |= arena_fixes
                        if arena_changed:
                            changed = True
                            last_fixes = None
                            continue
                        rule_timings.append(
                            (crawler.code, crawler.name, time.monotonic() - t0)
                        )
                        continue

                    tree = arena_session.flush(tree, fname=fname)

                    # fixes should be a dict {} with keys edit, delete, create
                    # delete is just a list of segments to delete
                    # edit and create are list of tuples. The first element is
                    # the "anchor", the segment to look for either to edit or to
                    # insert BEFORE. The second is the element to insert or create.
                    linting_errors, _, fixes, _ = crawler.crawl(
                        tree,
                        dialect=config.get("dialect_obj"),
                        fix=fix,
                        templated_file=templated_file,
                        ignore_mask=ignore_mask,
                        fname=fname,
                        config=config,
                    )
                    if is_first_linter_pass():
                        initial_linting_errors += linting_errors

                    if fix and fixes:
                        fixes_returned = True
                        linter_logger.info(f"Applying Fixes [{crawler.code}]: {fixes}")
                        # Do some sanity checks on the fixes before applying.
                        anchor_info = compute_anchor_edit_info(fixes)
                        if any(
                            not info.is_valid for info in anchor_info.values()
                        ):  # pragma: no cover
                            message = (
                                f"Rule {crawler.code} returned conflicting "
                                "fixes with the same anchor. This is only "
                                "supported for create_before+create_after, so "
                                "the fixes will not be applied. "
                            )
                            for uuid, info in anchor_info.items():
                                if not info.is_valid:
                                    message += f"\n{uuid}:"
                                    for _fix in info.fixes:
                                        message += f"\n    {_fix}"
                            cls._report_conflicting_fixes_same_anchor(message)
                            for lint_result in linting_errors:
                                lint_result.fixes = []
                        elif fixes == last_fixes:
                            # If we generate the same fixes two times in a row,
                            # that means we're in a loop, and we want to stop.
                            # (Fixes should address issues, hence different
                            # and/or fewer fixes next time.)
                            # This is most likely because fixes could not be safely
                            # applied last time, so we should stop gracefully.
                            linter_logger.debug(
                                f"Fixes generated for {crawler.code} are the same as "
                                "the previous pass. Assuming that we cannot apply them "
                                "safely. Passing gracefully."
                            )
                        else:
                            # This is the happy path. We have fixes, now we want to
                            # apply them.
                            last_fixes = fixes
                            rs_applied = None
                            if tree._rs_tree is not None and not tree.source_fixes:
                                from sqlfluff.core.parser.rust_parser import (
                                    apply_fixes_rust,
                                )

                                rs_applied = apply_fixes_rust(
                                    tree, anchor_info, templated_file, config
                                )

                            if rs_applied is not None:
                                rs_new_raw, materialize = rs_applied
                                rs_loop_check = (rs_new_raw, ())
                                if rs_loop_check == (
                                    tree.raw,
                                    tuple(tree.source_fixes),
                                ):
                                    linter_logger.debug(
                                        f"Fixes for {crawler.code} could not be safely be "
                                        "applied. Likely due to initially unparsable file."
                                    )
                                elif rs_loop_check not in previous_versions:
                                    tree = materialize()
                                    arena_session.on_python_tree_changed()
                                    previous_versions.add(rs_loop_check)
                                    changed = True
                                    continue
                                else:
                                    cls._warn_unfixable(crawler.code)
                            else:
                                new_tree, _, _, _valid = apply_fixes(
                                    tree,
                                    config.get("dialect_obj"),
                                    crawler.code,
                                    anchor_info,
                                    fix_even_unparsable=config.get(
                                        "fix_even_unparsable"
                                    ),
                                    max_parse_depth=config.get("max_parse_depth"),
                                    max_parse_nodes=config.get("max_parse_nodes"),
                                    use_rust_parser=config.rust_parser_enabled(),
                                    lexer=Lexer(config=config),
                                )

                                # Check for infinite loops. We use a combination of the
                                # fixed templated file and the list of source fixes to
                                # apply.
                                loop_check_tuple = (
                                    new_tree.raw,
                                    tuple(new_tree.source_fixes),
                                )
                                # Was anything actually applied? If not, then the fixes we
                                # had cannot be safely applied and we should stop trying.
                                if loop_check_tuple == (
                                    tree.raw,
                                    tuple(tree.source_fixes),
                                ):
                                    linter_logger.debug(
                                        f"Fixes for {crawler.code} could not be safely be "
                                        "applied. Likely due to initially unparsable file."
                                    )
                                elif not _valid:
                                    # The fixes result in an invalid file. Don't apply
                                    # the fix and skip onward. Show a warning.
                                    linter_logger.warning(
                                        f"Fixes for {crawler.code} not applied, as it "
                                        "would result in an unparsable file. Please "
                                        "report this as a bug with a minimal query "
                                        "which demonstrates this warning."
                                    )
                                elif loop_check_tuple not in previous_versions:
                                    # We've not seen this version of the file so
                                    # far. Continue.
                                    tree = new_tree
                                    arena_session.on_python_tree_changed()
                                    previous_versions.add(loop_check_tuple)
                                    changed = True
                                    continue
                                else:
                                    # Applying these fixes took us back to a state
                                    # which we've seen before. We're in a loop, so
                                    # we want to stop.
                                    cls._warn_unfixable(crawler.code)

                    # Record rule timing
                    rule_timings.append(
                        (crawler.code, crawler.name, time.monotonic() - t0)
                    )

                if fix and not changed:
                    # We did not change the file. Either the file is clean (no
                    # fixes), or any fixes which are present will take us back
                    # to a previous state.
                    linter_logger.info(
                        f"Fix loop complete for {phase} phase. Stability "
                        f"achieved after {loop}/{loop_limit} loops."
                    )
                    skip_post_phase = not fixes_returned and all(
                        rule in rules_this_phase for rule in post_rules
                    )
                    break
            else:
                if fix:
                    # The linter loop hit the limit before reaching a stable point
                    # (i.e. free of lint errors). If this happens, it's usually
                    # because one or more rules produced fixes which did not address
                    # the original issue **or** created new issues.
                    linter_logger.warning(
                        f"Loop limit on fixes reached [{loop_limit}]."
                    )

                    # Discard any fixes for the linting errors, since they caused a
                    # loop. IMPORTANT: By doing this, we are telling SQLFluff that
                    # these linting errors are "unfixable". This is important,
                    # because when "sqlfluff fix" encounters unfixable lint errors,
                    # it exits with a "failure" exit code, which is exactly what we
                    # want in this situation. (Reason: Although this is more of an
                    # internal SQLFluff issue, users deserve to know about it,
                    # because it means their file(s) weren't fixed.
                    for violation in initial_linting_errors:
                        if isinstance(violation, SQLLintError):
                            violation.fixes = []

                    # Return the original parse tree, before any fixes were applied.
                    # Reason: When the linter hits the loop limit, the file is often
                    # messy, e.g. some of the fixes were applied repeatedly, possibly
                    # other weird things. We don't want the user to see this junk!
                    return save_tree, initial_linting_errors, ignore_mask, rule_timings

            tree = arena_session.flush(tree, fname=fname)

        if config.get("ignore_templated_areas", default=True):
            initial_linting_errors = cls.remove_templated_errors(initial_linting_errors)

        if linter_logger.isEnabledFor(logging.INFO):
            linter_logger.info("\n###\n#\n# {}\n#\n###".format("Fixed Tree:"))
            linter_logger.info("\n" + tree.stringify())

        return tree, initial_linting_errors, ignore_mask, rule_timings

    @staticmethod
    def _is_plain_literal_file(templated_file: Optional["TemplatedFile"]) -> bool:
        """Return True if ``templated_file`` is an untemplated single-literal file."""
        return (
            templated_file is not None
            and len(templated_file.sliced_file) <= 1
            and (
                not templated_file.sliced_file
                or templated_file.sliced_file[0].slice_type == "literal"
            )
            and len(templated_file.raw_sliced) <= 1
            and (
                not templated_file.raw_sliced
                or templated_file.raw_sliced[0].slice_type == "literal"
            )
        )

    @staticmethod
    def _make_rule_progress_bar(
        rules: list[BaseRule],
    ) -> tuple["Optional[tqdm[BaseRule]]", Iterable[BaseRule]]:
        """Wrap ``rules`` in a ``tqdm`` bar when enabled in the main process.

        Skip ``tqdm`` when disabled or inside a worker: ``tqdm.__new__``
        creates a ``multiprocessing.RLock`` semaphore even when
        ``disable=True``, which leaks if a worker is terminated.
        """
        if (
            progress_bar_configuration.disable_progress_bar is not True
            and is_main_process.get()
        ):
            bar = tqdm(
                rules,
                desc="lint by rules",
                leave=False,
                disable=progress_bar_configuration.disable_progress_bar,
            )
            return bar, bar
        return None, rules

    @staticmethod
    def _build_arena_anchors(
        rs_tree: Any,
        templated_file: "TemplatedFile",
        anchor_indices: list[int],
    ) -> Optional[dict[int, _ArenaAnchor]]:
        """Fetch lightweight ``_ArenaAnchor`` instances for leaf indices."""
        if not anchor_indices:
            return {}
        raw_anchors = rs_tree.leaf_anchors_at(anchor_indices)
        if raw_anchors is None:
            return None
        return {
            idx: _ArenaAnchor(
                PositionMarker(
                    slice(s_start, s_end),
                    slice(t_start, t_end),
                    templated_file,
                    ln,
                    lp,
                ),
                raw=leaf_raw,
            )
            for idx, (s_start, s_end, t_start, t_end, ln, lp, leaf_raw) in zip(
                anchor_indices, raw_anchors
            )
        }

    @classmethod
    def _filter_arena_leaf_edits(
        cls,
        rs_tree: Any,
        templated_file: "TemplatedFile",
        is_plain_literal: bool,
        crawler: BaseRule,
        leaf_edits_full: list[tuple[int, str, str]],
        ignore_mask: Optional[IgnoreMask],
        need_errors: bool,
    ) -> Optional[tuple[list[SQLBaseError], list[tuple[int, str]]]]:
        """Filter leaf-edit results through template safety and ``ignore_mask``.

        Mirrors ``BaseRule._process_lint_result``: template-unsafe fixes are
        discarded (retaining the violation as unfixable), and noqa-ignored
        violations drop both the error and its fix while marking the directive
        used.
        """
        if not leaf_edits_full:
            return [], []
        check_template = not is_plain_literal and not crawler.template_safe_fixes
        check_noqa = ignore_mask is not None and ignore_mask.has_ignores
        if not need_errors and not check_template and not check_noqa:
            return [], [(idx, raw) for idx, raw, _ in leaf_edits_full]

        anchor_indices = list({idx for idx, _, _ in leaf_edits_full})
        anchors_by_idx = cls._build_arena_anchors(
            rs_tree, templated_file, anchor_indices
        )
        if anchors_by_idx is None:
            return None

        kept_errors: list[SQLBaseError] = []
        kept_edits: list[tuple[int, str]] = []
        for leaf_idx, fixed_raw, desc in leaf_edits_full:
            anchor = anchors_by_idx[leaf_idx]
            fix = _ArenaLintFix("replace", anchor, (fixed_raw,))
            fixes: list[Union[LintFix, _ArenaLintFix]] = [fix]
            keep_fix = True
            if check_template and arena_fixes_unsafe_for_template(
                [fix], templated_file
            ):
                fixes = []
                keep_fix = False
            if need_errors or check_noqa:
                err = SQLLintError(
                    rule=crawler,
                    segment=anchor,
                    fixes=fixes,
                    description=desc,
                )
                if check_noqa:
                    assert ignore_mask is not None
                    if not ignore_mask.ignore_masked_violations([err]):
                        continue
                if need_errors:
                    kept_errors.append(err)
            if keep_fix:
                kept_edits.append((leaf_idx, fixed_raw))
        return kept_errors, kept_edits

    @classmethod
    def _filter_arena_results(
        cls,
        rs_tree: Any,
        templated_file: "TemplatedFile",
        is_plain_literal: bool,
        crawler: BaseRule,
        arena_results: list[Any],
        ignore_mask: Optional[IgnoreMask],
        need_errors: bool,
    ) -> Optional[
        tuple[list[SQLBaseError], list[tuple[str, int, list[tuple[str, Any]]]]]
    ]:
        """Filter ``_eval_rust_arena`` results through template safety and ``ignore_mask``."""
        if not arena_results:
            return [], []
        check_template = not is_plain_literal and not crawler.template_safe_fixes
        check_noqa = ignore_mask is not None and ignore_mask.has_ignores
        if not need_errors and not check_template and not check_noqa:
            return [], [f for _, _, raw_fixes, _ in arena_results for f in raw_fixes]

        anchor_indices_set: set[int] = set()
        for anchor_idx, _, raw_fixes, _ in arena_results:
            if need_errors or check_noqa:
                anchor_indices_set.add(anchor_idx)
            if need_errors or check_template:
                for _, fix_idx, edits in raw_fixes:
                    anchor_indices_set.add(fix_idx)
                    if need_errors:
                        for edit_kind, val in edits:
                            if edit_kind == "existing":
                                anchor_indices_set.add(val)

        anchors_by_idx = cls._build_arena_anchors(
            rs_tree, templated_file, list(anchor_indices_set)
        )
        if anchors_by_idx is None:
            return None

        kept_errors: list[SQLBaseError] = []
        kept_raw_fixes: list[tuple[str, int, list[tuple[str, Any]]]] = []
        for anchor_idx, desc, raw_fixes, defer_to_fix in arena_results:
            arena_fixes: list[_ArenaLintFix] = []
            if need_errors or check_template:
                for edit_type, fix_idx, edits in raw_fixes:
                    fix_anchor = anchors_by_idx[fix_idx]
                    if not need_errors or edit_type == "delete":
                        edit_raws: Optional[tuple[str, ...]] = None
                    else:
                        raw_parts: list[str] = []
                        for edit_kind, val in edits:
                            if edit_kind == "existing":
                                raw_parts.append(anchors_by_idx[val].raw)
                            elif edit_kind in ("edit_target", "whitespace"):
                                raw_parts.append(val)
                            elif edit_kind == "newline":
                                raw_parts.append("\n")
                            elif edit_kind == "new_leaf":
                                raw_parts.append(val.raw)
                            elif edit_kind == "new_leaf_spec":
                                raw_parts.append(val[0])
                            else:  # pragma: no cover
                                return None
                        edit_raws = tuple(raw_parts)
                    arena_fixes.append(_ArenaLintFix(edit_type, fix_anchor, edit_raws))

            kept_raw = raw_fixes
            if (
                check_template
                and arena_fixes
                and arena_fixes_unsafe_for_template(arena_fixes, templated_file)
            ):
                arena_fixes = []
                kept_raw = []

            if need_errors or check_noqa:
                anchor = anchors_by_idx[anchor_idx]
                err = SQLLintError(
                    rule=crawler,
                    segment=anchor,
                    fixes=arena_fixes,
                    description=desc,
                    defer_to_fix=defer_to_fix,
                )
                if check_noqa:
                    assert ignore_mask is not None
                    if not ignore_mask.ignore_masked_violations([err]):
                        continue
                if need_errors:
                    kept_errors.append(err)
            if kept_raw:
                kept_raw_fixes.extend(kept_raw)
        return kept_errors, kept_raw_fixes

    @classmethod
    def _materialize_arena_errors(
        cls,
        rs_tree: Any,
        templated_file: "TemplatedFile",
        pending: list[tuple[BaseRule, bool, list[Any]]],
    ) -> Optional[list[SQLBaseError]]:
        """Build lightweight ``PositionMarker``-backed ``SQLLintError``s from arena indices."""
        if not pending:
            return []
        anchor_indices_set: set[int] = set()
        for _, is_leaf_edit, items in pending:
            if is_leaf_edit:
                for leaf_idx, _, _ in items:
                    anchor_indices_set.add(leaf_idx)
            else:
                for anchor_idx, _, raw_fixes, _ in items:
                    anchor_indices_set.add(anchor_idx)
                    for _, fix_idx, edits in raw_fixes:
                        anchor_indices_set.add(fix_idx)
                        for edit_kind, val in edits:
                            if edit_kind == "existing":
                                anchor_indices_set.add(val)

        anchors_by_idx = cls._build_arena_anchors(
            rs_tree, templated_file, list(anchor_indices_set)
        )
        if anchors_by_idx is None:
            return None

        errors: list[SQLBaseError] = []
        for crawler, is_leaf_edit, items in pending:
            if is_leaf_edit:
                for leaf_idx, fixed_raw, desc in items:
                    anchor = anchors_by_idx[leaf_idx]
                    errors.append(
                        SQLLintError(
                            rule=crawler,
                            segment=anchor,
                            fixes=[_ArenaLintFix("replace", anchor, (fixed_raw,))],
                            description=desc,
                        )
                    )
            else:
                for anchor_idx, desc, raw_fixes, defer_to_fix in items:
                    anchor = anchors_by_idx[anchor_idx]
                    fixes: list[Union[LintFix, _ArenaLintFix]] = []
                    for edit_type, fix_idx, edits in raw_fixes:
                        fix_anchor = anchors_by_idx[fix_idx]
                        if edit_type == "delete":
                            edit_raws: Optional[tuple[str, ...]] = None
                        else:
                            raw_parts: list[str] = []
                            for edit_kind, val in edits:
                                if edit_kind == "existing":
                                    raw_parts.append(anchors_by_idx[val].raw)
                                elif edit_kind in ("edit_target", "whitespace"):
                                    raw_parts.append(val)
                                elif edit_kind == "newline":
                                    raw_parts.append("\n")
                                elif edit_kind == "new_leaf":
                                    raw_parts.append(val.raw)
                                elif edit_kind == "new_leaf_spec":
                                    raw_parts.append(val[0])
                                else:  # pragma: no cover
                                    return None
                            edit_raws = tuple(raw_parts)
                        fixes.append(_ArenaLintFix(edit_type, fix_anchor, edit_raws))
                    errors.append(
                        SQLLintError(
                            rule=crawler,
                            segment=anchor,
                            fixes=fixes,
                            description=desc,
                            defer_to_fix=defer_to_fix,
                        )
                    )
        return errors

    @staticmethod
    def _raw_fixes_signature(
        cur_raw: str,
        rule_code: str,
        raw_fixes: list[tuple[str, int, list[tuple[str, Any]]]],
    ) -> tuple[Any, ...]:
        """Return a hashable signature for detecting repeated arena fixes.

        Includes ``cur_raw`` so identical numeric leaf indices across two
        different file states (after a rule changes leaf count) never trigger
        a false early stop.
        """
        return (
            cur_raw,
            rule_code,
            tuple(
                (
                    edit_type,
                    fix_idx,
                    tuple((edit_kind, val) for edit_kind, val in edits),
                )
                for edit_type, fix_idx, edits in raw_fixes
            ),
        )

    @classmethod
    def _lint_unmaterialized(
        cls,
        rs_tree: Any,
        templated_file: "TemplatedFile",
        is_plain_literal: bool,
        config: FluffConfig,
        rule_pack: RulePack,
        ignore_mask: Optional[IgnoreMask],
        noqa_violations: list[SQLBaseError],
        fname: Optional[str],
        formatter: Optional[FormatterInterface],
    ) -> Optional[
        tuple[
            list[SQLBaseError],
            Optional[IgnoreMask],
            RuleTimingsType,
            Any,
            Optional[list[FixPatch]],
        ]
    ]:
        """Run single-pass lint (``fix=False``) directly on an unmaterialized ``RsTree``."""
        dialect_obj = config.get("dialect_obj")
        rule_timings: RuleTimingsType = []
        pending: list[tuple[BaseRule, bool, list[Any]]] = []
        initial_linting_errors: list[SQLBaseError] = list(noqa_violations)
        fast_batch_anchors = is_plain_literal and not (
            ignore_mask is not None and ignore_mask.has_ignores
        )

        # Evaluate all Rust-batch rules in 1 single FFI call (sharing 1
        # ReflowSequence across LT01, LT02, LT05).
        lint_plan = _get_rust_lint_batch_plan(rule_pack, config)
        precomputed: dict[int, tuple[int, Any, float]] = {}
        if lint_plan.batch is not None:
            try:
                batch_results = _sqlfluffrs_mod.eval_rust_rule_batch(
                    rs_tree, lint_plan.batch, 0, False
                )
            except (bdb.BdbQuit, KeyboardInterrupt):  # pragma: no cover
                raise
            except Exception:
                return None
            for b_slot, kind_tag, payload, elapsed in batch_results:
                precomputed[lint_plan.slot_to_rule_idx[b_slot]] = (
                    kind_tag,
                    payload,
                    elapsed,
                )

        for rule_idx, crawler in enumerate(rule_pack.rules):
            if rule_idx in precomputed:
                kind_tag, payload, elapsed_time = precomputed[rule_idx]
                if kind_tag == _RUST_BATCH_DECLINED:
                    return None
                is_leaf_edit = kind_tag == _RUST_BATCH_LEAF_EDITS
                outcome: Optional[list[Any]] = payload
            else:
                t0 = time.monotonic()
                is_leaf_edit = (
                    type(crawler)._eval_rust_leaf_edits
                    is not BaseRule._eval_rust_leaf_edits
                )
                try:
                    if is_leaf_edit:
                        outcome = crawler._eval_rust_leaf_edits(
                            rs_tree, dialect_obj, config
                        )
                    else:
                        outcome = crawler._eval_rust_arena(rs_tree, dialect_obj, config)
                except (bdb.BdbQuit, KeyboardInterrupt):  # pragma: no cover
                    raise
                except Exception:
                    # Fall back to materialized lint_fix_parsed so BaseRule.crawl()
                    # records any unexpected exception as a recoverable violation.
                    return None
                if outcome is None:
                    return None
                elapsed_time = time.monotonic() - t0

            if outcome:
                if fast_batch_anchors:
                    pending.append((crawler, is_leaf_edit, outcome))
                elif is_leaf_edit:
                    filtered_leaf = cls._filter_arena_leaf_edits(
                        rs_tree,
                        templated_file,
                        is_plain_literal,
                        crawler,
                        outcome,
                        ignore_mask,
                        need_errors=True,
                    )
                    if filtered_leaf is None:
                        return None
                    initial_linting_errors.extend(filtered_leaf[0])
                else:
                    filtered_arena = cls._filter_arena_results(
                        rs_tree,
                        templated_file,
                        is_plain_literal,
                        crawler,
                        outcome,
                        ignore_mask,
                        need_errors=True,
                    )
                    if filtered_arena is None:
                        return None
                    initial_linting_errors.extend(filtered_arena[0])
            rule_timings.append((crawler.code, crawler.name, elapsed_time))

        if pending:
            batched_errors = cls._materialize_arena_errors(
                rs_tree, templated_file, pending
            )
            if batched_errors is None:
                return None
            initial_linting_errors.extend(batched_errors)

        if not is_plain_literal and config.get("ignore_templated_areas", default=True):
            initial_linting_errors = cls.remove_templated_errors(initial_linting_errors)

        if formatter:
            formatter.dispatch_lint_header(
                fname or "<filename>", sorted(rule_pack.codes())
            )
        return initial_linting_errors, ignore_mask, rule_timings, rs_tree, None

    @classmethod
    def _fix_unmaterialized(
        cls,
        rs_tree: Any,
        templated_file: "TemplatedFile",
        is_plain_literal: bool,
        config: FluffConfig,
        rule_pack: RulePack,
        ignore_mask: Optional[IgnoreMask],
        noqa_violations: list[SQLBaseError],
        fname: Optional[str],
        formatter: Optional[FormatterInterface],
    ) -> Optional[
        tuple[
            list[SQLBaseError],
            Optional[IgnoreMask],
            RuleTimingsType,
            Any,
            Optional[list[FixPatch]],
        ]
    ]:
        """Run the two-phase fix loop directly on an unmaterialized ``RsTree``."""
        from sqlfluff.core.parser.rust_parser import apply_arena_fixes_rust

        dialect_obj = config.get("dialect_obj")
        save_rs_tree = rs_tree
        cur_rs_tree = rs_tree
        cur_raw = templated_file.templated_str if is_plain_literal else cur_rs_tree.raw
        previous_versions: set[str] = {cur_raw}
        initial_linting_errors: list[SQLBaseError] = list(noqa_violations)
        rule_timings: RuleTimingsType = []
        last_fixes_sig: Optional[tuple[Any, ...]] = None
        loop_limit = config.get("runaway_limit")
        phases = ["main", "post"]
        post_rules = [rule for rule in rule_pack.rules if rule.lint_phase == "post"]
        skip_post_phase = False

        for phase in phases:
            if phase == "post" and skip_post_phase:
                continue
            rules_this_phase = [
                rule for rule in rule_pack.rules if rule.lint_phase == phase
            ]
            leaf_batch: Optional["RsLeafEditBatch"] = None

            for loop in range(loop_limit if phase == "main" else 2):
                is_first_pass = phase == phases[0] and loop == 0
                changed = False
                fixes_returned = False

                if is_first_pass:
                    rules_this_phase = rule_pack.rules

                progress_bar_crawler, crawlers = cls._make_rule_progress_bar(
                    rules_this_phase
                )

                for crawler in crawlers:
                    if not is_first_pass and not crawler.is_fix_compatible:
                        continue

                    if progress_bar_crawler is not None:
                        progress_bar_crawler.set_description(f"rule {crawler.code}")
                    t0 = time.monotonic()
                    is_leaf_edit = (
                        type(crawler)._eval_rust_leaf_edits
                        is not BaseRule._eval_rust_leaf_edits
                    )

                    if is_leaf_edit:
                        active_rs_tree = (
                            leaf_batch.tree if leaf_batch is not None else cur_rs_tree
                        )
                        try:
                            leaf_edits_full = crawler._eval_rust_leaf_edits(
                                active_rs_tree, dialect_obj, config
                            )
                        except (bdb.BdbQuit, KeyboardInterrupt):  # pragma: no cover
                            raise
                        except Exception:
                            return None
                        if leaf_edits_full is None:
                            return None
                        if not leaf_edits_full:
                            del active_rs_tree
                            rule_timings.append(
                                (crawler.code, crawler.name, time.monotonic() - t0)
                            )
                            continue

                        filtered_leaf = cls._filter_arena_leaf_edits(
                            active_rs_tree,
                            templated_file,
                            is_plain_literal,
                            crawler,
                            leaf_edits_full,
                            ignore_mask,
                            need_errors=is_first_pass,
                        )
                        if filtered_leaf is None:
                            return None
                        first_pass_errors, leaf_edits = filtered_leaf
                        if not leaf_edits:
                            del active_rs_tree
                            rule_timings.append(
                                (crawler.code, crawler.name, time.monotonic() - t0)
                            )
                            continue

                        if is_plain_literal:
                            new_batch: Optional["RsLeafEditBatch"] = None
                            if leaf_batch is None:
                                started = active_rs_tree.start_leaf_edit_batch(
                                    leaf_edits
                                )
                                new_batch, new_raw = (
                                    started if started is not None else (None, None)
                                )
                            else:
                                # Drop snapshot so Arc::make_mut mutates in place.
                                del active_rs_tree
                                new_raw = leaf_batch.apply(leaf_edits)

                            if new_raw is not None:
                                if is_first_pass and first_pass_errors:
                                    initial_linting_errors += first_pass_errors
                                fixes_returned = True
                                if (
                                    new_raw != cur_raw
                                    and new_raw not in previous_versions
                                ):
                                    if new_batch is not None:
                                        leaf_batch = new_batch
                                    cur_raw = new_raw
                                    previous_versions.add(new_raw)
                                    changed = True
                                    last_fixes_sig = None
                                    continue
                                if leaf_batch is not None:
                                    leaf_batch.rollback()
                                if new_raw != cur_raw:
                                    cls._warn_unfixable(crawler.code)
                                rule_timings.append(
                                    (crawler.code, crawler.name, time.monotonic() - t0)
                                )
                                continue

                        # Same-length batch declined (e.g. snake_case changed length)
                        # or templated file (use full arena_fix::position_new parity):
                        # flush batch and apply via general arena_fix below.
                        if leaf_batch is not None:
                            cur_rs_tree = leaf_batch.finish()
                            leaf_batch = None
                        all_raw_fixes: list[tuple[str, int, list[tuple[str, Any]]]] = [
                            ("replace", idx, [("edit_target", fixed_raw)])
                            for idx, fixed_raw in leaf_edits
                        ]
                    else:
                        if leaf_batch is not None:
                            cur_rs_tree = leaf_batch.finish()
                            leaf_batch = None
                        try:
                            arena_opt = crawler._eval_rust_arena(
                                cur_rs_tree, dialect_obj, config
                            )
                        except (bdb.BdbQuit, KeyboardInterrupt):  # pragma: no cover
                            raise
                        except Exception:
                            return None
                        if arena_opt is None:
                            return None
                        if not arena_opt:
                            rule_timings.append(
                                (crawler.code, crawler.name, time.monotonic() - t0)
                            )
                            continue
                        filtered_arena = cls._filter_arena_results(
                            cur_rs_tree,
                            templated_file,
                            is_plain_literal,
                            crawler,
                            arena_opt,
                            ignore_mask,
                            need_errors=is_first_pass,
                        )
                        if filtered_arena is None:
                            return None
                        first_pass_errors, all_raw_fixes = filtered_arena

                    if is_first_pass and first_pass_errors:
                        initial_linting_errors += first_pass_errors

                    if all_raw_fixes:
                        fixes_returned = True
                        fixes_sig = cls._raw_fixes_signature(
                            cur_raw, crawler.code, all_raw_fixes
                        )
                        if fixes_sig == last_fixes_sig:
                            linter_logger.debug(
                                f"Fixes generated for {crawler.code} are the same as "
                                "the previous pass. Assuming that we cannot apply them "
                                "safely. Passing gracefully."
                            )
                        else:
                            last_fixes_sig = fixes_sig
                            applied = apply_arena_fixes_rust(
                                cur_rs_tree,
                                all_raw_fixes,
                                bool(crawler._adjust_anchors),
                                templated_file,
                                config,
                            )
                            if applied is None:
                                return None
                            new_rs_tree, new_raw = applied
                            if new_raw == cur_raw:
                                linter_logger.debug(
                                    f"Fixes for {crawler.code} could not be safely be "
                                    "applied. Likely due to initially unparsable file."
                                )
                            elif new_raw not in previous_versions:
                                cur_rs_tree = new_rs_tree
                                cur_raw = new_raw
                                previous_versions.add(new_raw)
                                changed = True
                                continue
                            else:
                                cls._warn_unfixable(crawler.code)

                    rule_timings.append(
                        (crawler.code, crawler.name, time.monotonic() - t0)
                    )

                if not changed:
                    skip_post_phase = not fixes_returned and all(
                        rule in rules_this_phase for rule in post_rules
                    )
                    break
            else:
                linter_logger.warning(f"Loop limit on fixes reached [{loop_limit}].")
                for violation in initial_linting_errors:
                    if isinstance(violation, SQLLintError):
                        violation.fixes = []
                if formatter:
                    formatter.dispatch_lint_header(
                        fname or "<filename>", sorted(rule_pack.codes())
                    )
                return (
                    initial_linting_errors,
                    ignore_mask,
                    rule_timings,
                    save_rs_tree,
                    [],
                )

            if leaf_batch is not None:
                cur_rs_tree = leaf_batch.finish()
                leaf_batch = None

        if not is_plain_literal and config.get("ignore_templated_areas", default=True):
            initial_linting_errors = cls.remove_templated_errors(initial_linting_errors)

        source_patches = generate_source_patches_from_rs_tree(
            cur_rs_tree, templated_file
        )
        if formatter:
            formatter.dispatch_lint_header(
                fname or "<filename>", sorted(rule_pack.codes())
            )
        return (
            initial_linting_errors,
            ignore_mask,
            rule_timings,
            cur_rs_tree,
            source_patches,
        )

    @classmethod
    def _try_lint_fix_unmaterialized(
        cls,
        variant: ParsedVariant,
        config: FluffConfig,
        rule_pack: RulePack,
        fix: bool,
        fname: Optional[str],
        formatter: Optional[FormatterInterface],
    ) -> Optional[
        tuple[
            list[SQLBaseError],
            Optional[IgnoreMask],
            RuleTimingsType,
            Any,
            Optional[list[FixPatch]],
        ]
    ]:
        """Run pure-Rust lint and fix directly on an unmaterialized ``RsTree``.

        Handles clean and dirty SQL — including files with ``noqa`` directives
        and Jinja/placeholder templates — without constructing Python
        ``BaseSegment`` trees. Returns ``None`` to trigger lazy materialization
        and fall back to ``lint_fix_parsed`` whenever a Python/plugin rule is
        in the rule pack, a Rust rule declines, an arena fix declines, or an
        unexpected exception occurs.
        """
        rs_tree = variant._rs_tree
        if (
            variant._tree is not None
            or rs_tree is None
            or not rs_tree.has_full_metadata
            or not config.rust_rules_enabled()
            or linter_logger.isEnabledFor(logging.INFO)
        ):
            return None

        if not all(crawler._supports_rust_arena() for crawler in rule_pack.rules):
            return None

        templated_file = variant.templated_file
        is_plain_literal = cls._is_plain_literal_file(templated_file)

        disable_noqa_except: Optional[str] = config.get("disable_noqa_except")
        noqa_enabled = not config.get("disable_noqa") or bool(disable_noqa_except)
        noqa_violations: list[SQLBaseError] = []
        if noqa_enabled:
            allowed_rules_ref_map = cls.allowed_rule_ref_map(
                rule_pack.reference_map, disable_noqa_except
            )
            ignore_mask: Optional[IgnoreMask]
            ignore_mask, noqa_violations = IgnoreMask.from_rs_tree(
                rs_tree,
                templated_file,
                allowed_rules_ref_map,
                dialect=config.get("dialect_obj"),
                include_placeholders=not is_plain_literal,
            )
        else:
            ignore_mask = None

        if not fix:
            return cls._lint_unmaterialized(
                rs_tree,
                templated_file,
                is_plain_literal,
                config,
                rule_pack,
                ignore_mask,
                noqa_violations,
                fname,
                formatter,
            )
        return cls._fix_unmaterialized(
            rs_tree,
            templated_file,
            is_plain_literal,
            config,
            rule_pack,
            ignore_mask,
            noqa_violations,
            fname,
            formatter,
        )

    @classmethod
    def lint_parsed(
        cls,
        parsed: ParsedString,
        rule_pack: RulePack,
        fix: bool = False,
        formatter: Optional[FormatterInterface] = None,
        encoding: str = "utf8",
    ) -> LintedFile:
        """Lint a ParsedString and return a LintedFile."""
        time_dict = parsed.time_dict
        tree: Optional[BaseSegment] = None
        lazy_rs_tree: Optional[Any] = None
        lazy_materialize: Optional[Callable[[Any], BaseSegment]] = None
        templated_file: Optional[TemplatedFile] = None
        merged_source_patches = None
        t0 = time.monotonic()

        root_variant = parsed.root_variant()
        if not root_variant:
            linter_logger.info(
                "lint_parsed found no valid root variant for %s", parsed.fname
            )

        # Always surface templating violations. If we found a valid root variant,
        # only seed parse/lex violations from that root variant; alternate variants
        # are used to discover extra linting errors, but parse failures in them
        # should not make an otherwise valid file fail linting/fixing.
        violations: list[SQLBaseError] = list(parsed.templating_violations)
        if root_variant:
            violations += root_variant.violations()
        else:
            violations += [
                violation
                for variant in parsed.parsed_variants
                for violation in variant.violations()
            ]

        # If there is a root variant, handle that first.
        if root_variant:
            linter_logger.info("lint_parsed - linting root variant (%s)", parsed.fname)
            variant_source_patches: list[list[Any]] = []
            unmat = cls._try_lint_fix_unmaterialized(
                root_variant,
                config=parsed.config,
                rule_pack=rule_pack,
                fix=fix,
                fname=parsed.fname,
                formatter=formatter,
            )
            if unmat is not None:
                (
                    initial_linting_errors,
                    ignore_mask,
                    rule_timings,
                    final_rs_tree,
                    unmat_source_patches,
                ) = unmat
                templated_file = root_variant.templated_file
                tree = None
                lazy_rs_tree = final_rs_tree
                lazy_materialize = root_variant._materialize_tree
                if fix:
                    assert unmat_source_patches is not None
                    variant_source_patches.append(unmat_source_patches)
            else:
                assert root_variant.tree  # We just checked this.
                (
                    fixed_tree,
                    initial_linting_errors,
                    ignore_mask,
                    rule_timings,
                ) = cls.lint_fix_parsed(
                    root_variant.tree,
                    config=parsed.config,
                    rule_pack=rule_pack,
                    fix=fix,
                    fname=parsed.fname,
                    templated_file=root_variant.templated_file,
                    formatter=formatter,
                )

                # Set legacy variables for the return payload.
                templated_file = root_variant.templated_file
                tree = fixed_tree
                if fix:
                    variant_source_patches.append(
                        generate_source_patches(fixed_tree, root_variant.templated_file)
                    )

            # We're only going to return the *initial* errors, rather
            # than any generated during the fixing cycle.
            violations += initial_linting_errors

            # Lint alternate variants (if they exist) so branch-specific violations from
            # templated code are surfaced in the final deduplicated result set.
            for idx, alternate_variant in enumerate(parsed.parsed_variants):
                if (
                    alternate_variant is root_variant
                    or not alternate_variant.has_tree()
                ):
                    continue
                linter_logger.info("lint_parsed - linting alt variant (%s)", idx)
                alt_unmat = cls._try_lint_fix_unmaterialized(
                    alternate_variant,
                    config=parsed.config,
                    rule_pack=rule_pack,
                    fix=fix,
                    fname=parsed.fname,
                    formatter=formatter,
                )
                if alt_unmat is not None:
                    alt_linting_errors, _, _, _, alt_source_patches = alt_unmat
                    violations += alt_linting_errors
                    if fix:
                        assert alt_source_patches is not None
                        variant_source_patches.append(alt_source_patches)
                    continue
                assert alternate_variant.tree
                (
                    alt_fixed_tree,
                    alt_linting_errors,
                    _,  # Ignore Mask
                    _,  # Timings
                ) = cls.lint_fix_parsed(
                    alternate_variant.tree,
                    config=parsed.config,
                    rule_pack=rule_pack,
                    fix=fix,
                    fname=parsed.fname,
                    templated_file=alternate_variant.templated_file,
                    formatter=formatter,
                )
                violations += alt_linting_errors
                if fix:
                    variant_source_patches.append(
                        generate_source_patches(
                            alt_fixed_tree,
                            alternate_variant.templated_file,
                        )
                    )

            if fix:
                merged_source_patches = merge_source_patches(variant_source_patches)

        # If no root variant, we should still apply ignores to any parsing
        # or templating fails.
        else:
            rule_timings = []
            disable_noqa_except: Optional[str] = parsed.config.get(
                "disable_noqa_except"
            )
            if parsed.config.get("disable_noqa") and not disable_noqa_except:
                # NOTE: This path is only accessible if there is no valid `tree`
                # which implies that there was a fatal templating fail. Even an
                # unparsable file will still have a valid tree.
                ignore_mask = None
            else:
                # Templating and/or parsing have failed. Look for "noqa"
                # comments (the normal path for identifying these comments
                # requires access to the parse tree, and because of the failure,
                # we don't have a parse tree).
                allowed_rules_ref_map = cls.allowed_rule_ref_map(
                    rule_pack.reference_map, disable_noqa_except
                )
                ignore_mask, ignore_violations = IgnoreMask.from_source_with_dialect(
                    parsed.source_str,
                    parsed.config.get("dialect_obj"),
                    allowed_rules_ref_map,
                )
                violations += ignore_violations

        # Update the timing dict
        time_dict["linting"] = time.monotonic() - t0

        # We process the ignore config here if appropriate
        for violation in violations:
            violation.ignore_if_in(parsed.config.get("ignore"))
            violation.warning_if_in(parsed.config.get("warnings"))

        linted_file = LintedFile(
            parsed.fname,
            # Deduplicate violations
            LintedFile.deduplicate_in_source_space(
                violations, merged_source_patches, parsed.config.get("max_line_length")
            ),
            FileTimings(time_dict, rule_timings),
            tree,
            ignore_mask=ignore_mask,
            templated_file=templated_file,
            encoding=encoding,
            source_patches=merged_source_patches,
            rs_tree=lazy_rs_tree,
            materialize_tree=lazy_materialize,
        )

        # This is the main command line output from linting.
        if formatter:
            formatter.dispatch_file_violations(
                parsed.fname,
                linted_file,
                only_fixable=fix,
                warn_unused_ignores=parsed.config.get("warn_unused_ignores"),
            )

        # Safety flag for unset dialects
        if linted_file.get_violations(
            fixable=True if fix else None, types=SQLParseError
        ):
            if formatter:  # pragma: no cover TODO?
                formatter.dispatch_dialect_warning(
                    # The dialect property is the string, not the dialect object
                    cast(str, parsed.config.get("dialect"))
                )

        return linted_file

    @classmethod
    def allowed_rule_ref_map(
        cls, reference_map: dict[str, set[str]], disable_noqa_except: Optional[str]
    ) -> dict[str, set[str]]:
        """Generate a noqa rule reference map."""
        # disable_noqa_except is not set, return the entire map.
        if not disable_noqa_except:
            return reference_map
        output_map = reference_map
        # Add the special rules so they can be excluded for `disable_noqa_except` usage
        for special_rule in ["PRS", "LXR", "TMP"]:
            output_map[special_rule] = {special_rule}
        # Expand glob usage of rules
        unexpanded_rules = tuple(r.strip() for r in disable_noqa_except.split(","))
        noqa_set = set()
        for r in unexpanded_rules:
            r_lower = r.lower()
            for k, v in output_map.items():
                if fnmatch.fnmatchcase(k.lower(), r_lower):
                    noqa_set |= v
        # Return a new map with only the excluded rules
        return {k: v.intersection(noqa_set) for k, v in output_map.items()}

    @classmethod
    def lint_rendered(
        cls,
        rendered: RenderedFile,
        rule_pack: RulePack,
        fix: bool = False,
        formatter: Optional[FormatterInterface] = None,
    ) -> LintedFile:
        """Take a RenderedFile and return a LintedFile."""
        parsed = cls.parse_rendered(rendered)
        return cls.lint_parsed(
            parsed,
            rule_pack=rule_pack,
            fix=fix,
            formatter=formatter,
            encoding=rendered.encoding,
        )

    # ### Instance Methods
    # These are tied to a specific instance and so are not necessarily
    # safe to use in parallel operations.

    def render_string(
        self, in_str: str, fname: str, config: FluffConfig, encoding: str
    ) -> RenderedFile:
        """Template the file."""
        # Start the templating timer
        t0 = time.monotonic()

        # Newlines are normalised to unix-style line endings (\n).
        # The motivation is that Jinja normalises newlines during templating and
        # we want consistent mapping between the raw and templated slices.
        in_str = self._normalise_newlines(in_str)

        # Since Linter.__init__() does not require a dialect to be specified,
        # check for one now. (We're processing a string, not a file, so we're
        # not going to pick up a .sqlfluff or other config file to provide a
        # missing dialect at this point.)
        config.verify_dialect_specified()
        if config.get("templater_obj") != self.templater:
            linter_logger.warning(
                f"Attempt to set templater to {config.get('templater_obj').name} "
                f"failed. Using {self.templater.name} templater. Templater cannot "
                "be set in a .sqlfluff file in a subdirectory of the current "
                "working directory. It can be set in a .sqlfluff in the current "
                "working directory. See Nesting section of the docs for more "
                "details."
            )

        linter_logger.info("Rendering String [%s] (%s)", self.templater.name, fname)
        variant_limit = config.get("render_variant_limit")
        templated_variants: list[TemplatedFile] = []
        templater_violations: list[SQLTemplaterError] = []

        try:
            for variant, templater_errs in self.templater.process_with_variants(
                in_str=in_str, fname=fname, config=config, formatter=self.formatter
            ):
                if variant:
                    templated_variants.append(variant)
                # Duplicate templater errors can arise across variants. Final
                # linted output deduplicates these in source space, but the
                # intermediate ParsedString still preserves the per-variant list.
                templater_violations += templater_errs
                if len(templated_variants) >= variant_limit:
                    # Stop if we hit the limit.
                    break
        except SQLTemplaterError as templater_err:
            # Fatal templating error. Capture it and don't generate a variant.
            templater_violations.append(templater_err)
        except SQLFluffSkipFile as skip_file_err:  # pragma: no cover
            skip_file_err.log(linter_logger)

        if not templated_variants:
            linter_logger.info("TEMPLATING FAILED: %s", templater_violations)

        linter_logger.info("Rendered %s variants", len(templated_variants))

        # Record time
        time_dict = {"templating": time.monotonic() - t0}

        return RenderedFile(
            templated_variants,
            templater_violations,
            config,
            time_dict,
            fname,
            encoding,
            in_str,
        )

    def render_file(self, fname: str, root_config: FluffConfig) -> RenderedFile:
        """Load and render a file with relevant config."""
        # Load the raw file.
        raw_file, config, encoding = self.load_raw_file_and_config(
            fname, root_config, self._dir_config(fname, root_config)
        )
        # Render the file
        return self.render_string(raw_file, fname, config, encoding)

    def parse_string(
        self,
        in_str: str,
        fname: str = "<string>",
        config: Optional[FluffConfig] = None,
        encoding: str = "utf-8",
        parse_statistics: bool = False,
    ) -> ParsedString:
        """Parse a string."""
        violations: list[SQLBaseError] = []

        # Dispatch the output for the template header (including the config diff)
        if self.formatter:
            self.formatter.dispatch_template_header(fname, self.config, config)

        # Just use the local config from here:
        config = (config or self.config).copy()

        # Scan the raw file for config commands.
        config.process_raw_file_for_config(in_str, fname)
        rendered = self.render_string(in_str, fname, config, encoding)
        violations += rendered.templater_violations

        # Dispatch the output for the parse header
        if self.formatter:
            self.formatter.dispatch_parse_header(fname)

        return self.parse_rendered(rendered, parse_statistics=parse_statistics)

    def fix(
        self,
        tree: BaseSegment,
        config: Optional[FluffConfig] = None,
        fname: Optional[str] = None,
        templated_file: Optional["TemplatedFile"] = None,
    ) -> tuple[BaseSegment, list[SQLBaseError]]:
        """Return the fixed tree and violations from lintfix when we're fixing."""
        config = config or self.config
        rule_pack = self.get_rulepack(config=config)
        fixed_tree, violations, _, _ = self.lint_fix_parsed(
            tree,
            config,
            rule_pack,
            fix=True,
            fname=fname,
            templated_file=templated_file,
            formatter=self.formatter,
        )
        return fixed_tree, violations

    def lint(
        self,
        tree: BaseSegment,
        config: Optional[FluffConfig] = None,
        fname: Optional[str] = None,
        templated_file: Optional["TemplatedFile"] = None,
    ) -> list[SQLBaseError]:
        """Return just the violations from lintfix when we're only linting."""
        config = config or self.config
        rule_pack = self.get_rulepack(config=config)
        _, violations, _, _ = self.lint_fix_parsed(
            tree,
            config,
            rule_pack,
            fix=False,
            fname=fname,
            templated_file=templated_file,
            formatter=self.formatter,
        )
        return violations

    def lint_string(
        self,
        in_str: str = "",
        fname: str = "<string input>",
        fix: bool = False,
        config: Optional[FluffConfig] = None,
        encoding: str = "utf8",
    ) -> LintedFile:
        """Lint a string.

        Returns:
            :obj:`LintedFile`: an object representing that linted file.

        """
        # Sort out config, defaulting to the built in config if no override
        config = config or self.config
        # Parse the string.
        parsed = self.parse_string(
            in_str=in_str,
            fname=fname,
            config=config,
        )
        # Get rules as appropriate
        rule_pack = self.get_rulepack(config=config)
        # Match the behaviour of the CLI (see `_handle_unparsable()`): if the
        # string contains unparsable sections, don't attempt any fixes unless
        # the user has explicitly opted in with `fix_even_unparsable`. Fixes in
        # the parsable parts of an otherwise unparsable file aren't safe to
        # apply, because the parse tree of the surrounding file is unreliable
        # (e.g. a keyword can be interpreted as an alias and then removed by a
        # fix). The CLI already refuses to persist such fixes, so without this
        # guard the string API silently returns a corrupted file.
        # Read the parsed config rather than the one passed in: inline
        # directives (`-- sqlfluff:fix_even_unparsable:True`) are applied to
        # the config attached to the parse result, and the CLI honours them.
        if fix and not parsed.config.get("fix_even_unparsable"):
            if any(
                isinstance(v, SQLParseError) and not v.ignore for v in parsed.violations
            ):
                linter_logger.info(
                    "Skipping fixes for %s: it contains parsing errors. Set "
                    "`fix_even_unparsable` to fix it anyway.",
                    fname,
                )
                fix = False
        # Lint the file and return the LintedFile
        return self.lint_parsed(
            parsed,
            rule_pack,
            fix=fix,
            formatter=self.formatter,
            encoding=encoding,
        )

    def lint_string_wrapped(
        self,
        string: str,
        fname: str = "<string input>",
        fix: bool = False,
        stdin_filename: Optional[str] = None,
    ) -> LintingResult:
        """Lint strings directly."""
        result = LintingResult()
        linted_path = LintedDir(fname)
        if stdin_filename:
            # This opens up additional files like `Untitled` in vscode where linting
            # may be desired.
            sql_exts = ("",)
            ignore_case = self.config.get(
                "ignore_paths_case_insensitive", default=False
            )
            for _ in paths_from_path(
                stdin_filename,
                target_file_exts=sql_exts,
                check_non_existent_file=True,
                ignore_paths_case_insensitive=ignore_case,
            ):
                linted_path.add(self.lint_string(string, fname=fname, fix=fix))
                # Only return the first item, as stdin should only be one
                break
        else:
            linted_path.add(self.lint_string(string, fname=fname, fix=fix))
        result.add(linted_path)
        result.stop_timer()
        return result

    def lint_path(
        self,
        path: str,
        fix: bool = False,
        ignore_non_existent_files: bool = False,
        ignore_files: bool = True,
        processes: Optional[int] = None,
    ) -> LintedDir:
        """Lint a path."""
        return self.lint_paths(
            (path,), fix, ignore_non_existent_files, ignore_files, processes
        ).paths[0]

    def lint_paths(
        self,
        paths: tuple[str, ...],
        fix: bool = False,
        ignore_non_existent_files: bool = False,
        ignore_files: bool = True,
        processes: Optional[int] = None,
        apply_fixes: bool = False,
        fixed_file_suffix: str = "",
        fix_even_unparsable: bool = False,
        retain_files: bool = True,
    ) -> LintingResult:
        """Lint an iterable of paths."""
        # If no paths specified - assume local
        if not paths:  # pragma: no cover
            paths = (os.getcwd(),)
        # Set up the result to hold what we get back
        result = LintingResult()

        expanded_paths: list[str] = []
        expanded_path_to_linted_dir = {}
        sql_exts = self.config.get("sql_file_exts", default=".sql").lower().split(",")
        ignore_case = self.config.get("ignore_paths_case_insensitive", default=False)

        for path in paths:
            linted_dir = LintedDir(path, retain_files=retain_files)
            result.add(linted_dir)
            for fname in paths_from_path(
                path,
                ignore_non_existent_files=ignore_non_existent_files,
                ignore_files=ignore_files,
                target_file_exts=sql_exts,
                ignore_paths_case_insensitive=ignore_case,
            ):
                expanded_paths.append(fname)
                expanded_path_to_linted_dir[fname] = linted_dir

        files_count = len(expanded_paths)
        if processes is None:
            processes = self.config.get("processes", default=1)
        assert processes is not None
        # Hard set processes to 1 if only 1 file is queued.
        # The overhead will never be worth it with one file.
        if files_count == 1:
            processes = 1

        # to avoid circular import
        from sqlfluff.core.linter.runner import get_runner

        runner, effective_processes = get_runner(
            self,
            self.config,
            processes=processes,
            allow_process_parallelism=self.allow_process_parallelism,
            retain_files=retain_files,
        )

        if self.formatter and effective_processes != 1:
            self.formatter.dispatch_processing_header(effective_processes)

        # Show files progress bar only when there is more than one.
        first_path = expanded_paths[0] if expanded_paths else ""
        progress_bar_files = tqdm(
            total=files_count,
            desc=f"file {first_path}",
            leave=False,
            disable=files_count <= 1 or progress_bar_configuration.disable_progress_bar,
        )

        runner_iterator = runner.run(expanded_paths, fix)
        try:
            for i, linted_file in enumerate(runner_iterator, start=1):
                linted_dir = expanded_path_to_linted_dir[linted_file.path]
                linted_dir.add(linted_file)
                # If any fatal errors, then stop iteration.
                if any(v.fatal for v in linted_file.violations):  # pragma: no cover
                    linter_logger.error("Fatal linting error. Halting further linting.")
                    break

                # If we're applying fixes, then do that here.
                if apply_fixes:
                    num_tmp_prs_errors = linted_file.num_violations(
                        types=TMP_PRS_ERROR_TYPES,
                        filter_ignore=False,
                        filter_warning=False,
                    )
                    if fix_even_unparsable or num_tmp_prs_errors == 0:
                        linted_file.persist_tree(
                            suffix=fixed_file_suffix, formatter=self.formatter
                        )

                # Progress bar for files is rendered only when there is more
                # than one file. Additionally, as it's updated after each loop,
                # we need to get file name from the next loop. This is why
                # `enumerate` starts with `1` and there is `i < len` to not
                # exceed files list length.
                progress_bar_files.update(n=1)
                if i < len(expanded_paths):
                    progress_bar_files.set_description(f"file {expanded_paths[i]}")
        finally:
            progress_bar_files.close()
            runner_close = getattr(runner_iterator, "close", None)
            if runner_close:
                runner_close()

        # Transfer skipped file count from the runner to the result.
        result.files_skipped = runner.skipped_file_count
        result.stop_timer()
        return result

    def parse_path(
        self,
        path: str,
        parse_statistics: bool = False,
    ) -> Iterator[ParsedString]:
        """Parse a path of sql files.

        NB: This a generator which will yield the result of each file
        within the path iteratively.
        """
        sql_exts = self.config.get("sql_file_exts", default=".sql").lower().split(",")
        ignore_case = self.config.get("ignore_paths_case_insensitive", default=False)
        for fname in paths_from_path(
            path,
            target_file_exts=sql_exts,
            ignore_paths_case_insensitive=ignore_case,
        ):
            if self.formatter:
                self.formatter.dispatch_path(path)
            # Load the file with the config and yield the result.
            try:
                raw_file, config, encoding = self.load_raw_file_and_config(
                    fname, self.config, self._dir_config(fname, self.config)
                )
            except SQLFluffSkipFile as s:
                s.log(linter_logger)
                continue
            yield self.parse_string(
                raw_file,
                fname=fname,
                config=config,
                encoding=encoding,
                parse_statistics=parse_statistics,
            )
