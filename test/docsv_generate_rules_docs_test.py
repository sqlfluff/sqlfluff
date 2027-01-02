"""Tests for configuration notices in generated rule documentation."""

import importlib.util
from pathlib import Path

import pytest

NO_OPTIONS_NOTICE = (
    "**Configuration**: None (no rule-specific options). "
    "Shared and global settings may still apply."
)


@pytest.fixture(scope="module")
def generated_rules_docs(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Generate documentation from the registered rule classes."""
    script = (
        Path(__file__).resolve().parents[1]
        / "docsv"
        / "scripts"
        / "generate-rules-docs.py"
    )
    spec = importlib.util.spec_from_file_location("generate_rules_docs", script)
    assert spec is not None
    assert spec.loader is not None
    generator = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(generator)

    output_dir = tmp_path_factory.mktemp("rules-docs")
    generator.generate_rules_documentation(output_dir)
    return output_dir


def _rule_section(output_dir: Path, bundle: str, code: str) -> str:
    """Extract one rule section without including its neighbours."""
    markdown = (output_dir / f"{bundle}.md").read_text(encoding="utf-8")
    return markdown.split(f"## {code}: ", 1)[1].split("\n## ", 1)[0]


@pytest.mark.parametrize(
    ("bundle", "code"),
    [
        ("aliasing", "AL04"),
        ("structure", "ST10"),
        ("layout", "LT01"),
    ],
)
def test_rules_without_options_have_configuration_notice(
    generated_rules_docs: Path, bundle: str, code: str
) -> None:
    """Cover absent, explicitly empty and shared-layout configuration."""
    section = _rule_section(generated_rules_docs, bundle, code)
    assert section.count(NO_OPTIONS_NOTICE) == 1


@pytest.mark.parametrize(
    ("bundle", "code", "options"),
    [
        (
            "convention",
            "CV06",
            ("multiline_newline", "require_final_semicolon", "allow_closing_tokens"),
        ),
        ("capitalisation", "CP04", ("capitalisation_policy",)),
    ],
)
def test_configurable_rules_keep_option_tables(
    generated_rules_docs: Path, bundle: str, code: str, options: tuple[str, ...]
) -> None:
    """Preserve configuration tables, including inherited options."""
    section = _rule_section(generated_rules_docs, bundle, code)
    assert NO_OPTIONS_NOTICE not in section
    for option in options:
        assert f"| `{option}` |" in section


def test_rule_pages_incorrect_notes(generated_rules_docs: Path) -> None:
    """Ensure rule pages do not contain incorrectly formatted note blocks."""
    for page in generated_rules_docs.glob("*.md"):
        markdown = page.read_text(encoding="utf-8")
        assert ".. note:" not in markdown
