"""Tests for the configuration routines."""

import os
import re
import sys
from contextlib import contextmanager
from unittest.mock import call, patch

import pytest

from sqlfluff.core import FluffConfig, Linter
from sqlfluff.core.config import (
    clear_config_caches,
    load_config_at_path,
    load_config_file,
    load_config_resource,
    load_config_string,
    load_config_up_to_path,
)
from sqlfluff.core.config.loader import (
    _get_user_config_dir_path,
    _load_user_appdir_config,
)
from sqlfluff.core.config.toml import _format_toml_parse_error
from sqlfluff.core.errors import SQLFluffUserError
from sqlfluff.core.helpers.dict import nested_combine
from sqlfluff.core.templaters.jinja import JinjaTemplater
from sqlfluff.core.templaters.python import PythonTemplater

# tomllib is only in the stdlib from 3.11+
if sys.version_info >= (3, 11):
    import tomllib
else:  # pragma: no cover
    import tomli as tomllib

config_a = {
    "core": {"testing_val": "foobar", "testing_int": 4, "dialect": "mysql"},
    "bar": {"foo": "barbar"},
}


@pytest.fixture
def mock_xdg_home(monkeypatch):
    """Sets the XDG_CONFIG_HOME variable which must be an absolute path."""
    monkeypatch.setenv(
        "XDG_CONFIG_HOME", os.path.expanduser("~/.config/my/special/path")
    )


def test__config__load_file_dir():
    """Test loading config from a directory path."""
    cfg = load_config_at_path(
        os.path.join("test", "fixtures", "config", "inheritance_a")
    )
    assert cfg == config_a


def test__config__load_from_string():
    """Test loading config from a string."""
    # Load a string
    with open(
        os.path.join("test", "fixtures", "config", "inheritance_a", ".sqlfluff")
    ) as f:
        config_string = f.read()
    cfg = load_config_string(config_string)
    assert cfg == config_a


def test__config__load_file_f():
    """Test loading config from a file path."""
    cfg = load_config_at_path(
        os.path.join("test", "fixtures", "config", "inheritance_a", "testing.sql")
    )
    assert cfg == config_a


def test__config__load_file_missing_extra():
    """Test loading config from a file path if extra path is not found."""
    with pytest.raises(SQLFluffUserError):
        load_config_up_to_path(
            os.path.join("test", "fixtures", "config", "inheritance_a", "testing.sql"),
            extra_config_path="non/existent/path",
        )


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig"])
def test__config__load_ini_utf8(tmp_path, cp949_locale, encoding):
    """Test that ini config files are read as UTF-8, whatever the locale.

    They used to be read in the locale encoding, which on Windows either
    raised a ``UnicodeDecodeError`` or silently mangled the values.
    """
    (tmp_path / ".sqlfluff").write_text(
        "[sqlfluff]\ndialect = ansi\n"
        "[sqlfluff:templater:jinja:context]\n# 주문 테이블\ntable_name = 주문\n",
        encoding=encoding,
    )

    try:
        cfg = load_config_at_path(str(tmp_path))
    finally:
        clear_config_caches()

    assert cfg == {
        "core": {"dialect": "ansi"},
        "templater": {"jinja": {"context": {"table_name": "주문"}}},
    }


def test__config__load_ini_not_utf8(tmp_path):
    """Test that an ini config file in another encoding is a user error."""
    (tmp_path / ".sqlfluff").write_bytes(
        "[sqlfluff]\n# 사내 표준\ndialect = ansi\n".encode("cp949")
    )

    try:
        with pytest.raises(SQLFluffUserError, match="not valid UTF-8"):
            load_config_at_path(str(tmp_path))
    finally:
        clear_config_caches()


def test__config__load_resource_utf8(tmp_path, monkeypatch, cp949_locale):
    """Test that config bundled with a package is read as UTF-8 too."""
    package = tmp_path / "utf8_config_package"
    package.mkdir()
    (package / "__init__.py").write_text("", encoding="utf-8")
    (package / "default_config.cfg").write_text(
        "[sqlfluff:templater:jinja:context]\ntable_name = 주문\n", encoding="utf-8"
    )
    monkeypatch.syspath_prepend(str(tmp_path))

    try:
        cfg = load_config_resource("utf8_config_package", "default_config.cfg")
    finally:
        clear_config_caches()

    assert cfg == {"templater": {"jinja": {"context": {"table_name": "주문"}}}}


def test__config__load_with_config_dir(tmp_path):
    """Test that a directory named like a config file does not crash loading.

    https://github.com/sqlfluff/sqlfluff/issues/6617

    A directory sharing the name of a config file (here a directory named
    ``.sqlfluff``) used to be opened as if it were a config file, raising an
    ``IsADirectoryError``. It should be ignored instead.
    """
    # Create a *directory* named `.sqlfluff` alongside a valid config file.
    (tmp_path / ".sqlfluff").mkdir()
    (tmp_path / "pyproject.toml").write_text(
        '[tool.sqlfluff.core]\ndialect = "ansi"\n', encoding="utf-8"
    )

    try:
        cfg = load_config_at_path(str(tmp_path))
    finally:
        clear_config_caches()

    # The `.sqlfluff` directory is ignored and the valid config still loads.
    assert cfg == {"core": {"dialect": "ansi"}}


def test__config__load_extra_config_dir(tmp_path):
    """Test a clean user error when an extra config path is a directory.

    https://github.com/sqlfluff/sqlfluff/issues/6617

    Passing a directory (e.g. via ``--config``) used to raise an
    ``IsADirectoryError``. It should raise a ``SQLFluffUserError`` instead,
    consistent with the not-found case.
    """
    (tmp_path / ".sqlfluff").mkdir()

    with pytest.raises(SQLFluffUserError):
        load_config_up_to_path(
            str(tmp_path),
            extra_config_path=str(tmp_path / ".sqlfluff"),
        )


def test__config__load_extra_config_tilde(tmp_path, monkeypatch):
    """Test that an extra config path containing ``~`` is expanded.

    ``Path.resolve()`` does not expand ``~``, so a quoted path such as
    ``--config "~/.sqlfluff"`` used to be reported as not existing even when a
    valid config file was present in the home directory. The path should be
    expanded before the directory check and before loading.
    """
    # Point the home directory at tmp_path so that `~` expands here.
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    (tmp_path / ".sqlfluff").write_text(
        "[sqlfluff]\ndialect = ansi\n", encoding="utf-8"
    )

    try:
        cfg = load_config_up_to_path(
            str(tmp_path),
            extra_config_path="~/.sqlfluff",
            ignore_local_config=True,
        )
    finally:
        clear_config_caches()

    assert cfg == {"core": {"dialect": "ansi"}}


def test__config__load_nested():
    """Test nested overwrite and order of precedence of config files."""
    cfg = load_config_up_to_path(
        os.path.join(
            "test", "fixtures", "config", "inheritance_a", "nested", "blah.sql"
        ),
        extra_config_path=os.path.join(
            "test",
            "fixtures",
            "config",
            "inheritance_a",
            "extra",
            "this_can_have_any_name.cfg",
        ),
    )
    assert cfg == {
        "core": {
            # Outer .sqlfluff defines dialect & testing_val and not overridden.
            "dialect": "mysql",
            "testing_val": "foobar",
            # tesing_int is defined in many. Inner pyproject.toml takes precedence.
            "testing_int": 1,
            # testing_bar is defined only in setup.cfg
            "testing_bar": 7.698,
        },
        # bar is defined in a few, but the extra_config takes precedence.
        "bar": {"foo": "foobarextra"},
        # fnarr is defined in a few. Inner tox.ini takes precedence.
        "fnarr": {"fnarr": {"foo": "foobar"}},
    }


@contextmanager
def change_dir(path):
    """Set the current working directory to `path` for the duration of the context."""
    original_dir = os.getcwd()
    try:
        os.chdir(path)
        yield
    finally:
        os.chdir(original_dir)


@pytest.mark.skipif(
    sys.platform == "win32",
    reason="Seems test is not executed under home directory on Windows",
)
def test__config__load_parent():
    """Test that config is loaded from parent directory of current working directory."""
    with change_dir(
        os.path.join("test", "fixtures", "config", "inheritance_a", "nested")
    ):
        cfg = load_config_up_to_path("blah.sql")
    assert cfg == {
        "core": {
            "dialect": "mysql",
            "testing_val": "foobar",
            "testing_int": 1,
            "testing_bar": 7.698,
        },
        "bar": {"foo": "foobar"},
        "fnarr": {"fnarr": {"foo": "foobar"}},
    }


def test__config__load_toml():
    """Test loading config from a pyproject.toml file."""
    cfg = load_config_file(
        os.path.join("test", "fixtures", "config", "toml"),
        "pyproject.toml",
    )
    assert cfg == {
        "core": {
            "nocolor": True,
            "verbose": 2,
            "testing_int": 5,
            "testing_bar": 7.698,
            "testing_bool": False,
            "testing_arr": ["a", "b", "c"],
            "rules": ["LT03", "LT09"],
            "testing_inline_table": {"x": 1},
        },
        "bar": {"foo": "foobar"},
        "fnarr": {"fnarr": {"foo": "foobar"}},
        "rules": {"capitalisation.keywords": {"capitalisation_policy": "upper"}},
    }


def test__config__load_placeholder_cfg():
    """Test loading a sqlfluff configuration file for placeholder templater."""
    cfg = load_config_file(
        os.path.join("test", "fixtures", "config", "placeholder"),
        ".sqlfluff-placeholder",
    )
    assert cfg == {
        "core": {
            "testing_val": "foobar",
            "testing_int": 4,
        },
        "bar": {"foo": "barbar"},
        "templater": {
            "placeholder": {
                "param_style": "flyway_var",
                "flyway:database": "test_db",
            }
        },
    }


def test__config__placeholder_regex_preserves_literal_quotes():
    """A quoted custom regex only replaces the quoted positional parameters."""
    config = FluffConfig.from_string(
        "[sqlfluff]\n"
        "dialect = ansi\n"
        "templater = placeholder\n"
        "[sqlfluff:templater:placeholder]\n"
        "param_regex = '__[a-z]+__'\n"
        "1 = 10\n"
        "2 = 200\n"
    )

    parsed = Linter(config=config).parse_string(
        "SELECT '__first__', __untouched__, '__second__';"
    )
    assert not parsed.violations
    assert parsed.tree is not None
    assert parsed.tree.raw == "SELECT 10, __untouched__, 200;"


@patch("os.path.exists")
@patch("os.listdir")
@pytest.mark.skipif(sys.platform == "win32", reason="Not applicable on Windows")
@pytest.mark.parametrize(
    "sys_platform,xdg_exists,default_exists,resolved_config_path,paths_checked",
    [
        # On linux, if the default path exists, it should be the only path we check
        # and the chosen config path.
        ("linux", True, True, "~/.config/sqlfluff", ["~/.config/sqlfluff"]),
        # On linux, if the default path doesn't exist, then (because for this
        # test case we set XDG_CONFIG_HOME) it will check the default path
        # but then on finding it to not exist it will then try the XDG path.
        # In this case, neither actually exist and so what matters is that both
        # are either checked or used - rather than one in particular being the
        # end result.
        (
            "linux",
            False,
            False,
            "~/.config/my/special/path/sqlfluff",
            ["~/.config/sqlfluff"],
        ),
        # On MacOS, if the default config path and the XDG path don't exist, then
        # we should resolve config to the default MacOS config path.
        (
            "darwin",
            False,
            False,
            "~/Library/Application Support/sqlfluff",
            ["~/.config/sqlfluff", "~/.config/my/special/path/sqlfluff"],
        ),
        # However, if XDG_CONFIG_HOME is set, and the path exists then that should
        # be resolved _ahead of_ the default MacOS config path (as demonstrated
        # by us not checking the presence of that path in the process).
        # https://github.com/sqlfluff/sqlfluff/issues/889
        (
            "darwin",
            True,
            False,
            "~/.config/my/special/path/sqlfluff",
            ["~/.config/sqlfluff", "~/.config/my/special/path/sqlfluff"],
        ),
    ],
)
def test__config__get_user_config_dir_path(
    mock_listdir,
    mock_path_exists,
    mock_xdg_home,
    sys_platform,
    xdg_exists,
    default_exists,
    resolved_config_path,
    paths_checked,
):
    """Test loading config from user appdir."""
    xdg_home = os.environ.get("XDG_CONFIG_HOME")
    assert xdg_home, "XDG HOME should be set by the mock. Something has gone wrong."
    xdg_config_path = xdg_home + "/sqlfluff"

    def path_exists(check_path):
        """Patch for os.path.exists which depends on test parameters.

        Returns:
            True, unless `default_exists` is `False` and the path passed to
            the function is the default config path, or unless `xdg_exists`
            is `False` and the path passed is the XDG config path.
        """
        resolved_path = os.path.expanduser(check_path)
        if (
            resolved_path == os.path.expanduser("~/.config/sqlfluff")
            and not default_exists
        ):
            return False
        if resolved_path == os.path.expanduser(xdg_config_path) and not xdg_exists:
            return False
        return True

    mock_path_exists.side_effect = path_exists

    # Get the config path as though we are on macOS.
    resolved_path = _get_user_config_dir_path(sys_platform)
    assert os.path.expanduser(resolved_path) == os.path.expanduser(resolved_config_path)
    mock_path_exists.assert_has_calls(
        [call(os.path.expanduser(path)) for path in paths_checked]
    )


@patch("os.path.exists")
@patch("sqlfluff.core.config.loader.load_config_at_path")
def test__config__load_user_appdir_config(mock_load_config, mock_path_exists):
    """Test _load_user_appdir_config.

    NOTE: We mock `load_config_at_path()` so we can be really focussed with this test
    and also not need to actually interact with local home directories.
    """
    mock_load_config.side_effect = lambda x: {}
    mock_path_exists.side_effect = lambda x: True
    _load_user_appdir_config()
    # It will check that the default config path exists...
    mock_path_exists.assert_has_calls([call(os.path.expanduser("~/.config/sqlfluff"))])
    # ...and assuming it does, it will try and load config files at that path.
    mock_load_config.assert_has_calls([call(os.path.expanduser("~/.config/sqlfluff"))])


def test__config__toml_list_config():
    """Test Parsing TOML list of values."""
    loaded_config = load_config_file(
        os.path.join("test", "fixtures", "config", "toml"),
        "pyproject.toml",
    )
    loaded_config["core"]["dialect"] = "ansi"
    cfg = FluffConfig(loaded_config)

    # Verify we can later retrieve the config values.
    assert cfg.get("dialect") == "ansi"
    assert cfg.get("rules") == ["LT03", "LT09"]


@pytest.mark.parametrize("templater", ["jinja", "python", "dbt"])
def test__config__toml_nested_template_context(tmp_path, templater):
    """TOML context arrays retain their nested objects and scalar types."""
    (tmp_path / "pyproject.toml").write_text(
        '[tool.sqlfluff.core]\ndialect = "ansi"\nrules = [1, 2]\n'
        f"[tool.sqlfluff.templater.{templater}]\n"
        "ordinary_list = [1, 2]\n"
        f"[tool.sqlfluff.templater.{templater}.context]\n"
        'bundle = {metrics = [{name = "count", enabled = true, weight = 2}]}\n'
        'values = [1, "123", true, [2, 3], {name = "nested"}]\n',
        encoding="utf-8",
    )
    loaded = load_config_file(str(tmp_path), "pyproject.toml")
    context = loaded["templater"][templater]["context"]
    assert context["bundle"] == {
        "metrics": [{"name": "count", "enabled": True, "weight": 2}]
    }
    assert context["values"] == [1, "123", True, [2, 3], {"name": "nested"}]
    assert loaded["core"]["rules"] == ["1", "2"]
    assert loaded["templater"][templater]["ordinary_list"] == ["1", "2"]
    # Context dictionaries must remain mergeable across config files.
    merged = nested_combine(
        loaded, {"templater": {templater: {"context": {"bundle": {"extra": "kept"}}}}}
    )
    merged_context = merged["templater"][templater]["context"]
    assert merged_context["bundle"] == {**context["bundle"], "extra": "kept"}


@pytest.mark.parametrize(
    "renderer,sql",
    [
        (
            JinjaTemplater(),
            "SELECT {% for m in bundle.selected_metrics %}"
            "{{ m.definition }} AS {{ m.name }}{% endfor %}",
        ),
        (
            PythonTemplater(),
            "SELECT {bundle[selected_metrics][0][definition]} "
            "AS {bundle[selected_metrics][0][name]}",
        ),
    ],
    ids=["jinja", "python"],
)
def test__config__toml_ini_context_equivalence(tmp_path, renderer, sql):
    """Both forms of the issue's config yield the same context and SQL."""
    bundle = {
        "safe_name": "test_metric",
        "base_sql": "select 1",
        "join_key": "user_id",
        "selected_metrics": [{"name": "logged_days", "definition": "COUNT(*)"}],
    }
    (tmp_path / ".sqlfluff").write_text(
        f"[sqlfluff]\ntemplater = {renderer.name}\ndialect = snowflake\n"
        f"[sqlfluff:templater:{renderer.name}:context]\nbundle = {bundle!r}\n",
        encoding="utf-8",
    )
    (tmp_path / "pyproject.toml").write_text(
        f'[tool.sqlfluff.core]\ntemplater = "{renderer.name}"\ndialect = "snowflake"\n'
        f"[tool.sqlfluff.templater.{renderer.name}.context]\n"
        "bundle = {safe_name = 'test_metric', base_sql = 'select 1', "
        "join_key = 'user_id', selected_metrics = "
        "[{name = 'logged_days', definition = 'COUNT(*)'}]}\n",
        encoding="utf-8",
    )
    contexts = []
    for filename in (".sqlfluff", "pyproject.toml"):
        cfg = FluffConfig(load_config_file(str(tmp_path), filename))
        contexts.append(renderer.get_context("test.sql", cfg))
        rendered, violations = renderer.process(
            in_str=sql, fname="test.sql", config=cfg
        )
        assert not violations
        assert rendered.templated_str == "SELECT COUNT(*) AS logged_days"
    assert contexts[0] == contexts[1]
    assert contexts[0]["bundle"] == bundle


@pytest.mark.parametrize("templater", ["jinja", "python", "dbt"])
@pytest.mark.parametrize(
    "literal,expected",
    [
        ("2026-09-12", "2026-09-12"),
        ("12:34:56", "12:34:56"),
        ("2026-09-12T12:34:56", "2026-09-12 12:34:56"),
        ("2026-09-12T12:34:56Z", "2026-09-12 12:34:56+00:00"),
    ],
)
def test__config__toml_context_temporal_values(tmp_path, templater, literal, expected):
    """Temporal values normalize identically inside and outside context arrays."""
    (tmp_path / "pyproject.toml").write_text(
        f"[tool.sqlfluff.templater.{templater}.context]\n"
        f"scalar = {literal}\n"
        f"values = [{literal}, [{literal}], {{value = {literal}}}]\n"
        f"bundle = {{values = [{literal}]}}\n",
        encoding="utf-8",
    )
    loaded = load_config_file(str(tmp_path), "pyproject.toml")
    context = loaded["templater"][templater]["context"]
    assert context["scalar"] == expected
    assert context["values"] == [expected, [expected], {"value": expected}]
    assert context["bundle"] == {"values": [expected]}


def test__config__load_toml_invalid_syntax(tmp_path):
    """Invalid TOML should raise a SQLFluff user error with location info."""
    pyproject_path = tmp_path / "pyproject.toml"
    invalid_toml = '[tool.sqlfluff.core]\ndialect = "ansi"\nrules = [1,,2]\n'
    pyproject_path.write_text(invalid_toml, encoding="utf-8")

    try:
        with pytest.raises(SQLFluffUserError) as exc_info:
            load_config_file(str(tmp_path), "pyproject.toml")
    finally:
        clear_config_caches()
        pyproject_path.unlink(missing_ok=True)

    try:
        tomllib.loads(invalid_toml)
    except tomllib.TOMLDecodeError as err:
        raw_err = str(err)
        expected_line = getattr(err, "lineno", None)
        expected_column = getattr(err, "colno", None)
        if expected_line is None or expected_column is None:
            location_match = re.search(
                r"at line (?P<line>\d+), column (?P<column>\d+)",
                raw_err,
            )
            if location_match:
                expected_line = int(location_match.group("line"))
                expected_column = int(location_match.group("column"))
        # Strip the trailing " (at line …, column …)" to get the bare message,
        # matching what _format_toml_parse_error produces.
        expected_message = re.sub(r" \(at line \d+, column \d+\)$", "", raw_err)
    else:  # pragma: no cover
        raise AssertionError("Expected invalid TOML to fail parsing.")

    assert expected_line is not None
    assert expected_column is not None

    message = str(exc_info.value)
    assert str(pyproject_path).replace("\\", "/") in message.replace("\\", "/")
    assert "Failed to parse TOML config file" in message
    assert expected_message in message
    assert f"line {expected_line}" in message
    assert f"column {expected_column}" in message
    assert "UTF-8 BOM" not in message


def test__config__load_ini_invalid_syntax(tmp_path):
    """Invalid INI should raise a SQLFluff user error with the file path.

    https://github.com/sqlfluff/sqlfluff/issues/9067
    """
    sqlfluff_path = tmp_path / ".sqlfluff"
    sqlfluff_path.write_text("[sqlfluff\ndialect = ansi\n", encoding="utf-8")

    try:
        with pytest.raises(SQLFluffUserError) as exc_info:
            load_config_file(str(tmp_path), ".sqlfluff")
    finally:
        clear_config_caches()
        sqlfluff_path.unlink(missing_ok=True)

    message = str(exc_info.value)
    assert str(sqlfluff_path).replace("\\", "/") in message.replace("\\", "/")
    assert "Failed to parse INI config file" in message


def test__config__load_toml_utf8_bom_hint(tmp_path):
    """A UTF-8 BOM should surface a targeted configuration hint."""
    pyproject_path = tmp_path / "pyproject.toml"
    pyproject_path.write_text(
        '\ufeff[tool.sqlfluff.core]\ndialect = "ansi"\n',
        encoding="utf-8",
    )

    try:
        with pytest.raises(SQLFluffUserError) as exc_info:
            load_config_file(str(tmp_path), "pyproject.toml")
    finally:
        clear_config_caches()
        pyproject_path.unlink(missing_ok=True)

    message = str(exc_info.value)
    assert str(pyproject_path).replace("\\", "/") in message.replace("\\", "/")
    assert "UTF-8 BOM" in message
    assert "UTF-8 without BOM" in message
    assert "line 1" in message
    assert "column 1" in message


def test__config__load_toml_non_table_rules(tmp_path):
    """A `rules` value that isn't a table should raise a SQLFluffUserError.

    Regression test: a `pyproject.toml` with `rules` set directly under
    `[tool.sqlfluff]` (mirroring the `.sqlfluff` ini `rules = all` syntax,
    rather than the required `[tool.sqlfluff.rules.<rule_name>]` tables)
    used to raise a bare, uncaught ``AssertionError`` instead of the
    ``SQLFluffUserError`` every other malformed config case produces.
    """
    pyproject_path = tmp_path / "pyproject.toml"
    pyproject_path.write_text(
        '[tool.sqlfluff]\ndialect = "ansi"\nrules = "all"\n',
        encoding="utf-8",
    )

    try:
        with pytest.raises(SQLFluffUserError) as exc_info:
            load_config_file(str(tmp_path), "pyproject.toml")
    finally:
        clear_config_caches()
        pyproject_path.unlink(missing_ok=True)

    message = str(exc_info.value)
    assert str(pyproject_path).replace("\\", "/") in message.replace("\\", "/")
    assert "invalid `rules` value" in message
    assert "'all'" in message


def test__config__format_toml_parse_error_regex_location() -> None:
    """Regex fallback should extract location from the raw decode message."""

    class _DummyTomlError(Exception):
        def __str__(self) -> str:
            return "Invalid value (at line 3, column 12)"

    message = _format_toml_parse_error(
        "pyproject.toml",
        "[tool.sqlfluff.core]\nrules=[1,,2]\n",
        _DummyTomlError(),  # type: ignore[arg-type]
    )
    assert "Invalid value" in message
    assert "line 3" in message
    assert "column 12" in message


def test__config__format_toml_parse_error_line_only_location() -> None:
    """Line-only location should still be included in parse error output."""

    class _DummyTomlError(Exception):
        msg = "Invalid value"
        lineno = 7
        colno = None

        def __str__(self) -> str:
            return self.msg

    message = _format_toml_parse_error(
        "pyproject.toml",
        "[tool.sqlfluff.core]\n",
        _DummyTomlError(),  # type: ignore[arg-type]
    )
    assert "Invalid value" in message
    assert "line 7" in message
    assert "column" not in message


def test__config__extends_ini_relative_and_override(tmp_path, monkeypatch) -> None:
    """A child .sqlfluff inherits from a relative base config and overrides it."""
    shared_dir = tmp_path / "shared"
    project_dir = tmp_path / "project"
    shared_dir.mkdir()
    project_dir.mkdir()

    (shared_dir / "base.sqlfluff").write_text(
        "[sqlfluff]\ndialect = duckdb\nrules = LT01,CP01\n"
        "[sqlfluff:rules:capitalisation.keywords]\ncapitalisation_policy = upper\n",
        encoding="utf-8",
    )
    (project_dir / ".sqlfluff").write_text(
        "[sqlfluff]\nextends = ../shared/base.sqlfluff\nrules = LT01\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr("sqlfluff.core.config.loader._load_user_appdir_config", dict)
    monkeypatch.chdir(project_dir)

    try:
        cfg = load_config_up_to_path(str(project_dir))
    finally:
        clear_config_caches()

    assert cfg == {
        "core": {"dialect": "duckdb", "rules": "LT01"},
        "rules": {"capitalisation.keywords": {"capitalisation_policy": "upper"}},
    }


def test__config__extends_pyproject_toml_and_list_order(tmp_path) -> None:
    """pyproject.toml [tool.sqlfluff] extends supports ordered list + overrides."""
    (tmp_path / "base_one.sqlfluff").write_text(
        "[sqlfluff]\ndialect = ansi\nmax_line_length = 80\n",
        encoding="utf-8",
    )
    (tmp_path / "base_two.sqlfluff").write_text(
        "[sqlfluff]\ndialect = postgres\ntab_space_size = 2\n",
        encoding="utf-8",
    )
    (tmp_path / "pyproject.toml").write_text(
        '[tool.sqlfluff]\nextends = ["base_one.sqlfluff", "base_two.sqlfluff"]\n'
        "[tool.sqlfluff.core]\ntab_space_size = 4\n",
        encoding="utf-8",
    )

    try:
        cfg = load_config_at_path(str(tmp_path))
    finally:
        clear_config_caches()

    assert cfg == {
        "core": {
            "dialect": "postgres",
            "max_line_length": 80,
            "tab_space_size": 4,
        }
    }


def test__config__extends_chained_and_diamond(tmp_path) -> None:
    """Chained and diamond extends graphs resolve without false cycle errors."""
    (tmp_path / "root.sqlfluff").write_text(
        "[sqlfluff]\ndialect = ansi\nmax_line_length = 100\n",
        encoding="utf-8",
    )
    (tmp_path / "left.sqlfluff").write_text(
        "[sqlfluff]\nextends = root.sqlfluff\ntab_space_size = 2\n",
        encoding="utf-8",
    )
    (tmp_path / "right.sqlfluff").write_text(
        "[sqlfluff]\nextends = root.sqlfluff\ntab_space_size = 4\n",
        encoding="utf-8",
    )
    (tmp_path / ".sqlfluff").write_text(
        "[sqlfluff]\nextends = left.sqlfluff, right.sqlfluff\n",
        encoding="utf-8",
    )

    try:
        cfg = load_config_at_path(str(tmp_path))
    finally:
        clear_config_caches()

    assert cfg == {
        "core": {
            "dialect": "ansi",
            "max_line_length": 100,
            "tab_space_size": 4,
        }
    }


def test__config__extends_extra_config(tmp_path) -> None:
    """--config / extra_config_path also resolves extends relative to itself."""
    base_dir = tmp_path / "shared"
    base_dir.mkdir()
    (base_dir / "base.sqlfluff").write_text(
        "[sqlfluff]\ndialect = sqlite\n", encoding="utf-8"
    )
    extra_path = tmp_path / "extra.sqlfluff"
    extra_path.write_text(
        "[sqlfluff]\nextends = shared/base.sqlfluff\nmax_line_length = 120\n",
        encoding="utf-8",
    )
    work_dir = tmp_path / "work"
    work_dir.mkdir()

    try:
        cfg = load_config_up_to_path(
            str(work_dir),
            extra_config_path=str(extra_path),
            ignore_local_config=True,
        )
    finally:
        clear_config_caches()

    assert cfg == {"core": {"dialect": "sqlite", "max_line_length": 120}}


def test__config__extends_none_and_invalid_values(tmp_path) -> None:
    """`extends = none` is a no-op; malformed or duplicate values raise."""
    none_dir = tmp_path / "none_val"
    none_dir.mkdir()
    (none_dir / ".sqlfluff").write_text(
        "[sqlfluff]\nextends = none\ndialect = ansi\n", encoding="utf-8"
    )

    bool_dir = tmp_path / "bool_val"
    bool_dir.mkdir()
    (bool_dir / ".sqlfluff").write_text(
        "[sqlfluff]\nextends = true\n", encoding="utf-8"
    )

    int_dir = tmp_path / "int_val"
    int_dir.mkdir()
    (int_dir / ".sqlfluff").write_text("[sqlfluff]\nextends = 123\n", encoding="utf-8")

    empty_list_dir = tmp_path / "empty_list_item"
    empty_list_dir.mkdir()
    (empty_list_dir / "pyproject.toml").write_text(
        '[tool.sqlfluff]\nextends = [""]\n', encoding="utf-8"
    )

    int_list_dir = tmp_path / "int_list_item"
    int_list_dir.mkdir()
    (int_list_dir / "pyproject.toml").write_text(
        "[tool.sqlfluff]\nextends = [123]\n", encoding="utf-8"
    )

    bool_list_dir = tmp_path / "bool_list_item"
    bool_list_dir.mkdir()
    (bool_list_dir / "pyproject.toml").write_text(
        "[tool.sqlfluff.core]\nextends = [true]\n", encoding="utf-8"
    )

    dual_dir = tmp_path / "dual_toml"
    dual_dir.mkdir()
    (dual_dir / "pyproject.toml").write_text(
        '[tool.sqlfluff]\nextends = "a.sqlfluff"\n'
        '[tool.sqlfluff.core]\nextends = "b.sqlfluff"\n',
        encoding="utf-8",
    )

    try:
        assert load_config_at_path(str(none_dir)) == {"core": {"dialect": "ansi"}}
        with pytest.raises(SQLFluffUserError, match="invalid `extends` value"):
            load_config_at_path(str(bool_dir))
        with pytest.raises(SQLFluffUserError, match="invalid `extends` value"):
            load_config_at_path(str(int_dir))
        with pytest.raises(SQLFluffUserError, match="invalid `extends` entry"):
            load_config_at_path(str(empty_list_dir))
        with pytest.raises(SQLFluffUserError, match="invalid `extends` entry"):
            load_config_at_path(str(int_list_dir))
        with pytest.raises(SQLFluffUserError, match="invalid `extends` entry"):
            load_config_at_path(str(bool_list_dir))
        with pytest.raises(SQLFluffUserError, match="specify it in one place only"):
            load_config_at_path(str(dual_dir))
    finally:
        clear_config_caches()


def test__config__extends_cycle_detected(tmp_path) -> None:
    """Circular extends references fail with a clear SQLFluffUserError."""
    (tmp_path / "a.sqlfluff").write_text(
        "[sqlfluff]\nextends = b.sqlfluff\n", encoding="utf-8"
    )
    (tmp_path / "b.sqlfluff").write_text(
        "[sqlfluff]\nextends = a.sqlfluff\n", encoding="utf-8"
    )
    (tmp_path / ".sqlfluff").write_text(
        "[sqlfluff]\nextends = a.sqlfluff\n", encoding="utf-8"
    )

    try:
        with pytest.raises(SQLFluffUserError, match="Circular `extends`"):
            load_config_at_path(str(tmp_path))
    finally:
        clear_config_caches()


def test__config__extends_missing_or_directory_errors(tmp_path) -> None:
    """Missing extended files and directories raise SQLFluffUserError."""
    missing_dir = tmp_path / "missing"
    missing_dir.mkdir()
    (missing_dir / ".sqlfluff").write_text(
        "[sqlfluff]\nextends = nope.sqlfluff\n", encoding="utf-8"
    )

    dir_case = tmp_path / "dircase"
    (dir_case / "subdir").mkdir(parents=True)
    (dir_case / ".sqlfluff").write_text(
        "[sqlfluff]\nextends = subdir\n", encoding="utf-8"
    )

    try:
        with pytest.raises(SQLFluffUserError, match="does not exist"):
            load_config_at_path(str(missing_dir))
        with pytest.raises(SQLFluffUserError, match="is a directory"):
            load_config_at_path(str(dir_case))
    finally:
        clear_config_caches()
