"""Exercise runtime selection, invocation identity and useful failure messages."""

import json
import os
import shutil
import subprocess
import sys
from importlib import metadata
from pathlib import Path

import pytest
from sqlfluff_templater_dbt2.templater import Dbt2Templater

from sqlfluff.core import FluffConfig
from sqlfluff.core.errors import SQLFluffUserError, SQLTemplaterError


def config(project, **settings):
    """Configure a project without loading dbt in the test process."""
    return FluffConfig(
        configs={
            "core": {"dialect": "ansi", "templater": "dbt2"},
            "templater": {"dbt2": {"project_dir": str(project), **settings}},
        }
    )


@pytest.mark.parametrize("version", ["1.4.1", "1.10.15", "1.11.0rc1"])
def test_legacy_distribution(version, monkeypatch):
    """Direct Python dbt users to the established dbt templater."""
    monkeypatch.setattr(metadata, "version", lambda _: version)
    with pytest.raises(
        SQLFluffUserError, match="sqlfluff-templater-dbt and set templater = dbt"
    ):
        Dbt2Templater()._command({}, 300)


def test_missing_distribution(monkeypatch):
    """Identify the verified standalone CLI when no dbt runtime is found."""

    def missing(name):
        raise metadata.PackageNotFoundError(name)

    monkeypatch.setattr(metadata, "version", missing)
    monkeypatch.setattr(shutil, "which", lambda _: None)
    with pytest.raises(SQLFluffUserError, match=r"2\.1\.0\.dev20261202.*runtime_path"):
        Dbt2Templater()._command({}, 300)


@pytest.mark.parametrize("version", ["2.0.0rc9", "2.0.8", "2.99.0"])
def test_default_interpreter(version, monkeypatch):
    """Use the project's installed runtime rather than a bundled dbt binary."""
    monkeypatch.setattr(metadata, "version", lambda _: version)
    command = Dbt2Templater()._command({}, 300)
    assert command[:2] == [sys.executable, "-c"]
    assert "dbt.cli.main" in command[2]


@pytest.mark.parametrize("distribution", ["dbt", "dbt-core"])
def test_default_interpreter_supports_dbt_and_dbt_core_wheels(
    distribution, monkeypatch
):
    """Discover either the proprietary dbt or source-available dbt-core v2 wheel."""

    def version_for(name):
        if name == distribution:
            return "2.0.12"
        raise metadata.PackageNotFoundError(name)

    monkeypatch.setattr(metadata, "version", version_for)
    monkeypatch.setattr(shutil, "which", lambda _: None)
    command = Dbt2Templater()._command({}, 300)
    assert command[:2] == [sys.executable, "-c"]
    assert "dbt.cli.main" in command[2]


@pytest.mark.parametrize(
    "output",
    ["dbt 2.1.0.dev20261103", "dbt-oss 2.0.12", "dbt-fusion 2.0.0-beta.42"],
)
def test_path_fallback_cli(output, monkeypatch):
    """Fall back to a standalone dbt v2 binary on PATH when no wheel is installed."""

    def missing(name):
        raise metadata.PackageNotFoundError(name)

    monkeypatch.setattr(metadata, "version", missing)
    monkeypatch.setattr(shutil, "which", lambda name: "/usr/local/bin/dbt")
    monkeypatch.setattr(Dbt2Templater, "_execute", lambda *_args, **_kwargs: output)
    assert Dbt2Templater()._command({}, 300) == ["/usr/local/bin/dbt"]


def test_path_fallback_rejects_legacy_cli(monkeypatch):
    """Reject a legacy dbt 1.x binary discovered on PATH with the same guidance."""

    def missing(name):
        raise metadata.PackageNotFoundError(name)

    monkeypatch.setattr(metadata, "version", missing)
    monkeypatch.setattr(shutil, "which", lambda name: "/usr/local/bin/dbt")
    monkeypatch.setattr(
        Dbt2Templater,
        "_execute",
        lambda *_args, **_kwargs: "Core:\n  - installed: 1.10.15",
    )
    with pytest.raises(SQLFluffUserError, match="sqlfluff-templater-dbt and"):
        Dbt2Templater()._command({}, 300)


def test_runtime_path_overrides_python_and_path(monkeypatch):
    """Explicit runtime_path takes precedence over installed wheels and PATH."""
    monkeypatch.setattr(metadata, "version", lambda _: "1.10.15")
    monkeypatch.setattr(shutil, "which", lambda _: "/usr/bin/dbt")
    monkeypatch.setattr(
        Dbt2Templater, "_execute", lambda *_args, **_kwargs: "dbt-oss 2.0.12"
    )
    assert Dbt2Templater()._command({"runtime_path": "/custom/dbt"}, 300) == [
        "/custom/dbt"
    ]


@pytest.mark.parametrize(
    "output", ["Core:\n  - installed: 1.10.15", "dbt-core 1.10.15"]
)
def test_external_legacy_runtime(output, monkeypatch):
    """The external CLI option gives the same legacy-generation guidance."""
    monkeypatch.setattr(Dbt2Templater, "_execute", lambda *_args, **_kwargs: output)
    with pytest.raises(SQLFluffUserError, match="sqlfluff-templater-dbt and"):
        Dbt2Templater()._command({"runtime_path": "dbt"}, 300)


def test_missing_runtime_path(monkeypatch):
    """Show the missing path and how to select the verified executable."""

    def run(*args, **kwargs):
        raise FileNotFoundError

    monkeypatch.setattr(subprocess, "run", run)
    with pytest.raises(
        SQLFluffUserError, match=r"Cannot find.*missing-dbt.*runtime_path"
    ):
        Dbt2Templater()._command({"runtime_path": "missing-dbt"}, 300)


@pytest.mark.parametrize("timeout", ["bad", 0, -1, 1.5, True])
def test_invalid_timeout(timeout, tmp_path):
    """Surface bad timeout values through the usual batched render errors."""
    model = tmp_path / "model.sql"
    source = "select 1"
    model.write_text(source, encoding="utf-8")
    cfg = config(tmp_path, timeout=timeout)
    templater = Dbt2Templater()
    templater.sequence_files([str(model)], config=cfg)
    with pytest.raises(SQLFluffUserError, match="timeout.*positive integer"):
        templater.process(in_str=source, fname=str(model), config=cfg)


@pytest.mark.parametrize("case", ["stdin", "unsaved", "outside"])
def test_model_requirements(case, tmp_path):
    """Reject sources that cannot be identified as the exact compiled file."""
    model = tmp_path / "model.sql"
    model.write_text("select 1\n", encoding="utf-8")
    fname, source, project = str(model), "select 1\n", tmp_path
    if case == "stdin":
        fname = "stdin"
    elif case == "unsaved":
        source = "select 2\n"
    else:
        project = tmp_path / "other_project"
    with pytest.raises(SQLTemplaterError):
        Dbt2Templater().process(in_str=source, fname=fname, config=config(project))


def test_runtime_command_and_artifact(tmp_path, monkeypatch, traces):
    """Fresh target directories, explicit trace flag and manifest checks replace patches."""
    monkeypatch.setattr("tempfile.tempdir", str(tmp_path))
    monkeypatch.setattr(metadata, "version", lambda _: "2.0.8")
    model = tmp_path / "model.sql"
    source = traces["literal"]["source"]
    model.write_text(source, encoding="utf-8")
    calls = []

    def runtime(command, **kwargs):
        calls.append(command)
        assert kwargs["timeout"] == 42
        target = Path(command[command.index("--target-path") + 1])
        target.mkdir()
        trace = {
            **traces["literal"],
            "source_path": str(model),
            "filename": str(model),
        }
        (target / "model.render_trace.json").write_text(
            json.dumps(trace), encoding="utf-8"
        )
        (target / "manifest.json").write_text(
            json.dumps(
                {
                    "metadata": {"invocation_id": trace["invocation_id"]},
                    "nodes": {trace["unique_id"]: {"original_file_path": "model.sql"}},
                }
            ),
            encoding="utf-8",
        )
        # Only the experimental render-trace toggle is added; no forced log levels.
        assert kwargs["env"] == {
            **os.environ,
            "DBT_ENGINE_EXPERIMENTAL_WRITE_RENDER_TRACE": "1",
        }
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr(subprocess, "run", runtime)
    templater = Dbt2Templater()
    cfg = config(
        tmp_path,
        profiles_dir=str(tmp_path),
        target="dev",
        context={"x": 1},
        timeout="42",
    )
    for _ in range(2):
        tf, _ = templater.process(in_str=source, fname=str(model), config=cfg)
        assert tf.templated_str == traces["literal"]["rendered"]
    assert len(calls) == 2
    assert calls[0] != calls[1]
    assert "--feature" not in calls[0]
    assert "--generate-info-schema" in calls[0]
    assert json.loads(calls[0][-1]) == {"x": 1}
    assert calls[0][calls[0].index("--target") + 1] == "dev"


@pytest.mark.parametrize(
    "mutation", ["invocation", "node", "source", "duplicate", "missing", "manifest"]
)
def test_reject_mismatched_artifacts(mutation, tmp_path, traces):
    """Never use a stale, ambiguous or unrelated artifact as a writable source map."""
    model = tmp_path / "model.sql"
    trace = {**traces["literal"], "source_path": str(model)}
    manifest = {
        "metadata": {"invocation_id": trace["invocation_id"]},
        "nodes": {trace["unique_id"]: {"original_file_path": "model.sql"}},
    }
    if mutation == "invocation":
        manifest["metadata"]["invocation_id"] = "other"
    elif mutation == "node":
        manifest["nodes"] = {}
    elif mutation == "source":
        trace["source"] = "stale"
    if mutation != "missing":
        (tmp_path / "trace.render_trace.json").write_text(
            json.dumps(trace), encoding="utf-8"
        )
    if mutation == "duplicate":
        (tmp_path / "second.render_trace.json").write_text(
            json.dumps(trace), encoding="utf-8"
        )
    if mutation != "manifest":
        (tmp_path / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(SQLTemplaterError):
        Dbt2Templater._read_trace(
            tmp_path, tmp_path, model, traces["literal"]["source"]
        )


@pytest.mark.parametrize("failure", ["exit", "unsupported_trace", "missing", "timeout"])
def test_runtime_failures(failure, monkeypatch):
    """Translate subprocess failures into templater errors."""

    def run(*args, **kwargs):
        if failure == "missing":
            raise FileNotFoundError("dbt")
        if failure == "timeout":
            raise subprocess.TimeoutExpired("dbt", 300)
        if failure == "unsupported_trace":
            output = (
                "[error] [InvalidConfig (dbt1005)]: The following environment variable(s) "
                "use this reserved prefix: DBT_ENGINE_EXPERIMENTAL_WRITE_RENDER_TRACE."
            )
        else:
            output = "Model compilation failed"
        return subprocess.CompletedProcess(args[0], 1, "", output)

    monkeypatch.setattr(subprocess, "run", run)
    if failure in ("exit", "unsupported_trace"):
        with pytest.raises(SQLTemplaterError) as raised:
            Dbt2Templater._execute(
                ["dbt", "compile"],
                300,
                env={"DBT_ENGINE_EXPERIMENTAL_WRITE_RENDER_TRACE": "1"},
            )
        message = str(raised.value)
        if failure == "unsupported_trace":
            assert "does not support render tracing" in message
            assert "2.1.0.dev20261202" in message
            assert "runtime_path" in message
            assert "dbt1005" in message
        else:
            assert "Model compilation failed" in message
            assert "2.1.0.dev20261202" not in message
    else:
        # process() owns the translation of OS and timeout errors.
        monkeypatch.setattr(
            Dbt2Templater, "_runtime", lambda *_: Dbt2Templater._execute(["dbt"], 300)
        )
        with pytest.raises(SQLTemplaterError, match="trace export failed"):
            Dbt2Templater().process(in_str="", fname="model.sql")
