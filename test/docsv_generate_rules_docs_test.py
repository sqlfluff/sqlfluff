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
        ("convention", "CV06", ("multiline_newline", "require_final_semicolon")),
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


def test_rules_index_lists_core_rules(generated_rules_docs: Path) -> None:
    """The overview should define core rules and list them."""
    index = (generated_rules_docs / "index.md").read_text(encoding="utf-8")
    assert "The **core** group is the subset of rules enabled by" in index
    assert "## Core rules" in index
    assert "[LT01](./layout#lt01): `layout.spacing`" in index
    assert "[AL04](./aliasing#al04): `aliasing.unique.table`" in index
    assert (
        "[AL01]"
        not in index.split("## Core rules", 1)[1].split("## Rule Categories", 1)[0]
    )


def test_bundle_summary_marks_core_rules(generated_rules_docs: Path) -> None:
    """Bundle tables should show which rules are in the core group."""
    layout = (generated_rules_docs / "layout.md").read_text(encoding="utf-8")
    aliasing = (generated_rules_docs / "aliasing.md").read_text(encoding="utf-8")
    assert "| Code | Name | Core | Aliases | Fix Compatible |" in layout
    assert "| [LT01](#lt01) | layout.spacing | Yes |" in layout
    assert "| [AL04](#al04) | aliasing.unique.table | Yes |" in aliasing
    assert "| [AL01](#al01) | aliasing.table | - |" in aliasing


def test_configurable_rules_show_config_section(
    generated_rules_docs: Path,
) -> None:
    """Configurable rules should show the section used to set their options."""
    section = _rule_section(generated_rules_docs, "convention", "CV06")
    assert "Set these options in `[sqlfluff:rules:convention.terminator]`." in section
