"""Tests for generated CLI documentation."""

import importlib.util
from pathlib import Path
from types import ModuleType

import click
import pytest


@pytest.fixture(scope="module")
def cli_docs_generator() -> ModuleType:
    """Load the CLI documentation generator."""
    script = (
        Path(__file__).resolve().parents[1]
        / "docsv"
        / "scripts"
        / "generate-cli-docs.py"
    )
    spec = importlib.util.spec_from_file_location("generate_cli_docs", script)
    assert spec is not None
    assert spec.loader is not None
    generator = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(generator)
    return generator


def _render_parameter_help_text(generator: ModuleType, param: click.Parameter) -> str:
    """Render a parameter to see the final markdown."""
    command = click.Command("test", params=[param])
    command_info = generator.extract_command_info("test", command)
    return generator.generate_command_markdown(command_info)


def test_cli_docs_preserve_contractions(
    cli_docs_generator: ModuleType,
) -> None:
    """Contractions in help text (e.g. don't) should not be rendered as code blocks."""
    help_text = "They don't cause a failed run. For example, don't ignore parsing."
    markdown = _render_parameter_help_text(
        cli_docs_generator, click.Option(["--ignore"], help=help_text)
    )

    assert help_text in markdown


def test_cli_docs_append_choice_values_to_description(
    cli_docs_generator: ModuleType,
) -> None:
    """Choice values should appear at the end of the parameter description as possible values."""
    param = click.Option(
        ["--mode"],
        type=click.Choice(["fast", "safe"]),
        help="Choose a mode.",
    )

    markdown = _render_parameter_help_text(cli_docs_generator, param)

    option_row = next(
        line for line in markdown.splitlines() if line.startswith("| `--mode` |")
    )
    description = option_row.rsplit("|", 2)[1].strip()

    assert description == "Choose a mode. Possible values: `fast`, `safe`."


def test_cli_docs_do_not_show_click_unset_default(
    cli_docs_generator: ModuleType,
) -> None:
    """No generated command documentation should show Click's sentinel.UNSET."""
    for command_name, command in cli_docs_generator.cli.commands.items():
        command_info = cli_docs_generator.extract_command_info(command_name, command)
        markdown = cli_docs_generator.generate_command_markdown(command_info)

        assert "Sentinel.UNSET" not in markdown


def test_cli_docs_flag_without_default_is_false(
    cli_docs_generator: ModuleType,
) -> None:
    """Flags without an explicit default get "false" as default in docs."""
    param = click.Option(["--check"], is_flag=True)

    assert cli_docs_generator.format_option_default(param) == "false"
