"""Tests for the Linter class and LintingResult class."""

import contextvars
import logging
import os
import pickle
import threading
from unittest.mock import patch

import pytest

from sqlfluff.cli.formatters import OutputStreamFormatter
from sqlfluff.cli.outputstream import OutputPolicy, make_output_stream
from sqlfluff.core import FluffConfig, Linter
from sqlfluff.core.errors import (
    SQLBaseError,
    SQLFluffSkipFile,
    SQLFluffUserError,
    SQLLexError,
    SQLLintError,
    SQLParseError,
    SQLTemplaterError,
)
from sqlfluff.core.linter import runner
from sqlfluff.core.linter.common import DeferredRenderTask
from sqlfluff.core.linter.linted_dir import LintedDir
from sqlfluff.core.linter.linting_result import combine_dicts, sum_dicts
from sqlfluff.core.linter.runner import get_runner
from sqlfluff.core.plugin import hookimpl
from sqlfluff.core.plugin.host import get_plugin_manager
from sqlfluff.core.templaters import RawTemplater, TemplatedFile
from sqlfluff.utils.testing.logging import fluff_log_catcher

try:
    from sqlfluffrs import RsSQLLexerError

    SQLLexErrorClass = (SQLLexError, RsSQLLexerError)
except ImportError:
    SQLLexErrorClass = (SQLLexError,)


class DummyLintError(SQLBaseError):
    """Fake lint error used by tests, similar to SQLLintError."""

    def __init__(self, line_no: int, code: str = "LT01"):
        self._code = code
        super().__init__(line_no=line_no)


class DuplicateViolationTemplater(RawTemplater):
    """Test templater which emits duplicate templater violations per variant."""

    name = "duplicate_violation_test"

    def process_with_variants(
        self,
        *,
        in_str: str,
        fname: str,
        config=None,
        formatter=None,
    ):
        """Yield the same templated file twice with duplicate errors."""
        for _ in range(2):
            yield (
                TemplatedFile(in_str, fname=fname),
                [
                    SQLTemplaterError(
                        "Repeated templater issue",
                        line_no=1,
                        line_pos=1,
                    )
                ],
            )


def normalise_paths(paths):
    """Test normalising paths.

    NB Paths on difference platforms might look different, so this
    makes them comparable.
    """
    return {pth.replace("/", ".").replace("\\", ".") for pth in paths}


@pytest.mark.parametrize("filesize,raises_skip", [(0, False), (5, True), (2000, False)])
def test__linter__skip_large_bytes(filesize, raises_skip):
    """Test extracting paths from a file path."""
    config = FluffConfig(
        overrides={"large_file_skip_byte_limit": filesize, "dialect": "ansi"}
    )
    # First check the function directly
    if raises_skip:
        with pytest.raises(SQLFluffSkipFile) as excinfo:
            Linter.load_raw_file_and_config(
                "test/fixtures/linter/indentation_errors.sql", config
            )
        assert "Skipping" in str(excinfo.value)
        assert f"over the limit of {filesize}" in str(excinfo.value)
    # If NOT raises, then we'll catch the raise an error and the test will fail.

    # Then check that it either is or isn't linted appropriately via lint_paths.
    lntr = Linter(config)
    result = lntr.lint_paths(
        ("test/fixtures/linter/indentation_errors.sql",),
    )
    if raises_skip:
        assert not result.get_violations()
    else:
        assert result.get_violations()

    # Same again via parse_path, which is the other entry point.
    result = list(
        lntr.parse_path(
            "test/fixtures/linter/indentation_errors.sql",
        )
    )
    if raises_skip:
        assert not result
    else:
        assert result


@pytest.mark.parametrize(
    "path",
    [
        "test/fixtures/linter/indentation_errors.sql",
        "test/fixtures/linter/whitespace_errors.sql",
    ],
)
def test__linter__lint_string_vs_file(path):
    """Test the linter finds the same things on strings and files."""
    with open(path) as f:
        sql_str = f.read()
    lntr = Linter(dialect="ansi")
    assert (
        lntr.lint_string(sql_str).check_tuples() == lntr.lint_path(path).check_tuples()
    )


@pytest.mark.parametrize(
    "byte_lim, raises",
    [
        (0, False),
        (None, False),
        (200, False),
        ("200", False),
        ("Not a Valid value", True),
        ("None", True),
        ([1], True),
    ],
)
def test__linter__large_file_skip_byte_limit__setting(byte_lim, raises):
    """Test custom values for large_file_skip_byte_limit.

    Linter should raise an error only in cases
    where the value really is invalid
    """
    config = FluffConfig(
        overrides={"large_file_skip_byte_limit": byte_lim, "dialect": "ansi"}
    )

    try:
        Linter.load_raw_file_and_config(
            "test/fixtures/linter/indentation_errors.sql", config
        )
        assert not raises
    except (ValueError, TypeError):
        assert raises


@pytest.mark.parametrize(
    "byte_lim",
    ["Not a Valid value", "20,000", "None", [1], float("inf"), 1e999, ""],
)
def test__linter__large_file_skip_byte_limit__invalid_raises_user_error(byte_lim):
    """Invalid large_file_skip_byte_limit values raise a user error.

    Previously these escaped as a raw ValueError/TypeError/OverflowError traceback.
    https://github.com/sqlfluff/sqlfluff/issues/9069
    """
    config = FluffConfig(
        overrides={"large_file_skip_byte_limit": byte_lim, "dialect": "ansi"}
    )
    with pytest.raises(SQLFluffUserError) as excinfo:
        Linter.load_raw_file_and_config(
            "test/fixtures/linter/indentation_errors.sql", config
        )
    assert "large_file_skip_byte_limit" in str(excinfo.value)
    assert "integer" in str(excinfo.value)


@pytest.mark.parametrize(
    "char_lim",
    ["Not a Valid value", [1], float("inf"), 1e999, ""],
)
def test__linter__large_file_skip_char_limit__invalid_raises_user_error(char_lim):
    """Invalid large_file_skip_char_limit values raise a user error.

    Previously these escaped as a raw TypeError/OverflowError traceback.
    https://github.com/sqlfluff/sqlfluff/issues/9069
    """
    config = FluffConfig(
        overrides={"large_file_skip_char_limit": char_lim, "dialect": "ansi"}
    )
    with pytest.raises(SQLFluffUserError) as excinfo:
        Linter(config).render_string("SELECT 1;", "test.sql", config, "utf8")
    assert "large_file_skip_char_limit" in str(excinfo.value)
    assert "integer" in str(excinfo.value)


@pytest.mark.parametrize(
    "rules,num_violations", [(None, 7), ("CP01", 2), (("LT01", "LT12"), 1)]
)
def test__linter__get_violations_filter_rules(rules, num_violations):
    """Test filtering violations by which rules were violated."""
    lntr = Linter(dialect="ansi")
    lint_result = lntr.lint_string("select a, b FROM tbl c order BY d")

    assert len(lint_result.get_violations(rules=rules)) == num_violations


@pytest.mark.parametrize(
    "configs",
    [
        {"core": {"rules": "LT01"}},
        {"core": {"exclude_rules": "LT01"}},
        {"rules": {"capitalisation.keywords": {"capitalisation_policy": "upper"}}},
    ],
)
def test__linter__get_rulepack_reuse(configs):
    """A rule pack is reused until the config it is built from changes."""
    lntr = Linter(dialect="ansi")
    pack = lntr.get_rulepack()
    assert lntr.get_rulepack(config=FluffConfig(overrides={"dialect": "ansi"})) is pack
    changed = FluffConfig(configs=configs, overrides={"dialect": "ansi"})
    assert lntr.get_rulepack(config=changed) is not pack


@pytest.mark.parametrize(
    "rules,sql,overrides",
    [
        (
            "CP01",
            "SELECT a {{ 'from' }} t\n",
            [{"ignore_templated_areas": v} for v in (True, False, True)],
        ),
        (
            "RF03",
            "SELECT s.a, b FROM t\n",
            [{"dialect": d} for d in ("bigquery", "ansi", "bigquery")],
        ),
    ],
)
def test__linter__reused_rulepack_matches_fresh(rules, sql, overrides):
    """A reused pack lints like a fresh one when config outside the key differs."""
    rule_config = {"rules": {"references.consistent": {"force_enable": True}}}
    lntr = Linter(dialect="ansi")
    packs = []
    for override in overrides:
        cfg = FluffConfig(
            configs=rule_config,
            overrides={"dialect": "ansi", "rules": rules, **override},
        )
        shared = lntr.lint_string(sql, config=cfg).check_tuples()
        assert shared == Linter(config=cfg).lint_string(sql).check_tuples()
        packs.append(lntr.get_rulepack(config=cfg))
    # One pack served every config, so the comparison above tested reuse.
    assert all(pack is packs[0] for pack in packs)


def test__linter__linting_result__sum_dicts():
    """Test the summing of dictionaries in the linter."""
    i = {}
    a = dict(a=3, b=123, f=876.321)
    b = dict(a=19, b=321.0, g=23478)
    r = dict(a=22, b=444.0, f=876.321, g=23478)
    assert sum_dicts(a, b) == r
    # Check the identity too
    assert sum_dicts(r, i) == r


def test__linter__linting_result__combine_dicts():
    """Test the combination of dictionaries in the linter."""
    a = dict(a=3, b=123, f=876.321)
    b = dict(h=19, i=321.0, j=23478)
    r = dict(z=22)
    assert combine_dicts(a, b, r) == dict(
        a=3, b=123, f=876.321, h=19, i=321.0, j=23478, z=22
    )


def test__linter__linting_result_check_tuples():
    """Test that a LintingResult can partition violations by the source files."""
    lntr = Linter()
    result = lntr.lint_paths(
        (
            "test/fixtures/linter/comma_errors.sql",
            "test/fixtures/linter/whitespace_errors.sql",
        )
    )
    check_tuples = result.check_tuples()
    isinstance(check_tuples, list)
    assert check_tuples == [
        ("LT09", 2, 1),
        ("LT04", 4, 5),
        ("LT02", 5, 1),
        ("LT04", 5, 1),
        ("LT02", 6, 1),
        ("AL02", 6, 5),
        ("LT01", 6, 6),
        ("CP01", 8, 1),
        ("LT09", 1, 1),
        ("LT01", 2, 9),
        ("LT01", 3, 12),
        ("LT02", 4, 1),
        ("CP01", 6, 10),
    ]


def test__linter__linting_result_check_tuples_by_path():
    """Test that a LintingResult can partition violations by the source files."""
    lntr = Linter()
    result = lntr.lint_paths(
        (
            "test/fixtures/linter/comma_errors.sql",
            "test/fixtures/linter/whitespace_errors.sql",
        )
    )
    check_tuples = result.check_tuples_by_path()
    isinstance(check_tuples, dict)
    # Normalise the paths in the keys.
    check_tuples = {k.replace("\\", "/"): v for k, v in check_tuples.items()}
    assert check_tuples == {
        "test/fixtures/linter/comma_errors.sql": [
            ("LT09", 2, 1),
            ("LT04", 4, 5),
            ("LT02", 5, 1),
            ("LT04", 5, 1),
            ("LT02", 6, 1),
            ("AL02", 6, 5),
            ("LT01", 6, 6),
            ("CP01", 8, 1),
        ],
        "test/fixtures/linter/whitespace_errors.sql": [
            ("LT09", 1, 1),
            ("LT01", 2, 9),
            ("LT01", 3, 12),
            ("LT02", 4, 1),
            ("CP01", 6, 10),
        ],
    }


@pytest.mark.parametrize(
    "path,stats",
    [
        (
            "multifile_a",
            {
                "avg per file": 2.5,
                "clean": 0,
                "clean files": 0,
                "exit code": 111,
                "files": 2,
                "status": "FAIL",
                "unclean": 2,
                "unclean files": 2,
                "unclean rate": 1.0,
                "violations": 5,
            },
        ),
        (
            "multifile_b",
            {
                "avg per file": 2.0,
                "clean": 0,
                "clean files": 0,
                "exit code": 111,
                "files": 2,
                "status": "FAIL",
                "unclean": 2,
                "unclean files": 2,
                "unclean rate": 1.0,
                "violations": 4,
            },
        ),
    ],
)
def test__linter__linting_result_stats(path, stats):
    """Test that a LintingResult can get the right stats with multiple files.

    https://github.com/sqlfluff/sqlfluff/issues/5673
    """
    lntr = Linter()
    result = lntr.lint_paths((f"test/fixtures/linter/exit_codes/{path}",))
    # NOTE: We're using fake return codes for testing purposes.
    assert result.stats(111, 222) == stats


@pytest.mark.parametrize("processes", [1, 2])
def test__linter__linting_result_get_violations(processes):
    """Test that we can get violations from a LintingResult."""
    lntr = Linter()
    result = lntr.lint_paths(
        (
            "test/fixtures/linter/comma_errors.sql",
            "test/fixtures/linter/whitespace_errors.sql",
        ),
        processes=processes,
    )

    all([isinstance(v, SQLLintError) for v in result.get_violations()])


@pytest.mark.parametrize("force_error", [False, True])
def test__linter__linting_parallel_thread(force_error, monkeypatch):
    """Run linter in parallel mode using threads.

    Similar to test__linter__linting_result_get_violations but uses a thread
    pool of 1 worker to test parallel mode without subprocesses. This lets the
    tests capture code coverage information for the backend parts of parallel
    execution without having to jump through hoops.
    """
    if not force_error:
        monkeypatch.setattr(Linter, "allow_process_parallelism", False)

    else:

        def _create_pool(*args, **kwargs):
            class ErrorPool:
                def __enter__(self):
                    return self

                def __exit__(self, exc_type, exc_val, exc_tb):
                    pass

                def imap_unordered(self, *args, **kwargs):
                    yield runner.DelayedException(ValueError())

                def terminate(self):
                    pass

                def join(self):
                    pass

            return ErrorPool()

        monkeypatch.setattr(runner.MultiProcessRunner, "_create_pool", _create_pool)

    config = FluffConfig(overrides={"dialect": "ansi"})
    output_stream = make_output_stream(config, None, os.devnull)
    lntr = Linter(
        formatter=OutputStreamFormatter(output_stream, False, OutputPolicy()),
        dialect="ansi",
    )
    result = lntr.lint_paths(
        # NOTE: Lint more than one file to make sure we enabled the multithreaded
        # code path.
        (
            "test/fixtures/linter/comma_errors.sql",
            "test/fixtures/linter/whitespace_errors.sql",
        ),
        processes=2,
    )

    all([isinstance(v, SQLLintError) for v in result.get_violations()])


@patch("sqlfluff.core.linter.Linter.lint_rendered")
def test_lint_path_parallel_wrapper_exception(patched_lint):
    """Tests the error catching behavior of _lint_path_parallel_wrapper().

    Test on MultiThread runner because otherwise we have pickling issues.
    """
    patched_lint.side_effect = ValueError("Something unexpected happened")
    for result in runner.MultiThreadRunner(
        Linter(), FluffConfig(overrides={"dialect": "ansi"}), processes=1
    ).run(
        ["test/fixtures/linter/passing.sql"],
        fix=False,
    ):
        assert isinstance(result, runner.DelayedException)
        with pytest.raises(ValueError):
            result.reraise()


def test__linter__templates_in_worker_default():
    """RawTemplater (and subclasses) should have templates_in_worker=True."""
    assert RawTemplater().templates_in_worker is True


def test__parallel_runner__iter_partials_deferred():
    """iter_partials emits DeferredRenderTask items when templates_in_worker=True."""
    config = FluffConfig(overrides={"dialect": "ansi"})
    lntr = Linter(dialect="ansi")
    thd_runner = runner.MultiThreadRunner(lntr, config, processes=1)
    partials = list(
        thd_runner.iter_partials(
            ["test/fixtures/linter/passing.sql"],
            fix=False,
        )
    )
    assert len(partials) == 1
    fname, task = partials[0]
    assert isinstance(task, DeferredRenderTask)
    assert task.fname == "test/fixtures/linter/passing.sql"
    assert task.fix is False


def test__parallel_runner__iter_partials_non_worker_path(monkeypatch):
    """iter_partials falls back to callables when templates_in_worker=False.

    Simulates the behaviour of a main-process-only templater such as dbt.
    """
    config = FluffConfig(overrides={"dialect": "ansi"})
    lntr = Linter(dialect="ansi")
    # Force the flag off (mirrors what DbtTemplater sets)
    monkeypatch.setattr(lntr.templater, "templates_in_worker", False)
    thd_runner = runner.MultiThreadRunner(lntr, config, processes=1)
    partials = list(
        thd_runner.iter_partials(
            ["test/fixtures/linter/passing.sql"],
            fix=False,
        )
    )
    assert len(partials) == 1
    _fname, task = partials[0]
    assert callable(task)
    assert not isinstance(task, DeferredRenderTask)


@pytest.mark.parametrize("templates_in_worker", [True, False])
def test__parallel_runner__root_config_for_workers(templates_in_worker, monkeypatch):
    """Workers get the root config, without its dialect, only if they render."""
    config = FluffConfig(overrides={"dialect": "ansi"})
    lntr = Linter(config=config)
    monkeypatch.setattr(lntr.templater, "templates_in_worker", templates_in_worker)
    thd_runner = runner.MultiThreadRunner(lntr, config, processes=2)
    pickled = thd_runner._root_config_for_workers()
    if not templates_in_worker:
        assert pickled is None
        return
    worker_config = pickle.loads(pickled)
    assert worker_config.get("dialect") == "ansi"
    assert worker_config.get("dialect_obj") is None
    # The main process keeps its dialect.
    assert config.get("dialect_obj") is not None


def _apply_in_worker(partial_tuple, root_config=None, retain_files=True):
    """Run ParallelRunner._apply as a pool worker does, after its initializer."""
    ctx = contextvars.copy_context()
    pickled = pickle.dumps(root_config) if root_config else None
    ctx.run(runner.ParallelRunner._init_worker, pickled, retain_files)
    return ctx.run(runner.ParallelRunner._apply, partial_tuple)


def test__parallel_runner__apply_deferred_task():
    """_apply with a DeferredRenderTask should render and return a LintedFile."""
    from sqlfluff.core.linter import LintedFile

    config = FluffConfig(overrides={"dialect": "ansi"})
    task = DeferredRenderTask(fname="test/fixtures/linter/passing.sql", fix=False)
    result = _apply_in_worker(("test/fixtures/linter/passing.sql", task), config)
    assert isinstance(result, LintedFile)


def test__parallel_runner__apply_callable_task(monkeypatch):
    """_apply with a PartialLintCallable covers the dbt-like non-deferred path.

    When templates_in_worker=False (as with DbtTemplater), ParallelRunner
    iter_partials falls back to the base class and yields callables rather than
    DeferredRenderTask objects.  _apply() should call the callable directly and
    return a LintedFile.
    """
    from sqlfluff.core.linter import LintedFile

    config = FluffConfig(overrides={"dialect": "ansi"})
    lntr = Linter(dialect="ansi")
    # Simulate a main-process-only templater (e.g. dbt) that disables
    # worker-side rendering.
    monkeypatch.setattr(lntr.templater, "templates_in_worker", False)
    thd_runner = runner.MultiThreadRunner(lntr, config, processes=1)
    partials = list(
        thd_runner.iter_partials(
            ["test/fixtures/linter/passing.sql"],
            fix=False,
        )
    )
    fname, task = partials[0]
    assert callable(task) and not isinstance(task, DeferredRenderTask)
    result = runner.ParallelRunner._apply((fname, task))
    assert isinstance(result, LintedFile)


def test__parallel_runner__passes_formatter_to_main_process_templater(
    monkeypatch,
):
    """A templater which renders in the main process gets the formatter.

    Templaters which render in workers are sequenced without it.
    """
    config = FluffConfig(overrides={"dialect": "ansi"})
    formatter = OutputStreamFormatter(
        make_output_stream(config, None, os.devnull), False, OutputPolicy()
    )
    lntr = Linter(dialect="ansi", formatter=formatter)
    formatters = []

    def sequence_files(fnames, config=None, formatter=None):
        formatters.append(formatter)
        return fnames

    monkeypatch.setattr(lntr.templater, "sequence_files", sequence_files)
    thd_runner = runner.MultiThreadRunner(lntr, config, processes=1)
    fnames = ["test/fixtures/linter/passing.sql"]
    list(thd_runner.iter_partials(fnames))
    monkeypatch.setattr(lntr.templater, "templates_in_worker", False)
    list(thd_runner.iter_partials(fnames))

    assert formatters == [None, formatter]


def test__parallel_runner__apply_skip_file():
    """_apply wraps a SQLFluffSkipFile raised during render into DelayedException.

    Uses a byte limit of 5, which is below the size of passing.sql (16 bytes),
    so render_file raises SQLFluffSkipFile.
    """
    config = FluffConfig(overrides={"large_file_skip_byte_limit": 5, "dialect": "ansi"})
    task = DeferredRenderTask(fname="test/fixtures/linter/passing.sql", fix=False)
    result = _apply_in_worker(("test/fixtures/linter/passing.sql", task), config)
    assert isinstance(result, runner.DelayedException)
    assert isinstance(result.ee, SQLFluffSkipFile)


def test__parallel_runner__apply_unpicklable_base_exception():
    """A BaseException which can't be pickled still reaches the main process.

    If _apply lets one escape then the worker dies and the main process waits
    for it forever.
    """

    class UnpicklableAbort(BaseException):
        pass

    def _task():
        raise UnpicklableAbort("Out of budget")

    result = _apply_in_worker(("a.sql", _task))
    assert isinstance(result, runner.DelayedException)
    unpickled = pickle.loads(pickle.dumps(result))
    assert unpickled.fname == "a.sql"
    assert isinstance(unpickled.ee, RuntimeError)
    assert "UnpicklableAbort: Out of budget" in str(unpickled.ee)


def test__parallel_runner__apply_unprintable_base_exception():
    """A BaseException which can't be printed is still reported."""

    class UnprintableAbort(BaseException):
        def __str__(self):
            raise SystemExit("Can't print this")

    def _task():
        raise UnprintableAbort()

    result = _apply_in_worker(("a.sql", _task))
    assert result.fname == "a.sql"
    assert isinstance(result.ee, RuntimeError)
    assert "UnprintableAbort" in str(result.ee)


def test__parallel_runner__apply_leaves_system_exit():
    """SystemExit ends the worker, as pool.terminate() may rely on that."""

    def _task():
        raise SystemExit("Stop")

    with pytest.raises(SystemExit):
        _apply_in_worker(("a.sql", _task))


def test__parallel_runner__worker_base_exception_skips_file(monkeypatch):
    """A BaseException in a worker is reported for its file, and the run goes on.

    If it escaped the worker, the run would wait forever, so run it in a thread
    which we can stop waiting for.
    """

    class Abort(BaseException):
        pass

    failing = "test/fixtures/linter/passing.sql"
    other = "test/fixtures/linter/comma_errors.sql"
    lint_rendered = Linter.lint_rendered

    def _lint_rendered(rendered, *args, **kwargs):
        if rendered.fname == failing:
            raise Abort("Out of budget")
        return lint_rendered(rendered, *args, **kwargs)

    monkeypatch.setattr(Linter, "lint_rendered", staticmethod(_lint_rendered))
    results = []

    def _run():
        results.extend(
            runner.MultiThreadRunner(
                Linter(), FluffConfig(overrides={"dialect": "ansi"}), processes=2
            ).run([failing, other], fix=False)
        )

    with fluff_log_catcher(logging.WARNING, "sqlfluff.linter") as caplog:
        thread = threading.Thread(target=_run, daemon=True)
        thread.start()
        thread.join(timeout=30)

    assert not thread.is_alive(), "The run didn't end."
    assert f"Unable to lint {failing} due to an internal error" in caplog.text
    assert "Abort: Out of budget" in caplog.text
    assert [linted_file.path for linted_file in results] == [other]


def test__parallel_runner__apply_unpickles_root_config_once():
    """A worker unpickles the root config for its first file, then reuses it."""
    fname = "test/fixtures/linter/passing.sql"
    config = FluffConfig(overrides={"dialect": "ansi"})
    ctx = contextvars.copy_context()
    ctx.run(runner.ParallelRunner._init_worker, pickle.dumps(config), True)
    task = (fname, DeferredRenderTask(fname=fname, fix=False))
    assert isinstance(ctx.run(runner.ParallelRunner._apply, task), runner.LintedFile)
    first = ctx[runner._worker_state].root_config
    assert isinstance(ctx.run(runner.ParallelRunner._apply, task), runner.LintedFile)
    assert first is not None
    assert ctx[runner._worker_state].root_config is first


def test__parallel_runner__apply_bad_root_config():
    """A root config which can't be unpickled fails the file, not the worker."""
    fname = "test/fixtures/linter/passing.sql"
    ctx = contextvars.copy_context()
    ctx.run(runner.ParallelRunner._init_worker, b"not a pickle", True)
    task = (fname, DeferredRenderTask(fname=fname, fix=False))
    assert isinstance(
        ctx.run(runner.ParallelRunner._apply, task), runner.DelayedException
    )


@pytest.mark.parametrize(
    "fname,retain_files,tree_sent",
    [
        # The main process won't read the tree of a clean file it doesn't keep.
        ("test/fixtures/linter/passing.sql", False, False),
        # It reads the tree to write fixes.
        ("test/fixtures/linter/comma_errors.sql", False, True),
        # And it may read any tree of a file it keeps.
        ("test/fixtures/linter/passing.sql", True, True),
    ],
)
def test__parallel_runner__apply_leaves_out_unused_tree(fname, retain_files, tree_sent):
    """Workers leave out parse trees which the main process won't read."""
    config = FluffConfig(overrides={"dialect": "ansi"})
    expected = Linter(config=config).lint_paths((fname,), fix=True).paths[0].files[0]
    task = DeferredRenderTask(fname=fname, fix=True)
    result = _apply_in_worker((fname, task), config, retain_files)
    assert (result.tree is not None) == tree_sent
    if not tree_sent:
        assert result.segment_counts == (
            expected.tree.count_segments(raw_only=False),
            expected.tree.count_segments(raw_only=True),
        )


def test__linter__parallel_records_without_trees(monkeypatch):
    """Parallel runs which leave out trees still report the same records."""
    monkeypatch.setattr(Linter, "allow_process_parallelism", False)
    paths = (
        "test/fixtures/linter/passing.sql",
        "test/fixtures/linter/comma_errors.sql",
    )
    trees_received = {}
    real_add = LintedDir.add

    def add(self, file):
        trees_received[os.path.basename(file.path)] = file.tree is not None
        real_add(self, file)

    monkeypatch.setattr(LintedDir, "add", add)

    def records(processes):
        result = Linter(dialect="ansi").lint_paths(
            paths, fix=True, processes=processes, retain_files=False
        )
        # Timings vary from run to run.
        return [{**record, "timings": {}} for record in result.as_records()]

    parallel = records(2)
    # The clean file's tree stayed in the worker. The other has fixes to write.
    assert trees_received == {"passing.sql": False, "comma_errors.sql": True}
    assert parallel == records(1)


def test__parallel_runner__skip_file_handled_in_run():
    """SQLFluffSkipFile in a deferred worker logs a plain skip warning.

    Uses a byte limit of 5, which is below the size of passing.sql (16 bytes),
    so render_file raises SQLFluffSkipFile.
    The runner should not emit the "Unable to lint … Please report" error
    message — that is reserved for genuine unexpected failures.
    """
    config = FluffConfig(overrides={"large_file_skip_byte_limit": 5, "dialect": "ansi"})
    lntr = Linter(config=config)
    with fluff_log_catcher(logging.WARNING, "sqlfluff.linter") as caplog:
        # Consume the iterator — errors surface only when results are consumed.
        list(
            runner.MultiThreadRunner(lntr, config, processes=1).run(
                ["test/fixtures/linter/passing.sql"],
                fix=False,
            )
        )
    # The skip message must appear in the warning output.
    assert "over the limit of 5" in caplog.text
    # The "please report" message must NOT appear — a skip is not a bug.
    assert "Please report" not in caplog.text


@pytest.mark.parametrize(
    "mock_cpu,in_processes,exp_processes",
    [
        # Make the mocked cpu count a really high value which is
        # unlikely to collide with the real value. We can then
        # test all the different combos.
        (512, 1, 1),
        (512, 0, 512),
        (512, -12, 500),
        (512, 5, 5),
        # Check that we can't go lower than 1 in a 1 cpu case
        (1, -1, 1),
    ],
)
@patch("multiprocessing.cpu_count")
def test__linter__get_runner_processes(
    patched_cpu_count, mock_cpu, in_processes, exp_processes
):
    """Test that get_runner handles processes correctly."""
    # Make the mocked cpu count a really high value which is
    # unlikely to collide with the real value.
    patched_cpu_count.return_value = mock_cpu
    _, return_processes = get_runner(
        linter=Linter(),
        config=FluffConfig(overrides={"dialect": "ansi"}),
        processes=in_processes,
    )
    assert return_processes == exp_processes


@patch("sqlfluff.core.linter.runner.linter_logger")
@patch("sqlfluff.core.linter.Linter.lint_rendered")
def test__linter__linting_unexpected_error_handled_gracefully(
    patched_lint, patched_logger
):
    """Test that an unexpected internal error returns the issue-surfacing file."""
    patched_lint.side_effect = Exception("Something unexpected happened")
    lntr = Linter()
    lntr.lint_paths(("test/fixtures/linter/passing.sql",))
    assert (
        "Unable to lint test/fixtures/linter/passing.sql due to an internal error."
        # NB: Replace is to handle windows-style paths.
        in patched_logger.warning.call_args[0][0].replace("\\", "/")
        and "Exception: Something unexpected happened"
        in patched_logger.warning.call_args[0][0]
    )


def test__linter__lint_paths_closes_runner_iterator_on_early_break(monkeypatch):
    """Ensure lint_paths closes runner iterator when loop exits early."""
    test_path = os.path.normpath("test/fixtures/linter/passing.sql")

    class ClosableIterator:
        """Simple iterator tracking whether close() gets called."""

        def __init__(self, item):
            self.item = item
            self.closed = False
            self._yielded = False

        def __iter__(self):
            return self

        def __next__(self):
            if self._yielded:
                raise StopIteration
            self._yielded = True
            return self.item

        def close(self):
            self.closed = True

    class StubRunner:
        """Runner that returns a pre-created iterator."""

        def __init__(self, iterator):
            self.iterator = iterator
            self.skipped_file_count = 0

        def run(self, fnames, fix):
            return self.iterator

    fatal_error = DummyLintError(line_no=1)
    fatal_error.fatal = True
    linted_file = runner.LintedFile(
        path=test_path,
        violations=[fatal_error],
        timings=None,
        tree=None,
        ignore_mask=None,
        templated_file=None,
        encoding="utf8",
    )
    closable_iterator = ClosableIterator(linted_file)

    monkeypatch.setattr(
        runner,
        "get_runner",
        lambda *args, **kwargs: (StubRunner(closable_iterator), 2),
    )

    lntr = Linter(dialect="ansi")
    lntr.lint_paths((test_path,), processes=2)

    assert closable_iterator.closed


def test__parallel_runner__pool_join_called_on_cleanup(monkeypatch):
    """Ensure ParallelRunner.run() calls pool.terminate() and pool.join().

    Without pool.join(), worker processes may still be alive when Python's
    resource_tracker runs at shutdown, causing "leaked semaphore" warnings
    from the named POSIX semaphores used by the pool's internal queues.
    """

    class TrackingPool:
        """Fake pool that records terminate/join calls."""

        def __init__(self):
            self.terminated = False
            self.joined = False

        def imap_unordered(self, func, iterable):
            yield from ()

        def imap(self, func, iterable):
            yield from ()

        def terminate(self):
            self.terminated = True

        def join(self):
            self.joined = True

    tracking_pool = TrackingPool()

    monkeypatch.setattr(
        runner.MultiThreadRunner,
        "_create_pool",
        classmethod(lambda cls, *a, **kw: tracking_pool),
    )

    config = FluffConfig(overrides={"dialect": "ansi"})
    lntr = Linter(config=config)
    # Consume the generator to trigger the finally block.
    list(runner.MultiThreadRunner(lntr, config, processes=1).run([], fix=False))

    assert tracking_pool.terminated, "pool.terminate() was not called"
    assert tracking_pool.joined, "pool.join() was not called"


def test__parallel_runner__pool_join_called_on_generator_close(monkeypatch):
    """pool.join() is called even when the generator is closed early."""

    class TrackingPool:
        """Fake pool that records terminate/join calls."""

        def __init__(self):
            self.terminated = False
            self.joined = False
            # Like a pool worker, run the initializer and the tasks in one context.
            self.ctx = contextvars.copy_context()

        def imap_unordered(self, func, iterable):
            # Yield a sentinel so the generator suspends at yield.
            for item in iterable:
                yield self.ctx.run(func, item)

        def imap(self, func, iterable):
            for item in iterable:
                yield self.ctx.run(func, item)

        def terminate(self):
            self.terminated = True

        def join(self):
            self.joined = True

    tracking_pool = TrackingPool()

    def _create_pool(cls, processes, initializer):
        tracking_pool.ctx.run(initializer)
        return tracking_pool

    monkeypatch.setattr(
        runner.MultiThreadRunner, "_create_pool", classmethod(_create_pool)
    )

    config = FluffConfig(overrides={"dialect": "ansi"})
    lntr = Linter(config=config)
    gen = runner.MultiThreadRunner(lntr, config, processes=1).run(
        ["test/fixtures/linter/passing.sql"], fix=False
    )
    # Advance to the first yield, then close early.
    assert isinstance(next(gen), runner.LintedFile)
    gen.close()

    assert tracking_pool.terminated, "pool.terminate() was not called"
    assert tracking_pool.joined, "pool.join() was not called"


def test__linter__empty_file():
    """Test linter behaves nicely with an empty string.

    Much of this test is about making sure that ParsedString is
    instantiated appropriately.
    """
    lntr = Linter(dialect="ansi")
    # Make sure no exceptions raised and no violations found in empty file.
    parsed = lntr.parse_string("")
    # There should still be a parsed variant
    assert parsed.parsed_variants
    assert len(parsed.parsed_variants) == 1
    root_variant = parsed.parsed_variants[0]
    # That root variant should still have a templated file and a parsed tree
    # (although that parsed tree will likely just be an end of file marker).
    assert root_variant.templated_file
    assert root_variant.tree
    # No violations
    assert not parsed.violations


def test__linter__parse_fail():
    """Test linter behaves as expected with an unparsable string.

    Much of this test is about making sure that ParsedString is
    instantiated appropriately.
    """
    lntr = Linter(dialect="ansi")
    # Try and parse something which obviously isn't SQL
    parsed = lntr.parse_string("THIS IS NOT SQL")
    # There should still be a parsed variant
    assert parsed.parsed_variants
    assert len(parsed.parsed_variants) == 1
    root_variant = parsed.parsed_variants[0]
    # That root variant should still have a templated file and a parsed tree...
    assert root_variant.templated_file
    assert root_variant.tree
    # ...but that tree should contain an unparsable segment.
    assert "unparsable" in root_variant.tree.type_set()
    # There *should* be violations because there should be a parsing fail.
    assert parsed.violations
    assert any(isinstance(v, SQLParseError) for v in parsed.violations)


def test__linter__templating_fail():
    """Test linter behaves as expected with invalid jinja template.

    Much of this test is about making sure that ParsedString is
    instantiated appropriately.
    """
    lntr = Linter(dialect="ansi")
    # Try and parse something which breaks Jinja templating.
    parsed = lntr.parse_string("{% if foo %}")
    # For a templating fail, there won't be a parsed variant.
    assert not parsed.parsed_variants
    # There *should* be violations because there should be a templating fail.
    assert parsed.violations
    assert any(isinstance(v, SQLTemplaterError) for v in parsed.violations)


def test__linter__variant_limit_surfaces_additional_branch_violations():
    """Verify linting alternate variants surfaces branch-specific violations."""
    sql = """select
    {% if True %}
        a as foo
    {% else %}
        b as foo
    {% endif %}
from example_table
{% if False %}
where col_one between 1 and 2
{% elif True %}
where col_one between 2 and 3
{% else %}
where col_one between 3 and 4
{% endif %}
"""

    single_variant = Linter(
        config=FluffConfig(
            configs={
                "core": {
                    "dialect": "ansi",
                    "rules": "CP01",
                    "render_variant_limit": 1,
                },
                "rules": {
                    "capitalisation.keywords": {"capitalisation_policy": "upper"}
                },
            }
        )
    ).lint_string(sql)

    multi_variant = Linter(
        config=FluffConfig(
            configs={
                "core": {
                    "dialect": "ansi",
                    "rules": "CP01",
                    "render_variant_limit": 6,
                },
                "rules": {
                    "capitalisation.keywords": {"capitalisation_policy": "upper"}
                },
            }
        )
    ).lint_string(sql)

    assert single_variant.check_tuples() == [
        ("CP01", 1, 1),
        ("CP01", 3, 11),
        ("CP01", 7, 1),
        ("CP01", 11, 1),
        ("CP01", 11, 15),
        ("CP01", 11, 25),
    ]
    assert multi_variant.check_tuples() == [
        ("CP01", 1, 1),
        ("CP01", 3, 11),
        ("CP01", 5, 11),
        ("CP01", 7, 1),
        ("CP01", 9, 1),
        ("CP01", 9, 15),
        ("CP01", 9, 25),
        ("CP01", 11, 1),
        ("CP01", 11, 15),
        ("CP01", 11, 25),
        ("CP01", 13, 1),
        ("CP01", 13, 15),
        ("CP01", 13, 25),
    ]


def test__linter__ignores_alternate_variant_parse_errors_when_root_variant_parses():
    """Alternate variant parse errors should not fail a valid root variant."""
    sql = """-- This file combines product data from individual brands into a staging table
{% set products =  [
  'table1',
  'table2'] %}

{% for product in products %}
SELECT
  brand,
  country_code,
  category,
  name,
  id
FROM
  {{ product }}
{% if not loop.last -%} UNION ALL {%- endif %}
{% endfor %}
"""

    linted = Linter(
        config=FluffConfig(
            configs={
                "core": {
                    "dialect": "ansi",
                    "rules": "LT02",
                    "render_variant_limit": 5,
                }
            }
        )
    ).lint_string(sql, fix=True)

    assert not any(isinstance(v, SQLParseError) for v in linted.violations)
    assert linted.check_tuples() == [
        ("LT02", 7, 1),
        ("LT02", 8, 1),
        ("LT02", 9, 1),
        ("LT02", 10, 1),
        ("LT02", 11, 1),
        ("LT02", 12, 1),
        ("LT02", 13, 1),
        ("LT02", 14, 1),
        ("LT02", 15, 1),
    ]


def test__parsed_string__ignores_alternate_variant_parse_errors_with_valid_root():
    """ParsedString.violations should follow root-variant semantics."""
    sql = """-- This file combines product data from individual brands into a staging table
{% for product in ['table1', 'table2'] %}
    SELECT
        brand,
        country_code,
        category,
        name,
        id
    FROM
        {{ product }}
    {% if not loop.last -%} UNION ALL {%- endif %}
{% endfor %}
"""

    cfg = FluffConfig(overrides={"dialect": "ansi", "rules": "LT02"})
    linter = Linter(config=cfg)
    rendered = linter.render_string(sql, fname="<STR>", config=cfg, encoding="utf-8")
    parsed = linter.parse_rendered(rendered)

    assert len(parsed.parsed_variants) == 1
    assert parsed.root_variant() is not None
    assert not parsed.violations


def test__linter__fix_string_merges_non_conflicting_patches_across_variants():
    """fix_string() should merge safe source edits from all parsed variants."""
    sql = """{% if False %}
SELECT 1
{% else %}
SELECT c
FROM t
WHERE c < 0
{% endif %}"""
    expected = """{% if False %}
    SELECT 1
{% else %}
    SELECT c
    FROM t
    WHERE c < 0
{% endif %}
"""
    config = FluffConfig(
        configs={
            "core": {
                "dialect": "ansi",
                "templater": "jinja",
                "rules": "LT02,LT12",
                "render_variant_limit": 5,
            }
        }
    )

    linted = Linter(config=config).lint_string(sql, fname="test.sql", fix=True)
    fixed_sql, changed = linted.fix_string()

    assert changed
    assert fixed_sql == expected


def test__linter__deduplicates_duplicate_templater_violations_in_linted_output():
    """Verify duplicate templater errors from variants collapse in lint output."""
    config = FluffConfig(
        overrides={
            "dialect": "ansi",
            "rules": "CP01",
        }
    )
    linter = Linter(config=config)
    templater = DuplicateViolationTemplater()
    linter.templater = templater
    linter.config._configs["core"]["templater_obj"] = templater

    parsed = linter.parse_string("SELECT 1\n")
    linted = linter.lint_string("SELECT 1\n")

    assert len(parsed.templating_violations) == 2
    assert [
        (violation.rule_code(), violation.line_no, violation.line_pos, violation.desc())
        for violation in linted.violations
    ] == [("TMP", 1, 1, "Repeated templater issue")]


@pytest.mark.parametrize(
    "path,rules,ignore_templated_areas,check_tuples",
    [
        (
            "test/fixtures/templater/jinja_h_macros/jinja.sql",
            "L006",
            True,
            [("LT01", 3, 39), ("LT01", 3, 40)],
        ),
        (
            "test/fixtures/templater/jinja_h_macros/jinja.sql",
            "L006",
            False,
            [
                # there are still two of each because LT01 checks
                # for both *before* and *after* the operator.
                # The deduplication filter makes sure there aren't 4.
                ("LT01", 3, 16),
                ("LT01", 3, 16),
                ("LT01", 3, 39),
                ("LT01", 3, 40),
            ],
        ),
        (
            # AM04 anchors on the wildcard, which is literal even though the
            # table reference beside it is templated, so masking templated
            # areas should not discard the violation.
            "test/fixtures/linter/jinja_spacing.sql",
            "AM04",
            True,
            [("AM04", 3, 8)],
        ),
        (
            "test/fixtures/linter/jinja_variants/simple_CP01.sql",
            "CP01",
            False,
            [
                # We should get violations from both sides of the if
                # statement without doubling up on the one outside.
                ("CP01", 2, 10),
                ("CP01", 2, 34),
                ("CP01", 2, 52),
            ],
        ),
        (
            "test/fixtures/linter/jinja_variants/branching_cp01.sql",
            "CP01",
            False,
            [
                # Nested IF/ELIF blocks should surface keyword violations
                # from every variant we render.
                ("CP01", 3, 1),
                ("CP01", 5, 11),
                ("CP01", 7, 11),
                ("CP01", 9, 1),
                ("CP01", 11, 1),
                ("CP01", 11, 15),
                ("CP01", 11, 25),
                ("CP01", 13, 1),
                ("CP01", 13, 15),
                ("CP01", 13, 25),
                ("CP01", 15, 1),
                ("CP01", 15, 15),
                ("CP01", 15, 25),
            ],
        ),
    ],
)
def test__linter__mask_templated_violations(
    path, rules, ignore_templated_areas, check_tuples
):
    """Test linter masks files properly around templated content.

    NOTE: this also tests deduplication of fixes which have the same
    source position. i.e. `LintedFile.deduplicate_in_source_space()`.
    """
    lntr = Linter(
        config=FluffConfig(
            overrides={
                "rules": rules,
                "ignore_templated_areas": ignore_templated_areas,
                "dialect": "ansi",
            }
        )
    )
    linted = lntr.lint_path(path=path)
    assert linted.check_tuples() == check_tuples


@pytest.mark.parametrize(
    "fname,config_encoding,lexerror",
    [
        (
            "test/fixtures/linter/encoding-utf-8.sql",
            "autodetect",
            False,
        ),
        (
            "test/fixtures/linter/encoding-utf-8-sig.sql",
            "autodetect",
            False,
        ),
        (
            "test/fixtures/linter/encoding-utf-8.sql",
            "utf-8",
            False,
        ),
        (
            "test/fixtures/linter/encoding-utf-8-sig.sql",
            "utf-8",
            True,
        ),
        (
            "test/fixtures/linter/encoding-utf-8.sql",
            "utf-8-sig",
            False,
        ),
        (
            "test/fixtures/linter/encoding-utf-8-sig.sql",
            "utf-8-sig",
            False,
        ),
    ],
)
def test__linter__encoding(fname, config_encoding, lexerror):
    """Test linter deals with files with different encoding."""
    lntr = Linter(
        config=FluffConfig(
            overrides={
                "rules": "LT01",
                "encoding": config_encoding,
                "dialect": "ansi",
            }
        )
    )
    result = lntr.lint_paths((fname,))
    assert lexerror == any(
        True for v in result.get_violations() if type(v) in SQLLexErrorClass
    )


def test_delayed_exception():
    """Test that DelayedException stores and reraises a stored exception."""
    ve = ValueError()
    de = runner.DelayedException(ve)
    with pytest.raises(ValueError):
        de.reraise()


class MainProcessTemplater(RawTemplater):
    """A templater which cannot render in worker processes (like dbt)."""

    name = "main_process"
    templates_in_worker = False


def test__linter__uses_nested_worker_templater():
    """A nested templater is used when root and nested render in workers."""
    root = "test/fixtures/linter/mixed_templaters"
    lntr = Linter(config=FluffConfig.from_path(root))
    with fluff_log_catcher(logging.WARNING, "sqlfluff.linter") as caplog:
        rendered = lntr.render_file(f"{root}/placeholder/placeholder.sql", lntr.config)
    assert "Attempt to set templater to " not in caplog.text
    assert rendered.templated_variants[0].templated_str == (
        "SELECT value FROM my_table\n"
    )


def test__linter__root_config_templater_used(tmp_path):
    """A templater set when creating the root config applies to all files.

    Files only use another templater if it's set by a nested config file.
    """
    tmp_path.joinpath("query.sql").write_text("SELECT {{ 1 }}\n", encoding="utf-8")
    lntr = Linter(
        config=FluffConfig(
            configs={"core": {"templater": "raw"}}, overrides={"dialect": "ansi"}
        )
    )
    with fluff_log_catcher(logging.WARNING, "sqlfluff.linter") as caplog:
        rendered = lntr.render_file(str(tmp_path / "query.sql"), lntr.config)
    # The file's own config has the default templater, as on main.
    assert "Attempt to set templater to jinja failed" in caplog.text
    # Both templaters can render in workers, so the warning doesn't say that
    # they can't.
    assert "cannot render in worker processes" not in caplog.text
    assert rendered.templated_variants[0].templated_str == "SELECT {{ 1 }}\n"


def test__linter__root_config_file_exts_used(tmp_path):
    """File extensions set when creating the root config apply to all paths."""
    tmp_path.joinpath("a.txt").write_text("SELECT 1\n", encoding="utf-8")
    tmp_path.joinpath("b.sql").write_text("SELECT 1\n", encoding="utf-8")
    lntr = Linter(
        config=FluffConfig(
            configs={"core": {"sql_file_exts": ".txt"}}, overrides={"dialect": "ansi"}
        )
    )

    result = lntr.lint_paths((str(tmp_path),))

    assert [file.path for path in result.paths for file in path.files] == [
        str(tmp_path / "a.txt")
    ]


def test__linter__nested_config_file_exts_beat_root_config(tmp_path, monkeypatch):
    """Nested config files set file extensions even if the root config differs.

    This applies even when the nested value is the same as the value in the
    working directory's config file, which the root config replaces here.
    """
    tmp_path.joinpath(".sqlfluff").write_text(
        "[sqlfluff]\nsql_file_exts = .sql\n", encoding="utf-8"
    )
    tmp_path.joinpath("a.txt").write_text("SELECT 1\n", encoding="utf-8")
    tmp_path.joinpath("b.sql").write_text("SELECT 1\n", encoding="utf-8")
    nested = tmp_path / "nested"
    nested.mkdir()
    nested.joinpath(".sqlfluff").write_text(
        "[sqlfluff]\nsql_file_exts = .sql\n", encoding="utf-8"
    )
    nested.joinpath("c.txt").write_text("SELECT 1\n", encoding="utf-8")
    nested.joinpath("d.sql").write_text("SELECT 1\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    lntr = Linter(
        config=FluffConfig(
            configs={"core": {"sql_file_exts": ".txt"}}, overrides={"dialect": "ansi"}
        )
    )

    result = lntr.lint_paths((str(tmp_path),))

    assert sorted(file.path for path in result.paths for file in path.files) == [
        str(tmp_path / "a.txt"),
        str(nested / "d.sql"),
    ]


def test__linter__ignored_nested_config_file_exts(tmp_path, monkeypatch):
    """Nested config files don't set file extensions when local config is ignored."""
    extra_config = tmp_path / "extra.cfg"
    extra_config.write_text("[sqlfluff]\nsql_file_exts = .sql\n", encoding="utf-8")
    project = tmp_path / "project"
    nested = project / "nested"
    nested.mkdir(parents=True)
    nested.joinpath(".sqlfluff").write_text(
        "[sqlfluff]\nsql_file_exts = .sql\n", encoding="utf-8"
    )
    nested.joinpath("a.txt").write_text("SELECT 1\n", encoding="utf-8")
    nested.joinpath("b.sql").write_text("SELECT 1\n", encoding="utf-8")
    monkeypatch.chdir(project)
    lntr = Linter(
        config=FluffConfig(
            configs={"core": {"sql_file_exts": ".txt"}},
            extra_config_path=str(extra_config),
            ignore_local_config=True,
            overrides={"dialect": "ansi"},
        )
    )

    result = lntr.lint_paths((str(project),))

    assert [file.path for path in result.paths for file in path.files] == [
        str(nested / "a.txt")
    ]


def test__linter__discovery_ignores_bad_nested_config(tmp_path):
    """Discovery reads only file extensions from nested config files.

    A nested config which can't be used to lint (here with an unknown dialect)
    doesn't stop discovery when there are no files to lint next to it.
    """
    tmp_path.joinpath(".sqlfluff").write_text(
        "[sqlfluff]\ndialect = ansi\n", encoding="utf-8"
    )
    tmp_path.joinpath("a.sql").write_text("SELECT 1\n", encoding="utf-8")
    nested = tmp_path / "nested"
    nested.mkdir()
    nested.joinpath(".sqlfluff").write_text(
        "[sqlfluff]\ndialect = notadialect\n", encoding="utf-8"
    )
    nested.joinpath("readme.txt").write_text("Not SQL.\n", encoding="utf-8")
    lntr = Linter(config=FluffConfig.from_path(str(tmp_path)))

    result = lntr.lint_paths((str(tmp_path),))

    assert [file.path for path in result.paths for file in path.files] == [
        str(tmp_path / "a.sql")
    ]


def test__linter__discovery_ignores_unloadable_nested_config(tmp_path):
    """A nested config file which can't be loaded doesn't stop discovery.

    Discovery already reads `.sqlfluff` and `pyproject.toml` files for ignore
    patterns, but not other config files (e.g. a `tox.ini` of an unrelated
    project). If one of those can't be loaded, the root extensions are used for
    its directory instead.
    """
    tmp_path.joinpath(".sqlfluff").write_text(
        "[sqlfluff]\ndialect = ansi\n", encoding="utf-8"
    )
    tmp_path.joinpath("a.sql").write_text("SELECT 1\n", encoding="utf-8")
    nested = tmp_path / "nested"
    nested.mkdir()
    nested.joinpath("tox.ini").write_text("not an ini file\n", encoding="utf-8")
    nested.joinpath("readme.txt").write_text("Not SQL.\n", encoding="utf-8")
    lntr = Linter(config=FluffConfig.from_path(str(tmp_path)))

    result = lntr.lint_paths((str(tmp_path),))

    assert [file.path for path in result.paths for file in path.files] == [
        str(tmp_path / "a.sql")
    ]


@pytest.mark.parametrize("warm", [True, False])
def test__linter__parallel_lint_skips_unloadable_nested_config(
    warm, tmp_path, monkeypatch
):
    """A nested config file which can't be loaded only fails its own files.

    In a parallel run, files next to it are skipped with a warning, as their
    configs are built in the workers, and the other files are linted. This
    holds for warm workers and for the general parallel runner.
    """
    monkeypatch.chdir(tmp_path)
    tmp_path.joinpath(".sqlfluff").write_text(
        "[sqlfluff]\ndialect = ansi\n", encoding="utf-8"
    )
    good = tmp_path / "good"
    good.mkdir()
    good.joinpath("a.sql").write_text("SELECT 1\n", encoding="utf-8")
    good.joinpath("b.sql").write_text("SELECT 1\n", encoding="utf-8")
    bad = tmp_path / "bad"
    bad.mkdir()
    bad.joinpath("tox.ini").write_text("not an ini file\n", encoding="utf-8")
    bad.joinpath("c.sql").write_text("SELECT 1\n", encoding="utf-8")
    lntr = Linter(config=FluffConfig.from_path(str(tmp_path)))
    if not warm:
        monkeypatch.setattr(runner, "_use_warm_workers", lambda *_: False)

    result = lntr.lint_paths((str(tmp_path),), processes=2)

    assert sorted(file.path for path in result.paths for file in path.files) == [
        str(good / "a.sql"),
        str(good / "b.sql"),
    ]


def test__linter__root_config_file_exts_used_outside_cwd(tmp_path, monkeypatch):
    """Config files outside the working directory don't beat the root config.

    A config file next to a path outside the working directory, which sets the
    same value as the working directory's config file, is not treated as
    nested config, so the value from the root config applies.
    """
    cwd = tmp_path / "cwd"
    cwd.mkdir()
    cwd.joinpath(".sqlfluff").write_text(
        "[sqlfluff]\nsql_file_exts = .sql\n", encoding="utf-8"
    )
    sibling = tmp_path / "sibling"
    sibling.mkdir()
    sibling.joinpath(".sqlfluff").write_text(
        "[sqlfluff]\nsql_file_exts = .sql\n", encoding="utf-8"
    )
    sibling.joinpath("a.txt").write_text("SELECT 1\n", encoding="utf-8")
    sibling.joinpath("b.sql").write_text("SELECT 1\n", encoding="utf-8")
    monkeypatch.chdir(cwd)
    lntr = Linter(
        config=FluffConfig(
            configs={"core": {"sql_file_exts": ".txt"}}, overrides={"dialect": "ansi"}
        )
    )

    result = lntr.lint_paths((str(sibling),))

    assert [file.path for path in result.paths for file in path.files] == [
        str(sibling / "a.txt")
    ]


@pytest.mark.parametrize("main_process_root", [False, True])
def test__linter__ignores_nested_main_process_templater(main_process_root):
    """Templaters which can't render in workers are only used from the root."""
    root_config = FluffConfig(
        configs={"core": {"templater": "jinja", "dialect": "ansi"}}
    )
    file_config = FluffConfig(
        configs={"core": {"templater": "jinja", "dialect": "ansi"}}
    )
    lntr = Linter(config=root_config)
    main_process_templater = MainProcessTemplater()
    if main_process_root:
        lntr.templater = main_process_templater
    else:
        file_config._configs["core"]["templater_obj"] = main_process_templater
    with fluff_log_catcher(logging.WARNING, "sqlfluff.linter") as caplog:
        rendered = lntr.render_string(
            in_str="select {{ 1 }}",
            fname="test.sql",
            config=file_config,
            encoding="utf-8",
        )
    assert "Attempt to set templater to " in caplog.text
    assert "cannot render in worker processes" in caplog.text
    expected = "select {{ 1 }}" if main_process_root else "select 1"
    assert rendered.templated_variants[0].templated_str == expected


def test__linter__templater_override_beats_nested_config():
    """A templater override (e.g. ``--templater``) beats nested config."""
    root = "test/fixtures/linter/mixed_templaters"
    lntr = Linter(config=FluffConfig.from_path(root, overrides={"templater": "raw"}))
    with fluff_log_catcher(logging.WARNING, "sqlfluff.linter") as caplog:
        rendered = lntr.render_file(f"{root}/placeholder/placeholder.sql", lntr.config)
    assert "Attempt to set templater to " not in caplog.text
    assert rendered.templated_variants[0].templated_str == (
        "SELECT {value} FROM my_table\n"
    )


@pytest.mark.parametrize("processes", [1, 2])
@pytest.mark.parametrize("fix", [False, True])
def test__linter__uses_templater_from_file_config(processes, fix):
    """Lint files using different built-in templaters in one invocation."""
    config = FluffConfig.from_path("test/fixtures/linter/mixed_templaters")
    linter = Linter(config=config)

    result = linter.lint_paths(
        ("test/fixtures/linter/mixed_templaters",),
        fix=fix,
        processes=processes,
    )

    # Both files are linted, each with its own templater. Parallel runs return
    # files in the order they finish.
    # Normalise the expected paths, so that they use the native separator on
    # Windows, where mixed separators never compare equal.
    assert sorted(file.path for path in result.paths for file in path.files) == [
        os.path.normpath("test/fixtures/linter/mixed_templaters/jinja.sql"),
        os.path.normpath(
            "test/fixtures/linter/mixed_templaters/placeholder/placeholder.sql"
        ),
    ]
    assert not result.get_violations()


def test__linter__discovers_extensions_from_nested_config(tmp_path):
    """Directory discovery uses file extensions from nested configuration."""
    nested = tmp_path / "nested"
    nested.mkdir()
    tmp_path.joinpath(".sqlfluff").write_text(
        "[sqlfluff]\ndialect = ansi\ntemplater = jinja\n", encoding="utf-8"
    )
    nested.joinpath(".sqlfluff").write_text(
        "[sqlfluff]\ntemplater = placeholder\nsql_file_exts = .bq\n\n"
        "[sqlfluff:templater:placeholder]\nparam_style = colon\n",
        encoding="utf-8",
    )
    nested_file = nested / "query.bq"
    nested_file.write_text("SELECT :value\n", encoding="utf-8")
    linter = Linter(config=FluffConfig.from_path(str(tmp_path)))

    result = linter.lint_paths((str(tmp_path),))

    assert [file.path for path in result.paths for file in path.files] == [
        str(nested_file)
    ]


def test__linter__file_exts_override_beats_nested_config(tmp_path):
    """Overridden file extensions apply to all paths."""
    nested = tmp_path / "nested"
    nested.mkdir()
    nested.joinpath(".sqlfluff").write_text(
        "[sqlfluff]\nsql_file_exts = .bq\n", encoding="utf-8"
    )
    nested.joinpath("query.bq").write_text("SELECT 1\n", encoding="utf-8")
    nested_file = nested / "query.sql"
    nested_file.write_text("SELECT 1\n", encoding="utf-8")
    linter = Linter(
        config=FluffConfig.from_path(
            str(tmp_path), overrides={"dialect": "ansi", "sql_file_exts": ".sql"}
        )
    )

    result = linter.lint_paths((str(tmp_path),))

    assert [file.path for path in result.paths for file in path.files] == [
        str(nested_file)
    ]


def test__linter__parse_path_uses_nested_templaters():
    """Path parsing uses the templaters from nested configuration."""
    root = "test/fixtures/linter/mixed_templaters"
    linter = Linter(config=FluffConfig.from_path(root))

    parsed = list(linter.parse_path(root))

    assert len(parsed) == 2
    assert not [violation for result in parsed for violation in result.violations]


class StatefulTemplater(RawTemplater):
    """A templater which renders in the main process and shares state by key."""

    name = "stateful"
    templates_in_worker = False
    # What every instance did, set by the `stateful_events` fixture.
    events: list = []
    fail_close = False

    def __init__(self):
        super().__init__()
        self.closed = False

    def session_key(self, config):
        """Share instances by the key in the templater's config section."""
        return (self.name, str(config.get("key", section=("templater", self.name))))

    def sequence_files(self, fnames, config=None, formatter=None):
        """Render files in reverse order."""
        return list(reversed(fnames))

    def process(self, *, in_str, fname, config=None, formatter=None):
        """Record which instance rendered which file."""
        self.events.append(("render", fname, self))
        return super().process(
            in_str=in_str, fname=fname, config=config, formatter=formatter
        )

    def close(self):
        """Record closing, and fail if asked to."""
        self.closed = True
        self.events.append(("close", self))
        if self.fail_close:
            raise RuntimeError("close failed")


class UnkeyedTemplater(StatefulTemplater):
    """A main-process templater which doesn't say how its state is shared."""

    name = "unkeyed"
    session_key = RawTemplater.session_key


class _StatefulTemplaterPlugin:
    """Provides the test templaters above."""

    @hookimpl
    def get_templaters(self):
        """Return the test templaters."""
        return [StatefulTemplater, UnkeyedTemplater]


@pytest.fixture
def stateful_events(monkeypatch):
    """Provide the test templaters, and record what they do."""
    events = []
    monkeypatch.setattr(StatefulTemplater, "events", events)
    plugin_manager = get_plugin_manager()
    plugin = plugin_manager.register(_StatefulTemplaterPlugin())
    yield events
    plugin_manager.unregister(name=plugin)


def _stateful_file(tmp_path, key, index=0, templater="stateful"):
    """A file whose directory's config selects a test templater with a key.

    Without a key, the directory has no config.
    """
    directory = tmp_path / (key or "plain")
    directory.mkdir(exist_ok=True)
    if key:
        directory.joinpath(".sqlfluff").write_text(
            f"[sqlfluff]\ntemplater = {templater}\n\n"
            f"[sqlfluff:templater:{templater}]\nkey = {key}\n",
            encoding="utf-8",
        )
    path = directory / f"{index}.sql"
    path.write_text("select 1\n", encoding="utf-8")
    return str(path)


def test__linter__uses_nested_stateful_templater(tmp_path, stateful_events):
    """A main-process templater with a session key can be set in nested config.

    The session creates and closes its own instance, not the root templater.
    """
    fname = _stateful_file(tmp_path, "a")
    lntr = Linter(dialect="ansi")
    with fluff_log_catcher(logging.WARNING, "sqlfluff.linter") as caplog:
        rendered = lntr.render_file(fname, lntr.config)
    assert "Attempt to set templater to " not in caplog.text
    assert rendered.templated_variants[0].templated_str == "select 1\n"
    (_, _, session_templater), close_event = stateful_events
    assert isinstance(session_templater, StatefulTemplater)
    assert session_templater is not lntr.templater
    assert close_event == ("close", session_templater)


@pytest.mark.parametrize("nested", [True, False])
def test__warm_worker_runner__nested_templater_uses_general_runner(
    nested, tmp_path, stateful_events, monkeypatch
):
    """Warm workers don't render files whose nested config sets a templater.

    The jinja root templater uses warm workers, but a nested main-process
    templater must render in the main process, so the general parallel runner
    is used instead.
    """
    fnames = [_stateful_file(tmp_path, None)]
    if nested:
        fnames.append(_stateful_file(tmp_path, "a"))
    lntr = Linter(dialect="ansi")
    warm_runner, _ = runner.get_runner(lntr, lntr.config, processes=2)
    assert isinstance(warm_runner, runner.WarmWorkerRunner)
    general_runs = []

    def general_run(self, fnames, fix):
        general_runs.append(fnames)
        yield from ()

    monkeypatch.setattr(runner.MultiProcessRunner, "run", general_run)
    assert warm_runner._nested_templater_set(fnames) is nested
    if nested:
        assert list(warm_runner.run(fnames, fix=False)) == []
        assert general_runs == [fnames]


def test__linter__stateful_root_templater_is_shared_not_closed(
    tmp_path, stateful_events
):
    """A stateful root templater renders files with its key, and isn't closed."""
    fname = _stateful_file(tmp_path, None)
    lntr = Linter(
        config=FluffConfig(
            configs={
                "core": {"templater": "stateful"},
                "templater": {"stateful": {"key": "a"}},
            },
            overrides={"dialect": "ansi"},
        )
    )
    list(runner.SequentialRunner(lntr, lntr.config).run([fname], fix=False))
    assert stateful_events == [("render", fname, lntr.templater)]
    assert not lntr.templater.closed


def test__linter__ignores_nested_unkeyed_templater_once(tmp_path, stateful_events):
    """A nested main-process templater without a session key isn't used.

    The warning is logged once, when the file is rendered.
    """
    fname = _stateful_file(tmp_path, "a", templater="unkeyed")
    lntr = Linter(dialect="ansi")
    with fluff_log_catcher(logging.WARNING, "sqlfluff.linter") as caplog:
        list(runner.SequentialRunner(lntr, lntr.config).run([fname], fix=False))
    assert caplog.text.count("Attempt to set templater to unkeyed failed") == 1
    assert "cannot render in worker processes" in caplog.text
    assert not stateful_events


def test__sequential_runner__groups_files_by_templater(tmp_path, stateful_events):
    """Each templater sequences its own files, which keep its places in order.

    Each templater is closed after its last file.
    """
    fnames = [
        _stateful_file(tmp_path, key, index)
        for index, key in enumerate(["x", None, "x", "y", None])
    ]
    lntr = Linter(dialect="ansi")
    linted = list(runner.SequentialRunner(lntr, lntr.config).run(fnames, fix=False))

    # The "x" files are reversed, in the places of the "x" files.
    assert [linted_file.path for linted_file in linted] == [
        fnames[2],
        fnames[1],
        fnames[0],
        fnames[3],
        fnames[4],
    ]
    x_templater = stateful_events[0][2]
    y_templater = stateful_events[3][2]
    assert stateful_events == [
        ("render", fnames[2], x_templater),
        ("render", fnames[0], x_templater),
        ("close", x_templater),
        ("render", fnames[3], y_templater),
        ("close", y_templater),
    ]


def test__parallel_runner__iter_partials_by_templater(tmp_path, stateful_events):
    """Files are rendered where their own templater can render them."""
    fnames = [
        _stateful_file(tmp_path, key, index)
        for index, key in enumerate([None, "x", "x"])
    ]
    lntr = Linter(dialect="ansi")
    thd_runner = runner.MultiThreadRunner(lntr, lntr.config, processes=2)

    partials = list(thd_runner.iter_partials(fnames))

    assert [fname for fname, _ in partials] == [fnames[0], fnames[2], fnames[1]]
    assert isinstance(partials[0][1], DeferredRenderTask)
    assert [partial().path for _, partial in partials[1:]] == fnames[:0:-1]
    assert stateful_events[-1][0] == "close"


def test__linter__templater_session_close_failure(
    tmp_path, monkeypatch, caplog, stateful_events
):
    """A templater which fails to close fails the operation.

    Every templater is closed. Further failures are logged.
    """
    monkeypatch.setattr(StatefulTemplater, "fail_close", True)
    fnames = [_stateful_file(tmp_path, key) for key in ("a", "b")]
    lntr = Linter(dialect="ansi")
    with pytest.raises(RuntimeError, match="close failed"):
        with lntr._templater_session():
            for fname in fnames:
                lntr.render_file(fname, lntr.config)
    assert [event[0] for event in stateful_events] == [
        "render",
        "render",
        "close",
        "close",
    ]
    assert "Failed to close templater" in caplog.text


def test__linter__templater_session_close_failure_inside_handled_error(
    tmp_path, monkeypatch, stateful_events
):
    """A close failure is raised if the operation succeeded, despite a handler.

    The caller may be handling an unrelated exception around an operation
    which succeeds. That mustn't hide a failing close.
    """
    monkeypatch.setattr(StatefulTemplater, "fail_close", True)
    fname = _stateful_file(tmp_path, "a")
    lntr = Linter(dialect="ansi")
    with pytest.raises(RuntimeError, match="close failed"):
        try:
            raise ValueError("unrelated")
        except ValueError:
            lntr.render_file(fname, lntr.config)


def test__linter__templater_session_close_failure_after_error(
    tmp_path, monkeypatch, caplog, stateful_events
):
    """A close failure doesn't hide the error which ended the operation."""
    monkeypatch.setattr(StatefulTemplater, "fail_close", True)
    fname = _stateful_file(tmp_path, "a")
    lntr = Linter(dialect="ansi")
    with pytest.raises(ValueError, match="render failed"):
        with lntr._templater_session():
            lntr.render_file(fname, lntr.config)
            raise ValueError("render failed")
    assert "Failed to close templater session" in caplog.text


def test__parallel_runner__root_config_for_workers_stateful_root():
    """Workers get the root config if nested config may select their templater.

    That's possible under a main-process root templater with a session key.
    """
    config = FluffConfig(overrides={"dialect": "ansi"})
    lntr = Linter(config=config)
    lntr.templater = StatefulTemplater()
    thd_runner = runner.MultiThreadRunner(lntr, config, processes=2)
    assert pickle.loads(thd_runner._root_config_for_workers()).get("dialect") == "ansi"


def test__sequential_runner__release_failure_raised_at_end(
    tmp_path, monkeypatch, caplog, stateful_events
):
    """A templater which fails to close doesn't stop the other files.

    The failure is raised once the run ends.
    """
    monkeypatch.setattr(StatefulTemplater, "fail_close", True)
    fnames = [_stateful_file(tmp_path, key, index) for index, key in enumerate("xyz")]
    lntr = Linter(dialect="ansi")
    linted = []
    with pytest.raises(RuntimeError, match="close failed"):
        for linted_file in runner.SequentialRunner(lntr, lntr.config).run(
            fnames, fix=False
        ):
            linted.append(linted_file.path)
    assert linted == fnames
    assert [event[0] for event in stateful_events] == ["render", "close"] * 3
    assert caplog.text.count("Failed to close templater") == 2


def test__parallel_runner__run_closes_session_on_early_exit(tmp_path, stateful_events):
    """Stopping a parallel run early closes its templater session."""
    fnames = [
        _stateful_file(tmp_path, key, index)
        for index, key in enumerate(["x", "x", None, "x"])
    ]
    lntr = Linter(dialect="ansi")
    results = runner.MultiThreadRunner(lntr, lntr.config, processes=2).run(
        fnames, fix=False
    )
    next(results)
    results.close()
    assert stateful_events[-1][0] == "close"
    assert not lntr._templater_sessions


def test__linter__templater_sessions_per_thread():
    """Each thread using a linter has its own templater session."""
    lntr = Linter(dialect="ansi")
    sessions = []
    opened = threading.Event()
    finish = threading.Event()

    def hold_session():
        with lntr._templater_session() as session:
            sessions.append(session)
            opened.set()
            finish.wait(10)

    thread = threading.Thread(target=hold_session)
    thread.start()
    try:
        assert opened.wait(10)
        with lntr._templater_session() as session:
            assert session is not sessions[0]
            # Another thread's session ending doesn't end this one.
            finish.set()
            thread.join(10)
            assert lntr.lint_string("select 1\n").tree
            assert lntr._templater_sessions == {threading.current_thread(): session}
    finally:
        finish.set()
        thread.join(10)
    assert not lntr._templater_sessions


def test__linter__templater_session_not_reused_after_thread_ends():
    """A session left open by a thread which ended isn't used by other threads.

    Thread ids may be reused once a thread ends.
    """
    lntr = Linter(config=FluffConfig.from_path("test/fixtures/linter/mixed_templaters"))
    parsers = []
    sessions = []

    def start_parsing():
        parsed = lntr.parse_path("test/fixtures/linter/mixed_templaters")
        next(parsed)
        parsers.append(parsed)

    def open_session():
        with lntr._templater_session() as session:
            sessions.append(session)

    for target in (start_parsing, open_session):
        thread = threading.Thread(target=target)
        thread.start()
        thread.join(10)
    (left_open,) = lntr._templater_sessions.values()
    assert sessions[0] is not left_open
    parsers[0].close()
    assert not lntr._templater_sessions


def test__linter__nested_templater_chosen_without_config(tmp_path, monkeypatch):
    """Files using a nested worker templater don't need their config to group.

    Only one config is built, to sequence the files.
    """
    tmp_path.joinpath(".sqlfluff").write_text(
        "[sqlfluff]\ndialect = ansi\n", encoding="utf-8"
    )
    nested = tmp_path / "placeholder"
    nested.mkdir()
    nested.joinpath(".sqlfluff").write_text(
        "[sqlfluff]\ntemplater = placeholder\n\n"
        "[sqlfluff:templater:placeholder]\nparam_style = colon\n",
        encoding="utf-8",
    )
    fnames = []
    for index in range(3):
        nested.joinpath(f"{index}.sql").write_text("SELECT :value\n", encoding="utf-8")
        fnames.append(str(nested / f"{index}.sql"))
    lntr = Linter(config=FluffConfig.from_path(str(tmp_path)))
    built = []
    make_child = FluffConfig.make_child_from_path

    def record(config, path, **kwargs):
        built.append(path)
        return make_child(config, path, **kwargs)

    monkeypatch.setattr(FluffConfig, "make_child_from_path", record)
    partials = list(
        runner.MultiThreadRunner(lntr, lntr.config, processes=2).iter_partials(fnames)
    )
    assert [fname for fname, _ in partials] == fnames
    assert all(isinstance(task, DeferredRenderTask) for _, task in partials)
    assert built == fnames[:1]


def test__linter__closing_parse_path_ends_templater_session():
    """Closing a partly consumed path parser ends its templater session."""
    root = "test/fixtures/linter/mixed_templaters"
    lntr = Linter(config=FluffConfig.from_path(root))
    parsed = lntr.parse_path(root)

    assert next(parsed).tree
    assert lntr._templater_sessions
    parsed.close()

    assert not lntr._templater_sessions


def test_advanced_api_methods():
    """Test advanced API methods on segments."""
    # These aren't used by the simple API, which returns
    # a simple JSON representation of the parse tree, but
    # are available for advanced API usage and within rules.
    sql = """
    WITH cte AS (
        SELECT * FROM tab_a
    )
    SELECT
        cte.col_a,
        tab_b.col_b
    FROM cte
    INNER JOIN tab_b;
    """
    linter = Linter(dialect="ansi")
    parsed = linter.parse_string(sql)

    # CTEDefinitionSegment.get_identifier
    cte_segment = next(parsed.tree.recursive_crawl("common_table_expression"))
    assert cte_segment.get_identifier().raw == "cte"

    # BaseFileSegment.get_table_references & StatementSegment.get_table_references
    assert parsed.tree.get_table_references() == {"tab_a", "tab_b"}


def test_normalise_newlines():
    """Test normalising newlines to unix-style line endings."""
    in_str = "SELECT\r\n foo\n FROM \r \n\r bar;"
    out_str = "SELECT\n foo\n FROM \n \n\n bar;"
    assert out_str == Linter._normalise_newlines(in_str)


@pytest.mark.parametrize(
    "fix_even_unparsable",
    [False, True],
)
def test_unparsable_fix_output(fix_even_unparsable):
    """Tests functionality and logging output with unparsable sections.

    NOTE: While we cover different paths, the result for this test is the
    same for both values of `fix_even_unparsable`. We probably need a better
    test case at some point so that we can actually see the difference.
    """
    config = FluffConfig(
        overrides={"fix_even_unparsable": fix_even_unparsable, "dialect": "ansi"}
    )
    linter = Linter(config=config)
    # Attempt to fix it, capturing the logging output.
    with fluff_log_catcher(logging.WARNING, "sqlfluff.linter") as caplog:
        result = linter.lint_paths(
            ("test/fixtures/linter/parse_error_2.sql",),
            fix=True,
            apply_fixes=True,
            fixed_file_suffix=f"_{fix_even_unparsable}_fix",
            fix_even_unparsable=fix_even_unparsable,
        )
    # Assert that it parsed (i.e. we found a select_statement), but with an
    # unparsable section in there too.
    assert result.tree
    assert "select_statement" in result.tree.descendant_type_set
    assert "unparsable" in result.tree.descendant_type_set
    # We should still find linting issues too
    assert result.check_tuples(raise_on_non_linting_violations=False) == [
        ("CP01", 2, 7),  # `a as b` - capitalisation of AS
        ("AL03", 3, 5),  # 42 is an expression without an alias
        # The unparsable section is (wrongly) detected as an indentation issue.
        ("LT02", 4, 1),
        ("CP01", 5, 1),  # `from` is uncapitalised
    ]
    # We should make sure that the warning that asks users to report a bug is
    # NOT present. i.e. the warning which could happen in `lint_fix_parsed()`.`
    assert "Please report this as a bug" not in caplog.text
    # Also not the `fix not applied`. The one in `_warn_unfixable()`
    assert "it would re-cause the same error" not in caplog.text
    # In fact, there shouldn't be any warnings at all.
    assert not caplog.text.strip()
    # In both cases, the final capitalisation and the `a as b` sections should have
    # been fixed (because they aren't in the unparsable section).
    assert "from cte" not in result.tree.raw
    assert "FROM cte" in result.tree.raw
    assert "a as b" not in result.tree.raw
    assert "a AS b" in result.tree.raw
    # Check whether the file was persisted. If `fix_even_unparsable` was set, then
    # there should be a file, and it should have the fixes from above in it. If not
    # then there should be no fixed file, as the persist will have been aborted due
    # to the parsing issues.
    predicted_fix_path = (
        f"test/fixtures/linter/parse_error_2_{fix_even_unparsable}_fix.sql"
    )
    if fix_even_unparsable:
        with open(predicted_fix_path, "r") as f:
            fixed_sql = f.read()
        assert result.tree.raw == fixed_sql
    else:
        with pytest.raises(FileNotFoundError):
            open(predicted_fix_path, "r")


def test__linter__skip_large_bytes__files_skipped_count():
    """Verify that files_skipped is tracked in LintingResult when files are skipped."""
    # Use a very low byte limit so the file is always skipped.
    config = FluffConfig(overrides={"large_file_skip_byte_limit": 5, "dialect": "ansi"})
    lntr = Linter(config)
    result = lntr.lint_paths(
        ("test/fixtures/linter/indentation_errors.sql",),
    )
    assert result.files_skipped == 1
    assert not result.get_violations()


def test__linter__no_skip__files_skipped_zero():
    """Verify files_skipped is 0 when no files are skipped."""
    config = FluffConfig(overrides={"large_file_skip_byte_limit": 0, "dialect": "ansi"})
    lntr = Linter(config)
    result = lntr.lint_paths(
        ("test/fixtures/linter/indentation_errors.sql",),
    )
    assert result.files_skipped == 0
    assert result.get_violations()


def test__parallel_runner__skip_file_tracked_in_runner():
    """Verify skipped_file_count is incremented on the runner for parallel runs."""
    config = FluffConfig(overrides={"large_file_skip_byte_limit": 5, "dialect": "ansi"})
    lntr = Linter(config=config)
    r = runner.MultiThreadRunner(lntr, config, processes=1)
    # Consume the iterator so the skip logic fires.
    list(r.run(["test/fixtures/linter/passing.sql"], fix=False))
    assert r.skipped_file_count == 1


@pytest.mark.parametrize(
    "large_file_skip_fail,expected_would_fail",
    [
        (True, True),
        (False, False),
    ],
)
def test__linter__large_file_skip_fail_config(
    large_file_skip_fail, expected_would_fail
):
    """Verify that large_file_skip_fail config controls whether skipped files fail.

    This simulates the exit-code logic in the CLI: when files are skipped
    and large_file_skip_fail is True, the exit code should be non-zero.
    """
    config = FluffConfig(
        overrides={
            "large_file_skip_byte_limit": 5,
            "large_file_skip_fail": large_file_skip_fail,
            "dialect": "ansi",
        }
    )
    lntr = Linter(config)
    result = lntr.lint_paths(
        ("test/fixtures/linter/indentation_errors.sql",),
    )
    # The file should be skipped regardless of large_file_skip_fail.
    assert result.files_skipped == 1
    assert not result.get_violations()

    # Simulate CLI exit code logic:
    # exit_code from stats should be 0 (no violations).
    exit_code = result.stats(1, 0)["exit code"]
    assert exit_code == 0  # No violations means stats returns success.

    # But if large_file_skip_fail is set, the CLI would bump this to 1.
    would_fail = bool(result.files_skipped and config.get("large_file_skip_fail"))
    assert would_fail == expected_would_fail


@pytest.fixture
def config_dirs(tmp_path):
    """Two directories with different config, and files with inline config."""
    for name, dialect, rules in (("a", "ansi", "LT01"), ("b", "tsql", "CP01")):
        directory = tmp_path / name
        directory.mkdir()
        (directory / ".sqlfluff").write_text(
            f"[sqlfluff]\ndialect = {dialect}\nrules = {rules}\n"
        )
        (directory / "one.sql").write_text("select 1\n")
        (directory / "two.sql").write_text("select 2\n")
    (tmp_path / "a" / "inline.sql").write_text(
        "-- sqlfluff:dialect:postgres\nselect 1\n"
    )
    (tmp_path / "a" / "inline_no_space.sql").write_text(
        "--sqlfluff:dialect:bigquery\nselect 1\n"
    )
    (tmp_path / "a" / "inline_nested.sql").write_text(
        "-- sqlfluff:rules:capitalisation.keywords:capitalisation_policy:upper\n"
        "select 1\n"
    )
    return tmp_path


def test__linter__dir_config_shared(config_dirs):
    """Files in one directory share a file config."""
    root = FluffConfig(require_dialect=False)
    lntr = Linter(config=root)

    def file_config(*parts):
        return lntr.render_file(str(config_dirs.joinpath(*parts)), root).config

    a_one, a_two = file_config("a", "one.sql"), file_config("a", "two.sql")
    b_one, b_two = file_config("b", "one.sql"), file_config("b", "two.sql")
    assert a_one is a_two
    assert b_one is b_two
    assert a_one is not b_one
    assert (a_one.get("dialect"), b_one.get("dialect")) == ("ansi", "tsql")

    assert [r.code for r in lntr.get_rulepack(config=a_one).rules] == ["LT01"]
    assert [r.code for r in lntr.get_rulepack(config=b_one).rules] == ["CP01"]

    # A file with inline config gets a config of its own, in either spelling.
    inline = file_config("a", "inline.sql")
    inline_no_space = file_config("a", "inline_no_space.sql")
    assert inline.get("dialect") == "postgres"
    assert inline_no_space.get("dialect") == "bigquery"
    assert inline is not a_one
    # The same goes for a nested value.
    policy = ("capitalisation_policy", ["rules", "capitalisation.keywords"])
    inline_nested = file_config("a", "inline_nested.sql")
    assert inline_nested.get(*policy) == "upper"
    assert inline_nested is not a_one
    # ...and all of them leave the shared one as it was.
    assert file_config("a", "one.sql") is a_one
    assert a_one.get("dialect") == "ansi"
    assert a_one.get(*policy) == "consistent"

    # Another root config (other overrides or `--config`) is resolved afresh.
    other_root = FluffConfig(overrides={"dialect": "mysql"}, require_dialect=False)
    other = lntr.render_file(str(config_dirs / "a" / "one.sql"), other_root).config
    assert other is not a_one
    assert other.get("dialect") == "mysql"


@pytest.mark.parametrize(
    "path",
    [
        "a/one.sql",
        "a/two.sql",
        "a/inline.sql",
        "a/inline_no_space.sql",
        "a/inline_nested.sql",
        "b/one.sql",
    ],
)
def test__linter__dir_config_matches_uncached(config_dirs, path):
    """A file's config is the same with and without the shared config."""
    root = FluffConfig(require_dialect=False)
    lntr = Linter(config=root)
    fname = str(config_dirs / path)
    # Fill the cache from a sibling first, so `fname` gets the shared config.
    lntr.render_file(str(config_dirs / os.path.dirname(path) / "two.sql"), root)
    cached = lntr.render_file(fname, root).config
    _, uncached, _ = Linter.load_raw_file_and_config(fname, root)
    assert cached.diff_to(uncached) == {}
    assert uncached.diff_to(cached) == {}


def test__linter__dir_config_lint_paths(config_dirs):
    """Linting a tree applies each directory's config and inline config."""
    (config_dirs / "a" / "one.sql").write_text("select  1\n")
    (config_dirs / "b" / "one.sql").write_text("SELECT a  from b\n")
    result = Linter(config=FluffConfig(require_dialect=False)).lint_paths(
        (str(config_dirs),)
    )
    codes = {
        os.path.relpath(record["filepath"], config_dirs): [
            violation["code"] for violation in record["violations"]
        ]
        for record in result.as_records()
    }
    assert codes[os.path.join("a", "one.sql")] == ["LT01"]
    assert codes[os.path.join("b", "one.sql")] == ["CP01"]
    assert codes[os.path.join("a", "inline.sql")] == []


@pytest.mark.parametrize(
    "order", [("plain.sql", "inline.sql"), ("inline.sql", "plain.sql")]
)
def test__linter__dir_config_align_not_shared(tmp_path, order):
    """Linting a file doesn't change the layout config of its siblings."""
    sql = "SELECT\n    a AS b,\n    cccccccc AS d\nFROM t;\n\nSELECT e AS f\nFROM t;\n"
    (tmp_path / ".sqlfluff").write_text(
        "[sqlfluff]\ndialect = ansi\nrules = LT01\n\n"
        "[sqlfluff:layout:type:alias_expression]\n"
        "spacing_before = align\nalign_within = select_clause\n"
    )
    (tmp_path / "plain.sql").write_text(sql)
    (tmp_path / "inline.sql").write_text(
        "-- sqlfluff:layout:type:alias_expression:align_within:file\n" + sql
    )
    result = Linter(config=FluffConfig(require_dialect=False)).lint_paths(
        tuple(str(tmp_path / name) for name in order), fix=True
    )
    fixed = {
        os.path.basename(file.path): file.fix_string()[0]
        for path in result.paths
        for file in path.files
    }
    # Aligned within each select clause, so the second select is left alone.
    assert fixed["plain.sql"].endswith("SELECT e AS f\nFROM t;\n")
    # Aligned within the file.
    assert fixed["inline.sql"].endswith("SELECT e     AS f\nFROM t;\n")
