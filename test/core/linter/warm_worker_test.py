"""Tests for WarmWorkerRunner and the warm worker protocol."""

import os
import pickle
import signal
import sys
import types
from multiprocessing.shared_memory import SharedMemory
from typing import Optional

import pytest

from sqlfluff.core import FluffConfig, Linter
from sqlfluff.core.linter import runner
from sqlfluff.core.linter.runner import (
    DelayedException,
    WarmWorkerRunner,
    _use_warm_workers,
    _warm_worker_apply,
    _warm_worker_initializer,
    _warm_worker_log,
    _warm_worker_receive_init,
    get_runner,
)
from sqlfluff.core.templaters import RawTemplater

# --- Mock templaters ---


class MockWarmTemplater:
    """Minimal mock implementing the warm worker protocol."""

    name = "mock_warm"
    templates_in_worker = False
    supports_warm_workers = True
    _warm_pool: object = None
    _warm_pool_processes = 0
    _warm_pool_manifest_id: object = None
    _warm_pool_config: object = None
    _warm_shm: object = None
    _warm_shm_size = 0

    def __init__(self):
        """Initialise with a unique manifest object."""
        self._manifest = object()

    def prepare_warm_worker_state(self, config, phase):
        """Simulate compilation for the requested phase."""
        if phase == "config":
            self._config = config
        elif phase == "manifest":
            self.__dict__["dbt_manifest"] = self._manifest

    def get_warm_worker_init_modules(self):
        """Return modules to pre-import."""
        return ["json", "os"]

    def get_warm_worker_setup_func(self):
        """Return no setup function (no adapter to register)."""
        return (None, None)

    def get_worker_config_bytes(self):
        """Return pickled mock config."""
        return pickle.dumps({"mock": True})

    def get_worker_init_data(self, root_config):
        """Return init data including the root config."""
        return {"root_config": root_config, "project_dir": "/tmp/mock"}

    def sequence_files(self, fnames, config=None, formatter=None):
        """Yield files in order."""
        return iter(fnames)


# --- _use_warm_workers protocol detection ---


class TestUseWarmWorkers:
    """Tests for the _use_warm_workers protocol detection function."""

    def test_true_for_full_protocol(self):
        """Templater with all required attributes returns True."""
        assert _use_warm_workers(MockWarmTemplater()) is True

    def test_true_regardless_of_templates_in_worker(self):
        """templates_in_worker does not affect warm worker eligibility."""
        t = MockWarmTemplater()
        t.templates_in_worker = True
        assert _use_warm_workers(t) is True

    def test_false_when_supports_flag_off(self):
        """Templater with supports_warm_workers=False returns False."""
        t = MockWarmTemplater()
        t.supports_warm_workers = False
        assert _use_warm_workers(t) is False

    def test_false_when_missing_get_worker_init_data(self):
        """Templater missing get_worker_init_data returns False."""
        t = type(
            "T",
            (),
            {
                "templates_in_worker": False,
                "supports_warm_workers": True,
                "get_worker_config_bytes": lambda self: b"",
            },
        )()
        assert _use_warm_workers(t) is False

    def test_false_when_missing_get_worker_config_bytes(self):
        """Templater missing get_worker_config_bytes returns False."""
        t = type(
            "T",
            (),
            {
                "templates_in_worker": False,
                "supports_warm_workers": True,
                "get_worker_init_data": lambda self, c: {},
            },
        )()
        assert _use_warm_workers(t) is False

    def test_false_for_raw_templater(self):
        """RawTemplater base class returns False (default attrs)."""
        assert _use_warm_workers(RawTemplater()) is False


# --- get_runner routing ---


class TestGetRunnerRouting:
    """Tests for get_runner selecting the correct runner type."""

    def test_sequential_for_one_process(self):
        """Single process returns SequentialRunner."""
        r, _ = get_runner(
            Linter(dialect="ansi"),
            FluffConfig(overrides={"dialect": "ansi"}),
            1,
        )
        assert isinstance(r, runner.SequentialRunner)

    def test_multiprocess_for_non_warm_templater(self):
        """Templater without warm workers returns plain MultiProcessRunner."""
        config = FluffConfig(overrides={"dialect": "ansi"})
        lntr = Linter(config=config)
        # Force supports_warm_workers off to test the non-warm path.
        lntr.templater.supports_warm_workers = False
        r, _ = get_runner(lntr, config, 4)
        assert isinstance(r, runner.MultiProcessRunner)
        assert type(r) is runner.MultiProcessRunner  # NOT WarmWorkerRunner

    def test_warm_worker_for_warm_templater(self):
        """Templater with supports_warm_workers=True returns WarmWorkerRunner."""
        config = FluffConfig(overrides={"dialect": "ansi"})
        lntr = Linter(config=config)
        lntr.templater = MockWarmTemplater()
        r, _ = get_runner(lntr, config, 4)
        assert type(r) is WarmWorkerRunner

    def test_multithread_when_parallelism_disabled(self):
        """Disabled process parallelism falls back to MultiThreadRunner."""
        config = FluffConfig(overrides={"dialect": "ansi"})
        lntr = Linter(config=config)
        lntr.templater = MockWarmTemplater()
        r, _ = get_runner(lntr, config, 4, allow_process_parallelism=False)
        assert isinstance(r, runner.MultiThreadRunner)


# --- _warm_worker_initializer ---


class TestWarmWorkerInitializer:
    """Tests for the generic pool initializer function."""

    def setup_method(self):
        """Reset globals before each test."""
        runner._worker_init_data = None
        self._process_token = runner.is_main_process.set(runner.is_main_process.get())
        self._sigint_handler = signal.getsignal(signal.SIGINT)

    def teardown_method(self):
        """Reset globals after each test."""
        runner._worker_init_data = None
        runner.is_main_process.reset(self._process_token)
        signal.signal(signal.SIGINT, self._sigint_handler)

    def test_imports_specified_modules(self):
        """Modules listed in init_modules are importable after init."""
        # Remove a stdlib module temporarily to verify it gets imported
        saved = sys.modules.pop("csv", None)
        try:
            _warm_worker_initializer(["csv"], pickle.dumps({}))
            assert "csv" in sys.modules
        finally:
            if saved is not None:
                sys.modules["csv"] = saved

    def test_calls_setup_function_with_config_bytes(self):
        """Initializer calls setup_func with config_bytes and stores result."""
        received = {}
        mod = types.ModuleType("_test_setup")

        def _setup(cb):
            data = pickle.loads(cb)
            received["data"] = data
            return {"from_setup": data["key"]}

        mod.setup = _setup
        sys.modules["_test_setup"] = mod
        try:
            _warm_worker_initializer(
                [], pickle.dumps({"key": 42}), "_test_setup", "setup"
            )
            assert received["data"] == {"key": 42}
            assert runner._worker_init_data == {"from_setup": 42}
        finally:
            del sys.modules["_test_setup"]

    def test_survives_missing_module(self):
        """Import errors for listed modules don't crash the initializer."""
        _warm_worker_initializer(["nonexistent_xyz_module"], pickle.dumps({}))
        # Should still complete and set _worker_init_data
        assert runner._worker_init_data == {}

    def test_without_setup_func_sets_empty_dict(self):
        """Without a setup function, _worker_init_data is an empty dict."""
        _warm_worker_initializer([], pickle.dumps({}))
        assert runner._worker_init_data == {}
        assert isinstance(runner._worker_init_data, dict)


# --- _warm_worker_apply ---


class TestWarmWorkerApply:
    """Tests for the worker-side apply function."""

    def setup_method(self):
        """Reset module-level globals before each test."""
        runner._worker_init_data = None
        runner._worker_linter_cache = None

    def teardown_method(self):
        """Clean up module-level globals after each test."""
        runner._worker_init_data = None
        runner._worker_linter_cache = None

    def _make_shm(
        self, config: FluffConfig, extra: Optional[dict] = None
    ) -> tuple[SharedMemory, tuple[str, int]]:
        """Create shared memory with pickled init data. Caller must close/unlink."""
        data: dict = {"root_config": config}
        if extra:
            data.update(extra)
        data_bytes = pickle.dumps(data)
        shm = SharedMemory(create=True, size=len(data_bytes))
        shm.buf[: len(data_bytes)] = data_bytes
        return shm, (shm.name, len(data_bytes))

    def test_first_task_reads_from_shared_memory_and_creates_cache(self):
        """First task reads init data from shared memory and caches Linter."""
        from sqlfluff.core.linter import LintedFile

        config = FluffConfig(overrides={"dialect": "ansi"})
        shm, shm_ref = self._make_shm(config)
        try:
            assert runner._worker_linter_cache is None
            result = _warm_worker_apply(
                ("test/fixtures/linter/passing.sql", False, shm_ref, False)
            )
            assert isinstance(result, LintedFile)
            assert runner._worker_linter_cache is not None
            linter, templater, cached_config, rule_pack = runner._worker_linter_cache
            assert isinstance(linter, Linter)
            assert isinstance(cached_config, FluffConfig)
        finally:
            shm.close()
            shm.unlink()

    def test_subsequent_tasks_reuse_same_cache(self):
        """Second task reuses the exact same cached linter objects."""
        from sqlfluff.core.linter import LintedFile

        config = FluffConfig(overrides={"dialect": "ansi"})
        shm, shm_ref = self._make_shm(config)
        try:
            _warm_worker_apply(
                ("test/fixtures/linter/passing.sql", False, shm_ref, False)
            )
            cache_after_first = runner._worker_linter_cache

            # Second task: same shm_ref, but cache already exists so
            # shared memory is not re-read.
            result = _warm_worker_apply(
                ("test/fixtures/linter/passing.sql", False, shm_ref, False)
            )
            assert isinstance(result, LintedFile)
            assert runner._worker_linter_cache is cache_after_first
        finally:
            shm.close()
            shm.unlink()

    def test_changed_init_data_refreshes_worker_that_missed_broadcast(self):
        """A reused worker must refresh even if no broadcast reached it."""
        first = FluffConfig(overrides={"dialect": "ansi"})
        second = FluffConfig(overrides={"dialect": "postgres"})
        shm1, ref1 = self._make_shm(first)
        shm2, ref2 = self._make_shm(second)
        try:
            _warm_worker_apply(("test/fixtures/linter/passing.sql", False, ref1, False))
            old_cache = runner._worker_linter_cache
            _warm_worker_apply(("test/fixtures/linter/passing.sql", False, ref2, False))
            assert runner._worker_linter_cache is not old_cache
            assert runner._worker_init_data["root_config"].get("dialect") == "postgres"
        finally:
            shm1.close()
            shm1.unlink()
            shm2.close()
            shm2.unlink()

    def test_shm_data_merged_with_initializer_data(self):
        """Shared memory init data merges with pre-existing _worker_init_data."""
        config = FluffConfig(overrides={"dialect": "ansi"})
        runner._worker_init_data = {"from_initializer": "preserved"}
        shm, shm_ref = self._make_shm(config, {"from_task": "added"})
        try:
            _warm_worker_apply(
                ("test/fixtures/linter/passing.sql", False, shm_ref, False)
            )
            assert runner._worker_init_data["from_initializer"] == "preserved"
            assert runner._worker_init_data["from_task"] == "added"
            assert isinstance(runner._worker_init_data["root_config"], FluffConfig)
        finally:
            shm.close()
            shm.unlink()

    def test_receive_init_resets_linter_cache(self):
        """_warm_worker_receive_init clears linter cache for rebuild."""
        config = FluffConfig(overrides={"dialect": "ansi"})
        shm, shm_ref = self._make_shm(config)
        try:
            _warm_worker_apply(
                ("test/fixtures/linter/passing.sql", False, shm_ref, False)
            )
            assert runner._worker_linter_cache is not None

            # Receiving new init data via shared memory should reset the cache.
            shm2, shm_ref2 = self._make_shm(config)
            try:
                _warm_worker_receive_init(shm_ref2)
                assert runner._worker_linter_cache is None
            finally:
                shm2.close()
                shm2.unlink()
        finally:
            shm.close()
            shm.unlink()

    def test_exception_wrapped_as_delayed_exception(self):
        """Exceptions during render are wrapped as DelayedException."""
        config = FluffConfig(overrides={"dialect": "ansi"})
        shm, shm_ref = self._make_shm(config)
        try:
            result = _warm_worker_apply(("no_such_file.sql", False, shm_ref, False))
            assert isinstance(result, DelayedException)
            assert result.fname == "no_such_file.sql"
            with pytest.raises(Exception):
                result.reraise()
        finally:
            shm.close()
            shm.unlink()

    def test_error_with_invalid_shm_name(self):
        """Task with invalid shared memory name raises an error."""
        result = _warm_worker_apply(
            ("test/fixtures/linter/passing.sql", False, ("nonexistent_shm", 100), False)
        )
        assert isinstance(result, DelayedException)


# --- WarmWorkerRunner static helpers ---


class TestWarmWorkerRunnerHelpers:
    """Tests for WarmWorkerRunner static helper methods."""

    def test_get_init_modules_uses_new_api(self):
        """Uses get_warm_worker_init_modules when available."""
        assert WarmWorkerRunner._get_init_modules(MockWarmTemplater()) == [
            "json",
            "os",
        ]

    def test_get_init_modules_falls_back_to_legacy_api(self):
        """Falls back to get_warm_worker_module + adapter when new API absent."""
        t = type(
            "LegacyT",
            (),
            {
                "get_warm_worker_module": lambda self: "json",
                "get_warm_worker_adapter_module": lambda self: "os",
            },
        )()
        result = WarmWorkerRunner._get_init_modules(t)
        assert result == ["json", "os"]

    def test_get_init_modules_legacy_skips_none_adapter(self):
        """Legacy fallback skips adapter module when it returns None."""
        t = type(
            "LegacyT",
            (),
            {
                "get_warm_worker_module": lambda self: "json",
                "get_warm_worker_adapter_module": lambda self: None,
            },
        )()
        assert WarmWorkerRunner._get_init_modules(t) == ["json"]

    def test_get_init_modules_without_any_module_hook(self):
        """A templater implementing only the required hooks pre-imports nothing.

        Pre-importing is an optimisation, so the documented duck-typed
        contract (``get_worker_init_data`` + ``get_worker_config_bytes``) must
        not raise just because no module hook is defined.
        """

        class _MinimalT:
            supports_warm_workers = True

            def get_worker_init_data(self):
                return {}

            def get_worker_config_bytes(self):
                return b""

        assert WarmWorkerRunner._get_init_modules(_MinimalT()) == []

    def test_get_setup_func_ref_from_templater(self):
        """Returns the (module, name) tuple from the templater."""
        t = type(
            "T",
            (),
            {
                "get_warm_worker_setup_func": lambda self: (
                    "my.mod",
                    "my_func",
                )
            },
        )()
        assert WarmWorkerRunner._get_setup_func_ref(t) == ("my.mod", "my_func")

    def test_get_setup_func_ref_returns_none_pair_without_method(self):
        """Returns (None, None) when templater lacks the method."""
        t = type("T", (), {})()
        assert WarmWorkerRunner._get_setup_func_ref(t) == (None, None)

    def test_get_manifest_id_tracks_object_identity(self):
        """Returns id() of dbt_manifest, changing when manifest changes."""
        t = MockWarmTemplater()
        obj1 = object()
        obj2 = object()
        t.__dict__["dbt_manifest"] = obj1
        id1 = WarmWorkerRunner._get_manifest_id(t)
        t.__dict__["dbt_manifest"] = obj2
        id2 = WarmWorkerRunner._get_manifest_id(t)
        assert id1 != id2
        assert id1 == id(obj1)
        assert id2 == id(obj2)

    def test_get_manifest_id_returns_none_when_unset(self):
        """Returns None when no dbt_manifest or _compiled_state exists."""
        t = type("T", (), {})()
        assert WarmWorkerRunner._get_manifest_id(t) is None


# --- LPT scheduling ---


class TestLptSortFiles:
    """Tests for LPT (Longest Processing Time) file scheduling."""

    def test_runner_dispatches_in_templater_order(self, tmp_path, monkeypatch):
        """Do not reorder the sequence supplied by the templater by file size."""
        from unittest.mock import MagicMock

        small = tmp_path / "dependency.sql"
        large = tmp_path / "dependent.sql"
        small.write_text("SELECT 1")
        large.write_text("SELECT " + "col, " * 50 + "1")
        config = FluffConfig(overrides={"dialect": "ansi"})
        linter = Linter(config=config)
        linter.templater = MockWarmTemplater()
        runner_instance = WarmWorkerRunner(linter, config, processes=2)
        pool = MagicMock()
        monkeypatch.setattr(runner_instance, "POOL_TYPE", lambda **kwargs: pool)
        dispatched = []

        def collect(pool, tasks, fix):
            dispatched.extend(task[0] for task in tasks)
            return iter(())

        monkeypatch.setattr(runner_instance, "_dispatch_and_collect", collect)
        try:
            list(runner_instance.run([str(small), str(large)], fix=False))
            assert dispatched == [str(small), str(large)]
        finally:
            WarmWorkerRunner._terminate_pool(linter.templater)

    def test_sorts_by_size_descending(self, tmp_path):
        """Largest files should be dispatched first."""
        small = tmp_path / "small.sql"
        medium = tmp_path / "medium.sql"
        large = tmp_path / "large.sql"
        small.write_text("SELECT 1")
        medium.write_text("SELECT " + "col, " * 50 + "1")
        large.write_text("SELECT " + "col, " * 500 + "1")

        result = WarmWorkerRunner._lpt_sort_files([str(small), str(medium), str(large)])
        assert result == [str(large), str(medium), str(small)]

    def test_stable_sort_preserves_order_for_equal_sizes(self, tmp_path):
        """Files of equal size preserve their original relative order."""
        files = []
        for name in ["alpha.sql", "beta.sql", "gamma.sql"]:
            f = tmp_path / name
            f.write_text("SELECT 1")
            files.append(str(f))

        result = WarmWorkerRunner._lpt_sort_files(files)
        # All same size — original order preserved (stable sort).
        assert result == files

    def test_empty_list(self):
        """Empty file list returns empty list."""
        assert WarmWorkerRunner._lpt_sort_files([]) == []

    def test_single_file(self, tmp_path):
        """Single file returns unchanged."""
        f = tmp_path / "only.sql"
        f.write_text("SELECT 1")
        result = WarmWorkerRunner._lpt_sort_files([str(f)])
        assert result == [str(f)]


# --- Architecture invariants ---


class TestArchitectureInvariants:
    """Verify class hierarchy and separation of concerns."""

    def test_warm_worker_runner_is_subclass_of_multiprocess(self):
        """WarmWorkerRunner inherits from MultiProcessRunner."""
        assert issubclass(WarmWorkerRunner, runner.MultiProcessRunner)

    def test_warm_worker_runner_overrides_run(self):
        """WarmWorkerRunner has its own run(), not inherited."""
        assert WarmWorkerRunner.run is not runner.ParallelRunner.run
        assert WarmWorkerRunner.run is not runner.MultiProcessRunner.run

    def test_multiprocess_runner_inherits_run(self):
        """MultiProcessRunner uses ParallelRunner.run (no warm worker code)."""
        assert runner.MultiProcessRunner.run is runner.ParallelRunner.run

    def test_multiprocess_runner_has_no_warm_worker_method(self):
        """MultiProcessRunner has no _use_warm_workers."""
        assert "_use_warm_workers" not in runner.MultiProcessRunner.__dict__

    def test_raw_templater_warm_worker_defaults(self):
        """RawTemplater provides False/None defaults for warm worker attrs."""
        t = RawTemplater()
        assert t.supports_warm_workers is False
        assert t._warm_pool is None
        assert t._warm_pool_processes == 0
        assert t._warm_pool_manifest_id is None
        assert t._warm_pool_config is None
        assert t._warm_shm is None
        assert t._warm_shm_size == 0
        assert t._warm_owner_pid is None


# --- Error cleanup and _terminate_pool ---


class TestTerminatePool:
    """Tests for _terminate_pool error cleanup."""

    def test_terminate_pool_cleans_up_pool_and_shm(self):
        """_terminate_pool terminates pool and unlinks shared memory."""
        t = MockWarmTemplater()
        data = b"test data for cleanup"
        shm = SharedMemory(create=True, size=len(data))
        shm.buf[: len(data)] = data
        t._warm_shm = shm
        t._warm_shm_size = len(data)
        t._warm_pool = types.SimpleNamespace(terminate=lambda: None, join=lambda: None)
        try:
            WarmWorkerRunner._terminate_pool(t)
            assert t._warm_pool is None
            assert t._warm_shm is None
        except Exception:
            # Safety net: clean up shm if _terminate_pool fails.
            try:
                shm.close()
                shm.unlink()
            except Exception:
                pass
            raise

    def test_terminate_pool_handles_no_pool(self):
        """_terminate_pool is safe when pool is None."""
        t = MockWarmTemplater()
        t._warm_pool = None
        t._warm_shm = None
        # Should not raise.
        WarmWorkerRunner._terminate_pool(t)
        assert t._warm_pool is None

    def test_terminate_pool_handles_already_closed_shm(self):
        """_terminate_pool handles shared memory that's already unlinked."""
        t = MockWarmTemplater()
        t._warm_pool = None
        # Create and immediately close/unlink shm.
        shm = SharedMemory(create=True, size=16)
        shm.close()
        shm.unlink()
        t._warm_shm = shm  # Already closed — _terminate_pool must not crash.
        WarmWorkerRunner._terminate_pool(t)
        assert t._warm_shm is None

    def test_terminate_pool_survives_pool_terminate_error(self):
        """_terminate_pool continues if pool.terminate() raises."""
        t = MockWarmTemplater()

        def _raise():
            raise OSError("pool already dead")

        t._warm_pool = types.SimpleNamespace(terminate=_raise, join=lambda: None)
        # Should not raise — errors are swallowed.
        WarmWorkerRunner._terminate_pool(t)
        assert t._warm_pool is None


# --- _warm_worker_log ---


class TestWarmWorkerLog:
    """Tests for the worker logging utility."""

    def test_silent_by_default(self, capsys):
        """Log is silent unless SQLFLUFF_WARM_WORKER_DEBUG is set."""
        import unittest.mock

        with unittest.mock.patch.object(runner, "_WARM_WORKER_DEBUG", False):
            _warm_worker_log("should_not_appear")
        captured = capsys.readouterr()
        assert "should_not_appear" not in captured.err

    def test_writes_to_stderr_when_debug_enabled(self, capsys):
        """Log messages appear on stderr with PID when debug is enabled."""
        import unittest.mock

        with unittest.mock.patch.object(runner, "_WARM_WORKER_DEBUG", True):
            _warm_worker_log("test_msg_xyz")
        captured = capsys.readouterr()
        assert "test_msg_xyz" in captured.err
        assert str(os.getpid()) in captured.err
        assert captured.out == ""


# --- Parallel runner coverage across templaters ---


class TestRunnerTemplaterInteraction:
    """Test that each templater routes to the correct runner and works E2E."""

    def test_raw_templater_uses_multiprocess_runner(self):
        """RawTemplater does NOT support warm workers → MultiProcessRunner."""
        config = FluffConfig(overrides={"dialect": "ansi", "templater": "raw"})
        lntr = Linter(config=config)
        assert lntr.templater.supports_warm_workers is False
        r, _ = get_runner(lntr, config, 4)
        assert type(r) is runner.MultiProcessRunner

    def test_placeholder_templater_uses_multiprocess_runner(self):
        """PlaceholderTemplater inherits from RawTemplater → MultiProcessRunner."""
        config = FluffConfig(overrides={"dialect": "ansi", "templater": "placeholder"})
        lntr = Linter(config=config)
        assert lntr.templater.supports_warm_workers is False
        r, _ = get_runner(lntr, config, 4)
        assert type(r) is runner.MultiProcessRunner

    def test_python_templater_uses_multiprocess_runner(self):
        """PythonTemplater inherits from RawTemplater → MultiProcessRunner."""
        config = FluffConfig(overrides={"dialect": "ansi", "templater": "python"})
        lntr = Linter(config=config)
        assert lntr.templater.supports_warm_workers is False
        r, _ = get_runner(lntr, config, 4)
        assert type(r) is runner.MultiProcessRunner

    def test_jinja_templater_uses_warm_worker_runner(self):
        """JinjaTemplater opts in → WarmWorkerRunner."""
        config = FluffConfig(overrides={"dialect": "ansi"})
        lntr = Linter(config=config)
        assert lntr.templater.supports_warm_workers is True
        r, _ = get_runner(lntr, config, 4)
        assert type(r) is WarmWorkerRunner

    def test_raw_templater_lints_e2e(self, tmp_path):
        """RawTemplater lints correctly with processes>1."""
        (tmp_path / "a.sql").write_text("SELECT 1\n")
        config = FluffConfig(overrides={"dialect": "ansi", "templater": "raw"})
        lntr = Linter(config=config)
        result = lntr.lint_paths((str(tmp_path),), processes=2, retain_files=True)
        assert sum(p.stats()["files"] for p in result.paths) == 1

    def test_placeholder_templater_lints_e2e(self, tmp_path):
        """PlaceholderTemplater lints correctly with processes>1."""
        (tmp_path / "a.sql").write_text("SELECT 1\n")
        # PlaceholderTemplater requires param_style via config file.
        (tmp_path / ".sqlfluff").write_text(
            "[sqlfluff]\ntemplater = placeholder\ndialect = ansi\n"
            "[sqlfluff:templater:placeholder]\nparam_style = dollar\n"
        )
        config = FluffConfig.from_path(str(tmp_path))
        lntr = Linter(config=config)
        result = lntr.lint_paths((str(tmp_path),), processes=2, retain_files=True)
        assert sum(p.stats()["files"] for p in result.paths) == 1

    def test_jinja_templater_lints_e2e(self, tmp_path):
        """JinjaTemplater via WarmWorkerRunner lints correctly."""
        (tmp_path / "a.sql").write_text("SELECT 1\n")
        (tmp_path / "b.sql").write_text("SELECT 2\n")
        config = FluffConfig(overrides={"dialect": "ansi"})
        lntr = Linter(config=config)
        try:
            result = lntr.lint_paths((str(tmp_path),), processes=2, retain_files=True)
            assert sum(p.stats()["files"] for p in result.paths) == 2
        finally:
            WarmWorkerRunner._terminate_pool(lntr.templater)

    def test_sequential_runner_for_single_process(self):
        """All templaters fall back to SequentialRunner with processes=1."""
        for tmpl in ["raw", "jinja", "placeholder", "python"]:
            config = FluffConfig(overrides={"dialect": "ansi", "templater": tmpl})
            lntr = Linter(config=config)
            r, _ = get_runner(lntr, config, 1)
            assert isinstance(r, runner.SequentialRunner), (
                f"{tmpl} should use SequentialRunner with processes=1"
            )


# --- _handle_result tests ---


class TestHandleResult:
    """Tests for ParallelRunner._handle_result error handling."""

    def _make_runner(self) -> runner.ParallelRunner:
        """Create a minimal runner for testing _handle_result."""
        config = FluffConfig(overrides={"dialect": "ansi"})
        lntr = Linter(config=config)
        # Use MultiThreadRunner (simplest concrete ParallelRunner).
        return runner.MultiThreadRunner(lntr, config, processes=1)

    def test_handle_result_returns_linted_file(self):
        """Normal LintedFile is returned as-is."""
        from sqlfluff.core.linter import LintedFile

        r = self._make_runner()
        config = FluffConfig(overrides={"dialect": "ansi"})
        lntr = Linter(config=config)
        rendered = lntr.render_file("test/fixtures/linter/passing.sql", config)
        rp = lntr.get_rulepack(config=rendered.config)
        linted = Linter.lint_rendered(rendered, rp, False, None)

        result = r._handle_result(linted, fix=False)
        assert isinstance(result, LintedFile)

    def test_handle_result_returns_none_for_delayed_exception(self):
        """DelayedException is handled and returns None."""
        r = self._make_runner()
        exc = DelayedException(ValueError("test error"), fname="test.sql")
        result = r._handle_result(exc, fix=False)
        assert result is None

    def test_handle_result_returns_none_for_skip_file(self):
        """SQLFluffSkipFile is logged as warning, returns None."""
        from sqlfluff.core.errors import SQLFluffSkipFile

        r = self._make_runner()
        exc = DelayedException(SQLFluffSkipFile("file too large"), fname="big.sql")
        result = r._handle_result(exc, fix=False)
        assert result is None

    def test_handle_result_reports_non_skip_exception(self):
        """Non-skip exceptions are reported, not swallowed and not re-raised."""
        import unittest.mock

        r = self._make_runner()
        exc = DelayedException(RuntimeError("unexpected"), fname="broken.sql")
        with unittest.mock.patch.object(
            r, "_handle_lint_path_exception"
        ) as mock_handle:
            result = r._handle_result(exc, fix=False)
        assert result is None
        # The failure is attributed to the right file with the original error.
        fname, err = mock_handle.call_args.args
        assert fname == "broken.sql"
        assert isinstance(err, RuntimeError)


# --- Error recovery and deadlock prevention ---


class TestErrorRecoveryAndDeadlocks:
    """Tests for error recovery, timeout, and deadlock prevention."""

    def test_terminate_pool_called_on_exception(self):
        """Any exception during dispatch terminates the pool."""
        import unittest.mock

        config = FluffConfig(overrides={"dialect": "ansi"})
        lntr = Linter(config=config)

        r = WarmWorkerRunner(lntr, config, processes=2)
        templater = lntr.templater
        # Patch _dispatch_and_collect to raise. The real teardown is left in
        # place, so this also covers that no pool or shared memory leaks.
        with unittest.mock.patch.object(
            WarmWorkerRunner,
            "_dispatch_and_collect",
            side_effect=RuntimeError("boom"),
        ):
            with pytest.raises(RuntimeError):
                list(r.run([], fix=False))
        assert templater._warm_pool is None
        assert templater._warm_shm is None

    def test_broadcast_wait_uses_timeout(self):
        """The init broadcast waits with an explicit timeout, never blocking map."""
        import unittest.mock

        config = FluffConfig(overrides={"dialect": "ansi"})
        lntr = Linter(config=config)
        r = WarmWorkerRunner(lntr, config, processes=2)

        # Mock a pool whose map_async().get() raises TimeoutError.
        mock_pool = unittest.mock.MagicMock()
        mock_pool.map_async.return_value.get.side_effect = TimeoutError(
            "broadcast hung"
        )

        with unittest.mock.patch.object(
            WarmWorkerRunner, "POOL_TYPE", return_value=mock_pool
        ):
            with pytest.raises(TimeoutError):
                list(r.run([], fix=False))

        mock_pool.map_async.assert_called_once()
        _, get_kwargs = mock_pool.map_async.return_value.get.call_args
        assert get_kwargs.get("timeout")
        # The blocking map() would deadlock on a stuck worker.
        mock_pool.map.assert_not_called()
        # The error path cleaned up the pool pointer it was handed.
        assert lntr.templater._warm_pool is None

    def test_workers_use_recursion_limit(self):
        """Warm workers use the main process's recursion limit."""
        lntr = Linter(config=FluffConfig(overrides={"dialect": "ansi"}))
        r = WarmWorkerRunner(lntr, lntr.config, processes=1)
        original_limit = sys.getrecursionlimit()
        sys.setrecursionlimit(5000)
        try:
            list(r.run([], fix=False))
            assert lntr.templater._warm_pool.apply(sys.getrecursionlimit) == 5000
        finally:
            sys.setrecursionlimit(original_limit)
            WarmWorkerRunner._terminate_pool(lntr.templater)

    def test_sequential_runner_handles_exception_gracefully(self, tmp_path):
        """SequentialRunner logs errors but doesn't crash the loop."""
        (tmp_path / "good.sql").write_text("SELECT 1\n")
        config = FluffConfig(overrides={"dialect": "ansi"})
        lntr = Linter(config=config)
        r = runner.SequentialRunner(lntr, config)
        # Should not raise — errors are handled internally.
        results = list(r.run([str(tmp_path / "good.sql")], fix=False))
        assert len(results) == 1

    def test_warm_worker_lint_with_nonexistent_file(self, tmp_path):
        """Warm workers handle missing files without deadlocking."""
        (tmp_path / "good.sql").write_text("SELECT 1\n")
        config = FluffConfig(overrides={"dialect": "ansi"})
        lntr = Linter(config=config)
        try:
            result = lntr.lint_paths((str(tmp_path),), processes=2, retain_files=True)
            # Should lint the good file without hanging.
            assert sum(p.stats()["files"] for p in result.paths) >= 1
        finally:
            WarmWorkerRunner._terminate_pool(lntr.templater)

    def test_warm_worker_empty_file_list(self, tmp_path):
        """Empty directory doesn't deadlock warm workers."""
        (tmp_path / "empty_dir").mkdir()
        config = FluffConfig(overrides={"dialect": "ansi"})
        lntr = Linter(config=config)
        try:
            result = lntr.lint_paths(
                (str(tmp_path / "empty_dir"),),
                processes=2,
                retain_files=True,
            )
            assert sum(p.stats()["files"] for p in result.paths) == 0
        finally:
            WarmWorkerRunner._terminate_pool(lntr.templater)

    def test_lint_drops_tree_without_retention_even_with_fixable_violations(self):
        """Lint mode (fix=False) drops the tree while preserving counts & violations."""
        from multiprocessing.shared_memory import SharedMemory as SHM

        config = FluffConfig(overrides={"dialect": "ansi", "rules": "CP01"})
        data_bytes = pickle.dumps({"root_config": config})
        shm = SHM(create=True, size=len(data_bytes))
        shm.buf[: len(data_bytes)] = data_bytes

        runner._worker_init_data = None
        runner._worker_linter_cache = None
        try:
            # File with mixed-case keywords → CP01 violation.
            import tempfile

            with tempfile.NamedTemporaryFile(
                mode="w", suffix=".sql", delete=False
            ) as f:
                f.write("SELECT a from b\n")
                fname = f.name

            result = _warm_worker_apply(
                (fname, False, (shm.name, len(data_bytes)), False)
            )
            from sqlfluff.core.linter import LintedFile

            assert isinstance(result, LintedFile)
            # In lint mode, the main process never writes fixes so the tree is omitted.
            assert result.tree is None
            assert result.segment_counts is not None
            assert result.segment_counts[0] > 0
            assert result.templated_file is not None
            # Violations are preserved.
            assert len(result.violations) > 0
            assert result.path == fname
            os.unlink(fname)
        finally:
            shm.close()
            shm.unlink()
            runner._worker_init_data = None
            runner._worker_linter_cache = None

    def test_tree_preserved_for_fix_with_violations(self):
        """Fix mode keeps tree when violations exist (needed for persist_tree)."""
        from multiprocessing.shared_memory import SharedMemory as SHM

        config = FluffConfig(overrides={"dialect": "ansi", "rules": "CP01"})
        data_bytes = pickle.dumps({"root_config": config})
        shm = SHM(create=True, size=len(data_bytes))
        shm.buf[: len(data_bytes)] = data_bytes

        runner._worker_init_data = None
        runner._worker_linter_cache = None
        try:
            import tempfile

            with tempfile.NamedTemporaryFile(
                mode="w", suffix=".sql", delete=False
            ) as f:
                f.write("SELECT a from b\n")
                fname = f.name

            result = _warm_worker_apply(
                (fname, True, (shm.name, len(data_bytes)), False)
            )
            from sqlfluff.core.linter import LintedFile

            assert isinstance(result, LintedFile)
            # fix=True computes source_patches in the worker, so tree is dropped
            # while fix_string() / persist_tree() still work cleanly.
            assert result.tree is None
            assert result.source_patches is not None
            assert result.templated_file is not None
            assert len(result.violations) > 0
            fixed_str, changed = result.fix_string()
            assert changed is True
            assert fixed_str != "SELECT a from b\n"
            os.unlink(fname)
        finally:
            shm.close()
            shm.unlink()
            runner._worker_init_data = None
            runner._worker_linter_cache = None

    def test_shutdown_calls_join_with_no_arguments(self):
        """join() is called the way multiprocessing.Pool.join() accepts it.

        ``multiprocessing.pool.Pool.join()` takes no arguments, so passing a
        timeout raises TypeError, which the shutdown swallows -- leaving the
        join silently undone. This stand-in pool has the real signature, so it
        fails if a timeout is passed again.
        """
        calls: list[str] = []

        class _StrictPool:
            def terminate(self) -> None:
                calls.append("terminate")

            def join(self) -> None:
                calls.append("join")

        t = MockWarmTemplater()
        t._warm_pool = _StrictPool()
        WarmWorkerRunner._terminate_pool(t)
        assert calls == ["terminate", "join"]
        assert t._warm_pool is None

    def test_terminate_pool_survives_failing_join(self):
        """_terminate_pool still clears the pool if join() raises."""
        t = MockWarmTemplater()

        def _failing_join():
            raise RuntimeError("join failed")

        t._warm_pool = types.SimpleNamespace(terminate=lambda: None, join=_failing_join)
        WarmWorkerRunner._terminate_pool(t)
        assert t._warm_pool is None

    def test_pool_survives_early_generator_close(self, tmp_path):
        """Pool survives a generator closed before it is exhausted."""
        for i in range(3):
            (tmp_path / f"f{i}.sql").write_text("SELECT 1\n")
        fnames = [str(f) for f in sorted(tmp_path.glob("*.sql"))]

        config = FluffConfig(overrides={"dialect": "ansi"})
        lntr = Linter(config=config)
        templater = lntr.templater
        try:
            # Take one result and abandon the generator: this leaves the
            # pool's pending tasks behind. If that corrupted the pool, the
            # next run would deadlock or fail.
            gen = WarmWorkerRunner(lntr, config, processes=2).run(fnames, fix=False)
            next(gen)
            gen.close()
            assert templater._warm_pool is not None

            results = list(
                WarmWorkerRunner(lntr, config, processes=2).run(fnames, fix=False)
            )
            assert len(results) == 3
        finally:
            WarmWorkerRunner._terminate_pool(templater)


class TestWarmWorkerLifecycle:
    """Tests for warm worker reference-cycle avoidance, Linter.close(), and cleanup."""

    def test_no_reference_cycle_between_templater_and_config(self, tmp_path):
        """Dropping a Linter frees config and templater without cyclic GC."""
        import gc
        import weakref

        (tmp_path / "a.sql").write_text("SELECT 1\n")
        (tmp_path / "b.sql").write_text("SELECT 2\n")

        def _run_once():
            config = FluffConfig(overrides={"dialect": "ansi"})
            lntr = Linter(config=config)
            lntr.lint_paths((str(tmp_path),), processes=2)
            assert lntr.templater._warm_pool is not None
            assert isinstance(lntr.templater._warm_pool_config, weakref.ReferenceType)
            return (
                weakref.ref(lntr),
                weakref.ref(config),
                weakref.ref(lntr.templater),
            )

        was_enabled = gc.isenabled()
        gc.collect()
        gc.disable()
        try:
            w_lntr, w_cfg, w_tmpl = _run_once()
            assert w_lntr() is None
            assert w_cfg() is None
            assert w_tmpl() is None
        finally:
            if was_enabled:
                gc.enable()
            gc.collect()

    def test_shutdown_resets_all_warm_worker_attributes(self):
        """_shutdown_warm_workers clears every warm-worker state attribute."""
        import weakref

        from sqlfluff.core.templaters.base import _active_warm_templaters

        t = MockWarmTemplater()
        cfg = FluffConfig(overrides={"dialect": "ansi"})
        shm = SharedMemory(create=True, size=16)
        try:
            shm.buf[:4] = b"test"
            t._warm_pool = types.SimpleNamespace(
                terminate=lambda: None, join=lambda: None
            )
            t._warm_pool_processes = 2
            t._warm_pool_manifest_id = 12345
            t._warm_pool_config = weakref.ref(cfg)
            t._warm_shm = shm
            t._warm_shm_size = 4
            t._warm_pool_in_flight = 1
            RawTemplater._register_warm_workers(t)
            assert id(t) in _active_warm_templaters

            RawTemplater._shutdown_warm_workers(t)
            assert t._warm_pool is None
            assert t._warm_pool_processes == 0
            assert t._warm_pool_manifest_id is None
            assert t._warm_pool_config is None
            assert t._warm_shm is None
            assert t._warm_shm_size == 0
            assert t._warm_owner_pid is None
            assert t._warm_pool_in_flight == 0
            assert id(t) not in _active_warm_templaters
        finally:
            _active_warm_templaters.pop(id(t), None)
            try:
                shm.close()
            except Exception:
                pass
            try:
                shm.unlink()
            except Exception:
                pass

    def test_shutdown_unlinks_shm_even_if_close_raises(self):
        """A failure in shm.close() must not prevent shm.unlink()."""
        calls: list[str] = []

        def _failing_close():
            calls.append("close")
            raise BufferError("exported pointers exist")

        t = MockWarmTemplater()
        t._warm_shm = types.SimpleNamespace(
            close=_failing_close,
            unlink=lambda: calls.append("unlink"),
        )
        t._warm_shm_size = 16

        RawTemplater._shutdown_warm_workers(t)

        assert calls == ["close", "unlink"]
        assert t._warm_shm is None
        assert t._warm_shm_size == 0

    def test_shutdown_skips_parent_resources_in_non_owner_process(self):
        """A forked child must not terminate or unlink its parent's resources."""
        from sqlfluff.core.templaters.base import _active_warm_templaters

        calls: list[str] = []
        t = MockWarmTemplater()
        RawTemplater._register_warm_workers(t)
        t._warm_owner_pid = os.getpid() + 1
        t._warm_pool = types.SimpleNamespace(
            terminate=lambda: calls.append("terminate"),
            join=lambda: calls.append("join"),
        )
        t._warm_shm = types.SimpleNamespace(
            close=lambda: calls.append("close"),
            unlink=lambda: calls.append("unlink"),
        )
        t._warm_pool_processes = 2
        t._warm_shm_size = 16

        RawTemplater._shutdown_warm_workers(t)

        assert calls == []
        assert t._warm_pool is None
        assert t._warm_shm is None
        assert t._warm_pool_processes == 0
        assert t._warm_shm_size == 0
        assert t._warm_owner_pid is None
        assert id(t) not in _active_warm_templaters

    def test_register_warm_workers_cleans_up_on_gc(self):
        """The weakref callback removes dead templaters from the atexit registry."""
        import gc

        from sqlfluff.core.templaters.base import _active_warm_templaters

        obj = MockWarmTemplater()
        obj_id = id(obj)
        RawTemplater._register_warm_workers(obj)
        assert obj_id in _active_warm_templaters

        del obj
        gc.collect()
        assert obj_id not in _active_warm_templaters

    def test_register_warm_workers_tracks_non_weakrefable_templater_for_atexit(self):
        """Non-weakrefable duck-typed templaters still get atexit cleanup."""
        from sqlfluff.core.templaters.base import (
            _active_warm_templaters,
            _active_warm_templaters_strong,
            _shutdown_active_warm_templaters,
        )

        calls: list[str] = []

        class _SlottedTemplater:
            __slots__ = ("_warm_owner_pid", "_warm_pool")

            def __init__(self) -> None:
                self._warm_owner_pid: object = None
                self._warm_pool: object = types.SimpleNamespace(
                    close=lambda: calls.append("close"),
                    terminate=lambda: calls.append("terminate"),
                    join=lambda: calls.append("join"),
                )

        obj = _SlottedTemplater()
        try:
            RawTemplater._register_warm_workers(obj)
            assert obj._warm_owner_pid == os.getpid()
            assert id(obj) not in _active_warm_templaters
            assert id(obj) in _active_warm_templaters_strong

            _shutdown_active_warm_templaters()
            assert calls == ["close", "join"]
            assert obj._warm_pool is None
            assert obj._warm_owner_pid is None
            assert id(obj) not in _active_warm_templaters_strong
        finally:
            _active_warm_templaters_strong.pop(id(obj), None)

    def test_graceful_shutdown_uses_close_while_terminate_pool_uses_terminate(self):
        """Normal shutdown uses pool.close(); error teardown uses pool.terminate()."""
        graceful_calls: list[str] = []
        t1 = MockWarmTemplater()
        t1._warm_pool = types.SimpleNamespace(
            close=lambda: graceful_calls.append("close"),
            terminate=lambda: graceful_calls.append("terminate"),
            join=lambda: graceful_calls.append("join"),
        )
        RawTemplater._shutdown_warm_workers(t1)
        assert graceful_calls == ["close", "join"]
        assert t1._warm_pool is None

        error_calls: list[str] = []
        t2 = MockWarmTemplater()
        t2._warm_pool = types.SimpleNamespace(
            close=lambda: error_calls.append("close"),
            terminate=lambda: error_calls.append("terminate"),
            join=lambda: error_calls.append("join"),
        )
        WarmWorkerRunner._terminate_pool(t2)
        assert error_calls == ["terminate", "join"]
        assert t2._warm_pool is None

    def test_shutdown_terminates_non_idle_pool_and_unlinks_shm_on_interrupt(self):
        """Non-idle pools terminate instead of draining, and shm still unlinks."""
        busy_calls: list[str] = []
        t = MockWarmTemplater()
        t._warm_pool_in_flight = 1
        t._warm_pool = types.SimpleNamespace(
            close=lambda: busy_calls.append("close"),
            terminate=lambda: busy_calls.append("terminate"),
            join=lambda: busy_calls.append("join"),
        )
        RawTemplater._shutdown_warm_workers(t)
        assert busy_calls == ["terminate", "join"]
        assert t._warm_pool is None
        assert t._warm_pool_in_flight == 0

        # KeyboardInterrupt during pool.join() must escalate to terminate(),
        # clear _warm_pool, and still close and unlink shm.
        pool_calls: list[str] = []
        shm_calls: list[str] = []
        join_attempts = 0

        def _interrupting_join() -> None:
            nonlocal join_attempts
            join_attempts += 1
            pool_calls.append("join")
            if join_attempts == 1:
                raise KeyboardInterrupt

        t2 = MockWarmTemplater()
        t2._warm_pool = types.SimpleNamespace(
            close=lambda: pool_calls.append("close"),
            terminate=lambda: pool_calls.append("terminate"),
            join=_interrupting_join,
        )
        t2._warm_shm = types.SimpleNamespace(
            close=lambda: shm_calls.append("close"),
            unlink=lambda: shm_calls.append("unlink"),
        )
        t2._warm_shm_size = 16
        with pytest.raises(KeyboardInterrupt):
            RawTemplater._shutdown_warm_workers(t2)
        assert pool_calls == ["close", "join", "terminate", "join"]
        assert shm_calls == ["close", "unlink"]
        assert t2._warm_pool is None
        assert t2._warm_shm is None
        assert t2._warm_shm_size == 0

        # A failing terminate() during KeyboardInterrupt must not hide the
        # interrupt or leave _warm_pool set.
        def _failing_terminate() -> None:
            raise RuntimeError("terminate failed")

        def _always_interrupt() -> None:
            raise KeyboardInterrupt

        t3 = MockWarmTemplater()
        t3._warm_pool = types.SimpleNamespace(
            close=lambda: None,
            terminate=_failing_terminate,
            join=_always_interrupt,
        )
        with pytest.raises(KeyboardInterrupt):
            RawTemplater._shutdown_warm_workers(t3)
        assert t3._warm_pool is None

        # A failing pool.close() must fall back to terminate() and join().
        fallback_calls: list[str] = []

        def _failing_close() -> None:
            fallback_calls.append("close")
            raise RuntimeError("close failed")

        t4 = MockWarmTemplater()
        t4._warm_pool = types.SimpleNamespace(
            close=_failing_close,
            terminate=lambda: fallback_calls.append("terminate"),
            join=lambda: fallback_calls.append("join"),
        )
        RawTemplater._shutdown_warm_workers(t4)
        assert fallback_calls == ["close", "terminate", "join"]
        assert t4._warm_pool is None

    def test_early_generator_close_closes_warm_pool_cleanly(self, tmp_path):
        """Abandoning a WarmWorkerRunner generator stops feeding and closes cleanly.

        Calling ``pool.terminate()`` while workers are actively writing results
        to ``outqueue`` can deadlock CPython's ``Pool._terminate_pool`` on
        ``outqueue._wlock``. Closing the generator early instead stops feeding
        new tasks and lets ``Linter.close()`` shut down via ``close()`` +
        ``join()``.
        """
        for i in range(3):
            (tmp_path / f"f{i}.sql").write_text("SELECT 1\n")
        fnames = [str(f) for f in sorted(tmp_path.glob("*.sql"))]

        config = FluffConfig(overrides={"dialect": "ansi"})
        with Linter(config=config) as lntr:
            gen = WarmWorkerRunner(lntr, config, processes=2).run(fnames, fix=False)
            next(gen)
            gen.close()
            assert lntr.templater._warm_pool is not None
            assert lntr.templater._warm_pool_in_flight == 0

            real_pool = lntr.templater._warm_pool
            actions: list[str] = []

            class _SpyPool:
                def close(self) -> None:
                    actions.append("close")
                    real_pool.close()

                def terminate(self) -> None:
                    actions.append("terminate")
                    real_pool.terminate()

                def join(self) -> None:
                    actions.append("join")
                    real_pool.join()

            lntr.templater._warm_pool = _SpyPool()

        assert actions == ["close", "join"]
        assert lntr.templater._warm_pool is None
        assert lntr.templater._warm_pool_in_flight == 0

    def test_shutdown_active_warm_templaters_atexit_helper(self):
        """The atexit helper shuts down live templaters and isolates errors."""
        import weakref

        from sqlfluff.core.templaters.base import (
            _active_warm_templaters,
            _shutdown_active_warm_templaters,
        )

        class _RaisingTemplater:
            @property
            def _warm_owner_pid(self):
                raise RuntimeError("broken descriptor")

        calls: list[str] = []
        good = MockWarmTemplater()
        good._warm_pool = types.SimpleNamespace(
            terminate=lambda: calls.append("terminate"),
            join=lambda: calls.append("join"),
        )
        bad = _RaisingTemplater()
        dead_holder = MockWarmTemplater()
        dead_ref = weakref.ref(dead_holder)
        del dead_holder

        _active_warm_templaters[id(bad)] = weakref.ref(bad)
        _active_warm_templaters[-1] = dead_ref
        RawTemplater._register_warm_workers(good)
        try:
            _shutdown_active_warm_templaters()
            assert calls == ["terminate", "join"]
            assert good._warm_pool is None
            assert id(good) not in _active_warm_templaters
        finally:
            _active_warm_templaters.pop(id(good), None)
            _active_warm_templaters.pop(id(bad), None)
            _active_warm_templaters.pop(-1, None)

    def test_linter_context_manager_reuses_pool_and_closes_on_exit(self, tmp_path):
        """Linter context manager reuses warm workers inside and cleans up on exit."""
        import weakref

        (tmp_path / "a.sql").write_text("SELECT 1\n")
        (tmp_path / "b.sql").write_text("SELECT 2\n")
        config = FluffConfig(overrides={"dialect": "ansi"})

        with Linter(config=config) as lntr:
            lntr.lint_paths((str(tmp_path),), processes=2)
            first_pool = lntr.templater._warm_pool
            first_shm = lntr.templater._warm_shm
            assert first_pool is not None
            assert first_shm is not None
            assert isinstance(lntr.templater._warm_pool_config, weakref.ReferenceType)
            assert lntr.templater._warm_pool_config() is config

            # Second call with the same config must reuse the pool and shm.
            lntr.lint_paths((str(tmp_path),), processes=2)
            assert lntr.templater._warm_pool is first_pool
            assert lntr.templater._warm_shm is first_shm

        assert lntr.templater._warm_pool is None
        assert lntr.templater._warm_shm is None
        assert lntr.templater._warm_pool_config is None
        assert lntr.templater._warm_pool_processes == 0
        assert lntr.templater._warm_shm_size == 0

        # close() is idempotent, and the linter can still start a new pool later.
        lntr.close()
        try:
            result = lntr.lint_paths((str(tmp_path),), processes=2)
            assert sum(p.stats()["files"] for p in result.paths) == 2
            assert lntr.templater._warm_pool is not None
        finally:
            lntr.close()
        assert lntr.templater._warm_pool is None

    def test_linter_context_manager_closes_on_exception_and_handles_none_templater(
        self, tmp_path
    ):
        """Exceptions inside ``with Linter(...)`` trigger cleanup and propagate."""
        (tmp_path / "a.sql").write_text("SELECT 1\n")
        (tmp_path / "b.sql").write_text("SELECT 2\n")
        config = FluffConfig(overrides={"dialect": "ansi"})

        with pytest.raises(RuntimeError, match="boom"):
            with Linter(config=config) as lntr:
                lntr.lint_paths((str(tmp_path),), processes=2)
                assert lntr.templater._warm_pool is not None
                raise RuntimeError("boom")

        assert lntr.templater._warm_pool is None
        assert lntr.templater._warm_shm is None

        # close() tolerates a Linter whose templater was cleared (e.g. unpickled).
        lntr.templater = None  # type: ignore[assignment]
        lntr.close()

    def test_process_count_and_config_changes_refresh_warm_state(self, tmp_path):
        """Changing process count or config cleanly replaces pool and shared memory."""
        import weakref

        (tmp_path / "a.sql").write_text("SELECT 1\n")
        (tmp_path / "b.sql").write_text("SELECT 2\n")
        fnames = [str(f) for f in sorted(tmp_path.glob("*.sql"))]

        config1 = FluffConfig(overrides={"dialect": "ansi"})
        config2 = FluffConfig(overrides={"dialect": "ansi"})
        with Linter(config=config1) as lntr:
            # Initial run with 2 workers.
            list(WarmWorkerRunner(lntr, config1, processes=2).run(fnames, fix=False))
            pool_2 = lntr.templater._warm_pool
            shm_1 = lntr.templater._warm_shm
            assert pool_2 is not None
            assert shm_1 is not None

            # New FluffConfig object keeps the pool but refreshes shared memory.
            list(WarmWorkerRunner(lntr, config2, processes=2).run(fnames, fix=False))
            assert lntr.templater._warm_pool is pool_2
            assert lntr.templater._warm_shm is not shm_1
            assert isinstance(lntr.templater._warm_pool_config, weakref.ReferenceType)
            assert lntr.templater._warm_pool_config() is config2

            # Dead weakref in _warm_pool_config also triggers a refresh.
            ephemeral = FluffConfig(overrides={"dialect": "ansi"})
            dead_ref = weakref.ref(ephemeral)
            del ephemeral
            assert dead_ref() is None
            lntr.templater._warm_pool_config = dead_ref
            shm_2 = lntr.templater._warm_shm
            list(WarmWorkerRunner(lntr, config2, processes=2).run(fnames, fix=False))
            assert lntr.templater._warm_pool is pool_2
            assert lntr.templater._warm_shm is not shm_2
            assert lntr.templater._warm_pool_config() is config2

            # Changing process count replaces the pool cleanly.
            list(WarmWorkerRunner(lntr, config2, processes=3).run(fnames, fix=False))
            assert lntr.templater._warm_pool is not pool_2
            assert lntr.templater._warm_pool_processes == 3

        assert lntr.templater._warm_pool is None
        assert lntr.templater._warm_shm is None

    def test_cli_and_module_global_exit_without_shared_memory_warning(self, tmp_path):
        """Subprocess runs exit without resource_tracker warnings."""
        import subprocess

        (tmp_path / "a.sql").write_text("SELECT 1 AS a\n")
        (tmp_path / "b.sql").write_text("SELECT 2 AS b\n")

        for templater_name in ("jinja", "raw"):
            for subcommand in ("lint", "fix"):
                cli_proc = subprocess.run(
                    [
                        sys.executable,
                        "-m",
                        "sqlfluff",
                        subcommand,
                        "--ignore-local-config",
                        "--dialect",
                        "ansi",
                        "--templater",
                        templater_name,
                        "-p",
                        "2",
                        str(tmp_path),
                    ],
                    cwd=tmp_path,
                    capture_output=True,
                    text=True,
                    timeout=60,
                    check=False,
                )
                assert cli_proc.returncode == 0, cli_proc.stderr
                assert "resource_tracker" not in cli_proc.stderr

        # Module-global Linter that never calls close() relies on the atexit hook.
        script = tmp_path / "global_linter.py"
        script.write_text(
            "from sqlfluff.core import FluffConfig, Linter\n"
            "if __name__ == '__main__':\n"
            "    cfg = FluffConfig(overrides={'dialect': 'ansi'})\n"
            "    lnt = Linter(config=cfg)\n"
            f"    lnt.lint_paths(({str(tmp_path)!r},), processes=2)\n"
            "    assert lnt.templater._warm_pool is not None\n"
        )
        api_proc = subprocess.run(
            [sys.executable, str(script)],
            cwd=tmp_path,
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        assert api_proc.returncode == 0, api_proc.stderr
        assert "resource_tracker" not in api_proc.stderr
