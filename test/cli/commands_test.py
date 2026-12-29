"""The Test file for CLI (General)."""

import json
import logging
import os
import pathlib
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import textwrap
from unittest.mock import MagicMock, patch

# Testing libraries
import pytest
import yaml
from click.testing import CliRunner

# We import the library directly here to get the version
import sqlfluff
from sqlfluff.cli.commands import (
    cli_format,
    dialects,
    fix,
    get_config,
    lint,
    parse,
    render,
    rules,
    version,
)
from sqlfluff.core import FluffConfig, Linter
from sqlfluff.core.config import clear_config_caches, progress_bar_configuration
from sqlfluff.core.helpers.file import get_encoding
from sqlfluff.utils.testing.cli import invoke_assert_code

# tomllib is only in the stdlib from 3.11+
if sys.version_info >= (3, 11):
    import tomllib
else:  # pragma: no cover
    import tomli as tomllib


re_ansi_escape = re.compile(r"\x1b[^m]*m")


@pytest.fixture(autouse=True)
def logging_cleanup():
    """This gracefully handles logging issues at session teardown.

    Removes handlers from all loggers. Autouse applies this to all
    tests in this file (i.e. all the cli command tests), which should
    be all of the test cases where `set_logging_level` is called.

    https://github.com/sqlfluff/sqlfluff/issues/3702
    https://github.com/pytest-dev/pytest/issues/5502#issuecomment-1190557648
    """
    yield
    # NOTE: This is a teardown function so the clearup code
    # comes _after_ the yield.
    # Get only the sqlfluff loggers (which we set in set_logging_level)
    loggers = [
        logger
        for logger in logging.Logger.manager.loggerDict.values()
        if isinstance(logger, logging.Logger) and logger.name.startswith("sqlfluff")
    ]
    for logger in loggers:
        if not hasattr(logger, "handlers"):
            continue
        for handler in logger.handlers[:]:
            logger.removeHandler(handler)


def contains_ansi_escape(s: str) -> bool:
    """Does the string contain ANSI escape codes (e.g. color)?"""
    return re_ansi_escape.search(s) is not None


expected_output = """== [test/fixtures/linter/indentation_error_simple.sql] FAIL
L:   2 | P:   1 | LT02 | Expected indent of 4 spaces. [layout.indent]
L:   5 | P:  10 | CP01 | Keywords must be consistently upper case.
                       | [capitalisation.keywords]
"""


def test__cli__command_directed():
    """Basic checking of lint functionality."""
    result = invoke_assert_code(
        ret_code=1,
        args=[
            lint,
            [
                "--disable-progress-bar",
                "test/fixtures/linter/indentation_error_simple.sql",
            ],
        ],
    )
    # We should get a readout of what the error was
    check_a = "L:   2 | P:   1 | LT02"
    # NB: Skip the number at the end because it's configurable
    check_b = "ndentation"
    assert check_a in result.stdout
    assert check_b in result.stdout
    # Finally check the WHOLE output to make sure that unexpected newlines are not
    # added. The replace command just accounts for cross platform testing.
    assert result.stdout.replace("\\", "/").startswith(expected_output)


def test__cli__command_dialect():
    """Check the script raises the right exception on an unknown dialect."""
    # The dialect is unknown should be a non-zero exit code
    invoke_assert_code(
        ret_code=2,
        args=[
            lint,
            [
                "-n",
                "--dialect",
                "faslkjh",
                "test/fixtures/linter/indentation_error_simple.sql",
            ],
        ],
    )


@pytest.mark.parametrize(
    "command",
    [
        render,
        parse,
        lint,
        cli_format,
        fix,
    ],
)
def test__cli__command_no_dialect(command):
    """Check the script raises the right exception no dialect."""
    # The dialect is unknown should be a non-zero exit code
    result = invoke_assert_code(
        ret_code=2,
        args=[
            command,
            ["-"],
        ],
        cli_input="SELECT 1",
    )
    assert "User Error" in result.stderr
    assert "No dialect was specified" in result.stderr
    # No traceback should be in the output
    assert "Traceback (most recent call last)" not in result.stderr


@pytest.mark.parametrize(
    "command",
    [
        parse,
        lint,
        cli_format,
        fix,
    ],
)
def test__cli__command_no_dialect_stdin_filename_inline_dialect(command):
    """Check the script runs with no dialect but has an inline configuration."""
    # The dialect is unknown should be a non-zero exit code
    result = invoke_assert_code(
        ret_code=0,
        args=[
            command,
            ["--stdin-filename", "test.sql", "-"],
        ],
        cli_input="-- sqlfluff:dialect:ansi\nSELECT 1\n",
    )
    assert "User Error" not in result.stderr
    assert "No dialect was specified" not in result.stderr
    # No traceback should be in the output
    assert "Traceback (most recent call last)" not in result.stderr


@pytest.mark.parametrize("command", [render, parse, lint, cli_format, fix])
@pytest.mark.parametrize("inline_dialect", [False, True])
def test__cli__command_file_inline_dialect(command, inline_dialect, tmp_path):
    """File directives can provide a dialect, but a missing dialect still errors."""
    sql_file = tmp_path / "inline_dialect.sql"
    sql = "SELECT TOP (1) [name] FROM [users];\n"
    if inline_dialect:
        sql = "-- sqlfluff:dialect:tsql\n" + sql
    sql_file.write_text(sql)

    result = invoke_assert_code(
        ret_code=0 if inline_dialect else 2,
        args=[command, ["--ignore-local-config", str(sql_file)]],
    )
    if inline_dialect:
        assert "User Error" not in result.stderr
        assert "No dialect was specified" not in result.stderr
    else:
        assert "No dialect was specified" in result.stderr
    assert "Traceback (most recent call last)" not in result.stderr


def test__cli__command_parse_error_dialect_explicit_warning():
    """Check parsing error raises the right warning."""
    # For any parsing error there should be a non-zero exit code
    # and a human-readable warning should be displayed.
    # Dialect specified as commandline option.
    invoke_assert_code(
        ret_code=1,
        args=[
            parse,
            [
                "-n",
                "--dialect",
                "postgres",
                "test/fixtures/cli/fail_many.sql",
            ],
        ],
        assert_stdout_contains=(
            "WARNING: Parsing errors found and dialect is set to 'postgres'. "
            "Have you configured your dialect correctly?"
        ),
    )


def test__cli__command_parse_error_dialect_implicit_warning():
    """Check parsing error raises the right warning."""
    # For any parsing error there should be a non-zero exit code
    # and a human-readable warning should be displayed.
    # Dialect specified in .sqlfluff config.
    invoke_assert_code(
        ret_code=1,
        args=[
            # Config sets dialect to tsql
            parse,
            [
                "-n",
                "--config",
                "test/fixtures/cli/extra_configs/.sqlfluff",
                "test/fixtures/cli/fail_many.sql",
            ],
        ],
        assert_stdout_contains=(
            "WARNING: Parsing errors found and dialect is set to 'tsql'. "
            "Have you configured your dialect correctly?"
        ),
    )


def test__cli__command_dialect_legacy():
    """Check the script raises the right exception on a legacy dialect."""
    invoke_assert_code(
        ret_code=2,
        args=[
            lint,
            [
                "-n",
                "--dialect",
                "exasol_fs",
                "test/fixtures/linter/indentation_error_simple.sql",
            ],
        ],
        assert_stdout_contains="Please use the 'exasol' dialect instead.",
    )


def test__cli__command_extra_config_fail():
    """Check the script raises the right exception non-existent extra config path."""
    invoke_assert_code(
        ret_code=2,
        args=[
            lint,
            [
                "--config",
                "test/fixtures/cli/extra_configs/.sqlfluffsdfdfdfsfd",
                "test/fixtures/cli/extra_config_tsql.sql",
            ],
        ],
        assert_stdout_contains=(
            "Extra config path 'test/fixtures/cli/extra_configs/.sqlfluffsdfdfdfsfd' "
            "does not exist."
        ),
    )


def test__cli__command_invalid_ini_config(tmp_path, monkeypatch):
    """A malformed INI config is reported cleanly, not as a traceback.

    https://github.com/sqlfluff/sqlfluff/issues/9067
    """
    (tmp_path / ".sqlfluff").write_text("[sqlfluff\ndialect = ansi\n")
    (tmp_path / "in.sql").write_text("SELECT 1;\n")
    monkeypatch.chdir(tmp_path)

    invoke_assert_code(
        ret_code=2,
        args=[lint, ["in.sql"]],
        assert_stdout_contains=(
            "Error loading config: Failed to parse INI config file"
        ),
    )


def test__cli__command_unknown_encoding(tmp_path, monkeypatch):
    """An unknown ``--encoding`` is reported cleanly, not as a traceback."""
    (tmp_path / "in.sql").write_text("SELECT 1;\n")
    monkeypatch.chdir(tmp_path)

    invoke_assert_code(
        ret_code=2,
        args=[lint, ["in.sql", "--dialect", "ansi", "--encoding", "not-a-codec"]],
        assert_stdout_contains=("set an invalid value for `encoding`: 'not-a-codec'"),
    )


stdin_cli_input = (
    "SELECT\n    A.COL1,\n    B.COL2\nFROM TABA AS A\nPOSITIONAL JOIN TABB AS B;\n"
)


@pytest.mark.parametrize(
    ("command", "stdin_filepath", "ret_code", "stdout", "stderr"),
    [
        (
            parse,
            "test/fixtures/cli/stdin_filename/without_config/stdin_filename.sql",
            0,
            (
                "[L:  5, P:  1]      |                    join_clause:\n"
                "[L:  5, P:  1]      |                        keyword:"
                "                              'POSITIONAL'"
            ),
            "",
        ),
        (
            parse,
            "test/fixtures/an_ansi_config_here.sql",
            1,
            "Parsing errors found and dialect is set to 'ansi'.",
            "",
        ),
        (
            lint,
            "test/fixtures/cli/stdin_filename/stdin_filename.sql",
            0,
            "All Finished!",
            "",
        ),
        (
            lint,
            "test/fixtures/cli/stdin_filename/without_config/stdin_filename.sql",
            0,
            "All Finished!",
            "",
        ),
        (
            lint,
            "test/fixtures/an_ansi_config_here.sql",
            1,
            "Parsing errors found and dialect is set to 'ansi'.",
            "",
        ),
        (
            lint,
            "test/fixtures/cli/stdin_filename/ignored.sql",
            0,
            "re-run with `--disregard-sqlfluffignores`",
            "",
        ),
        (
            cli_format,
            "test/fixtures/cli/stdin_filename/stdin_filename.sql",
            0,
            stdin_cli_input,
            "",
        ),
        (
            cli_format,
            "test/fixtures/cli/stdin_filename/without_config/stdin_filename.sql",
            0,
            stdin_cli_input,
            "",
        ),
        (
            cli_format,
            "test/fixtures/an_ansi_config_here.sql",
            1,
            "",
            "[1 templating/parsing errors found]",
        ),
        (
            cli_format,
            "test/fixtures/cli/stdin_filename/ignored.sql",
            0,
            stdin_cli_input,
            "re-run with `--disregard-sqlfluffignores`",
        ),
        (
            fix,
            "test/fixtures/cli/stdin_filename/stdin_filename.sql",
            0,
            stdin_cli_input,
            "",
        ),
        (
            fix,
            "test/fixtures/cli/stdin_filename/without_config/stdin_filename.sql",
            0,
            stdin_cli_input,
            "",
        ),
        (
            fix,
            "test/fixtures/an_ansi_config_here.sql",
            1,
            "",
            "Unfixable violations detected.",
        ),
        (
            fix,
            "test/fixtures/cli/stdin_filename/ignored.sql",
            0,
            stdin_cli_input,
            "re-run with `--disregard-sqlfluffignores`",
        ),
    ],
)
def test__cli__command_stdin_filename_config(
    command, stdin_filepath, ret_code, stdout, stderr
):
    """Check the script picks up the config from the indicated path."""
    invoke_assert_code(
        ret_code=ret_code,
        args=[
            command,
            [
                "--stdin-filename",
                stdin_filepath,
                "-",
            ],
        ],
        cli_input=stdin_cli_input,
        assert_stdout_contains=stdout,
        assert_stderr_contains=stderr,
    )


@pytest.mark.parametrize(
    "command",
    [
        (
            "-",
            "-n",
        ),
        (
            "-",
            "-n",
            "-v",
        ),
        (
            "-",
            "-n",
            "-vv",
        ),
        (
            "-",
            "-vv",
        ),
    ],
)
def test__cli__command_lint_stdin(command):
    """Check basic commands on a simple script using stdin.

    The subprocess command should exit without errors, as no issues should be found.
    """
    with open("test/fixtures/cli/passing_a.sql") as test_file:
        sql = test_file.read()
    invoke_assert_code(args=[lint, ("--dialect=ansi",) + command], cli_input=sql)


def test__cli__command_lint_empty_stdin():
    """Check linting an empty file raises no exceptions.

    https://github.com/sqlfluff/sqlfluff/issues/4807
    """
    invoke_assert_code(args=[lint, ("-d", "ansi", "-")], cli_input="")


def test__cli__command_render_stdin():
    """Check render on a simple script using stdin."""
    with open("test/fixtures/cli/passing_a.sql") as test_file:
        sql = test_file.read()

    invoke_assert_code(
        args=[render, ("--dialect=ansi", "-")],
        cli_input=sql,
        # Check we get back out the same file we input.
        assert_stdout_contains=sql,
    )


@pytest.mark.parametrize(
    ("stdin_filename", "ret_code", "stdout"),
    [
        ("sub/foo.sql", 0, "SELECT 123"),
        (None, 1, "Undefined jinja template variable: 'myvar'"),
    ],
)
def test__cli__command_render_stdin_filename_config(
    tmp_path, monkeypatch, stdin_filename, ret_code, stdout
):
    """Check render loads the Jinja context from the indicated stdin path."""
    subdir = tmp_path / "sub"
    subdir.mkdir()
    (subdir / ".sqlfluff").write_text(
        "[sqlfluff:templater:jinja:context]\nmyvar = 123\n"
    )
    monkeypatch.chdir(tmp_path)
    args = ["--dialect=ansi", "-"]
    if stdin_filename:
        args.extend(["--stdin-filename", stdin_filename])
    invoke_assert_code(
        ret_code=ret_code,
        args=[render, args],
        cli_input="SELECT {{ myvar }}",
        assert_stdout_contains=stdout,
    )


@pytest.mark.parametrize(
    "command",
    [
        # Test basic linting
        (
            lint,
            [
                "-n",
                "test/fixtures/cli/passing_b.sql",
                "--exclude-rules",
                "AM05",
            ],
        ),
        # Basic render
        (
            render,
            [
                "test/fixtures/cli/passing_b.sql",
            ],
        ),
        # Render with variants
        (
            render,
            [
                "test/fixtures/cli/jinja_variants.sql",
            ],
        ),
        # Original tests from test__cli__command_lint
        (lint, ["-n", "test/fixtures/cli/passing_a.sql"]),
        (lint, ["-n", "-v", "test/fixtures/cli/passing_a.sql"]),
        (lint, ["-n", "-vvvv", "test/fixtures/cli/passing_a.sql"]),
        (lint, ["-vvvv", "test/fixtures/cli/passing_a.sql"]),
        # Test basic linting with very high verbosity
        (
            lint,
            [
                "-n",
                "test/fixtures/cli/passing_b.sql",
                "-vvvvvvvvvvv",
                "--exclude-rules",
                "AM05",
            ],
        ),
        # Test basic linting with specific logger.
        # Also test short rule exclusion.
        (
            lint,
            [
                "-n",
                "test/fixtures/cli/passing_b.sql",
                "-vvv",
                "--logger",
                "parser",
                "-e",
                "AM05",
            ],
        ),
        # Check basic parsing
        (
            parse,
            [
                "-n",
                "test/fixtures/cli/passing_b.sql",
                "--exclude-rules",
                "AM05",
            ],
        ),
        # Test basic parsing with very high verbosity
        (
            parse,
            [
                "-n",
                "test/fixtures/cli/passing_b.sql",
                "-vvvvvvvvvvv",
                "-e",
                "AM05",
            ],
        ),
        # Check basic parsing, with the code only option
        (parse, ["-n", "test/fixtures/cli/passing_b.sql", "-c"]),
        # Check basic parsing, with the yaml output
        (parse, ["-n", "test/fixtures/cli/passing_b.sql", "-c", "--format", "yaml"]),
        (parse, ["-n", "test/fixtures/cli/passing_b.sql", "--format", "yaml"]),
        # Check parsing with no output (used mostly for testing)
        (parse, ["-n", "test/fixtures/cli/passing_b.sql", "--format", "none"]),
        # Parsing with variants
        (
            parse,
            [
                "test/fixtures/cli/jinja_variants.sql",
            ],
        ),
        # Check the benching commands
        (parse, ["-n", "test/fixtures/cli/passing_timing.sql", "--bench"]),
        (lint, ["-n", "test/fixtures/cli/passing_timing.sql", "--bench"]),
        (fix, ["-n", "test/fixtures/cli/passing_timing.sql", "--bench"]),
        # Check linting works in specifying rules
        (
            lint,
            [
                "-n",
                "--rules",
                "CP01",
                "test/fixtures/linter/operator_errors.sql",
            ],
        ),
        # Check ignoring linting (multiprocess)
        # https://github.com/sqlfluff/sqlfluff/issues/5066
        (
            lint,
            [
                "-n",
                "--ignore",
                "linting",
                "-p",
                "2",
                "test/fixtures/linter/operator_errors.sql",
                "test/fixtures/linter/comma_errors.sql",
            ],
        ),
        # Check linting works in specifying multiple rules
        (
            lint,
            [
                "-n",
                "--rules",
                "CP01,LT02",
                "test/fixtures/linter/operator_errors.sql",
            ],
        ),
        # Check linting works with both included and excluded rules
        (
            lint,
            [
                "-n",
                "--rules",
                "CP01,LT01",
                "--exclude-rules",
                "LT01,AL07",
                "test/fixtures/linter/operator_errors.sql",
            ],
        ),
        # Check linting works with just excluded rules
        (
            lint,
            [
                "-n",
                "--exclude-rules",
                "LT01,LT03,AL07",
                "test/fixtures/linter/operator_errors.sql",
            ],
        ),
        # Check that ignoring works (also checks that unicode files parse).
        (
            lint,
            [
                "-n",
                "--exclude-rules",
                "LT02,LT12,AL07",
                "--ignore",
                "parsing,lexing",
                "test/fixtures/linter/parse_lex_error.sql",
            ],
        ),
        # Check nofail works
        (lint, ["--nofail", "test/fixtures/linter/parse_lex_error.sql"]),
        # Check config works (sets dialect to tsql)
        (
            lint,
            [
                "--config",
                "test/fixtures/cli/extra_configs/.sqlfluff",
                "test/fixtures/cli/extra_config_tsql.sql",
            ],
        ),
        (
            lint,
            [
                "--config",
                "test/fixtures/cli/extra_configs/pyproject.toml",
                "test/fixtures/cli/extra_config_tsql.sql",
            ],
        ),
        # Check timing outputs doesn't raise exceptions
        (lint, ["test/fixtures/cli/passing_a.sql", "--persist-timing", "test.csv"]),
        # Check lint --help command doesn't raise exception.
        # NOTE: This tests the LazySequence in action.
        (lint, ["--help"]),
    ],
)
def test__cli__command_lint_parse(command):
    """Check basic commands on a more complicated script."""
    invoke_assert_code(args=command)


@pytest.mark.parametrize(
    "command, ret_code",
    [
        # Check the script doesn't raise an unexpected exception with badly formed
        # files.
        (
            (
                fix,
                [
                    "--rules",
                    "LT01",
                    "test/fixtures/cli/fail_many.sql",
                    "-vvvvvvv",
                ],
            ),
            1,
        ),
        # Fix with a suffixs
        (
            (
                fix,
                [
                    "--rules",
                    "LT01",
                    "--fixed-suffix",
                    "_fix",
                    "test/fixtures/cli/fail_many.sql",
                ],
            ),
            1,
        ),
        # Fix without specifying rules
        (
            (
                fix,
                [
                    "--fixed-suffix",
                    "_fix",
                    "test/fixtures/cli/fail_many.sql",
                ],
            ),
            1,
        ),
        # Format
        (
            (
                cli_format,
                [
                    "--fixed-suffix",
                    "_fix",
                    "test/fixtures/linter/whitespace_errors.sql",
                ],
            ),
            0,
        ),
        # Format with --persist-timing
        (
            (
                cli_format,
                [
                    "--fixed-suffix",
                    "_fix",
                    "test/fixtures/linter/whitespace_errors.sql",
                    "--persist-timing",
                    "test.csv",
                ],
            ),
            0,
        ),
        # Format (specifying rules)
        (
            (
                cli_format,
                [
                    "--rules",
                    "LT01",
                    "--fixed-suffix",
                    "_fix",
                    "test/fixtures/linter/whitespace_errors.sql",
                ],
            ),
            2,
        ),
        # Template syntax error in macro file
        (
            (
                lint,
                ["test/fixtures/cli/unknown_jinja_tag/test.sql"],
            ),
            1,
        ),
        # Test overriding library path when it doesn't cause an issue
        (
            (
                lint,
                ["test/fixtures/cli/passing_a.sql", "--library-path", "none"],
            ),
            0,
        ),
        # Test overriding library path when it DOES cause an issue
        # (because macros won't be found).
        (
            (
                # Render because that's the step where the issue will
                # occur.
                render,
                [
                    "test/fixtures/templater/jinja_r_library_in_macro/jinja.sql",
                    "--library-path",
                    "none",
                ],
            ),
            1,
        ),
        # Test render fail
        (
            (
                render,
                ["test/fixtures/cli/fail_many.sql"],
            ),
            1,
        ),
        # Test a longer lint fail with --bench
        # This tests the threshold rules clause
        (
            (
                lint,
                [
                    "test/fixtures/linter/autofix/bigquery/004_templating/before.sql",
                    "--bench",
                ],
            ),
            1,
        ),
        # Test machine format parse command with an unparsable file.
        (
            (
                parse,
                ["test/fixtures/linter/parse_lex_error.sql", "-f", "yaml"],
            ),
            1,
        ),
        # Test machine format parse command with a fatal templating error.
        (
            (
                parse,
                ["test/fixtures/cli/jinja_fatal_fail.sql", "-f", "yaml"],
            ),
            1,
        ),
    ],
)
def test__cli__command_lint_parse_with_retcode(command, ret_code):
    """Check commands expecting a non-zero ret code."""
    invoke_assert_code(ret_code=ret_code, args=command)


@pytest.mark.parametrize(
    ("verbosity", "expected", "unexpected"),
    [
        (
            "-v",
            ["==== sqlfluff ====", "==== readout ====", "==== summary ===="],
            ["== Raw Config:", "unclean rate", "LINTING"],
        ),
        (
            "-vv",
            [
                "==== sqlfluff ====",
                "== Raw Config:",
                "==== readout ====",
                "==== summary ====",
                "unclean rate",
                "LINTING",
            ],
            [],
        ),
    ],
)
def test__cli__lint_verbosity_thresholds(verbosity, expected, unexpected):
    """Stacked verbosity should progressively enable detailed output."""
    result = invoke_assert_code(
        args=[
            lint,
            [
                verbosity,
                "--disable-progress-bar",
                "test/fixtures/cli/passing_a.sql",
            ],
        ]
    )
    for text in expected:
        assert text in result.stdout
    for text in unexpected:
        assert text not in result.stdout


@pytest.mark.parametrize(
    ("args", "file_timings", "overall_timings"),
    [
        (["-v"], False, False),
        (["-vv"], True, True),
        (["--bench"], False, True),
    ],
)
def test__cli__parse_verbosity_thresholds(args, file_timings, overall_timings):
    """Parse timings should respect verbosity unless explicitly requested."""
    result = invoke_assert_code(
        args=[parse, [*args, "test/fixtures/cli/passing_a.sql"]]
    )
    assert ("==== timings ====" in result.stdout) is file_timings
    assert ("==== overall timings ====" in result.stdout) is overall_timings


def test__cli__verbose_machine_output_stays_serialized():
    """Verbose logging should not contaminate machine-readable stdout."""
    result = invoke_assert_code(
        ret_code=1,
        args=[
            lint,
            [
                "-vvv",
                "--format=json",
                "--disable-progress-bar",
                "test/fixtures/linter/indentation_error_simple.sql",
            ],
        ],
    )
    json.loads(result.stdout)
    assert "==== sqlfluff ====" not in result.stdout
    assert result.stderr


@pytest.mark.parametrize(
    "format", ["json", "yaml", "sarif", "gitlab", "github-annotation"]
)
def test__cli__lint_bench_keeps_machine_output_serialized(format):
    """--bench must not append a timing table to a machine-readable payload.

    The payload must still parse: an appended table would leave a valid document
    followed by a second one, which every one of these formats would reject on
    the consumer's side.
    """
    result = invoke_assert_code(
        ret_code=1,
        args=[
            lint,
            [
                f"--format={format}",
                "--bench",
                "--disable-progress-bar",
                "test/fixtures/cli/fail_many.sql",
            ],
        ],
    )
    assert "==== overall timings ====" not in result.stdout
    payload = (
        yaml.safe_load(result.stdout) if format == "yaml" else json.loads(result.stdout)
    )
    assert payload, f"the {format} payload must carry the run's violations"


def test__cli__lint_bench_keeps_human_output():
    """--bench still reports timings when the output is meant for a person."""
    result = invoke_assert_code(
        args=[
            lint,
            ["--bench", "--disable-progress-bar", "test/fixtures/cli/passing_a.sql"],
        ],
    )
    assert "==== overall timings ====" in result.stdout


@pytest.mark.parametrize("command", [lint, fix, cli_format])
def test__cli__quiet_suppresses_success_output(command):
    """The linting commands should be silent on success when quiet."""
    result = invoke_assert_code(
        ret_code=0,
        args=[
            command,
            [
                "--quiet",
                "--disable-progress-bar",
                "test/fixtures/cli/passing_a.sql",
            ],
        ],
    )
    assert result.stdout == ""
    assert result.stderr == ""


def test__cli__lint_quiet_overrides_configured_verbosity():
    """Quiet lint should suppress verbosity loaded from configuration."""
    result = invoke_assert_code(
        ret_code=0,
        args=[
            lint,
            [
                "--quiet",
                "--disable-progress-bar",
                "--config",
                "test/fixtures/config/toml/pyproject.toml",
                "test/fixtures/cli/passing_a.sql",
            ],
        ],
    )
    assert result.stdout == ""


@pytest.mark.parametrize(
    ("extra_args", "ret_code", "paths", "expected_codes"),
    [
        (
            [],
            1,
            ["test/fixtures/linter/indentation_error_simple.sql"],
            ["CP01", "LT02"],
        ),
        (
            ["--nofail"],
            0,
            ["test/fixtures/linter/indentation_error_simple.sql"],
            ["CP01", "LT02"],
        ),
        (
            ["--processes", "2"],
            1,
            [
                "test/fixtures/linter/indentation_error_simple.sql",
                "test/fixtures/cli/fail_many.sql",
            ],
            ["CP01", "LT02", "TMP", "PRS"],
        ),
    ],
)
def test__cli__lint_quiet_preserves_rule_diagnostics(
    extra_args, ret_code, paths, expected_codes
):
    """Quiet lint should report rule diagnostics without routine output."""
    result = invoke_assert_code(
        ret_code=ret_code,
        args=[
            lint,
            [
                "--quiet",
                "--disable-progress-bar",
                *extra_args,
                *paths,
            ],
        ],
    )
    for code in expected_codes:
        assert code in result.stdout
    assert "All Finished" not in result.stdout


def test__cli__lint_quiet_preserves_parse_diagnostics():
    """Quiet lint should report templating and parsing diagnostics."""
    result = invoke_assert_code(
        ret_code=1,
        args=[
            lint,
            [
                "--quiet",
                "--disable-progress-bar",
                "test/fixtures/cli/fail_many.sql",
            ],
        ],
    )
    assert "TMP" in result.stdout
    assert "PRS" in result.stdout
    assert "All Finished" not in result.stdout


def test__cli__lint_quiet_preserves_warnings():
    """Quiet lint should report warnings even when the command succeeds."""
    result = invoke_assert_code(
        ret_code=0,
        args=[
            lint,
            [
                "--quiet",
                "--disable-progress-bar",
                "test/fixtures/cli/warning_a.sql",
            ],
        ],
    )
    assert "LT01 | WARNING" in result.stdout
    assert "All Finished" not in result.stdout


def test__cli__lint_quiet_preserves_machine_output():
    """Quiet lint should not alter machine-readable diagnostics."""
    result = invoke_assert_code(
        ret_code=1,
        args=[
            lint,
            [
                "--quiet",
                "--format",
                "json",
                "--disable-progress-bar",
                "test/fixtures/linter/indentation_error_simple.sql",
            ],
        ],
    )
    records = json.loads(result.stdout)
    assert {violation["code"] for violation in records[0]["violations"]} == {
        "CP01",
        "LT02",
    }


@pytest.mark.parametrize("command", [fix, cli_format])
def test__cli__quiet_preserves_unfixable_exit_code(command, tmp_path):
    """Quiet fix and format should still fail for unfixable violations."""
    test_file = tmp_path / "unfixable.sql"
    shutil.copy(
        "test/fixtures/linter/autofix/ansi/008_looping_rules_LT02_LT04_LT05/after.sql",
        test_file,
    )
    result = invoke_assert_code(
        ret_code=1,
        args=[
            command,
            [
                "--quiet",
                "--disable-progress-bar",
                "--dialect=ansi",
                str(test_file),
            ],
        ],
    )
    assert "unfixable linting violations found" in result.stdout
    assert "All Finished" not in result.stdout


def test__cli__fix_keeps_overlong_unrendered_macro(tmp_path):
    """Fix the SELECT and report the macro which still exceeds the limit."""
    test_file = tmp_path / "overlong_macro.sql"
    macro = "{% macro m() %}" + "b" * 70 + "{% endmacro %}"
    test_file.write_text(
        macro + "SELECT a{% if false %}, " + "c" * 65 + "{% endif %} FROM t\n",
        encoding="utf8",
    )
    args = ["--disable-progress-bar", "--dialect=ansi", "--rules=LT05", str(test_file)]
    result = invoke_assert_code(ret_code=1, args=[fix, args])
    assert "1 unfixable linting violations found" in result.stdout
    assert test_file.read_text(encoding="utf8").splitlines()[0] == macro
    result = invoke_assert_code(ret_code=1, args=[lint, args])
    assert "Line is too long (99 > 80)." in result.stdout


def test__cli__fix_resolves_line_with_patch_from_previous_line(tmp_path):
    """A fix which starts on the previous line can still resolve the line."""
    test_file = tmp_path / "cross_line_patch.sql"
    test_file.write_text(
        "select\n    a, b, c from tbl  -- trailing comment here"
        "{% if false %} xxxxxxxxxxx{% endif %}\n",
        encoding="utf8",
    )
    args = ["--disable-progress-bar", "--dialect=ansi", "--rules=LT05", str(test_file)]
    result = invoke_assert_code(ret_code=0, args=[fix, args])
    assert "unfixable" not in result.stdout
    invoke_assert_code(ret_code=0, args=[lint, args])


@pytest.mark.parametrize(
    ("command", "extra_args", "cli_input", "expected"),
    [
        (fix, ["--rules=LT02"], " select * from t", "select * from t"),
        (
            cli_format,
            [],
            "   select    *    FRoM     t    ",
            "select * from t\n",
        ),
    ],
)
def test__cli__quiet_preserves_formatted_stdin(
    command, extra_args, cli_input, expected
):
    """Quiet fix and format should preserve formatted stdin output."""
    result = invoke_assert_code(
        ret_code=0,
        args=[
            command,
            [
                "--quiet",
                "--disable-progress-bar",
                "--dialect=ansi",
                *extra_args,
                "-",
            ],
        ],
        cli_input=cli_input,
    )
    assert result.stdout == expected
    assert result.stderr == ""


@pytest.mark.parametrize("command", [fix, cli_format])
def test__cli__quiet_preserves_fix_parse_diagnostics(command):
    """Quiet fix and format should preserve parse diagnostics."""
    result = invoke_assert_code(
        ret_code=1,
        args=[
            command,
            [
                "--quiet",
                "--disable-progress-bar",
                "test/fixtures/cli/fail_many.sql",
            ],
        ],
    )
    assert "TMP" in result.stderr
    assert "PRS" in result.stderr
    assert "All Finished" not in result.stdout


@pytest.mark.parametrize("command", [lint, fix, cli_format])
def test__cli__quiet_rejects_verbose(command):
    """The linting commands should reject conflicting output options."""
    invoke_assert_code(
        ret_code=2,
        args=[
            command,
            [
                "--quiet",
                "--verbose",
                "test/fixtures/cli/passing_a.sql",
            ],
        ],
        assert_stdout_contains=(
            "ERROR: The --quiet flag can only be used if --verbose is not set."
        ),
    )


def test__cli__command_lint_warning_explicit_file_ignored():
    """Check ignoring file works when file is in an ignore directory."""
    runner = CliRunner()
    result = runner.invoke(
        lint, ["test/fixtures/linter/sqlfluffignore/path_b/query_c.sql"]
    )
    assert result.exit_code == 0
    assert (
        "Exact file path test/fixtures/linter/sqlfluffignore/path_b/query_c.sql "
        "was given but it was ignored"
    ) in result.stdout.strip()


def test__cli__command_lint_skip_ignore_files():
    """Check "ignore file" is skipped when --disregard-sqlfluffignores flag is set."""
    runner = CliRunner()
    result = runner.invoke(
        lint,
        [
            "test/fixtures/linter/sqlfluffignore/path_b/query_c.sql",
            "--disregard-sqlfluffignores",
        ],
    )
    assert result.exit_code == 1
    assert "LT12" in result.stdout.strip()


def test__cli__command_parse_respects_inline_noqa_for_prs():
    """Check parse command respects inline noqa suppression for PRS errors."""
    result = invoke_assert_code(
        args=[parse, ["-", "--dialect=mariadb"]],
        cli_input="SeLeCt  1 frm tBl ;    -- noqa",
    )

    assert result.exit_code == 0
    assert "==== parsing violations ====" not in result.stdout


def test__cli__command_parse_disable_noqa_shows_prs():
    """Check parse command ignores inline noqa when disable_noqa is enabled."""
    result = invoke_assert_code(
        ret_code=1,
        args=[parse, ["-", "--dialect=mariadb", "--disable-noqa"]],
        cli_input="SeLeCt  1 frm tBl ;    -- noqa",
    )

    assert "==== parsing violations ====" in result.stdout
    assert "PRS" in result.stdout


def test__get_filtered_parse_violations_caches_rulepack_per_config():
    """Check parse violation filtering reuses rulepack lookups for one config."""
    linter = Linter(config=FluffConfig(overrides={"dialect": "ansi"}))
    parsed_string = linter.parse_string("SELEC * FROM foo -- noqa: PRS")
    cache = {}

    with patch.object(
        linter, "get_rulepack", wraps=linter.get_rulepack
    ) as get_rulepack:
        sqlfluff.cli.commands._get_filtered_parse_violations(
            parsed_string, linter, cache
        )
        sqlfluff.cli.commands._get_filtered_parse_violations(
            parsed_string, linter, cache
        )

    assert get_rulepack.call_count == 1


def test__get_filtered_parse_violations_respects_warning_config_for_malformed_noqa():
    """Check malformed noqa parse errors are omitted when configured as warnings.

    Unlike the lint path (which still displays warnings), the parse path has no
    separate warnings display mechanism, so warning-class violations are silently
    dropped from the returned list.
    """
    linter = Linter(
        config=FluffConfig(overrides={"dialect": "ansi", "warnings": "PRS"})
    )
    parsed_string = linter.parse_string("select 1 --noqa missing semicolon")

    violations = sqlfluff.cli.commands._get_filtered_parse_violations(
        parsed_string, linter, {}
    )

    assert violations == []


@pytest.mark.parametrize(
    "command",
    [
        (fix),
        (cli_format),
    ],
)
def test__cli__command_fix_skip_ignore_files(command, tmp_path):
    """Check "ignore file" is skipped when --disregard-sqlfluffignores flag is set."""
    # Fix a copy: fixing writes a temporary file next to the fixed one, which
    # tests listing the files of the fixture folder would find while they run.
    fixture = tmp_path / "sqlfluffignore"
    shutil.copytree("test/fixtures/linter/sqlfluffignore", fixture)
    runner = CliRunner()
    result = runner.invoke(
        command,
        [
            str(fixture / "path_b" / "query_c.sql"),
            "--dialect",
            "ansi",
            "--disregard-sqlfluffignores",
            "-x",
            "_fix",
        ],
    )
    assert result.exit_code == 0
    assert "LT12" in result.stdout.strip()


def test__cli__command_lint_ignore_local_config():
    """Test that --ignore-local_config ignores .sqlfluff file as expected."""
    runner = CliRunner()
    # First we test that not including the --ignore-local-config includes
    # .sqlfluff file, and therefore the lint doesn't raise AL02
    result = runner.invoke(
        lint,
        [
            "test/fixtures/cli/ignore_local_config/ignore_local_config_test.sql",
        ],
    )
    assert result.exit_code == 0
    assert "AL02" not in result.stdout.strip()
    # Then repeat the same lint but this time ignoring the .sqlfluff file.
    # We should see AL02 raised.
    result = runner.invoke(
        lint,
        [
            "--ignore-local-config",
            "--dialect=ansi",
            "test/fixtures/cli/ignore_local_config/ignore_local_config_test.sql",
        ],
    )
    assert result.exit_code == 1
    assert "AL02" in result.stdout.strip()


def test__cli__command_lint_warning():
    """Test that configuring warnings works.

    For this test the warnings are configured using
    inline config in the file. That's more for simplicity
    however the code paths should be the same if it's
    configured in a file.
    """
    runner = CliRunner()
    result = runner.invoke(
        lint,
        [
            "test/fixtures/cli/warning_a.sql",
        ],
    )
    # Because we're only warning. The command should pass.
    assert result.exit_code == 0
    # The output should still say PASS.
    assert "PASS" in result.stdout.strip()
    # But should also contain the warnings.
    # NOTE: Not including the whole description because it's too long.
    assert (
        "L:   4 | P:   9 | LT01 | WARNING: Expected single whitespace"
        in result.stdout.strip()
    )


@pytest.mark.parametrize(
    "invalid_config_line",
    [
        "large_file_skip_byte_limit = abc\n",
        "large_file_skip_char_limit = abc\n",
        "large_file_skip_byte_limit = \n",
        "large_file_skip_char_limit = \n",
        "large_file_skip_byte_limit = 1e999\n",
        "large_file_skip_char_limit = 1e999\n",
    ],
)
def test__cli__command_invalid_large_file_skip_limit(
    tmp_path, monkeypatch, invalid_config_line
):
    """Invalid large-file skip limits are reported as user errors, not tracebacks.

    https://github.com/sqlfluff/sqlfluff/issues/9069
    """
    (tmp_path / ".sqlfluff").write_text(
        "[sqlfluff]\ndialect = ansi\n" + invalid_config_line
    )
    (tmp_path / "in.sql").write_text("SELECT 1;\n")
    monkeypatch.chdir(tmp_path)

    result = invoke_assert_code(ret_code=2, args=[lint, ["in.sql"]])
    assert "User Error:" in result.stderr
    assert "must be an integer" in result.stderr


def test__cli__command_lint_warning_name_rule():
    """Test that configuring warnings works.

    For this test the warnings are configured using
    inline config in the file. That's more for simplicity
    however the code paths should be the same if it's
    configured in a file.
    """
    runner = CliRunner()
    result = runner.invoke(
        lint,
        [
            "test/fixtures/cli/warning_name_a.sql",
        ],
    )
    # Because we're only warning. The command should pass.
    assert result.exit_code == 0
    # The output should still say PASS.
    assert "PASS" in result.stdout.strip()
    # But should also contain the warnings.
    # NOTE: Not including the whole description because it's too long.
    assert (
        "L:   4 | P:   9 | LT01 | WARNING: Expected single whitespace"
        in result.stdout.strip()
    )


def test__cli__command_versioning():
    """Check version command."""
    # Get the package version info
    pkg_version = sqlfluff.__version__
    # Get the version info from the config file.
    # NOTE: Toml files are always encoded in UTF-8.
    with open("pyproject.toml", "r", encoding="utf-8") as config_file:
        config = tomllib.loads(config_file.read())
    config_version = config["project"]["version"]
    assert pkg_version == config_version
    # Get the version from the cli
    runner = CliRunner()
    result = runner.invoke(version)
    assert result.exit_code == 0
    # We need to strip to remove the newline characters
    assert result.stdout.strip() == pkg_version


def test__cli__command_version():
    """Just check version command for exceptions."""
    # Get the package version info
    pkg_version = sqlfluff.__version__
    runner = CliRunner()
    result = runner.invoke(version)
    assert result.exit_code == 0
    assert pkg_version in result.stdout
    # Check a verbose version
    result = runner.invoke(version, ["-v"])
    assert result.exit_code == 0
    assert pkg_version in result.stdout


def test__cli__command_rules():
    """Check rules command for exceptions."""
    invoke_assert_code(args=[rules])


@pytest.mark.parametrize("line_length", [60, 120, 999])
def test__cli__command_rules_output_line_length(tmp_path, monkeypatch, line_length):
    """The rules listing respects the configured output width."""
    config_path = tmp_path / ".sqlfluff"
    config_path.write_text(f"[sqlfluff]\noutput_line_length = {line_length}\n")
    monkeypatch.chdir(tmp_path)
    result = CliRunner().invoke(rules, ["--nocolor"])
    assert result.exit_code == 0
    lines = [line.rstrip() for line in result.stdout.splitlines()]
    assert max(map(len, lines)) <= line_length
    description = (
        "CV01: [convention.not_equal] Consistent usage of '!=' or '<>' "
        'for "not equal to" operator.'
    )
    assert (description in lines) == (line_length >= len(description))


@pytest.mark.parametrize("line_length", [-1, 0, 1, 6, 7])
def test__cli__command_rules_small_output_line_length(
    tmp_path, monkeypatch, line_length
):
    """A width smaller than the rule label must not crash the listing."""
    config_path = tmp_path / ".sqlfluff"
    config_path.write_text(f"[sqlfluff]\noutput_line_length = {line_length}\n")
    monkeypatch.chdir(tmp_path)
    result = CliRunner().invoke(rules, ["--nocolor"])
    assert result.exit_code == 0
    assert "CV01:" in result.stdout


def test__cli__command_dialects():
    """Check dialects command for exceptions."""
    invoke_assert_code(args=[dialects])


def generic_roundtrip_test(
    source_file,
    rulestring,
    final_exit_code=0,
    check=False,
    fix_input=None,
    fix_exit_code=0,
    input_file_encoding="utf-8",
    output_file_encoding=None,
):
    """A test for roundtrip testing, take a file buffer, lint, fix and lint.

    This is explicitly different from the linter version of this, in that
    it uses the command line rather than the direct api.
    """
    filename = "testing.sql"
    # Lets get the path of a file to use
    tempdir_path = tempfile.mkdtemp()
    filepath = os.path.join(tempdir_path, filename)
    # Open the example file and write the content to it
    with open(filepath, mode="w", encoding=input_file_encoding) as dest_file:
        for line in source_file:
            dest_file.write(line)
    status = os.stat(filepath)
    assert stat.S_ISREG(status.st_mode)
    old_mode = stat.S_IMODE(status.st_mode)
    # Check that we first detect the issue
    invoke_assert_code(
        ret_code=1,
        args=[lint, ["--dialect=ansi", "--rules", rulestring, filepath]],
    )
    # Fix the file (in force mode)
    if check:
        fix_args = ["--rules", rulestring, "--check", filepath]
    else:
        fix_args = ["--rules", rulestring, filepath]
    fix_args.append("--dialect=ansi")
    invoke_assert_code(
        ret_code=fix_exit_code, args=[fix, fix_args], cli_input=fix_input
    )
    # Now lint the file and check for exceptions
    invoke_assert_code(
        ret_code=final_exit_code,
        args=[lint, ["--dialect=ansi", "--rules", rulestring, filepath]],
    )
    # Check the output file has the correct encoding after fix
    if output_file_encoding:
        assert (
            get_encoding(filepath, config_encoding="autodetect") == output_file_encoding
        )
    # Also check the file mode was preserved.
    status = os.stat(filepath)
    assert stat.S_ISREG(status.st_mode)
    new_mode = stat.S_IMODE(status.st_mode)
    assert new_mode == old_mode
    shutil.rmtree(tempdir_path)


@pytest.mark.parametrize(
    "rule,fname",
    [
        ("LT01", "test/fixtures/linter/indentation_errors.sql"),
        ("LT01", "test/fixtures/linter/whitespace_errors.sql"),
        ("LT01", "test/fixtures/linter/indentation_errors.sql"),
        # Really stretching the ability of the fixer to re-indent a file
        ("LT02", "test/fixtures/linter/indentation_error_hard.sql"),
    ],
)
def test__cli__command__fix(rule, fname):
    """Test the round trip of detecting, fixing and then not detecting the rule."""
    with open(fname) as test_file:
        generic_roundtrip_test(test_file, rule)


@pytest.mark.parametrize(
    "sql,fix_args,fixed,exit_code",
    [
        (
            # - One lint error: "where" is lower case
            # - Not fixable because of parse error, hence error exit
            """
            SELECT my_col
            FROM my_schema.my_table
            where processdate ! 3
            """,
            ["--fixed-suffix", "FIXED", "--rules", "CP01"],
            None,
            1,
        ),
        (
            # - One lint error: "where" is lower case
            # - Not fixable because of templater error, hence error exit
            """
            SELECT my_col
            FROM my_schema.my_table
            where processdate {{ condition }}
            """,
            # Test the short versions of the options.
            ["-x", "FIXED", "-r", "CP01"],
            None,
            1,
        ),
        (
            # - One lint error: "where" is lower case
            # - Not fixable because of parse error (even though "noqa"), hence
            #   error exit
            """
            SELECT my_col
            FROM my_schema.my_table
            where processdate ! 3  -- noqa: PRS
            """,
            # Test the short versions of the options.
            ["-x", "FIXED", "-r", "CP01"],
            None,
            1,
        ),
        (
            # - No lint errors
            # - Parse error not suppressed, hence error exit
            """
            SELECT my_col
            FROM my_schema.my_table
            WHERE processdate ! 3
            """,
            ["--fixed-suffix", "FIXED", "--rules", "CP01"],
            None,
            1,
        ),
        (
            # - No lint errors
            # - Parse error suppressed, hence success exit
            """
            SELECT my_col
            FROM my_schema.my_table
            WHERE processdate ! 3  --noqa: PRS
            """,
            ["--fixed-suffix", "FIXED", "--rules", "CP01"],
            None,
            0,
        ),
        (
            # - One lint error: "where" is lower case
            # - Parse error not suppressed
            # - "--FIX-EVEN-UNPARSABLE", hence fix anyway & success exit
            """
            SELECT my_col
            FROM my_schema.my_table
            where processdate ! 3
            """,
            [
                "--fixed-suffix",
                "FIXED",
                "--rules",
                "CP01",
                "--FIX-EVEN-UNPARSABLE",
            ],
            """
            SELECT my_col
            FROM my_schema.my_table
            WHERE processdate ! 3
            """,
            0,
        ),
        (
            # Two files:
            # File #1:
            #   - One lint error: "where" is lower case
            #   - Not fixable because of parse error
            # File #2:
            #   - One lint error: "where" is lower case
            #   - No parse error, thus fixable
            # Should fix the second file but not the first, and exit with an
            # error.
            [
                """
                SELECT my_col
                FROM my_schema.my_table
                where processdate ! 3
                """,
                """SELECT my_col
                FROM my_schema.my_table
                where processdate != 3""",
            ],
            ["--fixed-suffix", "FIXED", "--rules", "CP01"],
            [
                None,
                """SELECT my_col
                FROM my_schema.my_table
                WHERE processdate != 3""",
            ],
            1,
        ),
    ],
    ids=[
        "1_lint_error_1_unsuppressed_parse_error",
        "1_lint_error_1_unsuppressed_templating_error",
        "1_lint_error_1_suppressed_parse_error",
        "0_lint_errors_1_unsuppressed_parse_error",
        "0_lint_errors_1_suppressed_parse_error",
        "1_lint_error_1_unsuppressed_parse_error_FIX_EVEN_UNPARSABLE",
        "2_files_with_lint_errors_1_unsuppressed_parse_error",
    ],
)
def test__cli__fix_error_handling_behavior(sql, fix_args, fixed, exit_code, tmpdir):
    """Tests how "fix" behaves wrt parse errors, exit code, etc."""
    if not isinstance(sql, list):
        sql = [sql]
    if not isinstance(fixed, list):
        fixed = [fixed]
    assert len(sql) == len(fixed)
    tmp_path = pathlib.Path(str(tmpdir))
    for idx, this_sql in enumerate(sql):
        filepath = tmp_path / f"testing{idx + 1}.sql"
        filepath.write_text(textwrap.dedent(this_sql))
    with tmpdir.as_cwd():
        with pytest.raises(SystemExit) as e:
            fix(
                fix_args
                # Use the short dialect option
                + ["-d", "ansi"]
            )
        assert exit_code == e.value.code
    for idx, this_fixed in enumerate(fixed):
        fixed_path = tmp_path / f"testing{idx + 1}FIXED.sql"
        if this_fixed is not None:
            assert textwrap.dedent(this_fixed) == fixed_path.read_text()
        else:
            # A None value indicates "sqlfluff fix" should have skipped any
            # fixes for this file. To confirm this, we verify that the output
            # file WAS NOT EVEN CREATED.
            assert not fixed_path.is_file()


@pytest.mark.parametrize(
    "method,fix_even_unparsable",
    [
        ("command-line", False),
        ("command-line", True),
        ("config-file", False),
        ("config-file", True),
    ],
)
def test_cli_fix_even_unparsable(
    method: str, fix_even_unparsable: bool, monkeypatch, tmpdir
):
    """Test the fix_even_unparsable option works from cmd line and config."""
    sql_filename = "fix_even_unparsable.sql"
    sql_path = str(tmpdir / sql_filename)
    with open(sql_path, "w") as f:
        print(
            """SELECT my_col
FROM my_schema.my_table
where processdate ! 3
""",
            file=f,
        )
    options = [
        "--dialect",
        "ansi",
        "--fixed-suffix=FIXED",
        sql_path,
    ]
    if method == "command-line":
        if fix_even_unparsable:
            options.append("--FIX-EVEN-UNPARSABLE")
    else:
        assert method == "config-file"
        with open(str(tmpdir / ".sqlfluff"), "w") as f:
            print(
                f"[sqlfluff]\nfix_even_unparsable = {fix_even_unparsable}",
                file=f,
            )
    # TRICKY: Switch current directory to the one with the SQL file. Otherwise,
    # the setting doesn't work. That's because SQLFluff reads it in
    # sqlfluff.cli.commands.fix(), prior to reading any file-specific settings
    # (down in sqlfluff.core.linter.Linter._load_raw_file_and_config()).
    monkeypatch.chdir(str(tmpdir))
    invoke_assert_code(
        ret_code=0 if fix_even_unparsable else 1,
        args=[
            fix,
            options,
        ],
    )
    fixed_path = str(tmpdir / "fix_even_unparsableFIXED.sql")
    if fix_even_unparsable:
        with open(fixed_path, "r") as f:
            fixed_sql = f.read()
            assert (
                fixed_sql
                == """SELECT my_col
FROM my_schema.my_table
WHERE processdate ! 3
"""
            )
    else:
        assert not os.path.isfile(fixed_path)


@pytest.mark.parametrize("command", [fix, cli_format], ids=["fix", "format"])
@pytest.mark.parametrize(
    "config_suffix, cli_suffix, expected_suffix",
    [
        ("_fixed", None, "_fixed"),
        ("0", None, "0"),
        ("123", None, "123"),
        ("_fixed", "_cli", "_cli"),
        ("_fixed", "", ""),
        (None, None, ""),
    ],
    ids=[
        "config",
        "config-numeric-zero",
        "config-numeric-nonzero",
        "cli-override",
        "explicit-empty",
        "default",
    ],
)
def test_cli_fixed_suffix_configuration(
    command, config_suffix, cli_suffix, expected_suffix, tmp_path, monkeypatch
):
    """A CLI suffix overrides config, including an explicitly empty suffix."""
    source = tmp_path / "query.sql"
    source_sql = "SELECT  a FROM t;\n"
    source.write_text(source_sql)
    config = "[sqlfluff]\ndialect = ansi\n"
    if config_suffix is not None:
        config += f"fixed_suffix = {config_suffix}\n"
    (tmp_path / ".sqlfluff").write_text(config)
    monkeypatch.chdir(tmp_path)

    args = ["--disable-progress-bar"]
    if command is fix:
        args += ["--rules", "LT01"]
    if cli_suffix is not None:
        args += ["--fixed-suffix", cli_suffix]
    invoke_assert_code(ret_code=0, args=[command, args + ["query.sql"]])

    output = tmp_path / f"query{expected_suffix}.sql"
    assert output.read_text() == "SELECT a FROM t;\n"
    assert source.read_text() == (source_sql if expected_suffix else output.read_text())
    assert sorted(path.name for path in tmp_path.glob("*.sql")) == (
        ["query.sql"] if not expected_suffix else ["query.sql", output.name]
    )


def test_cli_fixed_suffix_check_confirmation(tmp_path, monkeypatch):
    """Fix --check uses the configured suffix after confirmation."""
    (tmp_path / ".sqlfluff").write_text(
        "[sqlfluff]\ndialect = ansi\nfixed_suffix = _fixed\n"
    )
    source = tmp_path / "query.sql"
    source.write_text("SELECT  a FROM t;\n")
    monkeypatch.chdir(tmp_path)

    invoke_assert_code(
        ret_code=0,
        args=[fix, ["--rules", "LT01", "--check", "query.sql"]],
        cli_input="y",
    )
    assert source.read_text() == "SELECT  a FROM t;\n"
    assert (tmp_path / "query_fixed.sql").read_text() == "SELECT a FROM t;\n"


@pytest.mark.parametrize("command", [fix, cli_format], ids=["fix", "format"])
def test_cli_fixed_suffix_stdin(command, tmp_path, monkeypatch):
    """Configured suffix does not change the stdin-to-stdout fix path."""
    (tmp_path / ".sqlfluff").write_text(
        "[sqlfluff]\ndialect = ansi\nfixed_suffix = _fixed\n"
    )
    monkeypatch.chdir(tmp_path)
    args = ["--disable-progress-bar"]
    if command is fix:
        args += ["--rules", "LT01"]
    result = invoke_assert_code(
        ret_code=0, args=[command, args + ["-"]], cli_input="SELECT  a FROM t;\n"
    )
    assert result.stdout == "SELECT a FROM t;\n"
    assert list(tmp_path.glob("*.sql")) == []


@pytest.mark.parametrize(
    "stdin,rules,stdout",
    [
        ("select * from t", "LT02", "select * from t"),  # no change
        (
            " select * from t",
            "LT02",
            "select * from t",
        ),  # fix preceding whitespace
    ],
)
def test__cli__command_fix_stdin(stdin, rules, stdout):
    """Check stdin input for fix works."""
    result = invoke_assert_code(
        args=[
            fix,
            ("-", "--rules", rules, "--disable-progress-bar", "--dialect=ansi"),
        ],
        cli_input=stdin,
    )
    assert result.stdout == stdout
    assert result.stderr == ""


@pytest.mark.parametrize(
    "stdin,stdout",
    [
        ("select * from t\n", "select * from t\n"),  # no change
        (
            "   select    *    FRoM     t    ",
            "select * from t\n",
        ),
        (
            # Check that warnings related to parsing errors on input don't
            # go to stdout. This query shouldn't change, but stdout should
            # remain clean.
            # https://github.com/sqlfluff/sqlfluff/issues/5327
            "select\n"
            "    count(*) over (\n"
            "        order by a desc \n"
            "        range between b row and '10 seconds' following  -- noqa: PRS\n"
            "    ) as c\n"
            "from d\n",
            "select\n"
            "    count(*) over (\n"
            "        order by a desc \n"
            "        range between b row and '10 seconds' following  -- noqa: PRS\n"
            "    ) as c\n"
            "from d\n",
        ),
    ],
)
def test__cli__command_format_stdin(stdin, stdout):
    """Check stdin input for fix works."""
    result = invoke_assert_code(
        args=[
            cli_format,
            ("-", "--disable-progress-bar", "--dialect=ansi"),
        ],
        cli_input=stdin,
    )
    assert result.stdout == stdout


def test__cli__command_fix_stdin_logging_to_stderr(monkeypatch):
    """Check that logging goes to stderr when stdin is passed to fix."""
    perfect_sql = "select col from table"

    class MockLinter(sqlfluff.core.Linter):
        @classmethod
        def lint_fix_parsed(cls, *args, **kwargs):
            cls._warn_unfixable("<FAKE CODE>")
            return super().lint_fix_parsed(*args, **kwargs)

    monkeypatch.setattr(sqlfluff.cli.commands, "Linter", MockLinter)
    result = invoke_assert_code(
        args=[fix, ("-", "--rules=LT02", "--dialect=ansi")],
        cli_input=perfect_sql,
    )

    assert result.stdout == perfect_sql
    assert "<FAKE CODE>" in result.stderr


def test__cli__command_fix_stdin_safety():
    """Check edge cases regarding safety when fixing stdin."""
    perfect_sql = "select col from table"

    # just prints the very same thing
    result = invoke_assert_code(
        args=[fix, ("-", "--disable-progress-bar", "--dialect=ansi")],
        cli_input=perfect_sql,
    )
    assert result.stdout.strip() == perfect_sql
    assert result.stderr == ""


@pytest.mark.parametrize(
    "sql,exit_code,params,assert_stderr_contains",
    [
        (
            "create TABLE {{ params.dsfsdfds }}.t (a int)",
            1,
            "-v",
            "Fix aborted due to unparsable template variables.",
        ),  # template error
        ("create TABLE a.t (a int)", 0, "", ""),  # fixable error
        ("create table a.t (a int)", 0, "", ""),  # perfection
        (
            "select col from a join b using (c)",
            1,
            "-v",
            "Unfixable violations detected.",
        ),  # unfixable error (using)
    ],
)
def test__cli__command_fix_stdin_error_exit_code(
    sql, exit_code, params, assert_stderr_contains
):
    """Check that the CLI fails nicely if fixing a templated stdin."""
    invoke_assert_code(
        ret_code=exit_code,
        args=[fix, ((params,) if params else ()) + ("--dialect=ansi", "-")],
        cli_input=sql,
        assert_stderr_contains=assert_stderr_contains,
    )


@pytest.mark.parametrize(
    "rule,fname,prompt,exit_code,fix_exit_code",
    [
        ("LT01", "test/fixtures/linter/indentation_errors.sql", "y", 0, 0),
        ("LT01", "test/fixtures/linter/indentation_errors.sql", "n", 1, 1),
    ],
)
def test__cli__command__fix_check(rule, fname, prompt, exit_code, fix_exit_code):
    """Round trip test, using the prompts."""
    with open(fname) as test_file:
        generic_roundtrip_test(
            test_file,
            rule,
            check=True,
            final_exit_code=exit_code,
            fix_input=prompt,
            fix_exit_code=fix_exit_code,
        )


@pytest.mark.parametrize("serialize", ["yaml", "json"])
@pytest.mark.parametrize("write_file", [None, "outfile"])
def test__cli__command_parse_serialize_from_stdin(serialize, write_file, tmp_path):
    """Check that the parser serialized output option is working.

    This tests both output to stdout and output to file.

    Not going to test for the content of the output as that is subject to change.
    """
    cmd_args = ("-", "--format", serialize, "--dialect=ansi")

    if write_file:
        target_file = os.path.join(tmp_path, write_file + "." + serialize)
        cmd_args += ("--write-output", target_file)

    result = invoke_assert_code(
        args=[parse, cmd_args],
        cli_input="select * from tbl",
    )

    if write_file:
        with open(target_file, "r") as payload_file:
            result_payload = payload_file.read()
    else:
        result_payload = result.stdout

    if serialize == "json":
        result = json.loads(result_payload)
    elif serialize == "yaml":
        result = yaml.safe_load(result_payload)
    else:
        raise Exception
    result = result[0]  # only one file
    assert result["filepath"] == "stdin"


@pytest.mark.parametrize("serialize", ["yaml", "json", "none"])
@pytest.mark.parametrize(
    "sql,rules,expected,exit_code",
    [
        (
            "select * from tbl",
            "CP01",
            [
                {
                    "filepath": "stdin",
                    "statistics": {
                        "raw_segments": 12,
                        "segments": 24,
                        "source_chars": 17,
                        "templated_chars": 17,
                    },
                    # Empty list because no violations.
                    "violations": [],
                }
            ],
            0,
        ),
        (
            "SElect * from tbl",
            "CP01",
            [
                {
                    "filepath": "stdin",
                    "violations": [
                        {
                            "code": "CP01",
                            "start_line_no": 1,
                            "start_line_pos": 1,
                            "start_file_pos": 0,
                            "end_line_no": 1,
                            "end_line_pos": 7,
                            "end_file_pos": 6,
                            "description": "Keywords must be consistently upper case.",
                            "name": "capitalisation.keywords",
                            "warning": False,
                            "fixes": [
                                {
                                    "type": "replace",
                                    "edit": "SELECT",
                                    "start_line_no": 1,
                                    "start_line_pos": 1,
                                    "start_file_pos": 0,
                                    "end_line_no": 1,
                                    "end_line_pos": 7,
                                    "end_file_pos": 6,
                                }
                            ],
                        },
                        {
                            "code": "CP01",
                            "start_line_no": 1,
                            "start_line_pos": 10,
                            "start_file_pos": 9,
                            "end_line_no": 1,
                            "end_line_pos": 14,
                            "end_file_pos": 13,
                            "description": "Keywords must be consistently upper case.",
                            "name": "capitalisation.keywords",
                            "warning": False,
                            "fixes": [
                                {
                                    "type": "replace",
                                    "edit": "FROM",
                                    "start_line_no": 1,
                                    "start_line_pos": 10,
                                    "start_file_pos": 9,
                                    "end_line_no": 1,
                                    "end_line_pos": 14,
                                    "end_file_pos": 13,
                                }
                            ],
                        },
                    ],
                    "statistics": {
                        "raw_segments": 12,
                        "segments": 24,
                        "source_chars": 17,
                        "templated_chars": 17,
                    },
                    # NOTE: There will be a timings section too, but we're not
                    # going to test that.
                }
            ],
            1,
        ),
        # Test serialisation with a source only fix.
        (
            "SELECT {{1}}",
            "JJ01",
            [
                {
                    "filepath": "stdin",
                    "violations": [
                        {
                            "code": "JJ01",
                            "start_line_no": 1,
                            "start_line_pos": 8,
                            "start_file_pos": 7,
                            "end_line_no": 1,
                            "end_line_pos": 13,
                            "end_file_pos": 12,
                            "description": (
                                "Jinja tags should have a single whitespace on "
                                "either side: {{1}}"
                            ),
                            "name": "jinja.padding",
                            "warning": False,
                            "fixes": [
                                {
                                    "type": "replace",
                                    "edit": "{{ 1 }}",
                                    "start_line_no": 1,
                                    "start_line_pos": 8,
                                    "start_file_pos": 7,
                                    "end_line_no": 1,
                                    "end_line_pos": 13,
                                    "end_file_pos": 12,
                                }
                            ],
                        },
                    ],
                    "statistics": {
                        "raw_segments": 6,
                        "segments": 11,
                        "source_chars": 12,
                        "templated_chars": 8,
                    },
                    # NOTE: There will be a timings section too, but we're not
                    # going to test that.
                }
            ],
            1,
        ),
    ],
)
def test__cli__command_lint_serialize_from_stdin(
    serialize, sql, rules, expected, exit_code
):
    """Check an explicit serialized return value for a single error."""
    result = invoke_assert_code(
        args=[
            lint,
            (
                "-",
                "--rules",
                rules,
                "--format",
                serialize,
                "--disable-progress-bar",
                "--dialect=ansi",
            ),
        ],
        cli_input=sql,
        ret_code=exit_code,
    )

    if serialize == "json":
        result = json.loads(result.stdout)
        # Drop any timing section (because it's less determinate)
        for record in result:
            if "timings" in record:
                del record["timings"]
        assert result == expected
    elif serialize == "yaml":
        result = yaml.safe_load(result.stdout)
        # Drop any timing section (because it's less determinate)
        for record in result:
            if "timings" in record:
                del record["timings"]
        assert result == expected
    elif serialize == "none":
        assert result.stdout == ""
    else:
        raise Exception


@pytest.mark.parametrize(
    "command",
    [
        [lint, ("this_file_does_not_exist.sql")],
        [fix, ("this_file_does_not_exist.sql")],
    ],
)
def test__cli__command_fail_nice_not_found(command):
    """Check commands fail as expected when then don't find files."""
    invoke_assert_code(
        args=command,
        ret_code=2,
        assert_stderr_contains=(
            "User Error: Specified path does not exist. Check it/they "
            "exist(s): this_file_does_not_exist.sql"
        ),
    )


def test__cli__command_invalid_pyproject_toml_user_error(monkeypatch):
    """Invalid pyproject.toml should surface a concise user error."""
    import sqlfluff.core.config.loader as config_loader

    original_load_config_at_path = config_loader.load_config_at_path
    home_path = os.path.expanduser("~")
    project_root = pathlib.Path.cwd().resolve()

    def safe_load_config_at_path(path):
        if os.path.abspath(path) == os.path.abspath(home_path):
            return {}
        return original_load_config_at_path(path)

    monkeypatch.setattr(config_loader, "load_config_at_path", safe_load_config_at_path)

    project_path = None
    sql_file = None
    for candidate in (pathlib.Path(tempfile.gettempdir()), project_root.parent):
        candidate = candidate.resolve()
        if candidate == project_root or project_root in candidate.parents:
            continue
        try:
            project_path = pathlib.Path(tempfile.mkdtemp(dir=str(candidate)))
            (project_path / "pyproject.toml").write_text(
                '\ufeff[tool.sqlfluff.core]\ndialect = "ansi"\n',
                encoding="utf-8",
            )
            sql_file = project_path / "query.sql"
            sql_file.write_text("select 1", encoding="utf-8")
            break
        except PermissionError:
            if project_path is not None:
                shutil.rmtree(project_path, ignore_errors=True)
            project_path = None
            sql_file = None
            continue

    if project_path is None or sql_file is None:
        pytest.skip("No writable temp directory available outside the project root.")

    try:
        result = invoke_assert_code(
            ret_code=2,
            args=[lint, ["--dialect", "ansi", str(sql_file)]],
            assert_stderr_contains="User Error: Failed to parse TOML config file",
        )
    finally:
        clear_config_caches()
        shutil.rmtree(project_path, ignore_errors=True)

    stderr = result.stderr.replace("\\", "/")
    assert str(project_path / "pyproject.toml").replace("\\", "/") in stderr
    assert "UTF-8 BOM" in stderr
    assert "Traceback" not in result.output


@patch("click.utils.should_strip_ansi")
@patch("sys.stdout.isatty")
@pytest.mark.parametrize(
    "flag, env_var, is_tty, has_color",
    [
        (None, None, True, True),
        (None, None, False, False),
        ("--nocolor", None, True, False),
        ("--color", None, True, True),
        ("--color", None, False, True),
        (None, "1", True, False),
        (None, "true", True, False),
        (None, "True", True, False),
        (None, "False", True, False),
        (None, "anything", True, False),
        (None, "", True, True),
        ("--color", "1", True, True),
        ("--color", "1", False, True),
    ],
)
def test__cli__command_lint_nocolor(
    isatty, should_strip_ansi, capsys, tmpdir, flag, env_var, is_tty, has_color
):
    """Test the --nocolor option prevents color output."""
    # Patch these two functions to control whether output behaves like a TTY.
    no_color_flag = [flag] if flag else []
    if env_var is not None:
        os.environ["NO_COLOR"] = env_var
    elif "NO_COLOR" in os.environ:
        os.environ.pop("NO_COLOR")

    isatty.return_value = is_tty
    should_strip_ansi.return_value = False
    fpath = "test/fixtures/linter/indentation_errors.sql"
    output_file = str(tmpdir / "result.txt")
    cmd_args = [
        "--verbose",
        *no_color_flag,
        "--dialect",
        "ansi",
        "--disable-progress-bar",
        fpath,
        "--write-output",
        output_file,
    ]
    with pytest.raises(SystemExit):
        lint(cmd_args)
    out = capsys.readouterr()[0]
    with open(output_file, "r") as f:
        file_contents = f.read()
    assert contains_ansi_escape(out + file_contents) == has_color


@pytest.mark.parametrize(
    "serialize",
    [
        "human",
        "yaml",
        "json",
        "sarif",
        "github-annotation",
        "github-annotation-native",
        "gitlab",
        "none",
    ],
)
@pytest.mark.parametrize("write_file", [None, "outfile"])
def test__cli__command_lint_serialize_multiple_files(serialize, write_file, tmp_path):
    """Test the output formats for multiple files.

    This tests runs both stdout checking and file checking.
    """
    fpath1 = "test/fixtures/linter/indentation_errors.sql"
    fpath2 = "test/fixtures/linter/multiple_sql_errors.sql"

    cmd_args = (
        fpath1,
        fpath2,
        "--format",
        serialize,
        "--disable-progress-bar",
    )

    if write_file:
        ext = {
            "human": ".txt",
            "yaml": ".yaml",
        }
        target_file = os.path.join(tmp_path, write_file + ext.get(serialize, ".json"))
        cmd_args += ("--write-output", target_file)

    # note the file is in here twice. two files = two payloads.
    result = invoke_assert_code(
        args=[lint, cmd_args],
        ret_code=1,
    )

    # NOTE: The "none" serializer doesn't write a file even if specified.
    if write_file and serialize != "none":
        with open(target_file, "r") as payload_file:
            result_payload = payload_file.read()
    else:
        result_payload = result.stdout

    # Print for debugging.
    payload_length = len(result_payload.split("\n"))
    print("=== BEGIN RESULT OUTPUT")
    print(result_payload)
    print("=== END RESULT OUTPUT")
    print("Result length:", payload_length)

    if serialize == "human":
        assert payload_length == 25 if write_file else 34
    elif serialize == "none":
        assert payload_length == 1  # There will be a single newline.
    elif serialize == "json":
        result = json.loads(result_payload)
        assert len(result) == 2
    elif serialize == "yaml":
        result = yaml.safe_load(result_payload)
        assert len(result) == 2
    elif serialize == "sarif":
        result = json.loads(result_payload)
        # Verify SARIF structure
        assert result["$schema"].startswith(
            "https://raw.githubusercontent.com/oasis-tcs/sarif-spec/master/Schemata/"
        )
        assert result["version"] == "2.1.0"
        assert len(result["runs"]) == 1
        run = result["runs"][0]
        assert run["tool"]["driver"]["name"] == "SQLFluff"
        # Should have results from 2 files
        filepaths = {
            r["locations"][0]["physicalLocation"]["artifactLocation"]["uri"]
            for r in run["results"]
        }
        assert len(filepaths) == 2
    elif serialize == "github-annotation":
        result = json.loads(result_payload)
        filepaths = {r["file"] for r in result}
        assert len(filepaths) == 2
    elif serialize == "gitlab":
        result = json.loads(result_payload)
        filepaths = {r["location"]["path"] for r in result}
        assert len(filepaths) == 2
    elif serialize == "github-annotation-native":
        result = result_payload.split("\n")
        # SQLFluff produces trailing newline
        if result[-1] == "":
            del result[-1]
        assert len(result) == 16
    else:
        raise Exception


@pytest.mark.parametrize(
    "sql,code,help_uri",
    [
        (
            "SELECT a  + b FROM tbl\n",
            "LT01",
            "https://docs.sqlfluff.com/en/stable/perma/rule/LT01.html",
        ),
        # Parse errors have no rule page, so no link.
        ("SELECT FROM WHERE (\n", "PRS", None),
    ],
)
def test__cli__command_lint_sarif_help_uri(sql, code, help_uri):
    """SARIF output only links to documentation for rules which have a page."""
    result = invoke_assert_code(
        ret_code=1,
        args=[lint, ("-", "--dialect", "ansi", "--format", "sarif")],
        cli_input=sql,
    )
    run = json.loads(result.stdout)["runs"][0]
    rules = {rule["id"]: rule for rule in run["tool"]["driver"]["rules"]}
    if help_uri is None:
        assert "helpUri" not in rules[code]
    else:
        assert rules[code]["helpUri"] == help_uri


def test__cli__command_lint_serialize_github_annotation():
    """Test format of github-annotation output."""
    fpath = "test/fixtures/linter/identifier_capitalisation.sql"
    result = invoke_assert_code(
        args=[
            lint,
            (
                fpath,
                "--format",
                "github-annotation",
                "--annotation-level",
                "warning",
                "--disable-progress-bar",
            ),
        ],
        ret_code=1,
    )
    result = json.loads(result.stdout)
    assert result == [
        {
            "annotation_level": "warning",
            # Normalise paths to control for OS variance
            "file": os.path.normpath(
                "test/fixtures/linter/identifier_capitalisation.sql"
            ),
            "start_line": 3,
            "end_line": 3,
            "message": "RF02: Unqualified reference 'foo' found in select with more "
            "than one referenced table/view.",
            "start_column": 5,
            "end_column": 8,
            "title": "SQLFluff",
        },
        {
            "annotation_level": "warning",
            # Normalise paths to control for OS variance
            "file": os.path.normpath(
                "test/fixtures/linter/identifier_capitalisation.sql"
            ),
            "start_line": 4,
            "end_line": 4,
            "message": "LT02: Expected indent of 8 spaces.",
            "start_column": 1,
            "end_column": 5,
            "title": "SQLFluff",
        },
        {
            "annotation_level": "warning",
            # Normalise paths to control for OS variance
            "file": os.path.normpath(
                "test/fixtures/linter/identifier_capitalisation.sql"
            ),
            "start_line": 4,
            "end_line": 4,
            "message": "AL02: Implicit/explicit aliasing of columns.",
            "start_column": 5,
            "end_column": 8,
            "title": "SQLFluff",
        },
        {
            "annotation_level": "warning",
            # Normalise paths to control for OS variance
            "file": os.path.normpath(
                "test/fixtures/linter/identifier_capitalisation.sql"
            ),
            "start_line": 4,
            "end_line": 4,
            "message": "CP02: Unquoted identifiers must be consistently lower case.",
            "start_column": 5,
            "end_column": 8,
            "title": "SQLFluff",
        },
        {
            # Warnings should come through as notices.
            "annotation_level": "notice",
            # Normalise paths to control for OS variance
            "file": os.path.normpath(
                "test/fixtures/linter/identifier_capitalisation.sql"
            ),
            "start_line": 5,
            "end_line": 5,
            "message": "CP01: Keywords must be consistently lower case.",
            "start_column": 1,
            "end_column": 5,
            "title": "SQLFluff",
        },
        {
            "annotation_level": "warning",
            # Normalise paths to control for OS variance
            "file": os.path.normpath(
                "test/fixtures/linter/identifier_capitalisation.sql"
            ),
            "start_line": 5,
            "end_line": 5,
            "message": "CP02: Unquoted identifiers must be consistently lower case.",
            "start_column": 12,
            "end_column": 16,
            "title": "SQLFluff",
        },
        {
            "annotation_level": "warning",
            # Normalise paths to control for OS variance
            "file": os.path.normpath(
                "test/fixtures/linter/identifier_capitalisation.sql"
            ),
            "start_line": 5,
            "end_line": 5,
            "message": "CP02: Unquoted identifiers must be consistently lower case.",
            "start_column": 18,
            "end_column": 22,
            "title": "SQLFluff",
        },
    ]


@pytest.mark.parametrize(
    "filename,expected_output",
    [
        (
            "test/fixtures/linter/identifier_capitalisation.sql",
            (
                "::group::{filename}\n"
                "::error title=SQLFluff,file={filename},"
                "line=3,col=5,endLine=3,endColumn=8::"
                "RF02: Unqualified reference 'foo' found in select with more than one "
                "referenced table/view. [references.qualification]\n"
                "::error title=SQLFluff,file={filename},"
                "line=4,col=1,endLine=4,endColumn=5::"
                "LT02: Expected indent of 8 spaces. [layout.indent]\n"
                "::error title=SQLFluff,file={filename},"
                "line=4,col=5,endLine=4,endColumn=8::"
                "AL02: Implicit/explicit aliasing of columns. [aliasing.column]\n"
                "::error title=SQLFluff,file={filename},"
                "line=4,col=5,endLine=4,endColumn=8::"
                "CP02: Unquoted identifiers must be consistently lower case. "
                "[capitalisation.identifiers]\n"
                # Warnings should always come through as notices.
                "::notice title=SQLFluff,file={filename},"
                "line=5,col=1,endLine=5,endColumn=5::"
                "CP01: Keywords must be consistently lower case. "
                "[capitalisation.keywords]\n"
                "::error title=SQLFluff,file={filename},"
                "line=5,col=12,endLine=5,endColumn=16::"
                "CP02: Unquoted identifiers must be consistently lower case. "
                "[capitalisation.identifiers]\n"
                "::error title=SQLFluff,file={filename},"
                "line=5,col=18,endLine=5,endColumn=22::"
                "CP02: Unquoted identifiers must be consistently lower case. "
                "[capitalisation.identifiers]\n"
                "::endgroup::\n"
                # SQLFluff produces trailing newline
            ),
        ),
        (
            "test/fixtures/linter/jinja_spacing.sql",
            (
                "::group::{filename}\n"
                # NOTE: AM04 is anchored on the wildcard, which is literal
                # even though the table reference beside it is templated.
                "::error title=SQLFluff,file={filename},"
                "line=3,col=8,endLine=3,endColumn=9::AM04: "
                "Query produces an unknown number of result columns. "
                "[ambiguous.column_count]\n"
                "::error title=SQLFluff,file={filename},"
                "line=3,col=15,endLine=3,endColumn=22::JJ01: "
                "Jinja tags should have a single whitespace on either "
                # NOTE: Double escaping, because we're going to pass this through a
                # .format() method.
                "side: {{{{foo}}}} "
                "[jinja.padding]\n"
                "::endgroup::\n"
            ),
        ),
    ],
)
def test__cli__command_lint_serialize_github_annotation_native(
    filename, expected_output
):
    """Test format of github-annotation output."""
    # Normalise paths to control for OS variance
    fpath_normalised = os.path.normpath(filename)

    result = invoke_assert_code(
        args=[
            lint,
            (
                filename,
                "--format",
                "github-annotation-native",
                "--annotation-level",
                "error",
                "--disable-progress-bar",
            ),
        ],
        ret_code=1,
    )
    assert result.stdout == expected_output.format(filename=fpath_normalised)


@pytest.mark.parametrize(
    "serialize", ["github-annotation", "github-annotation-native", "gitlab"]
)
def test__cli__command_lint_serialize_annotation_level_error_failure_equivalent(
    serialize,
):
    """Test format of github-annotation output."""
    fpath = "test/fixtures/linter/identifier_capitalisation.sql"
    result_error = invoke_assert_code(
        args=[
            lint,
            (
                fpath,
                "--format",
                serialize,
                "--annotation-level",
                "error",
                "--disable-progress-bar",
            ),
        ],
        ret_code=1,
    )

    result_failure = invoke_assert_code(
        args=[
            lint,
            (
                fpath,
                "--format",
                serialize,
                "--annotation-level",
                "failure",
                "--disable-progress-bar",
            ),
        ],
        ret_code=1,
    )

    assert result_error.stdout == result_failure.stdout


def test__cli__command_lint_serialize_gitlab():
    """Test format of gitlab Code Quality output."""
    fpath = "test/fixtures/linter/identifier_capitalisation.sql"
    result = invoke_assert_code(
        args=[
            lint,
            (
                fpath,
                "--format",
                "gitlab",
                "--annotation-level",
                "warning",
                "--disable-progress-bar",
            ),
        ],
        ret_code=1,
    )
    result = json.loads(result.stdout)
    assert result == [
        {
            "check_name": "RF02",
            "description": "RF02: Unqualified reference 'foo' found in select with more than one "
            "referenced table/view.",
            "severity": "major",
            "fingerprint": "ea72c87b48f117121c9dc88494e7a28c",
            "location": {
                "path": "test/fixtures/linter/identifier_capitalisation.sql",
                "positions": {
                    "begin": {
                        "line": 3,
                        "column": 5,
                    },
                    "end": {
                        "line": 3,
                        "column": 8,
                    },
                },
            },
        },
        {
            "check_name": "LT02",
            "description": "LT02: Expected indent of 8 spaces.",
            "severity": "major",
            "fingerprint": "2ff34290e123cd2433e5c99851980992",
            "location": {
                "path": "test/fixtures/linter/identifier_capitalisation.sql",
                "positions": {
                    "begin": {
                        "line": 4,
                        "column": 1,
                    },
                    "end": {
                        "line": 4,
                        "column": 5,
                    },
                },
            },
        },
        {
            "check_name": "AL02",
            "description": "AL02: Implicit/explicit aliasing of columns.",
            "severity": "major",
            "fingerprint": "2b77945fc8b2c5d3b272ca15017e7494",
            "location": {
                "path": "test/fixtures/linter/identifier_capitalisation.sql",
                "positions": {
                    "begin": {
                        "line": 4,
                        "column": 5,
                    },
                    "end": {
                        "line": 4,
                        "column": 8,
                    },
                },
            },
        },
        {
            "check_name": "CP02",
            "description": "CP02: Unquoted identifiers must be consistently lower case.",
            "severity": "major",
            "fingerprint": "0e3b951371f88c7eba5527dc8391ca23",
            "location": {
                "path": "test/fixtures/linter/identifier_capitalisation.sql",
                "positions": {
                    "begin": {
                        "line": 4,
                        "column": 5,
                    },
                    "end": {
                        "line": 4,
                        "column": 8,
                    },
                },
            },
        },
        {
            "check_name": "CP01",
            "description": "CP01: Keywords must be consistently lower case.",
            "severity": "info",
            "fingerprint": "5edaf68d9dfa280f4391b61343e4a6e8",
            "location": {
                "path": "test/fixtures/linter/identifier_capitalisation.sql",
                "positions": {
                    "begin": {
                        "line": 5,
                        "column": 1,
                    },
                    "end": {
                        "line": 5,
                        "column": 5,
                    },
                },
            },
        },
        {
            "check_name": "CP02",
            "description": "CP02: Unquoted identifiers must be consistently lower case.",
            "severity": "major",
            "fingerprint": "f65871bbe27ff3bad777629aa7a97b24",
            "location": {
                "path": "test/fixtures/linter/identifier_capitalisation.sql",
                "positions": {
                    "begin": {
                        "line": 5,
                        "column": 12,
                    },
                    "end": {
                        "line": 5,
                        "column": 16,
                    },
                },
            },
        },
        {
            "check_name": "CP02",
            "description": "CP02: Unquoted identifiers must be consistently lower case.",
            "severity": "major",
            "fingerprint": "a7cbc8b53f1c7ca425770b9504d6752d",
            "location": {
                "path": "test/fixtures/linter/identifier_capitalisation.sql",
                "positions": {
                    "begin": {
                        "line": 5,
                        "column": 18,
                    },
                    "end": {
                        "line": 5,
                        "column": 22,
                    },
                },
            },
        },
    ]


@pytest.mark.parametrize(
    "path_kind", ["omitted", "dot", "relative", "dot-relative", "absolute", "file"]
)
@pytest.mark.parametrize("write_output", [False, True])
def test__cli__command_lint_gitlab_relative_paths(
    tmp_path, monkeypatch, path_kind, write_output
):
    """GitLab paths and fingerprints do not depend on the input path form."""
    models = tmp_path / "models"
    models.mkdir()
    sql_file = models / "query.sql"
    sql_file.write_text("SELECT  1;\n", encoding="utf8")
    monkeypatch.chdir(tmp_path)
    paths = {
        "omitted": (),
        "dot": (".",),
        "relative": ("models",),
        "dot-relative": ("./models",),
        "absolute": (str(models),),
        "file": (str(sql_file),),
    }
    options = (
        "--ignore-local-config",
        "--dialect",
        "ansi",
        "--rules",
        "LT01",
        "--format",
        "gitlab",
        "--disable-progress-bar",
    )
    reference = invoke_assert_code(args=[lint, ("models", *options)], ret_code=1)
    output_options = ("--write-output", "report.json") if write_output else ()
    result = invoke_assert_code(
        args=[lint, (*paths[path_kind], *options, *output_options)], ret_code=1
    )
    output = (
        (tmp_path / "report.json").read_text(encoding="utf8")
        if write_output
        else result.stdout
    )
    report = json.loads(output)
    assert len(report) == 1
    assert report[0]["location"]["path"] == "models/query.sql"
    assert report == json.loads(reference.stdout)


@pytest.mark.parametrize("write_output", [False, True])
def test__cli__command_lint_gitlab_cross_drive_path(
    tmp_path, monkeypatch, write_output
):
    """An unrelativizable path does not prevent reporting it or other files."""
    cross_drive_file = tmp_path / "cross-drive.sql"
    cross_drive_file.write_text("SELECT  1;\n", encoding="utf8")
    (tmp_path / "same-drive.sql").write_text("SELECT  2;\n", encoding="utf8")
    monkeypatch.chdir(tmp_path)
    original_relpath = os.path.relpath

    def cross_drive_relpath(path, *args, **kwargs):
        if os.fspath(path) == str(cross_drive_file):
            raise ValueError("path is on a different mount")
        return original_relpath(path, *args, **kwargs)

    monkeypatch.setattr(os.path, "relpath", cross_drive_relpath)
    output_options = ("--write-output", "report.json") if write_output else ()
    result = invoke_assert_code(
        args=[
            lint,
            (
                str(tmp_path),
                "--ignore-local-config",
                "--dialect",
                "ansi",
                "--rules",
                "LT01",
                "--format",
                "gitlab",
                "--disable-progress-bar",
                *output_options,
            ),
        ],
        ret_code=1,
    )
    output = (
        (tmp_path / "report.json").read_text(encoding="utf8")
        if write_output
        else result.stdout
    )
    report = json.loads(output)
    assert [finding["location"]["path"] for finding in report] == [
        str(cross_drive_file).replace("\\", "/"),
        "same-drive.sql",
    ]
    assert all(finding["check_name"] == "LT01" for finding in report)


def test__cli__command_lint_gitlab_preserves_json_paths(tmp_path, monkeypatch):
    """Other output formats retain their existing absolute file paths."""
    sql_file = tmp_path / "query.sql"
    sql_file.write_text("SELECT  1;\n", encoding="utf8")
    monkeypatch.chdir(tmp_path)
    result = invoke_assert_code(
        args=[
            lint,
            (
                str(sql_file),
                "--ignore-local-config",
                "--dialect",
                "ansi",
                "--rules",
                "LT01",
                "--format",
                "json",
                "--disable-progress-bar",
            ),
        ],
        ret_code=1,
    )
    assert json.loads(result.stdout)[0]["filepath"] == str(sql_file)


def test__cli__command_lint_serialize_gitlab_parse_error():
    """Test gitlab Code Quality output for a failed parse."""
    fpath = "test/fixtures/linter/parse_error.sql"
    result = invoke_assert_code(
        args=[
            lint,
            (
                fpath,
                "--format",
                "gitlab",
                "--annotation-level",
                "warning",
                "--disable-progress-bar",
            ),
        ],
        ret_code=1,
    )
    result = json.loads(result.stdout)
    assert result == [
        {
            "check_name": "PRS",
            "description": "PRS: Line 1, Position 1: Found unparsable section: 'SELECT'. Expected: <Delimited: [<Ref: 'SelectClauseElementSegment'>]> after <WordSegment: ([L:  1, ...",
            "severity": "major",
            "fingerprint": "9319cfff6469f2165074d8033911e5b7",
            "location": {
                "path": "test/fixtures/linter/parse_error.sql",
                "positions": {
                    "begin": {
                        "line": 1,
                        "column": 1,
                    },
                    "end": {
                        "line": 1,
                        "column": 7,
                    },
                },
            },
        },
    ]


def test__cli__command_lint_templated_rule_exception(tmp_path, monkeypatch):
    """A rule crash remains in JSON, fails lint, and does not stop other files."""
    from sqlfluff.rules.capitalisation.CP01 import Rule_CP01

    original_eval = Rule_CP01._eval

    def fail_on_template(self, context):
        if not context.segment.pos_marker.is_literal():
            raise RuntimeError("rule failed")
        return original_eval(self, context)

    monkeypatch.setattr(Rule_CP01, "_eval", fail_on_template)
    monkeypatch.setattr(Rule_CP01, "_eval_rust", lambda self, context: None)
    (tmp_path / "a.sql").write_text("{{ 'select' }} 1\n", encoding="utf8")
    (tmp_path / "b.sql").write_text("select 2\n", encoding="utf8")
    result = invoke_assert_code(
        args=[
            lint,
            (
                str(tmp_path),
                "--ignore-local-config",
                "--dialect",
                "ansi",
                "--rules",
                "CP01",
                "--format",
                "json",
                "--processes",
                "1",
                "--disable-progress-bar",
            ),
        ],
        ret_code=1,
    )
    records = json.loads(result.stdout)
    assert len(records) == 2
    assert records[0]["violations"][0]["description"].startswith(
        "Unexpected exception: rule failed;"
    )
    assert records[0]["violations"][0]["code"] == "CP01"
    assert records[1]["violations"] == []


def test___main___help():
    """Test that the CLI can be access via __main__."""
    # nonzero exit is good enough
    subprocess.check_output(
        [sys.executable, "-m", "sqlfluff", "--help"], env=os.environ
    )


@pytest.mark.parametrize(
    "encoding_in,encoding_out",
    [
        ("utf-8", "ascii"),
        ("utf-8-sig", "utf-8-sig"),
        ("utf-32", "utf-32"),
    ],
)
def test_encoding(encoding_in, encoding_out):
    """Check the encoding of the test file remains the same after fix is applied."""
    with open("test/fixtures/linter/indentation_errors.sql", "r") as testfile:
        generic_roundtrip_test(
            testfile,
            "LT01",
            input_file_encoding=encoding_in,
            output_file_encoding=encoding_out,
        )


@pytest.mark.parametrize(
    "encoding,method,expect_success",
    [
        ("utf-8", "command-line", False),
        ("utf-8-SIG", "command-line", True),
        ("utf-8", "config-file", False),
        ("utf-8-SIG", "config-file", True),
    ],
)
def test_cli_encoding(encoding, method, expect_success, tmpdir):
    """Try loading a utf-8-SIG encoded file using the correct encoding via the cli."""
    sql_path = "test/fixtures/cli/encoding_test.sql"
    if method == "command-line":
        options = [sql_path, "--encoding", encoding]
    else:
        assert method == "config-file"
        with open(str(tmpdir / ".sqlfluff"), "w") as f:
            print(f"[sqlfluff]\ndialect=ansi\nencoding = {encoding}", file=f)
        shutil.copy(sql_path, tmpdir)
        options = [str(tmpdir / "encoding_test.sql")]
    result = invoke_assert_code(
        ret_code=1,
        args=[
            lint,
            options,
        ],
    )
    raw_stdout = repr(result.stdout)

    # Incorrect encoding raises parsing and lexer errors.
    success1 = r"L:   1 | P:   1 |  LXR |" not in raw_stdout
    success2 = r"L:   1 | P:   1 |  PRS |" not in raw_stdout
    assert success1 == expect_success
    assert success2 == expect_success


def test_cli_no_disable_noqa_flag():
    """Test that unset --disable-noqa flag respects inline noqa comments."""
    invoke_assert_code(
        ret_code=0,
        args=[
            lint,
            ["test/fixtures/cli/disable_noqa_test.sql"],
        ],
    )


def test_cli_disable_noqa_flag():
    """Test that --disable-noqa flag ignores inline noqa comments."""
    invoke_assert_code(
        ret_code=1,
        args=[
            lint,
            [
                "test/fixtures/cli/disable_noqa_test.sql",
                "--disable-noqa",
            ],
        ],
        # Linting error is raised even though it is inline ignored.
        assert_stdout_contains=r"L:   6 | P:  11 | CP01 |",
    )


def test_cli_disable_noqa_except_flag():
    """Test that --disable-noqa-except flag ignores inline noqa comments."""
    result = invoke_assert_code(
        ret_code=1,
        args=[
            lint,
            [
                "test/fixtures/cli/disable_noqa_test.sql",
                "--disable-noqa-except",
                "CP01",
            ],
        ],
        # Linting error is raised even though it is inline ignored.
        assert_stdout_contains=r"L:   8 | P:   5 | CP03 |",
    )
    assert r"L:   6 | P:  11 | CP01 |" not in result.stdout


def test_cli_disable_noqa_except_non_rules_flag():
    """Test that --disable-noqa-except flag ignores all inline noqa comments."""
    invoke_assert_code(
        ret_code=1,
        args=[
            lint,
            [
                "test/fixtures/cli/disable_noqa_test.sql",
                "--disable-noqa-except",
                "None",
            ],
        ],
        # Linting error is raised even though it is inline ignored.
        assert_stdout_contains=r"L:   6 | P:  11 | CP01 |",
    )


def test_cli_warn_unused_noqa_flag():
    """Test that --warn-unused-ignores flag works."""
    invoke_assert_code(
        # Return value should still be success.
        ret_code=0,
        args=[
            lint,
            [
                "test/fixtures/cli/disable_noqa_test.sql",
                "--warn-unused-ignores",
            ],
        ],
        # Warning shown.
        assert_stdout_contains=(
            r"L:   5 | P:  18 | NOQA | WARNING: Unused noqa: 'noqa: CP01'"
        ),
    )


def test_cli_get_default_config():
    """`nocolor` and `verbose` values loaded from config if not specified via CLI."""
    config = get_config(
        "test/fixtures/config/toml/pyproject.toml",
        True,
        nocolor=None,
        verbose=None,
        require_dialect=False,
    )
    assert config.get("nocolor") is True
    assert config.get("verbose") == 2


def test_cli_get_config_color_override():
    """`--color` and `--nocolor` set click's output color behavior explicitly."""
    color_config = get_config(None, True, nocolor=False, require_dialect=False)
    no_color_config = get_config(None, True, nocolor=True, require_dialect=False)

    assert color_config.get("color") is True
    assert no_color_config.get("color") is False


def test_cli_lint_quiet_disables_progress_bar():
    """Quiet mode should disable progress output without another flag."""
    previous_disable_progress_bar = progress_bar_configuration.disable_progress_bar
    try:
        progress_bar_configuration.disable_progress_bar = False
        result = invoke_assert_code(
            args=[lint, ["--quiet", "test/fixtures/linter/passing.sql"]]
        )

        assert progress_bar_configuration.disable_progress_bar is True
        assert result.stdout == ""
        assert result.stderr == ""
    finally:
        progress_bar_configuration.disable_progress_bar = previous_disable_progress_bar


@patch(
    "sqlfluff.core.linter.linter.progress_bar_configuration",
    disable_progress_bar=False,
)
class TestProgressBars:
    """Progress bars test cases.

    The tqdm package, used for handling progress bars, is able to tell when it is used
    in a not tty terminal (when `disable` is set to None). In such cases, it just does
    not render anything. To suppress that for testing purposes, we need to set
    implicitly that we don't want to disable it.
    Probably it would be better - cleaner - just to patch `isatty` at some point,
    but I didn't find a way how to do that properly.
    """

    def test_cli_lint_disabled_progress_bar(
        self, mock_disable_progress_bar: MagicMock
    ) -> None:
        """When progress bar is disabled, nothing should be printed into output."""
        result = invoke_assert_code(
            args=[
                lint,
                [
                    "--disable-progress-bar",
                    "test/fixtures/linter/passing.sql",
                ],
            ],
        )
        raw_stderr = repr(result.stderr)

        assert "\rpath test/fixtures/linter/passing.sql:" not in raw_stderr
        assert "\rparsing: 0it" not in raw_stderr
        assert "\r\rlint by rules:" not in raw_stderr

    def test_cli_lint_enabled_progress_bar(
        self, mock_disable_progress_bar: MagicMock
    ) -> None:
        """When progress bar is enabled, there should be some tracks in output."""
        result = invoke_assert_code(
            args=[
                lint,
                [
                    "test/fixtures/linter/passing.sql",
                ],
            ],
        )
        raw_stderr = repr(result.stderr)

        assert r"\rlint by rules:" in raw_stderr
        assert r"\rrule LT01:" in raw_stderr
        assert r"\rrule CV05:" in raw_stderr

    def test_cli_lint_enabled_progress_bar_multiple_paths(
        self, mock_disable_progress_bar: MagicMock
    ) -> None:
        """When progress bar is enabled, there should be some tracks in output."""
        result = invoke_assert_code(
            ret_code=1,
            args=[
                lint,
                [
                    "test/fixtures/linter/passing.sql",
                    "test/fixtures/linter/indentation_errors.sql",
                ],
            ],
        )
        normalised_stderr = repr(result.stderr.replace("\\", "/"))

        assert r"\rfile test/fixtures/linter/passing.sql:" in normalised_stderr
        assert (
            r"\rfile test/fixtures/linter/indentation_errors.sql:" in normalised_stderr
        )
        assert r"\rlint by rules:" in normalised_stderr
        assert r"\rrule LT01:" in normalised_stderr
        assert r"\rrule CV05:" in normalised_stderr

    def test_cli_lint_enabled_progress_bar_multiple_files(
        self, mock_disable_progress_bar: MagicMock
    ) -> None:
        """When progress bar is enabled, there should be some tracks in output."""
        result = invoke_assert_code(
            args=[
                lint,
                [
                    "test/fixtures/linter/multiple_files",
                ],
            ],
        )
        raw_stderr = repr(result.stderr)

        sep = os.sep
        if sys.platform == "win32":
            sep *= 2
        assert (
            r"\rfile test/fixtures/linter/multiple_files/passing.1.sql:".replace(
                "/", sep
            )
            in raw_stderr
        )
        assert (
            r"\rfile test/fixtures/linter/multiple_files/passing.2.sql:".replace(
                "/", sep
            )
            in raw_stderr
        )
        assert (
            r"\rfile test/fixtures/linter/multiple_files/passing.3.sql:".replace(
                "/", sep
            )
            in raw_stderr
        )
        assert r"\rlint by rules:" in raw_stderr
        assert r"\rrule LT01:" in raw_stderr
        assert r"\rrule CV05:" in raw_stderr


multiple_expected_output = """==== finding fixable violations ====
== [test/fixtures/linter/multiple_sql_errors.sql] FAIL
L:  12 | P:   1 | LT02 | Expected indent of 4 spaces. [layout.indent]
L:  44 | P:  12 | ST09 | Joins should list the table referenced earlier first.
                       | [structure.join_condition_order]
==== fixing violations ====
2 fixable linting violations found
Are you sure you wish to attempt to fix these? [Y/n] ...
Invalid input, please enter 'Y' or 'N'
Aborting...
  [4 unfixable linting violations found]
"""


def test__cli__fix_multiple_errors_no_show_errors():
    """Test the fix output."""
    invoke_assert_code(
        ret_code=1,
        args=[
            fix,
            [
                "--check",  # Run in check mode to get the confirmation.
                "--disable-progress-bar",
                "test/fixtures/linter/multiple_sql_errors.sql",
            ],
        ],
        assert_stdout_contains=multiple_expected_output,
    )


def test__cli__fix_multiple_errors_quiet_force():
    """Test the fix --quiet option with --force."""
    invoke_assert_code(
        ret_code=1,
        args=[
            fix,
            [
                "--disable-progress-bar",
                "test/fixtures/linter/multiple_sql_errors.sql",
                "--quiet",
                "-x",
                "_fix",
            ],
        ],
        assert_stdout_contains=(
            """== [test/fixtures/linter/multiple_sql_errors.sql] FIXED
2 fixable linting violations found"""
        ),
    )


def test__cli__fix_multiple_errors_quiet_check():
    """Test the fix --quiet option without --force."""
    invoke_assert_code(
        ret_code=1,
        args=[
            fix,
            [
                "--disable-progress-bar",
                "test/fixtures/linter/multiple_sql_errors.sql",
                "--check",  # Run in check mode to get the confirmation.
                "--quiet",
                "-x",
                "_fix",
            ],
            # Test with the confirmation step.
            "y",
        ],
        assert_stdout_contains=(
            """2 fixable linting violations found
Are you sure you wish to attempt to fix these? [Y/n] ...
== [test/fixtures/linter/multiple_sql_errors.sql] FIXED"""
        ),
    )


def test__cli__fix_multiple_errors_show_errors():
    """Test the fix --show-lint-violations option."""
    result = invoke_assert_code(
        ret_code=1,
        args=[
            fix,
            [
                "--disable-progress-bar",
                "--show-lint-violations",
                "test/fixtures/linter/multiple_sql_errors.sql",
                "--check",  # Run in check mode to get the confirmation.
            ],
        ],
    )
    # We should get a readout of what the error was
    check_a = "4 unfixable linting violations found"
    assert check_a in result.stdout
    # Finally check the WHOLE output to make sure that unexpected newlines are not
    # added. The replace command just accounts for cross platform testing.
    assert "L:  12 | P:   1 | LT02 | Expected indent of 4 spaces." in result.stdout
    assert (
        "L:  36 | P:   9 | RF02 | Unqualified reference 'package_id' found in "
        "select with more than" in result.stdout
    )
    assert (
        "L:  45 | P:  17 | RF02 | Unqualified reference 'owner_type' found in "
        "select with more than" in result.stdout
    )
    # With the joining space counted, this violation wraps onto a second line
    # instead of overflowing the line limit by one character.
    assert (
        "L:  45 | P:  50 | RF02 | Unqualified reference 'app_key' found in "
        "select with" in result.stdout
    )
    assert (
        "                       | more than one referenced table/view." in result.stdout
    )
    assert (
        "L:  42 | P:  45 | RF02 | Unqualified reference 'owner_id' found in "
        "select with more than" in result.stdout
    )


def test__cli__fix_show_parse_errors():
    """Test the fix --show-lint-violations option with parser error."""
    result = invoke_assert_code(
        ret_code=1,
        args=[
            fix,
            [
                "--show-lint-violations",
                "test/fixtures/linter/parse_lex_error.sql",
            ],
        ],
    )
    check_a = "1 templating/parsing errors found"
    assert check_a not in result.stderr
    assert (
        "L:   9 | P:  21 |  PRS | Couldn't find closing bracket for opening bracket."
        in result.stdout
    )
    assert "L:   9 | P:  22 |  LXR | Unable to lex characters: " in result.stdout

    # Calling without show-lint-violations
    result = invoke_assert_code(
        ret_code=1,
        args=[
            fix,
            [
                "test/fixtures/linter/parse_lex_error.sql",
            ],
        ],
    )
    assert check_a in result.stderr
    assert (
        "L:   9 | P:  21 |  PRS | Couldn't find closing bracket for opening bracket."
        not in result.stdout
    )
    assert "L:   9 | P:  22 |  LXR | Unable to lex characters: " not in result.stdout


def test__cli__multiple_files__fix_multiple_errors_show_errors():
    """Basic check of lint ensures with multiple files, filenames are listed."""
    sql_path = "test/fixtures/linter/multiple_sql_errors.sql"
    indent_path = "test/fixtures/linter/indentation_errors.sql"
    result = invoke_assert_code(
        ret_code=1,
        args=[
            fix,
            [
                "--disable-progress-bar",
                "--check",  # Run in check mode to get the confirmation.
                "--show-lint-violations",
                sql_path,
                indent_path,
            ],
        ],
    )

    unfixable_error_msg = "==== lint for unfixable violations ===="
    assert unfixable_error_msg in result.stdout

    indent_pass_msg = f"== [{os.path.normpath(indent_path)}] PASS"
    multi_fail_msg = f"== [{os.path.normpath(sql_path)}] FAIL"

    unfix_err_log = result.stdout[result.stdout.index(unfixable_error_msg) :]
    assert indent_pass_msg in unfix_err_log
    assert multi_fail_msg in unfix_err_log

    # Assert that they are sorted in alphabetical order
    assert unfix_err_log.index(indent_pass_msg) < unfix_err_log.index(multi_fail_msg)


def test__cli__render_fail():
    """Basic how render fails."""
    invoke_assert_code(
        ret_code=1,
        args=[
            render,
            [
                "test/fixtures/cli/fail_many.sql",
            ],
        ],
        assert_stdout_contains=(
            "L:   3 | P:   8 |  TMP | Undefined jinja template variable: 'something'"
        ),
    )


def test__cli__render_pass():
    """Basic how render works."""
    invoke_assert_code(
        ret_code=0,
        args=[
            render,
            [
                "test/fixtures/templater/jinja_a/jinja.sql",
            ],
        ],
        assert_stdout_contains="SELECT 56 FROM sch1.tbl2",
    )


@pytest.mark.parametrize(
    "command", [lint, fix, parse, render], ids=lambda cmd: cmd.name
)
def test__cli__large_file_skip_warn(tmp_path, monkeypatch, command):
    """A directory can opt out of size warnings without disabling skips (#6574)."""
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".sqlfluff").write_text(
        "[sqlfluff]\ndialect = ansi\nlarge_file_skip_byte_limit = 5\n"
    )
    subdir = tmp_path / "generated"
    subdir.mkdir()
    (subdir / ".sqlfluff").write_text("[sqlfluff]\nlarge_file_skip_warn = False\n")
    for directory, expect_warning in ((tmp_path, True), (subdir, False)):
        path = directory / "big.sql"
        # Invalid Jinja makes all four commands fail if they process the file.
        path.write_text("SELECT {{\n")
        result = invoke_assert_code(ret_code=0, args=[command, [str(path)]])
        assert ("Skipping to avoid parser lock" in result.output) == expect_warning

    # Without the inherited byte limit the same child file must fail templating.
    result = invoke_assert_code(
        ret_code=1,
        args=[
            command,
            ["--ignore-local-config", "--dialect", "ansi", str(subdir / "big.sql")],
        ],
    )
    assert "TMP" in result.stdout + result.stderr


def test__cli__large_file_skip_warn_with_fail(tmp_path):
    """Suppressing warnings must not turn a failed pre-commit check into a pass."""
    config = tmp_path / "extra.cfg"
    config.write_text(
        "[sqlfluff]\ndialect = ansi\nlarge_file_skip_byte_limit = 5\n"
        "large_file_skip_warn = False\nlarge_file_skip_fail = True\n"
    )
    path = tmp_path / "big.sql"
    path.write_text("SELECT 1;\n")
    result = invoke_assert_code(
        ret_code=1, args=[lint, ["--config", str(config), str(path)]]
    )
    assert "Skipping to avoid parser lock" not in result.output


def test__cli__large_file_skip_warn_char_limit(tmp_path):
    """Only the skip message is suppressed, not the character limit deprecation."""
    config = tmp_path / "extra.cfg"
    config.write_text(
        "[sqlfluff]\ndialect = ansi\nlarge_file_skip_char_limit = 5\n"
        "large_file_skip_warn = False\n"
    )
    result = invoke_assert_code(
        args=[render, ["--config", str(config), "-"]], cli_input="SELECT 1;\n"
    )
    assert "Skipping to avoid parser lock" not in result.output
    assert "will be removed in a future release" in result.output


def test__cli__command_lint_large_file_skip_fail(tmpdir):
    """Test that `lint` returns exit code 1 when large_file_skip_fail is set.

    When a file is skipped due to large_file_skip_byte_limit and the
    large_file_skip_fail config is True, the lint command should exit
    with a non-zero exit code instead of silently succeeding.
    """
    # Create a SQL file larger than the byte limit.
    sql_path = str(tmpdir / "big.sql")
    with open(sql_path, "w") as f:
        f.write("SELECT 1;\n")

    # Write a config file that sets the byte limit very low and
    # enables large_file_skip_fail.
    config_path = str(tmpdir / "extra.cfg")
    with open(config_path, "w") as f:
        f.write(
            "[sqlfluff]\n"
            "dialect = ansi\n"
            "large_file_skip_byte_limit = 5\n"
            "large_file_skip_fail = True\n"
        )

    invoke_assert_code(
        ret_code=1,
        args=[lint, ["--config", config_path, sql_path]],
    )


def test__cli__command_fix_large_file_skip_fail(tmpdir):
    """Test that `fix` returns exit code 1 when large_file_skip_fail is set.

    When a file is skipped due to large_file_skip_byte_limit and the
    large_file_skip_fail config is True, the fix command should exit
    with a non-zero exit code instead of silently succeeding.
    """
    # Create a SQL file larger than the byte limit.
    sql_path = str(tmpdir / "big.sql")
    with open(sql_path, "w") as f:
        f.write("SELECT 1;\n")

    # Write a config file that sets the byte limit very low and
    # enables large_file_skip_fail.
    config_path = str(tmpdir / "extra.cfg")
    with open(config_path, "w") as f:
        f.write(
            "[sqlfluff]\n"
            "dialect = ansi\n"
            "large_file_skip_byte_limit = 5\n"
            "large_file_skip_fail = True\n"
        )

    invoke_assert_code(
        ret_code=1,
        args=[fix, ["--config", config_path, sql_path]],
    )


def test__cli__command_render_large_file_skip(tmpdir):
    """Test that `render` reports a byte-limit skip without a traceback.

    https://github.com/sqlfluff/sqlfluff/issues/8979
    """
    # Create a SQL file larger than the byte limit.
    sql_path = str(tmpdir / "big.sql")
    with open(sql_path, "w") as f:
        f.write("SELECT 1;\n")

    # Write a config file that sets the byte limit very low.
    config_path = str(tmpdir / "extra.cfg")
    with open(config_path, "w") as f:
        f.write("[sqlfluff]\ndialect = ansi\nlarge_file_skip_byte_limit = 5\n")

    result = invoke_assert_code(
        ret_code=0,
        args=[render, ["--config", config_path, sql_path]],
    )
    # The skip should be reported rather than raising `SQLFluffSkipFile`.
    assert "Skipping to avoid parser lock" in result.output


def test__cli__command_render_large_file_skip_fail(tmpdir):
    """Test that `render` returns exit code 1 when large_file_skip_fail is set.

    https://github.com/sqlfluff/sqlfluff/issues/8979
    """
    # Create a SQL file larger than the byte limit.
    sql_path = str(tmpdir / "big.sql")
    with open(sql_path, "w") as f:
        f.write("SELECT 1;\n")

    # Write a config file that sets the byte limit very low and
    # enables large_file_skip_fail.
    config_path = str(tmpdir / "extra.cfg")
    with open(config_path, "w") as f:
        f.write(
            "[sqlfluff]\n"
            "dialect = ansi\n"
            "large_file_skip_byte_limit = 5\n"
            "large_file_skip_fail = True\n"
        )

    result = invoke_assert_code(
        ret_code=1,
        args=[render, ["--config", config_path, sql_path]],
    )
    assert "Skipping to avoid parser lock" in result.output


def test__cli__command_render_char_limit_skip(tmpdir):
    """Test that `render` reports a char-limit skip without an IndexError.

    The templater skips the file (rendering no variants) instead of raising,
    which used to crash on `rendered.templated_variants[0]`.

    https://github.com/sqlfluff/sqlfluff/issues/8979
    """
    config_path = str(tmpdir / "extra.cfg")
    with open(config_path, "w") as f:
        f.write("[sqlfluff]\ndialect = ansi\nlarge_file_skip_char_limit = 10\n")

    result = invoke_assert_code(
        ret_code=0,
        args=[render, ["--config", config_path, "-"]],
        cli_input="SELECT 1 FROM tbl_with_a_long_name\n",
    )
    # The skip should be reported rather than raising IndexError.
    assert "Skipping to avoid parser lock" in result.output


def test__cli__command_render_char_limit_skip_fail(tmpdir):
    """Test that a char-limit skip exits 1 when large_file_skip_fail is set.

    https://github.com/sqlfluff/sqlfluff/issues/8979
    """
    config_path = str(tmpdir / "extra.cfg")
    with open(config_path, "w") as f:
        f.write(
            "[sqlfluff]\n"
            "dialect = ansi\n"
            "large_file_skip_char_limit = 10\n"
            "large_file_skip_fail = True\n"
        )

    result = invoke_assert_code(
        ret_code=1,
        args=[render, ["--config", config_path, "-"]],
        cli_input="SELECT 1 FROM tbl_with_a_long_name\n",
    )
    assert "Skipping to avoid parser lock" in result.output


def test__cli__command_render_char_limit_skip_fail_file_config(tmp_path, monkeypatch):
    """A file-level `large_file_skip_fail` also fails char-limit skips.

    The char-limit check uses the per-file config, so the exit-code check must
    read `large_file_skip_fail` from that same config rather than the root one.

    https://github.com/sqlfluff/sqlfluff/issues/8979
    """
    (tmp_path / ".sqlfluff").write_text("[sqlfluff]\ndialect = ansi\n")
    subdir = tmp_path / "sub"
    subdir.mkdir()
    (subdir / ".sqlfluff").write_text(
        "[sqlfluff]\nlarge_file_skip_char_limit = 10\nlarge_file_skip_fail = True\n"
    )
    (subdir / "query.sql").write_text("SELECT 1 FROM tbl_with_a_long_name\n")
    monkeypatch.chdir(tmp_path)

    result = invoke_assert_code(
        ret_code=1,
        args=[render, ["sub/query.sql"]],
    )
    assert "Skipping to avoid parser lock" in result.output


def test__cli__command_render_byte_limit_skip_fail_file_config(tmp_path, monkeypatch):
    """A file-level `large_file_skip_fail` also fails byte-limit skips.

    The byte-limit check also uses the per-file config (nested `.sqlfluff`), so
    the exit-code check must read `large_file_skip_fail` from that config too.

    https://github.com/sqlfluff/sqlfluff/issues/8979
    """
    (tmp_path / ".sqlfluff").write_text("[sqlfluff]\ndialect = ansi\n")
    subdir = tmp_path / "sub"
    subdir.mkdir()
    (subdir / ".sqlfluff").write_text(
        "[sqlfluff]\nlarge_file_skip_byte_limit = 5\nlarge_file_skip_fail = True\n"
    )
    (subdir / "big.sql").write_text("SELECT 1;\n")
    monkeypatch.chdir(tmp_path)

    result = invoke_assert_code(
        ret_code=1,
        args=[render, ["sub/big.sql"]],
    )
    assert "Skipping to avoid parser lock" in result.output


def test__cli__command_render_char_limit_skip_fail_inline_config(tmp_path, monkeypatch):
    """An inline `large_file_skip_fail` also fails char-limit skips.

    Inline config directives are applied to the per-file config before
    templating, so the exit-code check must read the per-file config.

    https://github.com/sqlfluff/sqlfluff/issues/8979
    """
    (tmp_path / ".sqlfluff").write_text("[sqlfluff]\ndialect = ansi\n")
    (tmp_path / "query.sql").write_text(
        "-- sqlfluff:large_file_skip_char_limit:10\n"
        "-- sqlfluff:large_file_skip_fail:True\n"
        "SELECT 1 FROM tbl_with_a_long_name\n"
    )
    monkeypatch.chdir(tmp_path)

    result = invoke_assert_code(
        ret_code=1,
        args=[render, ["query.sql"]],
    )
    assert "Skipping to avoid parser lock" in result.output
