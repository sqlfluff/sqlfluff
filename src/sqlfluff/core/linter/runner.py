"""Implements runner classes used internally by the Linter class.

Implements various runner types for SQLFluff:
- Serial
- Parallel
  - Multiprocess (pipelined: template in main, lint in workers)
  - WarmWorker (persistent pool: template + lint in workers)
  - Multithread (used only by automated tests)
"""

import bdb
import functools
import logging
import multiprocessing
import multiprocessing.dummy
import multiprocessing.pool
import os
import pickle
import signal
import sys
import traceback
from abc import ABC, abstractmethod
from collections import Counter, defaultdict, deque
from collections.abc import Generator, Iterable, Iterator
from contextvars import ContextVar
from multiprocessing.shared_memory import SharedMemory
from types import TracebackType
from typing import TYPE_CHECKING, Any, Callable, NamedTuple, Optional, Union

from sqlfluff.core import FluffConfig, Linter
from sqlfluff.core.errors import SQLFluffSkipFile, SQLFluffUserError
from sqlfluff.core.linter import LintedFile, RenderedFile
from sqlfluff.core.linter.common import DeferredRenderTask
from sqlfluff.core.linter.linter import _selectable_by_nested_config
from sqlfluff.core.plugin.host import is_main_process

if TYPE_CHECKING:  # pragma: no cover
    from sqlfluff.core.formatter import FormatterInterface
    from sqlfluff.core.templaters import RawTemplater

linter_logger: logging.Logger = logging.getLogger("sqlfluff.linter")

PartialLintCallable = Callable[[], LintedFile]

# Module-level globals for warm worker state.
# Required because multiprocessing spawn creates fresh processes —
# the pool initializer and task functions share state only via
# module-level globals within each worker process.
_worker_init_data: Optional[dict[str, Any]] = None
_worker_linter_cache: Optional[Any] = None
_worker_init_ref: Optional[tuple[str, int]] = None

# Enable verbose warm worker logging via environment variable.
_WARM_WORKER_DEBUG = os.environ.get("SQLFLUFF_WARM_WORKER_DEBUG", "").lower() in (
    "1",
    "true",
    "yes",
)


def _warm_worker_log(msg: str) -> None:
    """Log from a worker process. Only active when SQLFLUFF_WARM_WORKER_DEBUG=1."""
    if _WARM_WORKER_DEBUG:
        print(f"[warm_worker {os.getpid()}] {msg}", file=sys.stderr, flush=True)


def _warm_worker_initializer(  # pragma: no cover
    init_modules: list[str],
    config_bytes: bytes,
    setup_func_module: Optional[str] = None,
    setup_func_name: Optional[str] = None,
) -> None:
    """Generic pool initializer for warm workers.

    Phase 1: Import specified modules to warm up the Python import cache.
    Phase 2: If a setup function is specified, call it with config_bytes
             for templater-specific initialization (e.g., register adapter).

    This function is templater-agnostic. Templater-specific logic lives
    in the setup function provided by the plugin (e.g., dbt's
    ``warm_worker_setup`` in the dbt templater module).
    """
    import importlib
    import time

    global _worker_init_data

    t0 = time.perf_counter()
    is_main_process.set(False)
    signal.signal(signal.SIGINT, signal.SIG_IGN)

    # Phase 1: Pre-import modules to warm up the import cache.
    for mod_name in init_modules:
        try:
            importlib.import_module(mod_name)
        except ImportError:
            _warm_worker_log(f"initializer: could not import {mod_name}")

    # Phase 2: Call templater-specific setup function.
    if setup_func_module and setup_func_name:
        try:
            setup_mod = importlib.import_module(setup_func_module)
            setup_func = getattr(setup_mod, setup_func_name)
            _worker_init_data = setup_func(config_bytes)
        except Exception as e:
            _warm_worker_log(f"initializer: setup function failed: {e}")
            _worker_init_data = {}
    else:
        _worker_init_data = {}

    _warm_worker_log(f"initializer: total {time.perf_counter() - t0:.3f}s")


def _warm_worker_receive_init(shm_info: tuple[str, int]) -> bool:  # pragma: no cover
    """Receive and merge init data from shared memory in a worker process.

    Pool scheduling can send several calls to the same worker. Tasks also
    check the shared-memory reference so workers missed here refresh lazily.
    """
    global _worker_init_data, _worker_linter_cache, _worker_init_ref

    # Reset cache so the next real task rebuilds with fresh init data.
    _worker_linter_cache = None

    shm_name, shm_size = shm_info
    shm = SharedMemory(name=shm_name, create=False)
    try:
        assert shm.buf is not None
        init_data_update = pickle.loads(shm.buf[:shm_size])
    finally:
        shm.close()
    if _worker_init_data is not None:
        _worker_init_data.update(init_data_update)
    else:
        _worker_init_data = init_data_update
    _worker_init_ref = shm_info
    _warm_worker_log(f"received init data ({shm_size / 1024:.1f} KB) via shared memory")
    return True


def _warm_worker_apply(
    args: tuple[str, bool, tuple[str, int], bool],
) -> Union["DelayedException", LintedFile]:
    """Worker function for warm workers that caches the templater.

    Tasks carry ``(fname, fix, shm_ref, retain_files)`` where ``shm_ref`` is a
    ``(name, size)`` pair identifying the current shared initialization data.
    Each worker refreshes when that reference changes, including workers
    missed by the pool broadcast and replacement workers after a crash.
    """
    import time

    global _worker_init_data, _worker_linter_cache, _worker_init_ref

    fname, fix, shm_ref, retain_files = args
    try:
        if _worker_init_ref != shm_ref:
            _warm_worker_receive_init(shm_ref)
        if _worker_linter_cache is None:
            # Rebuild after the first task or a change of initialization data.
            t0 = time.perf_counter()
            assert _worker_init_data is not None
            root_config: FluffConfig = _worker_init_data["root_config"]
            linter = Linter(config=root_config)
            templater = root_config.get_templater()
            if hasattr(templater, "init_from_worker_data"):
                templater.init_from_worker_data(  # pragma: no cover
                    _worker_init_data, root_config
                )
            linter.templater = templater
            # Pre-build and cache the rule pack for the root config.
            rule_pack = linter.get_rulepack(config=root_config)
            _worker_linter_cache = (linter, templater, root_config, rule_pack)
            _warm_worker_log(f"worker initialized in {time.perf_counter() - t0:.3f}s")
        else:
            linter, templater, root_config, rule_pack = _worker_linter_cache
            linter.templater = templater

        t_render = time.perf_counter()
        rendered = linter.render_file(fname, root_config)
        t_lint = time.perf_counter()
        # Reuse cached rule pack when file config matches root config.
        # Per-file overrides (inline noqa, directory .sqlfluff) get
        # a fresh pack; the common case skips get_rulepack entirely.
        if rendered.config is not root_config:
            rule_pack = linter.get_rulepack(config=rendered.config)
        result = Linter.lint_rendered(rendered, rule_pack, fix, None)
        t_done = time.perf_counter()
        _warm_worker_log(
            f"{os.path.basename(fname)}: "
            f"render={t_lint - t_render:.3f}s "
            f"lint={t_done - t_lint:.3f}s"
        )
        # Use the same result contract and tree optimisation as the regular
        # parallel runner. Retained files need their complete results; otherwise
        # preserve the templated file and segment counts for LintedDir records.
        return result if retain_files else ParallelRunner._without_unused_tree(result)
    except Exception as e:
        return DelayedException(e, fname=fname)


class _PreparedFile(NamedTuple):
    """A file with its effective config and the templater to render it."""

    fname: str
    # Only built in advance if needed to choose the templater.
    config: Optional[FluffConfig]
    templater: "RawTemplater"


class _WorkerState(NamedTuple):
    """What each parallel worker receives once, when its pool starts."""

    # The pickled root config, for templaters which render in the worker.
    pickled_root_config: Optional[bytes]
    # Whether the caller keeps each LintedFile. If not, workers can leave
    # out parse trees which the main process won't read.
    retain_files: bool
    # The root config, unpickled when the worker renders its first file.
    root_config: Optional[FluffConfig] = None


# Set in each worker by ParallelRunner._init_worker.
_worker_state: ContextVar[_WorkerState] = ContextVar(
    "_worker_state", default=_WorkerState(None, True)
)


class BaseRunner(ABC):
    """Base runner class."""

    def __init__(
        self,
        linter: Linter,
        config: FluffConfig,
    ) -> None:
        self.linter = linter
        self.config = config
        self.skipped_file_count: int = 0

    pass_formatter = True

    def _iter_prepared(self, fnames: list[str]) -> Iterator[_PreparedFile]:
        """Iterate through files with the templater for each, in render order.

        Files are grouped by templater, so each templater can sequence its
        own files. Those then fill the places in discovery order which that
        templater's files had. Each templater created for the operation is
        released after its last file.
        """
        with self.linter._templater_session() as session:
            groups: dict[int, list[tuple[int, _PreparedFile]]] = {}
            # The templater for the files in each directory, if it can be
            # chosen without their configs. Otherwise each file's config is
            # built here, and kept to render it.
            templater_by_dir: dict[str, Optional["RawTemplater"]] = {}
            for index, fname in enumerate(fnames):
                dirname = os.path.dirname(fname)
                if dirname not in templater_by_dir:
                    templater_by_dir[dirname] = self.linter._templater_for_path(
                        session, fname
                    )
                templater = templater_by_dir[dirname]
                config: Optional[FluffConfig] = None
                if templater is None:
                    config = self.config.make_child_from_path(
                        fname, require_dialect=False
                    )
                    # Any warning is logged when the file is rendered.
                    templater = self.linter._templater_for_config(
                        session, config, fname, warn=False
                    )
                groups.setdefault(id(templater), []).append(
                    (index, _PreparedFile(fname, config, templater))
                )
            ordered: dict[int, _PreparedFile] = {}
            for group in groups.values():
                first = group[0][1]
                templater = first.templater
                # The root templater is sequenced with the root config, and
                # others with the config of their first file.
                sequence_config = self.config
                if templater is not self.linter.templater:
                    sequence_config = first.config or self.config.make_child_from_path(
                        first.fname, require_dialect=False
                    )
                files_by_name: dict[str, deque[_PreparedFile]] = defaultdict(deque)
                for _, prepared in group:
                    files_by_name[prepared.fname].append(prepared)
                # A parallel run only passes the formatter to templaters
                # which render in the main process (e.g. dbt).
                formatter: Optional["FormatterInterface"] = None
                if self.pass_formatter or not templater.templates_in_worker:
                    formatter = self.linter.formatter
                sequenced = templater.sequence_files(
                    [prepared.fname for _, prepared in group],
                    config=sequence_config,
                    formatter=formatter,
                )
                for (index, _), fname in zip(group, sequenced):
                    ordered[index] = files_by_name[fname].popleft()
            remaining = Counter(id(prepared.templater) for prepared in ordered.values())
            for index in sorted(ordered):
                prepared = ordered[index]
                yield prepared
                remaining[id(prepared.templater)] -= 1
                if not remaining[id(prepared.templater)]:
                    session.release(prepared.templater)

    def _render(self, prepared: _PreparedFile) -> Optional[RenderedFile]:
        """Render a file, or return None if it's skipped."""
        try:
            if prepared.config is None:
                return self.linter.render_file(prepared.fname, self.config)
            raw_file, encoding = self.linter._load_raw_file(
                prepared.fname, prepared.config
            )
            return self.linter.render_string(
                raw_file, prepared.fname, prepared.config, encoding
            )
        except SQLFluffSkipFile as s:
            linter_logger.warning(str(s))
            self.skipped_file_count += 1
            return None

    def _lint_partial(self, rendered: RenderedFile, fix: bool) -> PartialLintCallable:
        """Make a callable which lints a rendered file."""
        # Generate a fresh ruleset
        rule_pack = self.linter.get_rulepack(config=rendered.config)
        return functools.partial(
            self.linter.lint_rendered,
            rendered,
            rule_pack,
            fix,
            # Formatters may or may not be passed. They don't pickle
            # nicely so aren't appropriate in a multiprocessing world.
            self.linter.formatter if self.pass_formatter else None,
        )

    def iter_rendered(self, fnames: list[str]) -> Iterator[tuple[str, RenderedFile]]:
        """Iterate through rendered files ready for linting."""
        for prepared in self._iter_prepared(fnames):
            rendered = self._render(prepared)
            if rendered is not None:
                yield prepared.fname, rendered

    def iter_partials(
        self,
        fnames: list[str],
        fix: bool = False,
    ) -> Iterator[tuple[str, Union[PartialLintCallable, DeferredRenderTask]]]:
        """Iterate through partials for linted files.

        Generates filenames and objects which return LintedFiles.
        """
        for fname, rendered in self.iter_rendered(fnames):
            yield fname, self._lint_partial(rendered, fix)

    @abstractmethod
    def run(self, fnames: list[str], fix: bool) -> Iterator[LintedFile]:
        """Run linting on the specified list of files."""
        ...

    @classmethod
    def _init_global(cls) -> None:
        """Initializes any global state.

        May be overridden by subclasses to apply global configuration, initialize
        logger state in child processes, etc.
        """
        pass

    @staticmethod
    def _handle_lint_path_exception(fname: Optional[str], e: BaseException) -> None:
        if isinstance(e, IOError):
            # IOErrors are caught in commands.py, so propagate it
            raise (e)  # pragma: no cover
        linter_logger.warning(
            f"""Unable to lint {fname} due to an internal error. \
Please report this as an issue with your query's contents and stacktrace below!
To hide this warning, add the failing file to .sqlfluffignore
{traceback.format_exc()}""",
        )


class SequentialRunner(BaseRunner):
    """Simple runner that does sequential processing."""

    def run(self, fnames: list[str], fix: bool) -> Iterator[LintedFile]:
        """Sequential implementation."""
        for fname, partial in self.iter_partials(fnames, fix=fix):
            try:
                if isinstance(partial, DeferredRenderTask):  # pragma: no cover
                    # DeferredRenderTask is normally only emitted by
                    # ParallelRunner.iter_partials.  Handle it here as a
                    # safety net: render + lint in one step in the main process.
                    rendered = self.linter.render_file(partial.fname, self.config)
                    rule_pack = self.linter.get_rulepack(config=rendered.config)
                    yield self.linter.lint_rendered(
                        rendered, rule_pack, partial.fix, self.linter.formatter
                    )
                else:
                    yield partial()
            except (bdb.BdbQuit, KeyboardInterrupt):  # pragma: no cover
                raise
            except Exception as e:
                self._handle_lint_path_exception(fname, e)


class ParallelRunner(BaseRunner):
    """Base class for parallel runner implementations (process or thread)."""

    POOL_TYPE: Callable[..., multiprocessing.pool.Pool]
    # Don't pass the formatter in a parallel world, they
    # don't pickle well.
    pass_formatter = False

    def __init__(
        self,
        linter: Linter,
        config: FluffConfig,
        processes: int,
        retain_files: bool = True,
    ) -> None:
        super().__init__(linter, config)
        self.processes = processes
        self.retain_files = retain_files

    def iter_partials(
        self,
        fnames: list[str],
        fix: bool = False,
    ) -> Generator[
        tuple[str, Union[PartialLintCallable, DeferredRenderTask]], None, None
    ]:
        """Iterate through partials or deferred tasks for parallel linting.

        For files whose templater supports worker-side rendering
        (``templates_in_worker = True``), we emit a lightweight
        ``DeferredRenderTask`` containing only the filename. The worker
        process calls ``render_file`` itself, with the root config it got
        when the pool started, keeping the full ``RenderedFile`` off the IPC
        boundary.

        For templaters that require main-process state (e.g. dbt), we
        template in the main process and emit a callable which lints the
        rendered file.
        """
        for prepared in self._iter_prepared(fnames):
            if prepared.templater.templates_in_worker:
                yield prepared.fname, DeferredRenderTask(prepared.fname, fix)
                continue
            rendered = self._render(prepared)
            if rendered is not None:
                yield prepared.fname, self._lint_partial(rendered, fix)

    def run(self, fnames: list[str], fix: bool) -> Iterator[LintedFile]:
        """Parallel implementation.

        Note that the partials are generated one at a time then
        passed directly into the pool as they're ready. This means
        the main thread can do the IO work while passing the parsing
        and linting work out to the threads.
        """
        # NOTE: We avoid using `with pool:` here because Pool.__exit__
        # calls pool.terminate() but NOT pool.join(). Without join(), worker
        # processes may still be alive when Python's resource_tracker runs at
        # shutdown, causing "leaked semaphore objects" warnings from the named
        # POSIX semaphores used by the pool's internal SimpleQueue locks.
        partials = self.iter_partials(fnames, fix=fix)
        pool = self._create_pool(
            self.processes,
            # Send each worker the root config once, rather than with every file.
            functools.partial(
                self._init_worker, self._root_config_for_workers(), self.retain_files
            ),
        )
        try:
            for lint_result in self._map(
                pool,
                self._apply,
                partials,
            ):
                handled = self._handle_result(lint_result, fix)
                if handled is not None:
                    yield handled
        except KeyboardInterrupt:  # pragma: no cover
            # On keyboard interrupt (Ctrl-C), terminate the workers.
            # Notify the user we've received the signal and are cleaning up,
            # in case it takes awhile.
            print("Received keyboard interrupt. Cleaning up and shutting down...")
        finally:
            try:
                pool.terminate()
            finally:
                pool.join()
                # Close the templater session now, even if we stopped early.
                partials.close()

    def _root_config_for_workers(self) -> Optional[bytes]:
        """The pickled root config to send each worker, so it can render files.

        It's needed if the root templater renders in workers, or if nested
        configuration may select one which does. Otherwise (e.g. dbt) every
        file is rendered in the main process.
        """
        if not _selectable_by_nested_config(self.linter.templater):
            return None
        config = self.config.copy()
        # Workers build each file's config, with its own dialect, from the
        # file's path, so they never use the root config's expanded dialect.
        # Leave it out: it's most of a pickled config, and the main process
        # waits for each new worker to read a large start-up message before
        # starting the next one.
        config._configs["core"]["dialect_obj"] = None
        return pickle.dumps(config)

    @classmethod
    def _init_worker(
        cls, pickled_root_config: Optional[bytes], retain_files: bool
    ) -> None:
        """Set up a pool worker, and keep what it needs for every file."""
        cls._init_global()
        _worker_state.set(_WorkerState(pickled_root_config, retain_files))

    @staticmethod
    def _apply(
        partial_tuple: tuple[str, Union[PartialLintCallable, DeferredRenderTask]],
    ) -> Union["DelayedException", LintedFile]:
        """Shim function used in parallel mode."""
        fname, task = partial_tuple
        state = _worker_state.get()
        try:
            if isinstance(task, DeferredRenderTask):
                root_config = state.root_config
                if root_config is None:
                    # Unpickle the root config here, on the worker's first
                    # file, rather than in its initializer: an error is then
                    # reported for the file instead of killing the worker, and
                    # any plugins it loads see that this isn't the main process.
                    assert state.pickled_root_config, "Worker has no root config."
                    root_config = pickle.loads(state.pickled_root_config)
                    _worker_state.set(state._replace(root_config=root_config))
                # Worker-side rendering: reconstruct a Linter from the root
                # config and do render + lint in one step, keeping the full
                # RenderedFile off the IPC boundary.
                linter = Linter(config=root_config)
                # FluffConfig.__getstate__ strips templater_obj to None before
                # pickling (it's designed for main-process use only). Since we
                # are deliberately rendering here in the worker, re-instantiate
                # the templater from the config's templater name.
                linter.templater = root_config.get_templater()
                rendered = linter.render_file(task.fname, root_config)
                rule_pack = linter.get_rulepack(config=rendered.config)
                linted_file = Linter.lint_rendered(rendered, rule_pack, task.fix, None)
            else:
                linted_file = task()
            if state.retain_files:
                return linted_file
            return ParallelRunner._without_unused_tree(linted_file)
        # Capture any exceptions and return as delayed exception to handle
        # in the main thread.
        except Exception as e:
            return DelayedException(e, fname=fname)
        # A worker's SIGTERM handler may raise this during pool.terminate(). If we
        # kept the worker alive here, that call would wait for it forever.
        except SystemExit:
            raise
        # Any other exception, such as a Rust panic, would end this worker without
        # a result, and the main process would wait for it forever. It might not
        # pickle, so we send a description of it instead.
        except BaseException as e:
            # NOTE: This is safe to call even if the exception can't be printed.
            description = "".join(traceback.format_exception_only(type(e), e))
            return DelayedException(RuntimeError(description.strip()), fname=fname)

    @staticmethod
    def _without_unused_tree(linted_file: LintedFile) -> LintedFile:
        """Leave out a parse tree which the main process won't read.

        When files aren't retained, the main process only reads a file's
        tree to write its fixes and to count its segments. Large trees are
        slow to send between processes, so we keep the tree only when the
        file has fixable violations, and otherwise send the counts instead.
        """
        if not linted_file.tree or linted_file.num_violations(
            fixable=True, filter_warning=False
        ):
            return linted_file
        return linted_file._replace(
            tree=None,
            segment_counts=(
                linted_file.tree.count_segments(raw_only=False),
                linted_file.tree.count_segments(raw_only=True),
            ),
        )

    def _handle_result(
        self,
        lint_result: Union["DelayedException", LintedFile],
        fix: bool,
    ) -> Optional[LintedFile]:
        """Process a single lint result, handling errors and formatting.

        Returns the LintedFile on success, None on error/skip.
        """
        if isinstance(lint_result, DelayedException):
            if isinstance(lint_result.ee, SQLFluffSkipFile):
                # A file was skipped (e.g. exceeded
                # large_file_skip_byte_limit). Log a plain warning,
                # not the "please report as bug" message.
                linter_logger.warning(str(lint_result.ee))
                self.skipped_file_count += 1
            else:
                try:
                    lint_result.reraise()
                except Exception as e:
                    self._handle_lint_path_exception(lint_result.fname, e)
            return None
        if self.linter.formatter:
            self.linter.formatter.dispatch_file_violations(
                lint_result.path,
                lint_result,
                only_fixable=fix,
                warn_unused_ignores=self.linter.config.get("warn_unused_ignores"),
            )
        return lint_result

    @classmethod
    def _init_global(cls) -> None:  # pragma: no cover
        """For the parallel runners indicate that we're not in the main thread."""
        is_main_process.set(False)
        super()._init_global()

    @classmethod
    def _create_pool(
        cls,
        processes: int,
        initializer: Callable[..., None],
        initargs: tuple[Any, ...] = (),
    ) -> multiprocessing.pool.Pool:
        return cls.POOL_TYPE(
            processes=processes, initializer=initializer, initargs=initargs
        )

    @classmethod
    @abstractmethod
    def _map(
        cls,
        pool: multiprocessing.pool.Pool,
        func: Callable[
            [tuple[str, Union[PartialLintCallable, DeferredRenderTask]]],
            Union["DelayedException", LintedFile],
        ],
        iterable: Iterable[tuple[str, Union[PartialLintCallable, DeferredRenderTask]]],
    ) -> Iterable[Union["DelayedException", LintedFile]]:  # pragma: no cover
        """Class-specific map method.

        NOTE: Must be overridden by an implementation.
        """
        ...


class MultiProcessRunner(ParallelRunner):
    """Runner that does parallel processing using multiple processes.

    Uses the pipelined approach: main process templates files sequentially,
    workers lint them in parallel. For templaters that support warm workers,
    use WarmWorkerRunner instead (selected automatically by get_runner).
    """

    # NOTE: Python 3.13 deprecates calling `Pool` without first setting
    # the context. The default was already "spawn" for MacOS and Windows
    # but was previously "fork" for other Linux platforms. From python
    # 3.14 onwards, the default will not be "fork" anymore.
    # In testing we've found no significant difference between "fork"
    # and "spawn", and so settle on "spawn" for all operating system.
    # https://docs.python.org/3/library/multiprocessing.html#contexts-and-start-methods
    POOL_TYPE = multiprocessing.get_context("spawn").Pool

    @classmethod
    def _init_global(cls) -> None:  # pragma: no cover
        super()._init_global()

        # Disable signal handling in the child processes to let the parent
        # control all KeyboardInterrupt handling (Control C). This is
        # necessary in order for keyboard interrupts to exit quickly and
        # cleanly. Adapted from this post:
        # https://stackoverflow.com/questions/11312525/catch-ctrlc-sigint-and-exit-multiprocesses-gracefully-in-python
        signal.signal(signal.SIGINT, signal.SIG_IGN)

    @classmethod
    def _map(
        cls,
        pool: multiprocessing.pool.Pool,
        func: Callable[
            [tuple[str, Union[PartialLintCallable, DeferredRenderTask]]],
            Union["DelayedException", LintedFile],
        ],
        iterable: Iterable[tuple[str, Union[PartialLintCallable, DeferredRenderTask]]],
    ) -> Iterable[Union["DelayedException", LintedFile]]:
        """Map using imap unordered.

        We use this so we can iterate through results as they arrive, and while other
        files are still being processed.
        """
        return pool.imap_unordered(  # pragma: no cover
            func=func, iterable=iterable
        )


class WarmWorkerRunner(MultiProcessRunner):
    """Runner using a persistent process pool with pre-warmed workers.

    Workers pre-import heavy modules during pool creation (overlapped
    with main-process compilation), then receive init data once and
    cache templater state across tasks. The pool persists across
    lint_paths() calls via storage on the templater instance.

    Selected automatically by get_runner() when the templater sets
    ``supports_warm_workers = True`` and implements the warm worker
    protocol (see RawTemplater docstring in base.py).

    Performance characteristics (200-model dbt project):
    - Cold start: pool init overlapped with manifest compile (~2.2s hidden)
    - Warm reuse: 3-4.5x speedup with 4-8 processes
    - Lightweight IPC: ~100 bytes per task (no FluffConfig per file)
    """

    def run(
        self, fnames: list[str], fix: bool
    ) -> Iterator[LintedFile]:  # pragma: no cover
        """Warm worker implementation with persistent pool."""
        import time

        # Cast is safe: _use_warm_workers() in get_runner verified attrs.
        templater: Any = self.linter.templater

        if self._nested_templater_set(fnames):
            # Warm workers render every file with the root templater's state
            # and file order. A templater set by nested config files may need
            # to render in the main process, or share state by its own
            # `session_key`, so use the general parallel runner instead.
            yield from super().run(fnames, fix)
            return

        t_start = time.perf_counter()

        # Step 1: Ensure templater config is compiled (fast, needed for
        # adapter type before pool creation).
        if hasattr(templater, "prepare_warm_worker_state"):
            templater.prepare_warm_worker_state(self.config, phase="config")

        # Step 2: Check if we can reuse the persistent pool.
        pool = templater._warm_pool
        pool_is_new = False

        if pool is None or templater._warm_pool_processes != self.processes:
            # Create a new persistent pool.
            if pool is not None:
                pool.terminate()
                pool.join()

            init_modules = self._get_init_modules(templater)
            config_bytes = templater.get_worker_config_bytes()
            setup_ref = self._get_setup_func_ref(templater)

            t_config = time.perf_counter()
            _warm_worker_log(
                f"main: creating persistent pool ({self.processes} workers), "
                f"config in {t_config - t_start:.3f}s"
            )

            pool = self.POOL_TYPE(
                processes=self.processes,
                initializer=_warm_worker_initializer,
                initargs=(init_modules, config_bytes, *setup_ref),
            )
            templater._warm_pool = pool
            templater._warm_pool_processes = self.processes
            pool_is_new = True

            t_pool = time.perf_counter()
            _warm_worker_log(
                f"main: pool created in {t_pool - t_config:.3f}s, compiling manifest..."
            )

        # Steps 3-6 are wrapped in try/except so that any failure (manifest
        # compilation, broadcast hang, worker crash, etc.) terminates the
        # pool and cleans up shared memory, ensuring the next call starts
        # fresh rather than reusing a broken pool.
        file_list: list[str] = []
        t_manifest = t_start
        t_dispatch = t_start
        try:
            # Step 3: Ensure manifest/project state is compiled (overlapped
            # with pool init on first call, instant on subsequent calls).
            # This can raise (e.g. a dbt compilation error), and the pool and
            # its workers already exist by now, so it belongs inside the
            # cleanup scope: otherwise a failed compile leaves the workers
            # running and the templater holding a broken pool.
            if hasattr(templater, "prepare_warm_worker_state"):
                templater.prepare_warm_worker_state(self.config, phase="manifest")

            t_manifest = time.perf_counter()

            # Step 4: Broadcast init data if config/manifest changed.
            state_changed = not pool_is_new and (
                getattr(templater, "_warm_pool_config", None) is not self.config
                or self._get_manifest_id(templater) != templater._warm_pool_manifest_id
            )
            need_init_data = pool_is_new or state_changed

            if need_init_data:
                init_data = templater.get_worker_init_data(self.config)
                data_bytes = pickle.dumps(init_data)
                shm_size = len(data_bytes)

                if shm_size > 50 * 1024 * 1024:
                    linter_logger.warning(
                        f"Large warm worker init data "
                        f"({shm_size / 1024 / 1024:.1f} MB). "
                        f"Each of {self.processes} workers will cache "
                        f"this in memory."
                    )

                # Replace any existing shared memory block.
                old_shm = templater._warm_shm
                if old_shm is not None:
                    try:
                        old_shm.close()
                        old_shm.unlink()
                    except Exception:
                        pass

                shm = SharedMemory(create=True, size=shm_size)
                assert shm.buf is not None
                shm.buf[:shm_size] = data_bytes
                templater._warm_shm = shm
                templater._warm_shm_size = shm_size

                templater._warm_pool_manifest_id = self._get_manifest_id(templater)
                templater._warm_pool_config = self.config
                _warm_worker_log(
                    f"main: init data ({shm_size / 1024:.1f} KB) "
                    f"written to shared memory '{shm.name}', "
                    f"setup {t_manifest - t_start:.3f}s"
                )

                # Broadcast init data to all workers with a timeout
                # so a hung worker doesn't block the main process forever.
                # Workers missed by this step initialize on their first task.
                _warm_worker_log("main: broadcasting init data to all workers")
                pool.map_async(
                    _warm_worker_receive_init,
                    [(shm.name, shm_size)] * self.processes,
                ).get(timeout=60)
            else:
                _warm_worker_log(
                    f"main: reusing pool + manifest, setup {t_manifest - t_start:.3f}s"
                )

            # Step 5: Respect the templater's file ordering. Some templaters
            # put dependencies first; sorting by size would destroy it.
            file_list = list(
                templater.sequence_files(fnames, config=self.config, formatter=None)
            )

            if file_list:
                _warm_worker_log(f"main: dispatching {len(file_list)} files")

            # Step 6: Dispatch tasks and collect results.
            t_dispatch = time.perf_counter()
            shm_ref = (
                templater._warm_shm.name,
                templater._warm_shm_size,
            )
            task_iter = (
                (fname, fix, shm_ref, self.retain_files) for fname in file_list
            )
            yield from self._dispatch_and_collect(pool, task_iter, fix)

        except KeyboardInterrupt:  # pragma: no cover
            print("Received keyboard interrupt. Cleaning up and shutting down...")
            self._terminate_pool(templater)
        except Exception:
            # Terminate pool on any error so next call starts fresh.
            self._terminate_pool(templater)
            raise
        else:
            _warm_worker_log(
                f"main: {len(file_list)} files completed in "
                f"{time.perf_counter() - t_dispatch:.3f}s"
            )

    def _nested_templater_set(self, fnames: list[str]) -> bool:
        """Whether nested config files set another templater for any file.

        If the root templater can't be replaced (e.g. dbt), the general runner
        is still correct: it renders those files with the root templater.
        """
        root_name = self.linter.templater.name
        for fname in fnames:
            try:
                name = self.linter._nested_core_value(fname, "templater")
            except SQLFluffUserError:
                # A config file which can't be loaded only fails the files it
                # applies to, when they're rendered.
                continue
            if name not in (None, root_name):
                return True
        return False

    def _dispatch_and_collect(
        self,
        pool: multiprocessing.pool.Pool,
        task_iter: Iterable[tuple[str, bool, tuple[str, int], bool]],
        fix: bool,
    ) -> Iterator[LintedFile]:
        """Send tasks to pool and yield results, handling errors."""
        for lint_result in pool.imap_unordered(
            func=_warm_worker_apply, iterable=task_iter
        ):
            handled = self._handle_result(lint_result, fix)
            if handled is not None:
                yield handled

    @staticmethod
    def _terminate_pool(templater: Any) -> None:
        """Terminate pool and shared memory, resetting templater state.

        Called on any error to ensure the next lint_paths() call
        starts with a fresh pool rather than reusing a broken one.

        The teardown itself lives on ``RawTemplater._shutdown_warm_workers``
        so that ``__del__`` and the runner share one implementation (and a
        fix such as the join timeout only needs making once). Uses a join
        timeout to prevent deadlock if a worker is stuck in a C extension
        (pickle, Jinja) and doesn't respond to SIGTERM from pool.terminate().
        """
        # Import here to avoid a circular import at module load time, and
        # call unbound so duck-typed templaters which don't inherit from
        # RawTemplater are torn down by the same code.
        from sqlfluff.core.templaters.base import RawTemplater

        RawTemplater._shutdown_warm_workers(templater)

    @staticmethod
    def _lpt_sort_files(fnames: list[str]) -> list[str]:
        """Sort files by size descending (LPT scheduling).

        Largest files are dispatched first so heavy work starts early
        and all workers finish at similar times. Uses stable sort to
        preserve relative ordering from sequence_files for equal-size
        files (important for dbt ephemeral model dependencies).
        """
        return sorted(fnames, key=lambda f: os.path.getsize(f), reverse=True)

    @staticmethod
    def _get_init_modules(templater: Any) -> list[str]:
        """Get the list of modules to pre-import in warm workers.

        Pre-importing is an optimisation, so a templater that only implements
        the hooks checked by ``_use_warm_workers()`` gets an empty list rather
        than an ``AttributeError``.
        """
        if hasattr(templater, "get_warm_worker_init_modules"):
            result: list[str] = templater.get_warm_worker_init_modules()
            return result
        # Fallback to legacy single-module methods, which were the whole
        # contract before the plural hook existed.
        get_module = getattr(templater, "get_warm_worker_module", None)
        if get_module is None:
            return []
        modules: list[str] = [get_module()]
        if hasattr(templater, "get_warm_worker_adapter_module"):
            adapter = templater.get_warm_worker_adapter_module()
            if adapter:
                modules.append(adapter)
        return modules

    @staticmethod
    def _get_setup_func_ref(
        templater: Any,
    ) -> tuple[Optional[str], Optional[str]]:
        """Get the (module, function_name) for worker setup."""
        if hasattr(templater, "get_warm_worker_setup_func"):
            ref: tuple[Optional[str], Optional[str]] = (
                templater.get_warm_worker_setup_func()
            )
            return ref
        return (None, None)

    @staticmethod
    def _get_manifest_id(templater: Any) -> Optional[int]:
        """Get an identity marker for the templater's compiled state."""
        for attr in ("dbt_manifest", "_compiled_state"):
            obj = templater.__dict__.get(attr)
            if obj is not None:
                return id(obj)
        return None


class MultiThreadRunner(ParallelRunner):
    """Runner that does parallel processing using multiple threads.

    Used only by automated tests.
    """

    POOL_TYPE = multiprocessing.dummy.Pool

    @classmethod
    def _map(
        cls,
        pool: multiprocessing.pool.Pool,
        func: Callable[
            [tuple[str, Union[PartialLintCallable, DeferredRenderTask]]],
            Union["DelayedException", LintedFile],
        ],
        iterable: Iterable[tuple[str, Union[PartialLintCallable, DeferredRenderTask]]],
    ) -> Iterable[Union["DelayedException", LintedFile]]:
        """Map using imap.

        We use this so we can iterate through results as they arrive, and while other
        files are still being processed.
        """
        return pool.imap(func=func, iterable=iterable)


class DelayedException(Exception):
    """Multiprocessing process pool uses this to propagate exceptions."""

    def __init__(self, ee: BaseException, fname: Optional[str] = None):
        self.ee = ee
        self.tb: Optional[TracebackType]
        _, _, self.tb = sys.exc_info()
        self.fname = fname
        super().__init__(str(ee))

    def reraise(self) -> None:
        """Reraise the encapsulated exception."""
        raise self.ee.with_traceback(self.tb)


def _use_warm_workers(templater: Any) -> bool:
    """Check if a templater supports the warm worker protocol.

    Returns True when the templater has opted in via
    ``supports_warm_workers = True`` and provides the required methods.
    Any templater can opt in regardless of ``templates_in_worker`` —
    WarmWorkerRunner bypasses iter_partials entirely.
    """
    return (
        getattr(templater, "supports_warm_workers", False)
        and hasattr(templater, "get_worker_init_data")
        and hasattr(templater, "get_worker_config_bytes")
    )


def get_runner(
    linter: Linter,
    config: FluffConfig,
    processes: int,
    allow_process_parallelism: bool = True,
    retain_files: bool = True,
) -> tuple[BaseRunner, int]:
    """Generate a runner instance based on parallel and system configuration.

    The processes argument can be positive or negative.
    - If positive, the integer is interpreted as the number of processes.
    - If negative or zero, the integer is interpreted as number_of_cpus - processes.

    e.g.
    -1 = all cpus but one.
    0 = all cpus
    1 = 1 cpu

    The retain_files argument tells parallel runners whether the caller keeps
    each LintedFile (see `Linter.lint_paths`).
    """
    if processes <= 0:
        processes = max(multiprocessing.cpu_count() + processes, 1)

    if processes > 1:
        # Process parallelism isn't really supported during testing
        # so this flag allows us to fall back to a threaded runner
        # in those cases.
        if allow_process_parallelism:
            if _use_warm_workers(linter.templater):
                return (
                    WarmWorkerRunner(
                        linter,
                        config,
                        processes=processes,
                        retain_files=retain_files,
                    ),
                    processes,
                )
            return (
                MultiProcessRunner(
                    linter, config, processes=processes, retain_files=retain_files
                ),
                processes,
            )
        else:
            return (
                MultiThreadRunner(
                    linter, config, processes=processes, retain_files=retain_files
                ),
                processes,
            )
    else:
        return SequentialRunner(linter, config), processes
