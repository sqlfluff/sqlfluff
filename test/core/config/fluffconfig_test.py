"""Tests for the configuration routines."""

import logging
import os
import sys

import pytest

import sqlfluff
from sqlfluff.core import FluffConfig, Linter
from sqlfluff.core.dialects import dialect_selector
from sqlfluff.core.errors import SQLFluffUserError
from sqlfluff.core.templaters import (
    JinjaTemplater,
    PlaceholderTemplater,
    PythonTemplater,
    RawTemplater,
)
from sqlfluff.utils.testing.logging import fluff_log_catcher

config_b = {
    "core": {"rules": "LT03", "dialect": "ansi"},
    "layout": {
        "type": {"comma": {"line_position": "trailing", "spacing_before": "touch"}}
    },
}

config_c = {
    "core": {"rules": "LT03", "dialect": "ansi"},
    # NOTE:
    # - NOT_A_RULE doesn't match anything.
    # - L001 is an alias, but no longer a rule.
    # - layout is a group and but doesn't match any individual rule.
    "rules": {
        "NOT_A_RULE": {"foo": "bar"},
        "L001": {"foo": "bar"},
        "layout": {"foo": "bar"},
    },
}


def test__config__from_strings():
    """Test loading config from multiple strings."""
    strings = [
        "[sqlfluff]\ndialect=mysql\ntesting_val=foobar",
        "[sqlfluff]\ndialect=postgres\ntesting_val2=bar",
        "[sqlfluff]\ndialect=mysql\ntesting_val=foo",
    ]
    cfg = FluffConfig.from_strings(*strings)
    assert cfg.get("dialect") == "mysql"
    assert cfg.get("testing_val2") == "bar"
    assert cfg.get("testing_val") == "foo"


def test__config__nested_config_tests():
    """Test linting with overridden config in nested paths.

    This looks like a linter test but it's actually a config
    test.
    """
    lntr = Linter(
        # Exclude CP02 in overrides (similar to cli --exclude-rules)
        config=FluffConfig(overrides=dict(exclude_rules="CP02", dialect="ansi"))
    )
    lnt = lntr.lint_path("test/fixtures/config/inheritance_b")
    violations = lnt.check_tuples_by_path()
    for k in violations:
        if k.endswith("nested\\example.sql"):
            # CP01 is enabled in the .sqlfluff file and not excluded.
            assert ("CP01", 1, 4) in violations[k]
            # LT02 is enabled in the .sqlfluff file and not excluded.
            assert ("LT02", 1, 1) in violations[k]
            # CP02 is enabled in the .sqlfluff file but excluded by the
            # override above.
            assert "CP02" not in [c[0] for c in violations[k]]
        elif k.endswith("inheritance_b\\example.sql"):
            # CP01 is enabled because while disabled in the tox.ini file,
            # the exclude-rules option is overridden by the override above
            # which effectively sets the exclude to CP02 and in effect
            # re-enables CP01.
            # This may seem counter-intuitive but is in line with current
            # documentation on how to use `rules` and `exclude-rules`.
            # https://docs.sqlfluff.com/en/latest/perma/rule_disabling.html
            assert ("CP01", 1, 4) in violations[k]
            # CP02 is disabled because of the override above.
            assert "CP02" not in [c[0] for c in violations[k]]
            # LT02 is disabled because it is not in the `rules` of tox.ini
            assert "LT02" not in [c[0] for c in violations[k]]


@pytest.mark.parametrize(
    "templater_name,templater_class,raises_error",
    [
        ("raw", RawTemplater, False),
        ("jinja", JinjaTemplater, False),
        ("python", PythonTemplater, False),
        ("placeholder", PlaceholderTemplater, False),
        ("afefhlsakufe", None, True),
        ("", None, True),
    ],
)
def test__config__templater_selection(templater_name, templater_class, raises_error):
    """Test template selection by name."""
    if raises_error:
        with pytest.raises(SQLFluffUserError):
            FluffConfig(overrides={"dialect": "ansi", "templater": templater_name})
    else:
        cfg = FluffConfig(overrides={"dialect": "ansi", "templater": templater_name})
        assert cfg.get_templater().__class__ is templater_class
        assert cfg._configs["core"]["templater_obj"].__class__ is templater_class


def test__config__glob_exclude_config_tests():
    """Test linting with a glob pattern in exclude_rules.

    This looks like a linter test but it's actually a config
    test.
    """
    lntr = Linter(config=FluffConfig.from_path("test/fixtures/config/glob_exclude"))
    lnt = lntr.lint_path("test/fixtures/config/glob_exclude/test.sql")
    violations = lnt.check_tuples_by_path()
    for k in violations:
        assert ("AM04", 12, 8) in violations[k]
        assert "RF02" not in [c[0] for c in violations[k]]
        assert "LT13" not in [c[0] for c in violations[k]]
        assert "AM05" not in [c[0] for c in violations[k]]
        assert "CV06" not in [c[0] for c in violations[k]]


def test__config__glob_include_config_tests():
    """Test linting with a glob pattern in rules.

    This looks like a linter test but it's actually a config
    test.
    """
    lntr = Linter(config=FluffConfig.from_path("test/fixtures/config/glob_include"))
    lnt = lntr.lint_path("test/fixtures/config/glob_include/test.sql")
    violations = lnt.check_tuples_by_path()
    for k in violations:
        assert ("LT13", 1, 1) in violations[k]
        assert ("AM05", 14, 1) in violations[k]
        assert ("CV06", 14, 9) in violations[k]
        assert ("RF02", 12, 8) in violations[k]
        assert "AM04" not in [c[0] for c in violations[k]]


def test__config__rules_set_to_none():
    """Test linting when rules are set to 'None'.

    Ensure that all rules are still run.
    """
    lntr = Linter(
        config=FluffConfig.from_path("test/fixtures/config/rules_set_to_none")
    )
    lnt = lntr.lint_path("test/fixtures/config/rules_set_to_none/test.sql")
    violations = lnt.check_tuples_by_path()
    for k in violations:
        assert ("LT13", 1, 1) in violations[k]
        assert ("AM04", 12, 8) in violations[k]
        assert ("CP01", 12, 10) in violations[k]


def test__config__rules_group_with_exclude():
    """Test linting when a rules group is selected and rules are excluded."""
    lntr = Linter(
        config=FluffConfig.from_path("test/fixtures/config/rules_group_with_exclude")
    )
    lnt = lntr.lint_path("test/fixtures/config/rules_group_with_exclude/test.sql")
    violations = lnt.check_tuples_by_path()
    for k in violations:
        assert ("CP01", 15, 1) in violations[k]
        assert "LT04" not in [c[0] for c in violations[k]]


def test__config__get_section():
    """Test FluffConfig.get_section method."""
    cfg = FluffConfig(config_b)

    assert cfg.get_section("core").get("rules", None) == "LT03"
    assert cfg.get_section(["layout", "type", "comma"]) == {
        "line_position": "trailing",
        "spacing_before": "touch",
    }
    assert cfg.get_section("non_existent") is None


def test__config__get():
    """Test FluffConfig.get method."""
    cfg = FluffConfig(config_b)

    assert cfg.get("rules") == "LT03"
    assert cfg.get("rulez") is None
    assert cfg.get("rulez", section="core", default=123) == 123
    assert (
        cfg.get("line_position", section=["layout", "type", "comma"], default=None)
        == "trailing"
    )
    assert (
        cfg.get("line_position", section=["layout", "type", "ASDFSDG007"], default=None)
        is None
    )


def test__config__from_kwargs():
    """Test from_kwargs method of FluffConfig."""
    # Instantiate config object.
    cfg = FluffConfig.from_kwargs(
        dialect="snowflake",
        rules=["LT01", "LT02"],
        exclude_rules=["CP01", "AL01"],
    )

    # Verify we can later retrieve the config values.
    assert cfg.get("dialect") == "snowflake"
    assert cfg.get("rules") == "LT01,LT02"
    assert cfg.get("exclude_rules") == "CP01,AL01"


def test__config__from_string():
    """Test from_string method of FluffConfig."""
    with open(
        os.path.join("test", "fixtures", "config", "inheritance_a", ".sqlfluff")
    ) as f:
        config_string = f.read()
    cfg = FluffConfig.from_string(config_string)
    # Verify we can later retrieve the config values.
    assert cfg.get("testing_val") == "foobar"
    assert cfg.get("dialect") == "mysql"


def test__config__deprecated_max_line_length_is_applied():
    """A deprecated `sqlfluff:rules:max_line_length` should still take effect."""
    cfg = FluffConfig.from_string(
        "[sqlfluff]\ndialect = ansi\n\n[sqlfluff:rules]\nmax_line_length = 30\n"
    )
    assert cfg.get("max_line_length") == 30


def test__config_missing_dialect():
    """Verify an exception is thrown if no dialect was specified."""
    with pytest.raises(SQLFluffUserError) as e:
        FluffConfig.from_kwargs()
    assert "must configure a dialect" in str(e.value)


def test__config__dialect_obj_shared():
    """Configs with the same dialect share one expanded dialect object."""
    ansi_a = FluffConfig(overrides={"dialect": "ansi"})
    ansi_b = FluffConfig(overrides={"dialect": "ansi"})
    postgres = FluffConfig(overrides={"dialect": "postgres"})
    assert ansi_a.get("dialect_obj") is ansi_b.get("dialect_obj")
    assert ansi_a.get("dialect_obj") is not postgres.get("dialect_obj")
    assert ansi_a.get("dialect_obj").name == "ansi"
    assert postgres.get("dialect_obj").name == "postgres"
    # An inline dialect change switches to the other shared object.
    ansi_a.process_inline_config("-- sqlfluff:dialect:postgres", "test.sql")
    assert ansi_a.get("dialect_obj") is postgres.get("dialect_obj")
    # Copies share it too.
    assert ansi_b.copy().get("dialect_obj") is ansi_b.get("dialect_obj")
    # The public `dialect_selector` still returns a fresh dialect each call.
    assert dialect_selector("ansi") is not ansi_b.get("dialect_obj")


@pytest.mark.parametrize(
    "dialect,expected_error",
    [("not_a_dialect", KeyError), ("spark3", SQLFluffUserError)],
)
def test__config__dialect_errors_not_cached(dialect, expected_error):
    """Failures are not cached, so unknown and legacy dialects raise every time."""
    for _ in range(2):
        with pytest.raises(expected_error):
            FluffConfig(overrides={"dialect": dialect})


def test__config__validate_configs_indirect():
    """Test _validate_configs method of FluffConfig indirectly."""
    # Instantiate config object.
    with pytest.raises(SQLFluffUserError):
        FluffConfig(
            configs={
                "core": {"dialect": "ansi"},
                # This is a known removed value.
                "rules": {"L003": {"lint_templated_tokens": True}},
            }
        )


def test__config__invalid_prefer_quoted_keyword_style():
    """Invalid RF06 quote-style config should raise a user-facing error."""
    config = FluffConfig(
        configs={
            "core": {"dialect": "sqlite"},
            "rules": {
                "references.quoting": {"prefer_quoted_keyword_style": "square_brackets"}
            },
        }
    )

    with pytest.raises(SQLFluffUserError) as exc_info:
        Linter(config=config).get_rulepack()

    assert "prefer_quoted_keyword_style" in str(exc_info.value)
    assert "square_brackets" in str(exc_info.value)
    assert "double_quotes" in str(exc_info.value)
    assert "backticks" in str(exc_info.value)


def test__config__unset_max_alias_length():
    """An unset AL06 length config should not raise an error.

    The option validates against `range(1000)`, which does not contain `None`.
    """
    config = FluffConfig(
        configs={
            "core": {"dialect": "ansi"},
            "rules": {"aliasing.length": {"max_alias_length": None}},
        }
    )

    rule_pack = Linter(config=config).get_rulepack()

    (al06,) = [rule for rule in rule_pack.rules if rule.code == "AL06"]
    assert al06.max_alias_length is None


def test__config__invalid_max_alias_length():
    """Out of range AL06 length config should raise a user-facing error."""
    config = FluffConfig(
        configs={
            "core": {"dialect": "ansi"},
            "rules": {"aliasing.length": {"max_alias_length": 1000}},
        }
    )

    with pytest.raises(SQLFluffUserError) as exc_info:
        Linter(config=config).get_rulepack()

    assert "max_alias_length" in str(exc_info.value)
    assert "Invalid option '1000'" in str(exc_info.value)


@pytest.mark.parametrize(
    "raw_sql",
    [
        (
            # "types" not "type"
            "-- sqlfluff:layout:types:comma:line_position:leading\nSELECT 1"
        ),
        (
            # Unsupported layout config length
            "-- sqlfluff:layout:foo:bar\nSELECT 1"
        ),
        (
            # Unsupported layout config length
            "-- sqlfluff:layout:type:comma:bar\nSELECT 1"
        ),
        (
            # Unsupported layout config key ("foo")
            "-- sqlfluff:layout:type:comma:foo:bar\nSELECT 1"
        ),
        (
            # Unsupported layout config key ("foo") [no space]
            "--sqlfluff:layout:type:comma:foo:bar\nSELECT 1"
        ),
    ],
)
def test__config__validate_configs_inline_layout(raw_sql):
    """Test _validate_configs method of FluffConfig when used on a file.

    This test covers both the validation of inline config
    directives but also the validation of layout configs.
    """
    # Instantiate config object.
    cfg = FluffConfig(configs={"core": {"dialect": "ansi"}})

    # Try to process an invalid inline config. Make sure we get an error.
    with pytest.raises(SQLFluffUserError):
        cfg.process_raw_file_for_config(raw_sql, "test.sql")


def test__config__warn_unknown_rule():
    """Test warnings when rules are unknown."""
    lntr = Linter(config=FluffConfig(config_c))

    with fluff_log_catcher(logging.WARNING, "sqlfluff.rules") as caplog:
        lntr.get_rulepack()

    # Check we get a warning on the unrecognised rule.
    assert (
        "Rule configuration contain a section for unexpected rule 'NOT_A_RULE'."
    ) in caplog.text
    # Check we get a warning for the deprecated rule.
    assert (
        "Rule configuration contain a section for unexpected rule 'L001'."
    ) in caplog.text
    # Check we get a hint for the matched rule.
    assert "match for rule LT01 with name 'layout.spacing'" in caplog.text
    # Check we get a warning for the group name.
    assert (
        "Rule configuration contain a section for unexpected rule 'layout'."
    ) in caplog.text
    # Check we get a hint for the matched rule group.
    # NOTE: We don't check the set explicitly because we can't assume ordering.
    assert ("The reference was found as a match for multiple rules: {") in caplog.text
    assert ("LT01") in caplog.text
    assert ("LT02") in caplog.text


def test__process_inline_config():
    """Test the processing of inline in-file configuration directives."""
    cfg = FluffConfig(config_b)
    assert cfg.get("rules") == "LT03"

    cfg.process_inline_config("-- sqlfluff:rules:LT02", "test.sql")
    assert cfg.get("rules") == "LT02"

    assert cfg.get("tab_space_size", section="indentation") == 4
    cfg.process_inline_config("-- sqlfluff:indentation:tab_space_size:20", "test.sql")
    assert cfg.get("tab_space_size", section="indentation") == 20

    assert cfg.get("dialect") == "ansi"
    assert cfg.get("dialect_obj").name == "ansi"
    cfg.process_inline_config("-- sqlfluff:dialect:postgres", "test.sql")
    assert cfg.get("dialect") == "postgres"
    assert cfg.get("dialect_obj").name == "postgres"

    assert cfg.get("rulez") is None
    cfg.process_inline_config("-- sqlfluff:rulez:LT06", "test.sql")
    assert cfg.get("rulez") == "LT06"

    # Check that Windows paths don't get mangled
    cfg.process_inline_config("-- sqlfluff:jinja:my_path:c:\\foo", "test.sql")
    assert cfg.get("my_path", section="jinja") == "c:\\foo"

    # Check that JSON objects are not mangled
    cfg.process_inline_config('-- sqlfluff:jinja:my_dict:{"k":"v"}', "test.sql")
    assert cfg.get("my_dict", section="jinja") == '{"k":"v"}'

    # Check that JSON arrays are not mangled
    cfg.process_inline_config('-- sqlfluff:jinja:my_dict:[{"k":"v"}]', "test.sql")
    assert cfg.get("my_dict", section="jinja") == '[{"k":"v"}]'


def test__process_inline_config__malformed_equals_syntax():
    """Malformed inline config using `=` syntax should warn, not crash."""
    cfg = FluffConfig(overrides={"dialect": "ansi"})
    with fluff_log_catcher(logging.WARNING, "sqlfluff.config") as caplog:
        # Should not raise IndexError
        cfg.process_inline_config("-- sqlfluff:disable=AM04", "test.sql")
    assert "Malformed inline config" in caplog.text


@pytest.mark.parametrize(
    "inline_line,section,key,initial_overrides,expected",
    [
        # Parser & linter DoS / resource limits
        ("-- sqlfluff:max_parse_depth:0", "core", "max_parse_depth", {}, 600),
        ("-- sqlfluff:core:max_parse_depth:0", "core", "max_parse_depth", {}, 600),
        ("-- sqlfluff:max_parse_nodes:0", "core", "max_parse_nodes", {}, 100000),
        ("-- sqlfluff:core:max_parse_nodes:0", "core", "max_parse_nodes", {}, 100000),
        ("-- sqlfluff:recursion_limit:99999", "core", "recursion_limit", {}, None),
        (
            "-- sqlfluff:rust_parser_max_iterations:0",
            "core",
            "rust_parser_max_iterations",
            {},
            3000000,
        ),
        (
            "-- sqlfluff:rust_parser_warn_threshold:0",
            "core",
            "rust_parser_warn_threshold",
            {},
            2000000,
        ),
        ("-- sqlfluff:runaway_limit:99999", "core", "runaway_limit", {}, 10),
        (
            "-- sqlfluff:large_file_skip_byte_limit:0",
            "core",
            "large_file_skip_byte_limit",
            {},
            20000,
        ),
        ("-- sqlfluff:processes:64", "core", "processes", {}, 1),
        # Invocation-level / code-loading / templater security settings
        (
            "-- sqlfluff:library_path:some_dir",
            "core",
            "library_path",
            {"library_path": None},
            None,
        ),
        (
            "-- sqlfluff:core:library_path:some_dir",
            "core",
            "library_path",
            {"library_path": "none"},
            "none",
        ),
        ("-- sqlfluff:templater:raw", "core", "templater", {}, "jinja"),
        (
            "-- sqlfluff:templater:jinja:library_path:some_dir",
            ("templater", "jinja"),
            "library_path",
            {},
            None,
        ),
        (
            "-- sqlfluff:templater:jinja:loader_search_path:some_dir",
            ("templater", "jinja"),
            "loader_search_path",
            {},
            None,
        ),
        (
            "-- sqlfluff:templater:jinja:load_macros_from_path:some_dir",
            ("templater", "jinja"),
            "load_macros_from_path",
            {},
            None,
        ),
        (
            "-- sqlfluff:templater:jinja:exclude_macros_from_path:some_dir",
            ("templater", "jinja"),
            "exclude_macros_from_path",
            {},
            None,
        ),
        (
            "-- sqlfluff:templater:jinja:apply_dbt_builtins:True",
            ("templater", "jinja"),
            "apply_dbt_builtins",
            {},
            False,
        ),
        (
            "-- sqlfluff:templater:dbt:profiles_dir:some_dir",
            ("templater", "dbt"),
            "profiles_dir",
            {},
            None,
        ),
        (
            "-- sqlfluff:templater:dbt:project_dir:some_dir",
            ("templater", "dbt"),
            "project_dir",
            {},
            None,
        ),
        (
            "-- sqlfluff:templater:dbt:target_path:some_dir",
            ("templater", "dbt"),
            "target_path",
            {},
            None,
        ),
        # Case-insensitive matching on restricted keys
        ("-- sqlfluff:MAX_PARSE_DEPTH:0", "core", "max_parse_depth", {}, 600),
    ],
)
def test__process_inline_config__disallowed_keys(
    inline_line, section, key, initial_overrides, expected
):
    """Security-sensitive and resource-limit keys cannot be set inline."""
    cfg = FluffConfig(overrides={"dialect": "ansi", **initial_overrides})
    if key == "apply_dbt_builtins":
        cfg.set_value(["templater", "jinja", "apply_dbt_builtins"], False)

    with fluff_log_catcher(logging.WARNING, "sqlfluff.config") as caplog:
        cfg.process_raw_file_for_config(f"{inline_line}\nSELECT 1\n", "test.sql")

    assert "Disallowed inline config directive" in caplog.text
    if isinstance(section, tuple):
        actual = cfg.get_section((*section, key))
    else:
        actual = cfg.get(key, section=section)
    assert actual == expected


@pytest.mark.parametrize(
    "raw_sql",
    [
        (
            "-- sqlfluff:max_line_length:25\n"
            "-- sqlfluff:rules:LT05,LT06\n"
            "-- sqlfluff:exclude_rules:LT01,LT02\n"
            "SELECT 1"
        )
    ],
)
def test__process_raw_file_for_config(raw_sql):
    """Test the processing of a file inline directives."""
    cfg = FluffConfig(config_b)

    # verify initial attributes based on the preloaded configuration
    assert cfg.get("max_line_length") == 80
    assert cfg.get("rules") == "LT03"
    assert cfg.get("exclude_rules") is None

    # internal list attributes should have corresponding exploded list values
    assert cfg.get("rule_allowlist") == ["LT03"]
    assert cfg.get("rule_denylist") == []

    cfg.process_raw_file_for_config(raw_sql, "test.sql")

    # verify overrides based on the file inline directives
    assert cfg.get("max_line_length") == 25
    assert cfg.get("rules") == "LT05,LT06"
    assert cfg.get("exclude_rules") == "LT01,LT02"

    # internal list attributes should have overridden exploded list values
    assert cfg.get("rule_allowlist") == ["LT05", "LT06"]
    assert cfg.get("rule_denylist") == ["LT01", "LT02"]


def test__api__immutable_config():
    """Tests that a config is not mutated when parsing."""
    config = FluffConfig.from_path(
        "test/fixtures/api/config_path_test/extra_configs/.sqlfluff"
    )
    assert config.get("dialect") == "ansi"
    sqlfluff.parse(
        "-- sqlfluff:dialect: postgres\nSELECT * FROM table1\n", config=config
    )
    assert config.get("dialect") == "ansi"


def test_resolve_path_glob_patterns(tmp_path):
    """Test that _resolve_path function supports glob patterns."""
    from sqlfluff.core.config.file import _resolve_path

    # Set up test directory structure
    macros_dir = tmp_path / "macros"
    macros_dir.mkdir()
    (macros_dir / "macro1.sql").touch()
    (macros_dir / "macro2.sql").touch()
    (macros_dir / "other.txt").touch()

    subdir = macros_dir / "subdirectory"
    subdir.mkdir()
    (subdir / "macro3.sql").touch()

    # Test glob patterns
    config_path = str(tmp_path / ".sqlfluff")

    # Test *.sql pattern
    sql_matches = _resolve_path(config_path, "macros/*.sql")
    assert len(sql_matches) == 2
    assert any("macro1.sql" in path for path in sql_matches)
    assert any("macro2.sql" in path for path in sql_matches)
    assert not any("other.txt" in path for path in sql_matches)

    # Test subdirectory pattern
    subdir_matches = _resolve_path(config_path, "macros/subdirectory/*.sql")
    assert len(subdir_matches) == 1
    assert any("macro3.sql" in path for path in subdir_matches)

    # Test * pattern (matches all)
    all_matches = _resolve_path(config_path, "macros/*")
    assert len(all_matches) == 4  # 2 sql + 1 txt + 1 subdirectory


def test_resolve_path_exact_files(tmp_path):
    """Test that _resolve_path works with exact file paths."""
    from sqlfluff.core.config.file import _resolve_path

    # Set up test directory
    macros_dir = tmp_path / "macros"
    macros_dir.mkdir()
    specific_file = macros_dir / "specific_macro.sql"
    specific_file.touch()

    # Test exact file path
    config_path = str(tmp_path / ".sqlfluff")
    matches = _resolve_path(config_path, "macros/specific_macro.sql")

    assert len(matches) == 1
    assert "specific_macro.sql" in matches[0]


def test_resolve_path_no_matches(tmp_path):
    """Test _resolve_path behavior when no files match."""
    from sqlfluff.core.config.file import _resolve_path

    # Set up empty directory
    empty_dir = tmp_path / "empty"
    empty_dir.mkdir()

    # Test no matches
    config_path = str(tmp_path / ".sqlfluff")
    matches = _resolve_path(config_path, "empty/*.sql")

    # Should return empty list when no matches
    assert len(matches) == 0


def test_resolve_path_directory_with_glob_characters(tmp_path):
    """Test that glob characters in the config directory are literal.

    Regression test for #8970: a project directory named e.g.
    ``project[1]`` was passed into the glob pattern, so ``[1]`` acted
    as a character class. Resolution then missed the real directory
    or, worse, matched an unrelated sibling such as ``project1``.
    """
    from sqlfluff.core.config.file import _resolve_path

    project_dir = tmp_path / "project[1]"
    macros_dir = project_dir / "macros"
    macros_dir.mkdir(parents=True)
    (macros_dir / "macro1.sql").touch()

    # A sibling that the unescaped pattern would wrongly match.
    sibling_macros = tmp_path / "project1" / "macros"
    sibling_macros.mkdir(parents=True)
    (sibling_macros / "sibling.sql").touch()

    config_path = str(project_dir / ".sqlfluff")

    # Exact paths resolve inside the literal directory.
    exact_matches = _resolve_path(config_path, "macros")
    assert exact_matches == [str(macros_dir)]

    # Wildcards in the configured value still act as patterns, and
    # only match inside the literal directory.
    wildcard_matches = _resolve_path(config_path, "macros/*.sql")
    assert wildcard_matches == [str(macros_dir / "macro1.sql")]


@pytest.mark.parametrize(
    "dirname,sibling",
    [
        # ``*`` and ``?`` are not valid in Windows folder names.
        pytest.param(
            "pro*ject",
            "project",
            marks=pytest.mark.skipif(
                sys.platform == "win32",
                reason="* is not valid in Windows folder names",
            ),
        ),
        pytest.param(
            "pro?ject",
            "proxject",
            marks=pytest.mark.skipif(
                sys.platform == "win32",
                reason="? is not valid in Windows folder names",
            ),
        ),
        ("project[1]", "project1"),
    ],
)
def test_resolve_path_directory_glob_characters_parametrized(
    tmp_path, dirname, sibling
):
    """Directories containing ``*``, ``?`` or ``[...]`` resolve literally."""
    from sqlfluff.core.config.file import _resolve_path

    project_dir = tmp_path / dirname
    macros_dir = project_dir / "macros"
    macros_dir.mkdir(parents=True)
    (macros_dir / "macro1.sql").touch()

    # A sibling that the directory name would wrongly match if it
    # were treated as a glob pattern rather than a literal path.
    sibling_macros = tmp_path / sibling / "macros"
    sibling_macros.mkdir(parents=True)
    (sibling_macros / "sibling.sql").touch()

    config_path = str(project_dir / ".sqlfluff")
    assert _resolve_path(config_path, "macros/*.sql") == [
        str(macros_dir / "macro1.sql")
    ]


def test_resolve_paths_in_config_directory_with_glob_characters(tmp_path):
    """Comma-separated paths resolve under a bracketed directory (#8970)."""
    from sqlfluff.core.config.file import _resolve_paths_in_config

    project_dir = tmp_path / "project[1]"
    macros_dir = project_dir / "macros"
    macros_dir.mkdir(parents=True)
    (macros_dir / "macro1.sql").touch()

    test_config = {
        "templater:jinja": {
            "load_macros_from_path": "macros",
        }
    }

    _resolve_paths_in_config(test_config, str(project_dir / ".sqlfluff"))

    resolved_path = test_config["templater:jinja"]["load_macros_from_path"]
    assert resolved_path == str(macros_dir)


def test_resolve_paths_in_config_comma_separated(tmp_path):
    """Test that _resolve_paths_in_config handles comma-separated glob patterns."""
    from sqlfluff.core.config.file import _resolve_paths_in_config

    # Set up test structure
    macros_dir = tmp_path / "macros"
    macros_dir.mkdir()
    (macros_dir / "macro1.sql").touch()
    (macros_dir / "macro2.sql").touch()

    subdir = macros_dir / "subdirectory"
    subdir.mkdir()
    (subdir / "macro3.sql").touch()

    # Test config processing
    test_config = {
        "templater:jinja": {
            "load_macros_from_path": "macros/*.sql, macros/subdirectory/*.sql",
        }
    }

    config_path = str(tmp_path / ".sqlfluff")
    _resolve_paths_in_config(test_config, config_path)

    # Check results
    resolved_path = test_config["templater:jinja"]["load_macros_from_path"]
    resolved_files = [f.strip() for f in resolved_path.split(",")]

    # Should have 3 files total
    assert len(resolved_files) == 3
    assert any("macro1.sql" in f for f in resolved_files)
    assert any("macro2.sql" in f for f in resolved_files)
    assert any("macro3.sql" in f for f in resolved_files)


def test_resolve_paths_in_config_no_matches_fallback(tmp_path):
    """Test that _resolve_paths_in_config falls back to original when no matches."""
    from sqlfluff.core.config.file import _resolve_paths_in_config

    # Set up empty directory
    empty_dir = tmp_path / "empty"
    empty_dir.mkdir()

    # Test config with no matches
    test_config = {
        "templater:jinja": {
            "load_macros_from_path": "empty/*.sql, nonexistent/*.sql",
        }
    }

    config_path = str(tmp_path / ".sqlfluff")
    _resolve_paths_in_config(test_config, config_path)

    # Should keep original pattern when no matches
    resolved_path = test_config["templater:jinja"]["load_macros_from_path"]
    assert resolved_path == "empty/*.sql, nonexistent/*.sql"


def test_resolve_paths_in_config_skips_jinja_context(tmp_path):
    """Test that _resolve_paths_in_config leaves the jinja context alone.

    Values in the jinja context are arbitrary user data, so the `_path`/`_dir`
    suffix heuristics must not be applied to them. The inline config route
    already guarantees this (see the `my_path` case in
    test_process_inline_config), and the file route should match it.
    """
    from sqlfluff.core.config.file import _resolve_paths_in_config

    (tmp_path / "data").mkdir()

    test_config = {
        "templater": {
            "jinja": {
                "context": {
                    "tbl_path": "data",
                    "is_dir": True,
                },
            },
        },
    }

    _resolve_paths_in_config(test_config, str(tmp_path / ".sqlfluff"))

    context = test_config["templater"]["jinja"]["context"]
    assert context["tbl_path"] == "data"
    assert context["is_dir"] is True
