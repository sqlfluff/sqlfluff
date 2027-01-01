"""Tests for the dbt templater."""

import glob
import json
import logging
import os
import pickle
import shutil
import subprocess
from copy import deepcopy
from pathlib import Path
from unittest import mock

import pytest

from sqlfluff.cli.commands import lint
from sqlfluff.core import FluffConfig, Lexer, Linter
from sqlfluff.core.errors import SQLFluffSkipFile, SQLFluffUserError, SQLTemplaterError
from sqlfluff.utils.testing.cli import invoke_assert_code
from sqlfluff.utils.testing.logging import fluff_log_catcher
from sqlfluff_templater_dbt.templater import DbtTemplater


def test__templater_dbt_missing(dbt_templater, project_dir, dbt_fluff_config):
    """Check that a nice error is returned when dbt module is missing."""
    try:
        import dbt  # noqa: F401

        pytest.skip(reason="dbt is installed")
    except ModuleNotFoundError:
        pass

    with pytest.raises(ModuleNotFoundError, match=r"pip install sqlfluff\[dbt\]"):
        dbt_templater.process(
            in_str="",
            fname=os.path.join(project_dir, "models/my_new_project/test.sql"),
            config=FluffConfig(configs=dbt_fluff_config),
        )


def test__templater_dbt_profiles_dir_expanded(dbt_templater):
    """Check that the profiles_dir is expanded."""
    dbt_templater.sqlfluff_config = FluffConfig(
        configs={
            "core": {"dialect": "ansi"},
            "templater": {
                "dbt": {
                    "profiles_dir": "~/.dbt",
                    "profile": "default",
                    "target": "dev",
                    "target_path": "target",
                }
            },
        },
    )
    profiles_dir = dbt_templater._get_profiles_dir()
    # Normalise paths to control for OS variance
    assert os.path.normpath(profiles_dir) == os.path.normpath(
        os.path.expanduser("~/.dbt")
    )
    assert dbt_templater._get_profile() == "default"
    assert dbt_templater._get_target() == "dev"
    assert dbt_templater._get_target_path() == "target"


def test__templater_dbt_profiles_dir_from_dbt_engine_env_var(
    dbt_templater, tmp_path, monkeypatch
):
    """Check that the profiles_dir can be set by DBT_ENGINE_PROFILES_DIR."""
    profiles_dir = tmp_path / "engine_profiles"
    profiles_dir.mkdir()
    monkeypatch.setenv("DBT_ENGINE_PROFILES_DIR", str(profiles_dir))
    dbt_templater.sqlfluff_config = FluffConfig(
        configs={
            "core": {"dialect": "ansi"},
            "templater": {"dbt": {"profiles_dir": None}},
        },
    )

    assert dbt_templater._get_profiles_dir() == os.path.abspath(profiles_dir)


def test__templater_dbt_profiles_dir_dbt_engine_env_var_precedence(
    dbt_templater, tmp_path, monkeypatch
):
    """Check DBT_ENGINE_PROFILES_DIR takes precedence over DBT_PROFILES_DIR."""
    engine_profiles_dir = tmp_path / "engine_profiles"
    legacy_profiles_dir = tmp_path / "legacy_profiles"
    engine_profiles_dir.mkdir()
    legacy_profiles_dir.mkdir()
    monkeypatch.setenv("DBT_ENGINE_PROFILES_DIR", str(engine_profiles_dir))
    monkeypatch.setenv("DBT_PROFILES_DIR", str(legacy_profiles_dir))
    dbt_templater.sqlfluff_config = FluffConfig(
        configs={
            "core": {"dialect": "ansi"},
            "templater": {"dbt": {"profiles_dir": None}},
        },
    )

    assert dbt_templater._get_profiles_dir() == os.path.abspath(engine_profiles_dir)


def test__templater_dbt_profiles_dir_config_precedence(
    dbt_templater, tmp_path, monkeypatch
):
    """Check SQLFluff profiles_dir config takes precedence over dbt env vars."""
    config_profiles_dir = tmp_path / "config_profiles"
    engine_profiles_dir = tmp_path / "engine_profiles"
    legacy_profiles_dir = tmp_path / "legacy_profiles"
    config_profiles_dir.mkdir()
    engine_profiles_dir.mkdir()
    legacy_profiles_dir.mkdir()
    monkeypatch.setenv("DBT_ENGINE_PROFILES_DIR", str(engine_profiles_dir))
    monkeypatch.setenv("DBT_PROFILES_DIR", str(legacy_profiles_dir))
    dbt_templater.sqlfluff_config = FluffConfig(
        configs={
            "core": {"dialect": "ansi"},
            "templater": {"dbt": {"profiles_dir": str(config_profiles_dir)}},
        },
    )

    assert dbt_templater._get_profiles_dir() == os.path.abspath(config_profiles_dir)


@pytest.mark.parametrize(
    "fname",
    [
        # dbt_utils
        "use_dbt_utils.sql",
        # macro calling another macro
        "macro_in_macro.sql",
        # config.get(...)
        "use_headers.sql",
        # var(...)
        "use_var.sql",
        # {# {{ 1 + 2 }} #}
        "templated_inside_comment.sql",
        # {{ dbt_utils.last_day(
        "last_day.sql",
        # Many newlines at end, tests templater newline handling
        "trailing_newlines.sql",
        # Ends with whitespace stripping, so trailing newline handling should
        # be disabled
        "ends_with_whitespace_stripping.sql",
        # Access dbt graph nodes
        "access_graph_nodes.sql",
        # Call statements
        "call_statement.sql",
    ],
)
def test__templater_dbt_templating_result(
    project_dir,
    dbt_templater,
    fname,
    dbt_fluff_config,
    dbt_project_folder,
):
    """Test that input sql file gets templated into output sql file."""
    _run_templater_and_verify_result(
        dbt_templater,
        project_dir,
        fname,
        dbt_fluff_config,
        dbt_project_folder,
    )


def test_dbt_profiles_dir_env_var_uppercase(
    project_dir,
    dbt_templater,
    tmpdir,
    monkeypatch,
    dbt_fluff_config,
    dbt_project_folder,
    profiles_dir,
):
    """Tests specifying the dbt profile dir with env var."""
    sub_profiles_dir = tmpdir.mkdir("SUBDIR")  # Use uppercase to test issue 2253
    monkeypatch.setenv("DBT_PROFILES_DIR", str(sub_profiles_dir))
    shutil.copy(os.path.join(profiles_dir, "profiles.yml"), str(sub_profiles_dir))
    _run_templater_and_verify_result(
        dbt_templater,
        project_dir,
        "use_dbt_utils.sql",
        dbt_fluff_config,
        dbt_project_folder,
    )


def _run_templater_and_verify_result(
    dbt_templater,
    project_dir,
    fname,
    dbt_fluff_config,
    dbt_project_folder,
):
    path = Path(project_dir) / "models/my_new_project" / fname
    config = FluffConfig(configs=dbt_fluff_config)
    templated_file, _ = dbt_templater.process(
        in_str=path.read_text(),
        fname=str(path),
        config=config,
    )
    template_output_folder_path = dbt_project_folder / "templated_output/"
    fixture_path = _get_fixture_path(template_output_folder_path, fname)
    assert str(templated_file) == fixture_path.read_text()
    # Check we can lex the output too.
    # https://github.com/sqlfluff/sqlfluff/issues/4013
    lexer = Lexer(config=config)
    _, lexing_violations = lexer.lex(templated_file)
    assert not lexing_violations


@pytest.mark.parametrize(
    "source, expected",
    [
        ("", ""),
        ("\n", "\n"),
        ("  \n", "  \n"),
        ("{{ '' }}", ""),
        ("{{ config(materialized='table') }}", ""),
        ("{% if false %}select 1{% endif %}", ""),
        ("{{ '' -}}\n", ""),
        ("{# empty model -#}\n", ""),
        ("select 1\n", "select 1\n"),
        ("select {{ 1 }} -- -}}\n", "select 1 -- -}}\n"),
        ("select {{ 1 }} -- -#}\n", "select 1 -- -#}\n"),
        ("select {{ 1 }} -- -%}\n", "select 1 -- -%}\n"),
        ("select {{ 1 -}}\n", "select 1"),
        ("select 1 {# comment -#}\n", "select 1 "),
        ("{% if true %}select 1{% endif -%}\n", "select 1"),
        ("{% raw %}select 1{% endraw -%}\n", "select 1"),
    ],
)
@mock.patch("dbt.adapters.postgres.impl.PostgresAdapter.set_relations_cache")
def test__templater_dbt_empty_output(
    _set_relations_cache, project_dir, dbt_templater, dbt_fluff_config, source, expected
):
    """Empty models and templates may successfully compile to an empty string."""
    path = Path(project_dir) / "models/my_new_project/empty_model.sql"
    path.write_text(source)
    config = FluffConfig(configs=dbt_fluff_config)
    try:
        templated_file, violations = dbt_templater.process(
            in_str=source, fname=str(path), config=config
        )
    finally:
        path.unlink()

    assert not violations
    assert templated_file.source_str == source
    assert templated_file.templated_str == expected
    _, lexing_violations = Lexer(config=config).lex(templated_file)
    assert not lexing_violations


@pytest.mark.parametrize("source", ["", "select 1\n"])
@mock.patch("dbt.adapters.postgres.impl.PostgresAdapter.set_relations_cache")
def test__templater_dbt_missing_compiled_output(
    _set_relations_cache, project_dir, dbt_templater, dbt_fluff_config, source
):
    """A missing compilation result remains an error, even for an empty source."""
    from dbt.compilation import Compiler

    path = Path(project_dir) / "models/my_new_project/missing_compilation.sql"
    path.write_text(source)
    config = FluffConfig(configs=dbt_fluff_config)
    compile_node = Compiler.compile_node

    def missing_compiled_output(*args, **kwargs):
        node = compile_node(*args, **kwargs)
        node.compiled_code = None
        return node

    try:
        with mock.patch.object(Compiler, "compile_node", new=missing_compiled_output):
            with pytest.raises(SQLTemplaterError, match="compilation failed silently"):
                dbt_templater.process(in_str=source, fname=str(path), config=config)
    finally:
        path.unlink()


def _get_fixture_path(template_output_folder_path, fname):
    fixture_path: Path = template_output_folder_path / fname  # Default fixture location
    dbt_version_specific_fixture_folder = "dbt_utils_0.8.0"
    # Determine where it would exist.
    version_specific_path = (
        Path(template_output_folder_path) / dbt_version_specific_fixture_folder / fname
    )
    if version_specific_path.is_file():
        # Ok, it exists. Use this path instead.
        fixture_path = version_specific_path
    return fixture_path


@pytest.mark.parametrize(
    "fnames_input, fnames_expected_sequence",
    [
        [
            (
                Path("models") / "depends_on_ephemeral" / "a.sql",
                Path("models") / "depends_on_ephemeral" / "b.sql",
                Path("models") / "depends_on_ephemeral" / "d.sql",
            ),
            # c.sql is not present in the original list and should not appear here,
            # even though b.sql depends on it. This test ensures that "out of scope"
            # files, e.g. those ignored using ".sqlfluffignore" or in directories
            # outside what was specified, are not inadvertently processed.
            (
                Path("models") / "depends_on_ephemeral" / "a.sql",
                Path("models") / "depends_on_ephemeral" / "b.sql",
                Path("models") / "depends_on_ephemeral" / "d.sql",
            ),
        ],
        [
            (
                Path("models") / "depends_on_ephemeral" / "a.sql",
                Path("models") / "depends_on_ephemeral" / "b.sql",
                Path("models") / "depends_on_ephemeral" / "c.sql",
                Path("models") / "depends_on_ephemeral" / "d.sql",
            ),
            # c.sql should come before b.sql because b.sql depends on c.sql.
            # It also comes first overall because ephemeral models come first.
            (
                Path("models") / "depends_on_ephemeral" / "c.sql",
                Path("models") / "depends_on_ephemeral" / "a.sql",
                Path("models") / "depends_on_ephemeral" / "b.sql",
                Path("models") / "depends_on_ephemeral" / "d.sql",
            ),
        ],
    ],
)
def test__templater_dbt_sequence_files_ephemeral_dependency(
    project_dir,
    dbt_templater,
    fnames_input,
    fnames_expected_sequence,
    dbt_fluff_config,
):
    """Test that dbt templater sequences files based on dependencies."""
    result = dbt_templater.sequence_files(
        [str(Path(project_dir) / fn) for fn in fnames_input],
        config=FluffConfig(configs=dbt_fluff_config),
    )
    pd = Path(project_dir)
    expected = [str(pd / fn) for fn in fnames_expected_sequence]
    assert list(result) == expected


@pytest.mark.parametrize(
    "raw_file,templated_file,result",
    [
        (
            "select * from a",
            """
with dbt__CTE__INTERNAL_test as (
select * from a
)select count(*) from dbt__CTE__INTERNAL_test
""",
            # The unwrapper should trim the ends.
            [
                ("literal", slice(0, 15, None), slice(0, 15, None)),
            ],
        )
    ],
)
def test__templater_dbt_slice_file_wrapped_test(
    raw_file,
    templated_file,
    result,
    dbt_templater,
    caplog,
):
    """Test that wrapped queries are sliced safely using _check_for_wrapped()."""

    def _render_func(in_str) -> str:
        """Create a dummy render func.

        Importantly one that does actually allow different content to be added.
        """
        # Find the raw location in the template for the test case.
        loc = templated_file.find(raw_file)
        # Replace the new content at the previous position.
        # NOTE: Doing this allows the tracer logic to do what it needs to do.
        return templated_file[:loc] + in_str + templated_file[loc + len(raw_file) :]

    with caplog.at_level(logging.DEBUG, logger="sqlfluff.templater"):
        _, resp, _ = dbt_templater.slice_file(
            raw_file,
            render_func=_render_func,
        )
    assert resp == result


@pytest.mark.parametrize(
    "fname",
    [
        "tests/test.sql",
        "models/my_new_project/single_trailing_newline.sql",
        "models/my_new_project/multiple_trailing_newline.sql",
    ],
)
def test__templater_dbt_templating_test_lex(
    project_dir,
    dbt_templater,
    fname,
    dbt_fluff_config,
):
    """Demonstrate the lexer works on both dbt models and dbt tests.

    Handle any number of newlines.
    """
    path = Path(project_dir) / fname
    config = FluffConfig(configs=dbt_fluff_config)
    source_dbt_sql = path.read_text()
    # Count the newlines.
    n_trailing_newlines = len(source_dbt_sql) - len(source_dbt_sql.rstrip("\n"))
    print(
        f"Loaded {path!r} (n_newlines: {n_trailing_newlines}): {source_dbt_sql!r}",
    )

    templated_file, _ = dbt_templater.process(
        in_str=source_dbt_sql,
        fname=str(path),
        config=config,
    )

    lexer = Lexer(config=config)
    # Test that it successfully lexes.
    _, _ = lexer.lex(templated_file)

    assert (
        templated_file.source_str
        == "select a\nfrom table_a" + "\n" * n_trailing_newlines
    )
    assert (
        templated_file.templated_str
        == "select a\nfrom table_a" + "\n" * n_trailing_newlines
    )


@pytest.mark.parametrize(
    "path,reason",
    [
        (
            "models/my_new_project/disabled_model.sql",
            "it is disabled",
        ),
        (
            "macros/echo.sql",
            "it is a macro",
        ),
    ],
)
def test__templater_dbt_skips_file(
    path,
    reason,
    dbt_templater,
    project_dir,
    dbt_fluff_config,
):
    """A disabled dbt model should be skipped."""
    with pytest.raises(SQLFluffSkipFile, match=reason):
        dbt_templater.process(
            in_str="",
            fname=os.path.join(project_dir, path),
            config=FluffConfig(configs=dbt_fluff_config),
        )


@pytest.mark.parametrize(
    "path",
    [
        # Defined under tests/generic/, so dbt stores it as a macro.
        "tests/generic/test_not_empty.sql",
        # Same `{% test %}` block outside tests/generic/. dbt parses that as a
        # singular test and compiles it to an empty string.
        "tests/generic_test_definition.sql",
    ],
)
def test__templater_dbt_lints_generic_test(
    path,
    dbt_templater,
    project_dir,
    dbt_fluff_config,
):
    """Generic test definitions should lint, not fail compilation.

    Regression test for https://github.com/sqlfluff/sqlfluff/issues/6939.
    """
    fname = os.path.join(project_dir, path)
    source = Path(fname).read_text()
    config = FluffConfig(configs=dbt_fluff_config)
    templated_file, violations = dbt_templater.process(
        in_str=source,
        fname=fname,
        config=config,
    )
    assert violations == []
    assert "from model" in templated_file.templated_str
    assert "column_name" in templated_file.templated_str
    assert "orders" in templated_file.templated_str
    # The rendered identifier maps back to the jinja variable in the source.
    idx = templated_file.templated_str.index("column_name")
    mapped = templated_file.templated_slice_to_source_slice(
        slice(idx, idx + len("column_name"))
    )
    assert "column_name" in source[mapped.start : mapped.stop]

    linter = Linter(
        config=FluffConfig(configs=dbt_fluff_config, overrides={"rules": "LT01"})
    )
    linted = linter.lint_path(fname)
    assert len(linted.files) == 1
    assert linted.files[0].check_tuples() == [("LT01", 3, 11)]


def test__templater_dbt_generic_test_skips_macros_without_path(
    dbt_templater, project_dir, dbt_fluff_config
):
    """Macros with no file path are ignored while looking for a generic test."""
    fname = os.path.join(project_dir, "tests/generic/test_not_empty.sql")
    config = FluffConfig(configs=dbt_fluff_config)
    dbt_templater.process(
        in_str=Path(fname).read_text(),
        fname=fname,
        config=config,
    )

    class _MacroWithoutPath:
        original_file_path = ""
        macro_sql = "{% test t(model) %}select 1{% endtest %}"

    dbt_templater.dbt_manifest.macros["macro.missing_path"] = _MacroWithoutPath()
    # An empty path joined to the project dir is the project dir itself, so
    # without the guard this fake generic test would match.
    assert dbt_templater._is_generic_test_file(Path(project_dir).resolve()) is False


def test__templater_dbt_lints_generic_test_after_helper_macro(
    dbt_templater, project_dir, dbt_fluff_config
):
    """A generic test in macros/ is linted even if a helper macro comes first.

    dbt stores each block in the file as its own macro, so the helper is found
    before the test when looking the file up in the manifest.
    """
    fname = os.path.join(project_dir, "macros/generic_test_with_helper.sql")
    templated_file, violations = dbt_templater.process(
        in_str=Path(fname).read_text(),
        fname=fname,
        config=FluffConfig(configs=dbt_fluff_config),
    )
    assert violations == []
    assert "from model" in templated_file.templated_str
    assert "column_name is null" in templated_file.templated_str


def test__templater_dbt_generic_test_uses_configured_vars(
    dbt_templater, project_dir, dbt_fluff_config
):
    """``var()`` in a generic test returns values from the dbt context config."""
    fname = os.path.join(project_dir, "tests/generic/test_not_empty.sql")
    config = deepcopy(dbt_fluff_config)
    config["templater"]["dbt"]["context"] = {"min_rows": 5}
    templated_file, violations = dbt_templater.process(
        in_str=(
            "{% test t(model) %}\n"
            "select 1 from {{ model }}\n"
            "having count(*) < {{ var('min_rows') }}"
            " and {{ var('unset', 'fallback') }} = {{ var('missing') }}\n"
            "{% endtest %}\n"
        ),
        fname=fname,
        config=FluffConfig(configs=config),
    )
    assert violations == []
    assert "count(*) < 5 and fallback = item" in templated_file.templated_str


def test__templater_dbt_generic_test_keeps_builtin_names(
    dbt_templater, project_dir, dbt_fluff_config
):
    """A test argument named like a builtin must not replace that builtin."""
    fname = os.path.join(project_dir, "tests/generic/test_not_empty.sql")
    source = (
        "{% test test_not_empty(model, ref) %}\n"
        "select 1 from {{ model }} where {{ ref('orders') }} is null\n"
        "{% endtest %}\n"
    )
    templated_file, violations = dbt_templater.process(
        in_str=source,
        fname=fname,
        config=FluffConfig(configs=dbt_fluff_config),
    )
    assert violations == []
    assert "from model" in templated_file.templated_str
    assert "orders" in templated_file.templated_str


def test__templater_dbt_generic_test_vars_without_config(dbt_templater):
    """With no config there are no dbt vars to pass to a generic test."""
    assert dbt_templater._generic_test_vars(None) == {}


def test__templater_dbt_generic_test_reraises_templater_error(
    dbt_templater, project_dir, dbt_fluff_config
):
    """Rendering a builtin as a value is still a templater error."""
    fname = os.path.join(project_dir, "tests/generic/test_not_empty.sql")
    with pytest.raises(SQLTemplaterError, match="Unable to render builtin callable"):
        dbt_templater.process(
            in_str="{% test t(model) %}\nselect {{ ref }}\n{% endtest %}\n",
            fname=fname,
            config=FluffConfig(configs=dbt_fluff_config),
        )


def test__templater_dbt_generic_test_wraps_render_failure(
    dbt_templater, project_dir, dbt_fluff_config
):
    """A broken test template is reported as a templater error."""
    fname = os.path.join(project_dir, "tests/generic/test_not_empty.sql")
    with pytest.raises(SQLTemplaterError, match="could not render generic test"):
        dbt_templater.process(
            in_str="{% test t(model) %}{% endtest %",
            fname=fname,
            config=FluffConfig(configs=dbt_fluff_config),
        )


def test_dbt_fails_stdin(dbt_templater, dbt_fluff_config):
    """Reading from stdin is not supported with dbt templater."""
    with pytest.raises(SQLFluffUserError):
        dbt_templater.process(
            in_str="",
            fname="stdin",
            config=FluffConfig(configs=dbt_fluff_config),
        )


def test__find_node_with_symlinked_local_package(tmp_path):
    """Test that _find_node resolves symlinks for dbt local packages.

    When a dbt local package is used (via 'local:' in packages.yml), dbt deps
    creates a symlink in dbt_packages/ pointing to the local package directory.
    The manifest records the symlink path (dbt_packages/...) as original_file_path.
    _find_node must resolve symlinks to match input paths against manifest entries.
    """
    # Create a real file structure with a symlink mimicking dbt local packages:
    #   dbt_dir/
    #     packages/my_pkg/models/my_model.sql  <- real file
    #     dbt_packages/my_pkg -> ../packages/my_pkg  <- symlink created by dbt deps
    real_dir = tmp_path / "packages" / "my_pkg" / "models"
    real_dir.mkdir(parents=True)
    (real_dir / "my_model.sql").write_text("select 1 as id")

    pkg_dir = tmp_path / "dbt_packages"
    pkg_dir.mkdir()
    (pkg_dir / "my_pkg").symlink_to(tmp_path / "packages" / "my_pkg")

    # The manifest records the symlink path as original_file_path
    symlink_rel_path = "dbt_packages/my_pkg/models/my_model.sql"
    real_rel_path = "packages/my_pkg/models/my_model.sql"

    # Build a mock node whose original_file_path is the symlink path
    mock_node = mock.MagicMock()
    mock_node.original_file_path = symlink_rel_path

    # Build a mock manifest with this node
    mock_manifest = mock.MagicMock()
    mock_manifest.nodes = {"model.my_pkg.my_model": mock_node}
    mock_manifest.macros = {}
    mock_manifest.disabled = {}

    # The dbt path selector returns nothing (simulating the path mismatch)
    mock_selector = mock.MagicMock()
    mock_selector.search.return_value = []

    dbt_templater = FluffConfig(
        overrides={"dialect": "ansi", "templater": "dbt"}
    ).get_templater()
    dbt_templater.project_dir = str(tmp_path)
    config = FluffConfig(overrides={"dialect": "ansi", "templater": "dbt"})

    with (
        mock.patch.object(
            type(dbt_templater),
            "dbt_manifest",
            new_callable=lambda: property(lambda self: mock_manifest),
        ),
        mock.patch.object(
            type(dbt_templater),
            "dbt_selector_method",
            new_callable=lambda: property(lambda self: mock_selector),
        ),
    ):
        # Input via real path (packages/my_pkg/...) should find the node
        node = dbt_templater._find_node(
            fname=str(tmp_path / real_rel_path),
            config=config,
            dbt_dir=str(tmp_path),
        )
        assert node is mock_node

        # Input via symlink path (dbt_packages/my_pkg/...) should also find the node
        node = dbt_templater._find_node(
            fname=str(tmp_path / symlink_rel_path),
            config=config,
            dbt_dir=str(tmp_path),
        )
        assert node is mock_node


@pytest.mark.parametrize(
    "fname",
    [
        # NOTE: `use_var.sql` is deliberately not in this list. It selects a
        # wildcard from a literal table, so it carries a genuine AM04
        # violation which has nothing to do with its templated WHERE clause.
        # It is covered by the test below instead.
        "incremental.sql",
        "single_trailing_newline.sql",
        "ST06_test.sql",
    ],
)
def test__dbt_templated_models_do_not_raise_lint_error(
    project_dir,
    fname,
    caplog,
    dbt_fluff_config,
):
    """Test that templated dbt models do not raise a linting error."""
    linter = Linter(config=FluffConfig(configs=dbt_fluff_config))
    # Log rules output.
    with caplog.at_level(logging.DEBUG, logger="sqlfluff.rules"):
        lnt = linter.lint_path(
            path=os.path.join(project_dir, "models/my_new_project/", fname)
        )
    for linted_file in lnt.files:
        # Log the rendered file to facilitate better debugging of the files.
        print(f"## FILE: {linted_file.path}")
        print("\n\n## RENDERED FILE:\n\n")
        print(linted_file.templated_file.templated_str)
        print("\n\n## PARSED TREE:\n\n")
        print(linted_file.tree.stringify())
        print("\n\n## VIOLATIONS:")
        for idx, v in enumerate(linted_file.violations):
            print(f"   {idx}:{v.to_dict()}")

    violations = lnt.check_tuples()
    assert len(violations) == 0


def test__dbt_lint_error_outside_templated_section_is_reported(
    project_dir,
    dbt_fluff_config,
):
    """Violations outside a model's templated sections are still reported.

    `use_var.sql` selects a wildcard from a literal table, so AM04 applies to
    it; only its WHERE clause is templated. AM04 used to anchor the violation
    on the whole `select_statement`, which spans the `var()` call, so the
    violation was found and then discarded as templated - any dbt model
    selecting a wildcard was silently exempt from the rule.
    https://github.com/sqlfluff/sqlfluff/issues/6032
    """
    linter = Linter(config=FluffConfig(configs=dbt_fluff_config))
    lnt = linter.lint_path(
        path=os.path.join(project_dir, "models/my_new_project/use_var.sql")
    )
    # Line 2, position 8 is the wildcard, which is literal - not the start of
    # the select statement, which is not.
    assert lnt.check_tuples() == [("AM04", 2, 8)]


def _clean_path(glob_expression):
    """Clear out files matching the provided glob expression."""
    for fsp in glob.glob(glob_expression):
        os.remove(fsp)


@pytest.mark.parametrize(
    "path", ["models/my_new_project/issue_1608.sql", "snapshots/issue_1771.sql"]
)
def test__dbt_templated_models_fix_does_not_corrupt_file(
    project_dir,
    path,
    caplog,
    dbt_fluff_config,
):
    """Test issues where previously "sqlfluff fix" corrupted the file."""
    test_glob = os.path.join(project_dir, os.path.dirname(path), "*FIXED.sql")
    _clean_path(test_glob)
    lntr = Linter(config=FluffConfig(configs=dbt_fluff_config))
    with caplog.at_level(logging.INFO, logger="sqlfluff.linter"):
        lnt = lntr.lint_path(os.path.join(project_dir, path), fix=True)
    try:
        lnt.persist_changes(fixed_file_suffix="FIXED")
        with open(os.path.join(project_dir, path + ".after")) as f:
            comp_buff = f.read()
        with open(os.path.join(project_dir, path.replace(".sql", "FIXED.sql"))) as f:
            fixed_buff = f.read()
        assert fixed_buff == comp_buff
    finally:
        _clean_path(test_glob)


def test__templater_dbt_templating_absolute_path(
    project_dir,
    dbt_templater,
    dbt_fluff_config,
):
    """Test that absolute path of input path does not cause RuntimeError."""
    try:
        dbt_templater.process(
            in_str="",
            fname=os.path.abspath(
                os.path.join(project_dir, "models/my_new_project/use_var.sql")
            ),
            config=FluffConfig(configs=dbt_fluff_config),
        )
    except Exception as e:
        pytest.fail(f"Unexpected RuntimeError: {e}")


@pytest.mark.parametrize(
    ("fname", "exception_msg", "dbt_skip_compilation_error", "exception_class"),
    [
        (
            "compiler_error.sql",
            "Compilation Error in model compiler_error "
            "(models/my_new_project/compiler_error.sql)\n  "
            "Unexpected end of template. Jinja was looking for the following tags: "
            "'endfor' or 'else'.",
            True,
            SQLFluffUserError,
        ),
        (
            "unknown_ref.sql",
            # https://github.com/sqlfluff/sqlfluff/issues/3849
            "Model 'model.my_new_project.unknown_ref' "
            "(models/my_new_project/unknown_ref.sql) depends on a node named "
            "'i_do_not_exist' which was not found",
            True,
            SQLFluffUserError,
        ),
        (
            "unknown_macro.sql",
            # https://github.com/sqlfluff/sqlfluff/issues/3849
            "Compilation Error in model unknown_macro "
            "(models/my_new_project/unknown_macro.sql)\n  'invalid_macro' is "
            "undefined. This can happen when calling a macro that does not exist.",
            True,
            SQLTemplaterError,
        ),
        (
            "compile_missing_table.sql",
            # In the test suite we don't get a very helpful error message from dbt
            # but in live testing, the inclusion of the triggering error sometimes
            # gives us something much more useful.
            "because dbt raised a fatal exception during compilation",
            True,
            SQLFluffSkipFile,
        ),
        pytest.param(
            "compile_missing_table.sql",
            "Runtime Error",
            False,
            SQLTemplaterError,
            id="dbt_skip_compilation_error",
        ),
    ],
)
def test__templater_dbt_handle_exceptions(
    project_dir,
    dbt_templater,
    dbt_fluff_config,
    dbt_project_folder,
    fname,
    exception_msg,
    dbt_skip_compilation_error,
    exception_class,
):
    """Test that exceptions during compilation are returned as violation."""
    from dbt.adapters.factory import get_adapter

    src_fpath = dbt_project_folder / "error_models" / fname
    target_fpath = os.path.abspath(
        os.path.join(project_dir, "models/my_new_project/", fname)
    )
    # We move the file that throws an error in and out of the project directory
    # as dbt throws an error if a node fails to parse while computing the DAG
    shutil.move(src_fpath, target_fpath)
    dbt_fluff_config["templater"]["dbt"]["dbt_skip_compilation_error"] = (
        dbt_skip_compilation_error
    )
    try:
        with pytest.raises(exception_class) as excinfo:
            dbt_templater.process(
                in_str="",
                fname=target_fpath,
                config=FluffConfig(
                    configs=dbt_fluff_config, overrides={"dialect": "ansi"}
                ),
            )
    finally:
        shutil.move(target_fpath, src_fpath)
        get_adapter(dbt_templater.dbt_config).connections.release()

    # Debug logging.
    print("Raised:", excinfo.value)
    for trace in excinfo.traceback:
        print(trace)

    # NB: Replace slashes to deal with different platform paths being returned.
    if exception_class is SQLTemplaterError:
        _msg = excinfo.value.desc().replace("\\", "/")
    else:
        _msg = str(excinfo.value).replace("\\", "/")
    assert exception_msg in _msg
    # Ensure that there's no context parent exception, because they don't pickle well.
    # https://github.com/sqlfluff/sqlfluff/issues/6037
    # We *should* be stripping any inherited exceptions from anything returned here.
    # Any residual dbt exceptions are a risk for pickling errors.
    assert not excinfo.value.__context__
    assert not excinfo.value.__cause__
    # We also ensure that the exception can be pickled and unpickled safely.
    # Pickling of exceptions happens during parallel operation and so if it can't
    # be done safely then that will cause bugs.
    pickled_exception = pickle.dumps(excinfo.value)
    roundtrip_exception = pickle.loads(pickled_exception)
    assert isinstance(roundtrip_exception, type(excinfo.value))
    assert str(roundtrip_exception) == str(excinfo.value)


@mock.patch("dbt.adapters.postgres.impl.PostgresAdapter.set_relations_cache")
def test__templater_dbt_handle_database_connection_failure(
    set_relations_cache,
    project_dir,
    dbt_templater,
    dbt_fluff_config,
):
    """Test the result of a failed database connection."""
    from dbt.adapters.factory import get_adapter

    try:
        from dbt.adapters.exceptions import (
            FailedToConnectError as DbtFailedToConnectException,
        )
    except ImportError:
        try:
            from dbt.exceptions import (
                FailedToConnectError as DbtFailedToConnectException,
            )
        except ImportError:
            from dbt.exceptions import (
                FailedToConnectException as DbtFailedToConnectException,
            )

    # Clear the adapter cache to force this test to create a new connection.
    DbtTemplater.adapters.clear()

    set_relations_cache.side_effect = DbtFailedToConnectException("dummy error")

    src_fpath = (
        "plugins/sqlfluff-templater-dbt/test/fixtures/dbt/error_models"
        "/exception_connect_database.sql"
    )
    target_fpath = os.path.abspath(
        os.path.join(
            project_dir, "models/my_new_project/exception_connect_database.sql"
        )
    )
    dbt_fluff_config_fail = deepcopy(dbt_fluff_config)
    dbt_fluff_config_fail["templater"]["dbt"]["profiles_dir"] = (
        "plugins/sqlfluff-templater-dbt/test/fixtures/dbt/profiles_yml_fail"
    )
    # We move the file that throws an error in and out of the project directory
    # as dbt throws an error if a node fails to parse while computing the DAG
    shutil.move(src_fpath, target_fpath)
    try:
        with pytest.raises(SQLTemplaterError) as excinfo:
            dbt_templater.process(
                in_str="",
                fname=target_fpath,
                config=FluffConfig(configs=dbt_fluff_config),
            )
    finally:
        shutil.move(target_fpath, src_fpath)
        get_adapter(dbt_templater.dbt_config).connections.release()
    # NB: Replace slashes to deal with different platform paths being returned.
    error_message = excinfo.value.desc().replace("\\", "/")
    assert "dbt tried to connect to the database" in error_message


def test__project_dir_from_env(dbt_templater, project_dir, monkeypatch):
    """Test possibility to set project_dir from env variable."""
    dbt_templater.sqlfluff_config = FluffConfig(
        configs={
            "core": {"dialect": "ansi"},
            "templater": {"dbt": {"project_dir": None}},
        }
    )
    assert dbt_templater._get_project_dir() == os.path.abspath(os.getcwd())
    monkeypatch.setenv("DBT_PROJECT_DIR", project_dir)
    assert dbt_templater._get_project_dir() == os.path.abspath(project_dir)
    monkeypatch.setenv("DBT_ENGINE_PROJECT_DIR", os.getcwd())
    assert dbt_templater._get_project_dir() == os.path.abspath(os.getcwd())


def test__profile_from_env(dbt_templater, monkeypatch):
    """Test possibility to set profile from dbt profile env variables."""
    dbt_templater.sqlfluff_config = FluffConfig(
        configs={
            "core": {"dialect": "ansi"},
            "templater": {"dbt": {"profile": None}},
        }
    )
    assert dbt_templater._get_profile() is None
    monkeypatch.setenv("DBT_PROFILE", "legacy_profile")
    assert dbt_templater._get_profile() == "legacy_profile"
    monkeypatch.setenv("DBT_ENGINE_PROFILE", "engine_profile")
    assert dbt_templater._get_profile() == "engine_profile"


def test__profile_config_precedence(dbt_templater, monkeypatch):
    """Test SQLFluff profile config takes precedence over dbt profile env vars."""
    monkeypatch.setenv("DBT_ENGINE_PROFILE", "engine_profile")
    monkeypatch.setenv("DBT_PROFILE", "legacy_profile")
    dbt_templater.sqlfluff_config = FluffConfig(
        configs={
            "core": {"dialect": "ansi"},
            "templater": {"dbt": {"profile": "config_profile"}},
        }
    )

    assert dbt_templater._get_profile() == "config_profile"


def test__target_from_env(dbt_templater, monkeypatch):
    """Test possibility to set target from dbt target env variables."""
    dbt_templater.sqlfluff_config = FluffConfig(
        configs={
            "core": {"dialect": "ansi"},
            "templater": {"dbt": {"target": None}},
        }
    )
    assert dbt_templater._get_target() is None
    monkeypatch.setenv("DBT_TARGET", "dev")
    assert dbt_templater._get_target() == "dev"
    monkeypatch.setenv("DBT_ENGINE_TARGET", "prod")
    assert dbt_templater._get_target() == "prod"


def test__target_path_from_env(dbt_templater, monkeypatch):
    """Test possibility to set target_path from dbt target path env variables."""
    dbt_templater.sqlfluff_config = FluffConfig(
        configs={
            "core": {"dialect": "ansi"},
            "templater": {"dbt": {"target_path": None}},
        }
    )
    assert dbt_templater._get_target_path() is None
    monkeypatch.setenv("DBT_TARGET_PATH", "custom_target")
    assert dbt_templater._get_target_path() == "custom_target"
    monkeypatch.setenv("DBT_ENGINE_TARGET_PATH", "engine_target")
    assert dbt_templater._get_target_path() == "engine_target"


def test__project_dir_does_not_exist_error(dbt_templater):
    """Test an error is logged if the given dbt project directory doesn't exist."""
    dbt_templater.sqlfluff_config = FluffConfig(
        configs={
            "core": {"dialect": "ansi"},
            "templater": {"dbt": {"project_dir": "./non_existing_directory"}},
        }
    )
    with fluff_log_catcher(logging.ERROR, "sqlfluff.templater") as caplog:
        dbt_project_dir = dbt_templater._get_project_dir()
    assert (
        f"dbt_project_dir: {dbt_project_dir} could not be accessed. Check it exists."
    ) in caplog.text


@pytest.mark.parametrize(
    ("model_path", "var_value"),
    [
        ("models/vars_from_cli.sql", "expected_value"),
        ("models/vars_from_cli.sql", [1]),
        ("models/vars_from_cli.sql", {"nested": 1}),
    ],
)
def test__context_in_config_is_loaded(
    project_dir,
    dbt_templater,
    model_path,
    var_value,
    dbt_fluff_config,
):
    """Test that variables inside .sqlfluff are passed to dbt."""
    context = {"passed_through_cli": var_value} if var_value else {}

    config_dict = deepcopy(dbt_fluff_config)
    config_dict["templater"]["dbt"]["context"] = context
    config = FluffConfig(config_dict)

    path = Path(project_dir) / model_path

    processed, violations = dbt_templater.process(
        in_str=path.read_text(), fname=str(path), config=config
    )

    assert violations == []
    assert str(var_value) in processed.templated_str


@pytest.mark.parametrize(
    ("model_path", "var_value"),
    [
        ("models/vars_from_env.sql", "expected_value"),
    ],
)
def test__context_in_env_is_loaded(
    project_dir,
    dbt_templater,
    model_path,
    var_value,
    dbt_fluff_config,
):
    """Test that variables inside env are passed to dbt."""
    os.environ["passed_through_env"] = var_value

    config = FluffConfig(dbt_fluff_config)
    path = Path(project_dir) / model_path

    processed, violations = dbt_templater.process(
        in_str=path.read_text(), fname=str(path), config=config
    )

    assert violations == []
    assert str(var_value) in processed.templated_str


def test__dbt_log_supression(dbt_project_folder):
    """Test that when we try and parse in JSON format we get JSON.

    This actually tests that we can successfully suppress unwanted
    logging from dbt.
    """
    oldcwd = os.getcwd()
    try:
        os.chdir(dbt_project_folder)

        cli_options = [
            "--disable-progress-bar",
            "dbt_project/models/my_new_project/operator_errors.sql",
            "-f",
            "json",
        ]

        result = invoke_assert_code(
            ret_code=1,
            args=[
                lint,
                cli_options,
            ],
        )
        # the CliRunner isn't isolated from the dbt plugin loading
        isolated_lint = subprocess.run(
            ["sqlfluff", "lint"] + cli_options, capture_output=True
        )
    finally:
        os.chdir(oldcwd)
    # Check that the full output parses as json
    parsed = json.loads(result.output)
    assert isolated_lint.returncode == 1
    assert b" Registered adapter:" not in isolated_lint.stdout
    assert isinstance(parsed, list)
    assert len(parsed) == 1
    first_file = parsed[0]
    assert isinstance(first_file, dict)
    # NOTE: Path translation for linux/windows.
    assert (
        first_file["filepath"].replace("\\", "/")
        == "dbt_project/models/my_new_project/operator_errors.sql"
    )
    assert len(first_file["violations"]) == 2


def test__templater_dbt_threads_default(dbt_templater):
    """When threads is not configured, _get_threads() returns None.

    This lets dbt use the value from profiles.yml rather than
    overriding it.
    """
    dbt_templater.sqlfluff_config = FluffConfig(
        configs={
            "core": {"dialect": "ansi"},
            "templater": {
                "dbt": {
                    "profiles_dir": "~/.dbt",
                }
            },
        },
    )
    assert dbt_templater._get_threads() is None


def test__templater_dbt_threads_explicit(dbt_templater):
    """When threads is set in the config, _get_threads() returns it as int."""
    dbt_templater.sqlfluff_config = FluffConfig(
        configs={
            "core": {"dialect": "ansi"},
            "templater": {
                "dbt": {
                    "profiles_dir": "~/.dbt",
                    "threads": "4",
                }
            },
        },
    )
    assert dbt_templater._get_threads() == 4
