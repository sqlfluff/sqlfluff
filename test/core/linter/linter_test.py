"""Tests for the Linter class and LintingResult class."""

import contextvars
import logging
import os
import pickle
import sys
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


def test__linter__undecodable_file_raises_user_error(tmp_path):
    """Files which cannot be decoded raise a user error, not corruption.

    Previously files were read with errors="backslashreplace", so a byte
    which is invalid in the configured encoding was silently turned into
    literal backslash-escape text in the parsed sql, and `fix` wrote that
    mangled text back to disk.
    """
    bad_file = tmp_path / "bad.sql"
    bad_file.write_bytes(b"SELECT * FROM t WHERE x = 'caf\xe9'\n")
    config = FluffConfig(overrides={"dialect": "ansi", "encoding": "utf-8"})
    with pytest.raises(SQLFluffUserError) as excinfo:
        Linter.load_raw_file_and_config(str(bad_file), config)
    assert "bad.sql" in str(excinfo.value)
    assert "utf-8" in str(excinfo.value)
    # The file on disk is left byte-identical.
    assert bad_file.read_bytes() == b"SELECT * FROM t WHERE x = 'caf\xe9'\n"


def test__linter__file_in_configured_encoding_loads(tmp_path):
    """A file which is valid in its configured encoding still loads."""
    latin_file = tmp_path / "latin.sql"
    latin_file.write_bytes(b"SELECT * FROM t WHERE x = 'caf\xe9'\n")
    config = FluffConfig(overrides={"dialect": "ansi", "encoding": "latin-1"})
    raw_file, _, encoding = Linter.load_raw_file_and_config(str(latin_file), config)
    assert encoding == "latin-1"
    assert raw_file == "SELECT * FROM t WHERE x = 'caf\xe9'\n"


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


def _apply_in_worker(partial_tuple, root_config=None, retain_files=True, fix=True):
    """Run ParallelRunner._apply as a pool worker does, after its initializer."""
    ctx = contextvars.copy_context()
    pickled = pickle.dumps(root_config) if root_config else None
    ctx.run(runner.ParallelRunner._init_worker, pickled, retain_files, fix)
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


def test__parallel_runner__workers_use_recursion_limit(tmp_path):
    """Worker processes use the main process's recursion limit."""
    nested = "ABS(" * 60 + "1" + ")" * 60
    for fname in ("a.sql", "b.sql"):
        (tmp_path / fname).write_text(f"SELECT {nested} AS x\n")
    lntr = Linter(
        config=FluffConfig(
            overrides={"dialect": "ansi", "max_parse_depth": 0, "rules": "LT12"}
        )
    )
    original_limit = sys.getrecursionlimit()
    sys.setrecursionlimit(5000)
    try:
        result = lntr.lint_paths((str(tmp_path),), processes=2)
    finally:
        sys.setrecursionlimit(original_limit)
    assert result.stats(1, 0)["files"] == 2
    assert result.get_violations() == []


def test__parallel_runner__apply_unpickles_root_config_once():
    """A worker unpickles root_config and builds its Linter once, then reuses both."""
    fname = "test/fixtures/linter/passing.sql"
    config = FluffConfig(overrides={"dialect": "ansi"})
    ctx = contextvars.copy_context()
    ctx.run(runner.ParallelRunner._init_worker, pickle.dumps(config), True)
    task = (fname, DeferredRenderTask(fname=fname, fix=False))
    assert isinstance(ctx.run(runner.ParallelRunner._apply, task), runner.LintedFile)
    first_config = ctx[runner._worker_state].root_config
    first_linter = ctx[runner._worker_state].linter
    assert first_config is not None
    assert first_linter is not None
    assert first_linter._dir_configs
    assert first_linter._rulepack_cache is not None
    first_rulepack = first_linter._rulepack_cache
    assert isinstance(ctx.run(runner.ParallelRunner._apply, task), runner.LintedFile)
    assert ctx[runner._worker_state].root_config is first_config
    assert ctx[runner._worker_state].linter is first_linter
    assert first_linter._rulepack_cache is first_rulepack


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
    "fname,retain_files,fix,tree_sent",
    [
        # The main process won't read the tree of a clean file it doesn't keep.
        ("test/fixtures/linter/passing.sql", False, True, False),
        # In fix mode, source_patches are already computed in the worker, so
        # the tree is dropped too.
        ("test/fixtures/linter/comma_errors.sql", False, True, False),
        # In lint mode, it never writes fixes, so even fixable files drop the tree.
        ("test/fixtures/linter/comma_errors.sql", False, False, False),
        # And it may read any tree of a file it keeps.
        ("test/fixtures/linter/passing.sql", True, True, True),
        ("test/fixtures/linter/comma_errors.sql", True, False, True),
    ],
)
def test__parallel_runner__apply_leaves_out_unused_tree(
    fname, retain_files, fix, tree_sent
):
    """Workers leave out parse trees which the main process won't read."""
    config = FluffConfig(overrides={"dialect": "ansi"})
    expected = Linter(config=config).lint_paths((fname,), fix=fix).paths[0].files[0]
    task = DeferredRenderTask(fname=fname, fix=fix)
    result = _apply_in_worker((fname, task), config, retain_files, fix=fix)
    assert (result.tree is not None) == tree_sent
    if not tree_sent:
        assert result.segment_counts == (
            expected.tree.count_segments(raw_only=False),
            expected.tree.count_segments(raw_only=True),
        )


@pytest.mark.parametrize(
    "fix,expected_trees",
    [
        # In fix mode, source_patches are computed in the worker so both files
        # drop their trees while still producing identical fixed output/records.
        (True, {"passing.sql": False, "comma_errors.sql": False}),
        # In lint mode, no fixes are written so both files drop their trees.
        (False, {"passing.sql": False, "comma_errors.sql": False}),
    ],
)
def test__linter__parallel_records_without_trees(monkeypatch, fix, expected_trees):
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
            paths, fix=fix, processes=processes, retain_files=False
        )
        # Timings vary from run to run.
        return [{**record, "timings": {}} for record in result.as_records()]

    parallel = records(2)
    assert trees_received == expected_trees
    assert parallel == records(1)


def test__linter__parallel_apply_fixes_without_trees(monkeypatch, tmp_path):
    """Parallel fix with retain_files=False writes identical SQL without trees."""
    monkeypatch.setattr(Linter, "allow_process_parallelism", False)
    src = os.path.abspath("test/fixtures/linter/comma_errors.sql")
    with open(src, encoding="utf-8") as f:
        original_sql = f.read()

    seq_file = tmp_path / "seq.sql"
    par_file = tmp_path / "par.sql"
    clean_file = tmp_path / "clean.sql"
    seq_file.write_text(original_sql, encoding="utf-8")
    par_file.write_text(original_sql, encoding="utf-8")
    clean_file.write_text("SELECT 1\n", encoding="utf-8")

    trees_received: dict[str, bool] = {}
    real_add = LintedDir.add

    def add(self, file):
        trees_received[os.path.basename(file.path)] = file.tree is not None
        real_add(self, file)

    monkeypatch.setattr(LintedDir, "add", add)

    Linter(dialect="ansi").lint_paths(
        (str(seq_file),),
        fix=True,
        apply_fixes=True,
        processes=1,
        retain_files=False,
    )
    # Pass two files so get_runner() uses ParallelRunner rather than SequentialRunner.
    Linter(dialect="ansi").lint_paths(
        (str(clean_file), str(par_file)),
        fix=True,
        apply_fixes=True,
        processes=2,
        retain_files=False,
    )

    assert trees_received["clean.sql"] is False
    assert trees_received["par.sql"] is False
    fixed_par = par_file.read_text(encoding="utf-8")
    assert fixed_par == seq_file.read_text(encoding="utf-8")
    assert fixed_par != original_sql


def test__parallel_runner__without_unused_tree_edge_cases():
    """Cover _without_unused_tree when tree is None or retained for fix."""
    from sqlfluff.core.linter.linted_file import LintedFile
    from sqlfluff.core.linter.runner import ParallelRunner
    from sqlfluff.core.templaters import TemplatedFile

    tf = TemplatedFile.from_string("SELECT 1\n")

    linted = Linter(dialect="ansi").lint_string("SELECT a from b\n", fix=True)

    # No tree and no violations: returned unchanged.
    empty_file = LintedFile(
        path="empty.sql",
        violations=[],
        timings=linted.timings,
        tree=None,
        ignore_mask=None,
        templated_file=tf,
        encoding="utf8",
    )
    assert ParallelRunner._without_unused_tree(empty_file, fix=False) is empty_file

    # Fix mode with fixable violations and no precomputed source_patches: keeps
    # tree so persist_tree() can still generate patches, while stripping violations.
    no_patches = linted._replace(source_patches=None)
    result = ParallelRunner._without_unused_tree(no_patches, fix=True)
    assert result.tree is no_patches.tree
    assert result.violations
    assert result.violations[0].to_dict() == no_patches.violations[0].to_dict()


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
    """Normal ParallelRunner.run() completion closes and joins the pool.

    Normal exit uses pool.close() + pool.join() so workers finish atexit
    cleanup before exiting rather than being killed by SIGTERM.
    """

    class TrackingPool:
        """Fake pool that records close/terminate/join calls."""

        def __init__(self):
            self.closed = False
            self.terminated = False
            self.joined = False

        def imap_unordered(self, func, iterable):
            yield from ()

        def imap(self, func, iterable):
            yield from ()

        def close(self):
            self.closed = True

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

    assert tracking_pool.closed, "pool.close() was not called"
    assert not tracking_pool.terminated, (
        "pool.terminate() should not run on normal exit"
    )
    assert tracking_pool.joined, "pool.join() was not called"


def test__parallel_runner__pool_join_called_on_generator_close(monkeypatch):
    """Early generator close terminates and joins the pool without draining."""

    class TrackingPool:
        """Fake pool that records close/terminate/join calls."""

        def __init__(self):
            self.closed = False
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

        def close(self):
            self.closed = True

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

    assert not tracking_pool.closed, "pool.close() should not run on early close"
    assert tracking_pool.terminated, "pool.terminate() was not called"
    assert tracking_pool.joined, "pool.join() was not called"


def test__progress_bars_skipped_when_disabled_or_in_worker(monkeypatch):
    """Progress bars skip tqdm when disabled or inside a worker process."""
    from sqlfluff.core.config import progress_bar_configuration
    from sqlfluff.core.parser.context import ParseContext
    from sqlfluff.core.plugin.host import is_main_process

    linter_tqdm_calls = 0
    parser_tqdm_calls = 0
    real_linter_tqdm = Linter.__module__
    import importlib

    linter_mod = importlib.import_module(real_linter_tqdm)
    parser_ctx_mod = importlib.import_module(ParseContext.__module__)
    orig_linter_tqdm = linter_mod.tqdm
    orig_parser_tqdm = parser_ctx_mod.tqdm

    def _spy_linter_tqdm(*args, **kwargs):
        nonlocal linter_tqdm_calls
        linter_tqdm_calls += 1
        return orig_linter_tqdm(*args, **kwargs)

    def _spy_parser_tqdm(*args, **kwargs):
        nonlocal parser_tqdm_calls
        parser_tqdm_calls += 1
        return orig_parser_tqdm(*args, **kwargs)

    monkeypatch.setattr(linter_mod, "tqdm", _spy_linter_tqdm)
    monkeypatch.setattr(parser_ctx_mod, "tqdm", _spy_parser_tqdm)

    config = FluffConfig(overrides={"dialect": "ansi"})
    lntr = Linter(config=config)
    rule_pack = lntr.get_rulepack()
    parsed = lntr.parse_string("SELECT 1\n")
    prev_disable = progress_bar_configuration._disable_progress_bar
    try:
        # 1. Disabled in main process: neither linter nor parser touches tqdm.
        progress_bar_configuration._disable_progress_bar = True
        lntr.lint_parsed(parsed, rule_pack)
        with ParseContext.from_config(config).progress_bar(10) as ctx:
            assert ctx._tqdm is None
        assert linter_tqdm_calls == 0
        assert parser_tqdm_calls == 0

        # 2. Enabled in config, but inside a worker: still skip tqdm.
        progress_bar_configuration._disable_progress_bar = False
        token = is_main_process.set(False)
        try:
            lntr.lint_parsed(parsed, rule_pack)
            with ParseContext.from_config(config).progress_bar(10) as ctx:
                assert ctx._tqdm is None
        finally:
            is_main_process.reset(token)
        assert linter_tqdm_calls == 0
        assert parser_tqdm_calls == 0

        # 3. Enabled in main process: both instantiate tqdm normally.
        lntr.lint_parsed(parsed, rule_pack)
        with ParseContext.from_config(config).progress_bar(10) as ctx:
            assert ctx._tqdm is not None
        assert linter_tqdm_calls > 0
        assert parser_tqdm_calls == 1
    finally:
        progress_bar_configuration._disable_progress_bar = prev_disable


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
    "sql,check_tuples",
    [
        # The root variant does not render the `if` block. The other
        # variant renders it and fixes the line.
        (
            "SELECT a{% if false %}, " + "b" * 65 + "{% endif %} FROM t\n",
            [("LT05", 1, 1)],
        ),
        # The second pass of the loop does not render the `if` block. The
        # first pass renders it and fixes the line.
        (
            "{% for x in [1, 2] %}\n"
            "select a from t where b = {{ x }}"
            "{% if loop.first %} and some_really_long_column_name = 1{% endif %}\n"
            "{% if not loop.last %}union all{% endif %}\n"
            "{% endfor %}\n",
            [("LT05", 2, 1)],
        ),
        # The `if` block starts the line, after a `{% set %}` block.
        (
            "{% set x = 1 %}{% if false %}select "
            + "a" * 65
            + " union all {% endif %}select 1\n",
            [("LT05", 1, 1)],
        ),
        # The two variants measure the line with a different length.
        (
            "select a, b, c from tbl  -- trailing comment here"
            "{% if false %} " + "x" * 23 + "{% endif %}\n",
            [("LT05", 1, 1)],
        ),
    ],
    ids=["skipped_if", "loop_first", "set_block", "trailing_comment"],
)
def test__linter__dedupe_unfixable_copy_of_fixable_violation(sql, check_tuples):
    """A line which another rendering can fix is reported once.

    LT05 reports the line with no fix where the block is not rendered, and
    with a fix where it is.
    """
    lntr = Linter(dialect="ansi", rules=["LT05"])
    linted = lntr.lint_string(sql, fix=True)
    assert linted.check_tuples() == check_tuples
    assert linted.get_violations(fixable=False) == []


def test__linter__dedupe_deferred_copy_of_unfixable_violation():
    """A comment line which every variant reports is reported once.

    The variant which renders the `if` block can't fix the comment, so the
    line stays unfixable.
    """
    sql = (
        "select\n    -- a comment which is quite long {% if false %}"
        + "x" * 37
        + "{% endif %}\n    a\nfrom t\n"
    )
    lntr = Linter(dialect="ansi", rules=["LT05"])
    linted = lntr.lint_string(sql, fix=True)
    assert [(v.rule_code(), v.line_no, v.fixable) for v in linted.get_violations()] == [
        ("LT05", 2, False)
    ]


@pytest.mark.parametrize(
    "rules,sql,violations",
    [
        # Only the macro definition makes line 1 too long, so no variant fixes
        # it. The long line 2 must not hide it.
        (
            ["LT05"],
            "{% macro m() %}" + "b" * 70 + "{% endmacro %}select 1 from t;\n"
            "select " + ", ".join(f"column_{i}" for i in range(12)) + " from t;\n",
            [("LT05", 1, False), ("LT05", 2, True)],
        ),
        # The CP01 violation on line 1 must not hide the LT05 one.
        (
            ["LT05", "CP01"],
            "{% macro m() %}" + "b" * 70 + "{% endmacro %}SELECT 1 from t\n",
            [("LT05", 1, False), ("CP01", 1, True)],
        ),
    ],
    ids=["other_line", "other_rule"],
)
def test__linter__dedupe_deferred_needs_same_rule_and_line(rules, sql, violations):
    """A deferred violation is only dropped for the same rule on the same line."""
    lntr = Linter(dialect="ansi", rules=rules)
    linted = lntr.lint_string(sql, fix=True)
    assert [
        (v.rule_code(), v.line_no, v.fixable) for v in linted.get_violations()
    ] == violations


@pytest.mark.parametrize(
    "rule,sql,line_no,line_pos",
    [
        # Moving the comma in the loop would span two template blocks, so
        # one pass has its fix discarded.
        (
            "LT04",
            'select\n    a\n    {% for c in ["b", "c"] %}\n    , {{ c }}\n'
            "    {% endfor %}\nfrom t\n",
            4,
            5,
        ),
        # The variant which skips the `if` block can't move the comma safely,
        # so its fix is discarded. The other variant moves it into the block.
        (
            "LT04",
            "select\n    a{% if false %}, b{% endif %}\n    , c\nfrom t\n",
            3,
            5,
        ),
        # The comment line is too long in every variant, so the fix from the
        # variant which renders the `if` block does not shorten it.
        (
            "LT05",
            "select\n    -- " + "x" * 80 + "{% if false %}\n    b,{% endif %}\n"
            "    c\nfrom t\n",
            2,
            5,
        ),
    ],
    ids=["unsafe_loop_fix", "unsafe_variant_fix", "long_comment_line"],
)
def test__linter__dedupe_keeps_unfixable_copy(rule, sql, line_no, line_pos):
    """An unfixable copy of a fixable violation is still reported.

    That copy keeps `fix` from reporting success.
    """
    lntr = Linter(dialect="ansi", rules=[rule])
    linted = lntr.lint_string(sql, fix=True)
    assert sorted(
        (v.rule_code(), v.line_no, v.line_pos, v.fixable)
        for v in linted.get_violations()
    ) == [(rule, line_no, line_pos, False), (rule, line_no, line_pos, True)]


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


def test__linter__inline_templater() -> None:
    """SQL files cannot change the templater chosen by the project."""
    linter = Linter(dialect="ansi")
    with fluff_log_catcher(logging.WARNING, "sqlfluff.config") as caplog:
        parsed = linter.parse_string("-- sqlfluff:templater:raw\nSELECT {{ 42 }}")

    assert "core:templater" in caplog.text
    assert not parsed.violations
    assert parsed.tree.raw.endswith("SELECT 42")


def test__linter__inline_placeholder_values() -> None:
    """A configured placeholder templater still accepts per-file values."""
    config = FluffConfig(overrides={"dialect": "tsql", "templater": "placeholder"})
    linter = Linter(config=config)
    parsed = linter.parse_string(
        "-- sqlfluff:templater:placeholder:param_style:question_mark\n"
        "-- sqlfluff:templater:placeholder:1:'2000-01-01'\n"
        "-- sqlfluff:templater:placeholder:2:'2000-01-31'\n"
        "SELECT * FROM dbo.my_table WHERE date_column BETWEEN ? AND ?;"
    )
    assert not parsed.violations
    assert parsed.tree.raw.endswith("BETWEEN '2000-01-01' AND '2000-01-31';")

    other = linter.parse_string(
        "-- sqlfluff:templater:placeholder:param_style:question_mark\nSELECT ?"
    )
    assert not other.violations
    assert other.tree.raw.endswith("SELECT 1")


def test__attempt_to_change_templater_warning():
    """Test warning when changing templater in .sqlfluff file in subdirectory."""
    initial_config = FluffConfig(
        configs={"core": {"templater": "jinja", "dialect": "ansi"}}
    )
    lntr = Linter(config=initial_config)
    updated_config = FluffConfig(
        configs={"core": {"templater": "python", "dialect": "ansi"}}
    )
    with fluff_log_catcher(logging.WARNING, "sqlfluff.linter") as caplog:
        lntr.render_string(
            in_str="select * from table",
            fname="test.sql",
            config=updated_config,
            encoding="utf-8",
        )
    assert "Attempt to set templater to " in caplog.text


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


@pytest.mark.parametrize(
    "fix_even_unparsable,should_change",
    [
        (False, False),
        (True, True),
    ],
)
def test__linter__lint_string_fix_unparsable(fix_even_unparsable, should_change):
    """Fixing a string with unparsable sections should respect `fix_even_unparsable`.

    NOTE: The unparsable section in this query is the `PIVOT (...)` clause, while
    the `PIVOT` keyword itself is (wrongly) parsed as an alias for `t`. Without
    this guard, AL05 deletes the keyword from an otherwise unparsable file, which
    is exactly what the CLI refuses to persist.
    """
    sql = "SELECT * FROM t PIVOT (SUM(a) FOR b IN ('x','y'))"
    config = FluffConfig(
        overrides={"fix_even_unparsable": fix_even_unparsable, "dialect": "ansi"}
    )
    linter = Linter(config=config)
    linted_file = linter.lint_string(sql, fix=True)
    # The parse error is still reported either way.
    assert linted_file.num_violations(types=SQLParseError) == 1
    fixed_sql, success = linted_file.fix_string()
    if should_change:
        assert "PIVOT" not in fixed_sql
        assert success
    else:
        assert fixed_sql == sql
        assert not success


def test__linter__lint_string_fix_unparsable_inline_config():
    """An inline `fix_even_unparsable` directive should also opt in to fixes.

    The guard has to read the config attached to the parse result, otherwise a
    directive in the file itself is ignored here while the CLI honours it.
    """
    sql = (
        "-- sqlfluff:fix_even_unparsable:True\n"
        "SELECT * FROM t PIVOT (SUM(a) FOR b IN ('x','y'))"
    )
    config = FluffConfig(overrides={"dialect": "ansi"})
    linter = Linter(config=config)
    linted_file = linter.lint_string(sql, fix=True)
    fixed_sql, success = linted_file.fix_string()
    assert "PIVOT" not in fixed_sql
    assert success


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


@pytest.mark.parametrize(
    "warn,level", [(True, logging.WARNING), (False, logging.DEBUG)]
)
def test__parallel_runner__skip_file_tracked_in_runner(warn, level):
    """A deferred skip retains its log level and is always counted."""
    config = FluffConfig(
        overrides={
            "large_file_skip_byte_limit": 5,
            "large_file_skip_warn": warn,
            "dialect": "ansi",
        }
    )
    lntr = Linter(config=config)
    r = runner.MultiThreadRunner(lntr, config, processes=1)
    with fluff_log_catcher(logging.DEBUG, "sqlfluff.linter") as caplog:
        list(r.run(["test/fixtures/linter/passing.sql"], fix=False))
    assert r.skipped_file_count == 1
    assert [
        record.levelno
        for record in caplog.records
        if "Skipping to avoid parser lock" in record.getMessage()
    ] == [level]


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


def test__linter__dir_config_reuses_parent_for_empty_subdirs(tmp_path, monkeypatch):
    """Empty nested subdirectories reuse their nearest config-bearing ancestor."""
    (tmp_path / ".sqlfluff").write_text("[sqlfluff]\ndialect = ansi\nrules = LT01\n")
    sub1 = tmp_path / "models" / "m1"
    sub2 = tmp_path / "models" / "m2" / "deep"
    override_dir = tmp_path / "models" / "custom"
    sub1.mkdir(parents=True)
    sub2.mkdir(parents=True)
    override_dir.mkdir(parents=True)
    (override_dir / ".sqlfluff").write_text("[sqlfluff]\ndialect = postgres\n")
    for d in (sub1, sub2, override_dir):
        (d / "q.sql").write_text("SELECT 1\n")

    root = FluffConfig(require_dialect=False)
    calls: list[str] = []
    orig_make_child = root.make_child_from_path

    def spy_make_child(path, require_dialect=True):
        calls.append(path)
        return orig_make_child(path, require_dialect=require_dialect)

    monkeypatch.setattr(root, "make_child_from_path", spy_make_child)
    lntr = Linter(config=root)

    cfg1 = lntr.render_file(str(sub1 / "q.sql"), root).config
    cfg2 = lntr.render_file(str(sub2 / "q.sql"), root).config
    cfg_custom = lntr.render_file(str(override_dir / "q.sql"), root).config

    assert cfg1 is cfg2
    assert cfg1.get("dialect") == "ansi"
    assert cfg_custom is not cfg1
    assert cfg_custom.get("dialect") == "postgres"
    # Only two make_child_from_path calls: tmp_path (shared) and override_dir.
    assert len(calls) == 2

    # Matches uncached resolution for every file, and inline overrides in a
    # reused empty subdirectory do not mutate the shared ancestor config.
    (sub1 / "inline.sql").write_text("-- sqlfluff:dialect:bigquery\nSELECT 1\n")
    cfg_inline = lntr.render_file(str(sub1 / "inline.sql"), root).config
    assert cfg_inline.get("dialect") == "bigquery"
    assert cfg_inline is not cfg1
    assert lntr.render_file(str(sub2 / "q.sql"), root).config is cfg1
    assert cfg1.get("dialect") == "ansi"

    for d in (sub1, sub2, override_dir):
        fname = str(d / "q.sql")
        cached = lntr.render_file(fname, root).config
        _, uncached, _ = Linter.load_raw_file_and_config(fname, root)
        assert cached.diff_to(uncached) == {}
        assert uncached.diff_to(cached) == {}


def test__linter__dir_config_ignore_local_symlink_and_env_changes(
    tmp_path, monkeypatch
):
    """ignore_local_config shares one config; symlinks, cwd/HOME, and drives stay safe."""
    root_a = tmp_path / "a"
    root_b = tmp_path / "b"
    sub_a = root_a / "sub"
    nested_b = root_b / "nested"
    sub_a.mkdir(parents=True)
    nested_b.mkdir(parents=True)
    (root_a / ".sqlfluff").write_text("[sqlfluff]\ndialect = ansi\n")
    (root_b / ".sqlfluff").write_text("[sqlfluff]\ndialect = postgres\n")
    (sub_a / "q.sql").write_text("SELECT 1\n")
    (root_b / "q.sql").write_text("SELECT 1\n")
    (nested_b / "q.sql").write_text("SELECT 1\n")

    # ignore_local_config=True calls make_child_from_path once across directories.
    ign_root = FluffConfig(
        overrides={"dialect": "mysql"},
        ignore_local_config=True,
    )
    ign_calls: list[str] = []
    orig_ign = ign_root.make_child_from_path
    monkeypatch.setattr(
        ign_root,
        "make_child_from_path",
        lambda path, require_dialect=True: (
            ign_calls.append(path) or orig_ign(path, require_dialect=require_dialect)
        ),
    )
    lntr_ign = Linter(config=ign_root)
    c1 = lntr_ign.render_file(str(sub_a / "q.sql"), ign_root).config
    c2 = lntr_ign.render_file(str(root_b / "q.sql"), ign_root).config
    assert c1 is c2
    assert c1.get("dialect") == "mysql"
    assert len(ign_calls) == 1

    # Symlink under root_a pointing to root_b (and a nested child under it)
    # must resolve root_b's dialect, not root_a's.
    link_dir = root_a / "link_to_b"
    try:
        link_dir.symlink_to(root_b, target_is_directory=True)
    except OSError:  # pragma: no cover
        pass
    else:
        lntr = Linter(config=FluffConfig(require_dialect=False))
        root = FluffConfig(require_dialect=False)
        cfg_a = lntr.render_file(str(sub_a / "q.sql"), root).config
        cfg_link = lntr.render_file(str(link_dir / "q.sql"), root).config
        cfg_link_nested = lntr.render_file(
            str(link_dir / "nested" / "q.sql"), root
        ).config
        assert cfg_a.get("dialect") == "ansi"
        assert cfg_link.get("dialect") == "postgres"
        assert cfg_link_nested.get("dialect") == "postgres"

    # Changing cwd invalidates cached configs that depend on cwd (e.g., relative
    # extra_config_path), producing the new config instead of the stale one.
    (root_a / "extra.cfg").write_text("[sqlfluff]\ndialect = sqlite\n")
    (root_b / "extra.cfg").write_text("[sqlfluff]\ndialect = duckdb\n")
    monkeypatch.chdir(root_a)
    rel_root = FluffConfig(extra_config_path="extra.cfg", require_dialect=False)
    lntr_cwd = Linter(config=rel_root)
    cfg_before = lntr_cwd.render_file(str(sub_a / "q.sql"), rel_root).config
    assert cfg_before.get("dialect") == "sqlite"
    monkeypatch.chdir(root_b)
    cfg_after = lntr_cwd.render_file(str(sub_a / "q.sql"), rel_root).config
    assert cfg_after.get("dialect") == "duckdb"
    assert cfg_after is not cfg_before

    # Changing HOME / USERPROFILE invalidates cached configs (including
    # ignore_local_config=True with a ~-prefixed extra_config_path).
    def set_home(path):
        monkeypatch.setenv("HOME", str(path))
        monkeypatch.setenv("USERPROFILE", str(path))

    home1 = tmp_path / "home1"
    home2 = tmp_path / "home2"
    plain_dir = tmp_path / "plain" / "sub"
    home1.mkdir()
    home2.mkdir()
    plain_dir.mkdir(parents=True)
    (home1 / ".sqlfluff").write_text("[sqlfluff]\ndialect = ansi\n")
    (home2 / ".sqlfluff").write_text("[sqlfluff]\ndialect = postgres\n")
    (plain_dir / "q.sql").write_text("SELECT 1\n")
    monkeypatch.chdir(plain_dir.parent)
    home_root = FluffConfig(require_dialect=False)
    lntr_home = Linter(config=home_root)
    set_home(home1)
    cfg_h1 = lntr_home.render_file(str(plain_dir / "q.sql"), home_root).config
    assert cfg_h1.get("dialect") == "ansi"
    set_home(home2)
    cfg_h2 = lntr_home.render_file(str(plain_dir / "q.sql"), home_root).config
    assert cfg_h2.get("dialect") == "postgres"
    assert cfg_h2 is not cfg_h1

    ign_home_root = FluffConfig(
        extra_config_path="~/.sqlfluff",
        ignore_local_config=True,
        require_dialect=False,
    )
    lntr_ign_home = Linter(config=ign_home_root)
    set_home(home1)
    cfg_ih1 = lntr_ign_home.render_file(str(plain_dir / "q.sql"), ign_home_root).config
    assert cfg_ih1.get("dialect") == "ansi"
    set_home(home2)
    cfg_ih2 = lntr_ign_home.render_file(str(plain_dir / "q.sql"), ign_home_root).config
    assert cfg_ih2.get("dialect") == "postgres"
    assert cfg_ih2 is not cfg_ih1

    # Simulated cross-drive paths (Windows) must not climb into parent dirs.
    monkeypatch.chdir(root_a)
    drive_root = FluffConfig(require_dialect=False)
    drive_calls: list[str] = []
    stub_cfg = FluffConfig(overrides={"dialect": "ansi"})

    def fake_make_child(path, require_dialect=True):
        drive_calls.append(path)
        return stub_cfg

    monkeypatch.setattr(drive_root, "make_child_from_path", fake_make_child)
    orig_splitdrive = os.path.splitdrive
    monkeypatch.setattr(
        os.path,
        "splitdrive",
        lambda p: (
            ("Z:", orig_splitdrive(p)[1]) if "nested" in p else orig_splitdrive(p)
        ),
    )
    lntr_drive = Linter(config=drive_root)
    target_file = str(nested_b / "q.sql")
    assert lntr_drive._dir_config(target_file, drive_root) is stub_cfg
    assert drive_calls == [target_file]
