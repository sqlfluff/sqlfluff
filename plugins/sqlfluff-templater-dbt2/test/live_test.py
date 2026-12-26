"""Opt-in end-to-end validation against a dbt runtime with render tracing."""

import json
import logging
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from sqlfluff_templater_dbt2.templater import Dbt2Templater

from sqlfluff.core import FluffConfig, Linter
from sqlfluff.core.errors import SQLParseError, SQLTemplaterError

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        os.environ.get("SQLFLUFF_DBT2_INTEGRATION") != "1",
        reason="Set SQLFLUFF_DBT2_INTEGRATION=1 with a trace-capable dbt build installed",
    ),
]


def test_live_lint_fix_and_cli(tmp_path, monkeypatch):
    """Compile a project, fix Jinja source, recompile and persist fixes through the CLI."""
    monkeypatch.setattr("tempfile.tempdir", str(tmp_path))
    project = tmp_path / "project"
    shutil.copytree(Path(__file__).parent / "fixtures/project", project)
    model = project / "models/probe.sql"
    source = model.read_text(encoding="utf-8")
    settings = {"project_dir": str(project), "profiles_dir": str(project)}
    config = FluffConfig(
        configs={
            "core": {
                "dialect": "duckdb",
                "templater": "dbt2",
                "rules": "CP01",
                "use_rust_parser": False,
            },
            "templater": {"dbt2": settings},
            "rules": {"capitalisation.keywords": {"capitalisation_policy": "upper"}},
        }
    )
    trace = Dbt2Templater()._runtime(source, str(model), settings)
    assert "99 as base_value" not in trace["rendered"]
    assert trace["source"] == source
    linter = Linter(config=config)
    result = linter.lint_string(source, fname=str(model), fix=True)
    assert not result.get_violations(types=(SQLTemplaterError, SQLParseError))
    fixed = result.fix_string()[0]
    expected = (
        source.replace("select ", "SELECT ")
        .replace(" as ", " AS ")
        .replace(" from ", " FROM ")
        .replace("union all", "UNION ALL")
    )
    assert fixed == expected
    model.write_text(fixed, encoding="utf-8")
    again = linter.lint_string(fixed, fname=str(model), fix=True)
    assert not again.get_violations()
    assert again.fix_string()[0] == fixed

    model.write_text(source, encoding="utf-8")
    ini = project / "lint.ini"
    ini.write_text(
        "[sqlfluff]\ntemplater = dbt2\ndialect = duckdb\nrules = CP01\n"
        f"[sqlfluff:templater:dbt2]\nproject_dir = {project}\nprofiles_dir = {project}\n"
        "[sqlfluff:rules:capitalisation.keywords]\ncapitalisation_policy = upper\n",
        encoding="utf-8",
    )
    # Use the same writable temp parent in the fresh CLI process.
    run = subprocess.run(
        [
            sys.executable,
            "-m",
            "sqlfluff",
            "fix",
            "--ignore-local-config",
            "--config",
            str(ini),
            str(model),
        ],
        capture_output=True,
        encoding="utf-8",
        timeout=300,
        env={
            **os.environ,
            "TMP": str(tmp_path),
            "TEMP": str(tmp_path),
            "TMPDIR": str(tmp_path),
        },
    )
    assert run.returncode == 0, (run.stdout, run.stderr)
    assert run.stdout.count("=== [dbt2 templater] Compiling dbt project...") == 1
    assert run.stdout.count("=== [dbt2 templater] Project Compiled.") == 1
    assert model.read_text(encoding="utf-8") == expected


def test_live_batch_with_elif_and_parallel_workers(tmp_path, monkeypatch):
    """One real compile serves multiple worker jobs, including the reported elif case."""
    monkeypatch.setattr("tempfile.tempdir", str(tmp_path))
    project = tmp_path / "project"
    shutil.copytree(Path(__file__).parent / "fixtures/project", project)
    first = project / "models/probe.sql"
    first.write_text(
        "{% if false %}select 0{% elif true %}select 1{% else %}select 2{% endif %}\n",
        encoding="utf-8",
    )
    second = project / "models/second.sql"
    second.write_text("select 2\n", encoding="utf-8")
    (project / ".sqlfluff").write_text(
        "[sqlfluff]\ntemplater = dbt2\ndialect = duckdb\nrules = CP01\n"
        f"[sqlfluff:templater:dbt2]\nproject_dir = {project}\nprofiles_dir = {project}\n"
        "[sqlfluff:rules:capitalisation.keywords]\ncapitalisation_policy = upper\n",
        encoding="utf-8",
    )
    config = FluffConfig.from_path(str(project))
    execute = Dbt2Templater._execute
    calls = []

    def counted(command, timeout, env=None):
        if "compile" in command:
            calls.append(command)
        return execute(command, timeout, env=env)

    monkeypatch.setattr(Dbt2Templater, "_execute", staticmethod(counted))
    result = Linter(config=config).lint_paths(
        [str(first), str(second)], fix=True, processes=2
    )
    files = [file for directory in result.paths for file in directory.files]
    assert len(files) == 2
    assert all(
        not file.get_violations(types=(SQLTemplaterError, SQLParseError))
        for file in files
    )
    assert len(calls) == 1
    fixes = {Path(file.path).name: file.fix_string()[0] for file in files}
    assert fixes["probe.sql"] == (
        "{% if false %}select 0{% elif true %}SELECT 1{% else %}select 2{% endif %}\n"
    )
    assert fixes["second.sql"] == "SELECT 2\n"


def test_live_disabled_models_warn_without_template_errors(
    tmp_path, monkeypatch, caplog
):
    """A successful batch distinguishes a disabled model from missing provenance."""
    monkeypatch.setattr("tempfile.tempdir", str(tmp_path))
    project = tmp_path / "project"
    shutil.copytree(Path(__file__).parent / "fixtures/project", project)
    disabled = project / "models/disabled.sql"
    disabled.write_text("{{ config(enabled=false) }}\nselect 3\n", encoding="utf-8")
    (project / ".sqlfluff").write_text(
        "[sqlfluff]\ntemplater = dbt2\ndialect = duckdb\nrules = CP01\n"
        f"[sqlfluff:templater:dbt2]\nproject_dir = {project}\nprofiles_dir = {project}\n",
        encoding="utf-8",
    )
    config = FluffConfig.from_path(str(project))
    execute = Dbt2Templater._execute
    calls = []

    def counted(command, timeout, env=None):
        if "compile" in command:
            calls.append(command)
        return execute(command, timeout, env=env)

    monkeypatch.setattr(Dbt2Templater, "_execute", staticmethod(counted))
    with caplog.at_level(logging.WARNING, logger="sqlfluff.linter"):
        result = Linter(config=config).lint_paths([str(disabled)], processes=1)
    assert "Skipped disabled dbt model" in caplog.text
    assert all(
        not file.get_violations(types=SQLTemplaterError)
        for directory in result.paths
        for file in directory.files
    )
    assert len(calls) == 1


def test_live_review_regressions_fix_only_executed_source(tmp_path, monkeypatch):
    """Consume the raw/block/loop provenance corrected in dbt's Copilot review."""
    monkeypatch.setattr("tempfile.tempdir", str(tmp_path))
    project = tmp_path / "project"
    shutil.copytree(Path(__file__).parent / "fixtures/project", project)
    cases = {
        "raw": (
            "{% raw -%} select 1 {%- endraw %}\n",
            "{% raw -%} SELECT 1 {%- endraw %}\n",
        ),
        "blocks": (
            "select {% block columns %}{% block nested %}1{% endblock %}{% endblock %} as n\n",
            "SELECT {% block columns %}{% block nested %}1{% endblock %}{% endblock %} AS n\n",
        ),
        "loop_else": (
            "{% for x in [1, 2] %}select {{ x }};{% else %}select 0{% endfor %}\n",
            "{% for x in [1, 2] %}SELECT {{ x }};{% else %}select 0{% endfor %}\n",
        ),
        "empty_else": (
            "{% for x in [] %}select {{ x }};{% else %}select 0{% endfor %}\n",
            "{% for x in [] %}select {{ x }};{% else %}SELECT 0{% endfor %}\n",
        ),
        "filtered": (
            "{% for n in [1, 2, 3] if n == 3 %}select {{ n }};{% endfor %}\n",
            "{% for n in [1, 2, 3] if n == 3 %}SELECT {{ n }};{% endfor %}\n",
        ),
        "filtered_empty": (
            "{% for n in [1, 2, 3] if n > 3 %}select {{ n }};{% endfor %}select 0\n",
            "{% for n in [1, 2, 3] if n > 3 %}select {{ n }};{% endfor %}SELECT 0\n",
        ),
        "repeated_empty_body": (
            "{% for n in [1, 2, 3] %}{% endfor %}select 1\n",
            "{% for n in [1, 2, 3] %}{% endfor %}SELECT 1\n",
        ),
        "continued": (
            "{% for n in [1, 2] %}{% if n > 0 %}select {{ n }};{% continue %}{% endif %}{% endfor %}select 9\n",
            "{% for n in [1, 2] %}{% if n > 0 %}SELECT {{ n }};{% continue %}{% endif %}{% endfor %}SELECT 9\n",
        ),
        "broken": (
            "{% for n in [1, 2] %}{% if n > 0 %}select {{ n }};{% break %}{% endif %}{% else %}select 0;{% endfor %}select 9\n",
            "{% for n in [1, 2] %}{% if n > 0 %}SELECT {{ n }};{% break %}{% endif %}{% else %}SELECT 0;{% endfor %}SELECT 9\n",
        ),
        "returned": (
            "select 0 {{ return('select 1') }}\n",
            "select 0 {{ return('select 1') }}\n",
        ),
        "block_returned": (
            "select {% block columns %}0{{ return('1') }}{% endblock %} as n\n",
            "SELECT {% block columns %}0{{ return('1') }}{% endblock %} AS n\n",
        ),
        "recursive": (
            "{% for item in [{'n': 1, 'children': [{'n': 2, 'children': []}]}] recursive %}"
            "select {{ item.n }};{{ loop(item.children) }}{% endfor %}\n",
            "{% for item in [{'n': 1, 'children': [{'n': 2, 'children': []}]}] recursive %}"
            "SELECT {{ item.n }};{{ loop(item.children) }}{% endfor %}\n",
        ),
        "recursive_transformed": (
            "{% for item in [{'n': 1, 'children': [{'n': 2, 'children': []}]}] recursive %}"
            "select {{ item.n }};{{ loop(item.children) | upper }}{% endfor %}\n",
            "{% for item in [{'n': 1, 'children': [{'n': 2, 'children': []}]}] recursive %}"
            "SELECT {{ item.n }};{{ loop(item.children) | upper }}{% endfor %}\n",
        ),
        "recursive_else": (
            "{% for item in [{'n': 1, 'children': []}] recursive %}"
            "select {{ item.n }};{{ loop(item.children) }}{% else %}select 0{% endfor %}\n",
            "{% for item in [{'n': 1, 'children': []}] recursive %}"
            "SELECT {{ item.n }};{{ loop(item.children) }}{% else %}select 0{% endfor %}\n",
        ),
    }
    paths = []
    for name, (source, _) in cases.items():
        path = project / "models" / f"{name}.sql"
        path.write_text(source, encoding="utf-8")
        paths.append(str(path))
    (project / ".sqlfluff").write_text(
        "[sqlfluff]\ntemplater = dbt2\ndialect = duckdb\nrules = CP01\n"
        f"[sqlfluff:templater:dbt2]\nproject_dir = {project}\nprofiles_dir = {project}\n"
        "[sqlfluff:rules:capitalisation.keywords]\ncapitalisation_policy = upper\n",
        encoding="utf-8",
    )
    result = Linter(config=FluffConfig.from_path(str(project))).lint_paths(
        paths, fix=True, processes=2
    )
    files = [file for directory in result.paths for file in directory.files]
    assert len(files) == len(cases)
    for file in files:
        assert not file.get_violations(types=(SQLTemplaterError, SQLParseError)), (
            file.path
        )
        assert file.fix_string()[0] == cases[Path(file.path).stem][1]


def test_live_nested_loop_indentation_stabilizes(tmp_path, monkeypatch):
    """Recompile the saved LT02 fix before checking that a second pass is a no-op."""
    monkeypatch.setattr("tempfile.tempdir", str(tmp_path))
    fixtures = Path(__file__).parent / "fixtures"
    first, second = json.loads(
        (fixtures / "loop_indentation.json").read_text(encoding="utf-8")
    )["nested"]
    project = tmp_path / "project"
    shutil.copytree(fixtures / "project", project)
    model = project / "models/probe.sql"
    config = FluffConfig(
        configs={
            "core": {
                "dialect": "duckdb",
                "templater": "dbt2",
                "rules": "LT02",
                "use_rust_parser": False,
            },
            "templater": {
                "dbt2": {"project_dir": str(project), "profiles_dir": str(project)}
            },
        }
    )
    source = first["source"]
    for should_change in (True, False):
        model.write_text(source, encoding="utf-8", newline="")
        result = Linter(config=config).lint_string(source, fname=str(model), fix=True)
        assert not result.get_violations(types=(SQLTemplaterError, SQLParseError))
        source, changed = result.fix_string()
        assert (source, changed) == (second["source"], should_change)


def test_live_public_parquet_contract(tmp_path, monkeypatch):
    """Read the producer's actual public snapshot, not a synthetic Parquet fixture."""
    import pyarrow as pa
    import pyarrow.parquet as pq

    monkeypatch.setattr("tempfile.tempdir", str(tmp_path))
    project = tmp_path / "project"
    shutil.copytree(Path(__file__).parent / "fixtures/project", project)
    model = project / "models/probe.sql"
    source = model.read_text(encoding="utf-8")
    execute = Dbt2Templater._execute
    recorded = []

    def inspect_snapshot(command, timeout, env=None):
        if "compile" not in command:
            return execute(command, timeout, env=env)
        assert env is not None
        assert env.get("DBT_ENGINE_EXPERIMENTAL_WRITE_RENDER_TRACE") == "1"
        result = execute(command, timeout, env=env)
        target = Path(command[command.index("--target-path") + 1])
        assert not (target / "render_traces.parquet").exists()
        assert not list(target.rglob("*.render_trace.json"))
        paths = [target / "info_schema/v1/dbt.render_traces.parquet"]
        assert paths[0].is_file()
        for path in paths:
            table = pq.read_table(path)
            assert table.schema.field("protocol_version").type == pa.int64()
            assert table.schema.field("ingested_at").type == pa.int64()
            events = table.schema.field("events").type
            assert pa.types.is_list(events)
            assert pa.types.is_struct(events.value_type)
            assert events.value_type.field("source_start").type == pa.int64()
            recorded.extend(table.to_pylist())
        return result

    monkeypatch.setattr(Dbt2Templater, "_execute", staticmethod(inspect_snapshot))
    trace = Dbt2Templater()._runtime(
        source,
        str(model),
        {"project_dir": str(project), "profiles_dir": str(project)},
    )
    produced = [row for row in recorded if row["unique_id"] == trace["unique_id"]]
    assert len(produced) == 1
    row = produced[0]
    assert row["protocol_version"] == 2
    assert row["ingested_at"] > 0
    assert row["invocation_id"] == trace["invocation_id"]
    assert row["source"] == source
    assert row["rendered"] == trace["rendered"]
    assert row["events"] == trace["events"]
    assert any(event["kind"] == "loop_iteration" for event in row["events"])
