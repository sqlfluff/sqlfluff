"""Tests for generating the expected YAML for Jinja fixtures."""

from pathlib import Path
from shutil import copyfile, copytree, ignore_patterns

import pytest
from click.testing import CliRunner

from test.generate_jinja_fixture_yml import generate_jinja_fixture_yml


@pytest.mark.parametrize(
    "fixture,options",
    [
        ("jinja_a/jinja.sql", []),
        ("jinja_b/jinja.sql", ["--include-whitespace"]),
        ("jinja_c_dbt/dbt_builtins_test.sql", []),
        ("jinja_l_metas/001.sql", ["--include-meta"]),
        ("jinja_t_loader_search_path/jinja.sql", []),
    ],
)
def test_generate_jinja_fixture_yml(tmp_path, yaml_loader, fixture, options):
    """Each serialization mode must match a fixture used by the Jinja tests."""
    fixtures = Path(__file__).parent / "fixtures"
    source = fixtures / "templater" / fixture
    target = tmp_path / fixture
    copyfile(fixtures / ".sqlfluff", tmp_path / ".sqlfluff")
    copytree(source.parent, target.parent, ignore=ignore_patterns("*.yml"))

    result = CliRunner().invoke(generate_jinja_fixture_yml, [*options, str(target)])

    assert result.exit_code == 0, result.output
    assert yaml_loader(target.with_suffix(".yml")) == yaml_loader(
        source.with_suffix(".yml")
    )


def test_invalid_jinja_fixture_preserves_expectation(tmp_path):
    """A parse failure must not replace a previously reviewed tree."""
    (tmp_path / ".sqlfluff").write_text("[sqlfluff]\ndialect = ansi\n")
    source = tmp_path / "broken.sql"
    source.write_text("SELECT 1 +;")
    expected = source.with_suffix(".yml")
    expected.write_text("previous expectation")

    result = CliRunner().invoke(generate_jinja_fixture_yml, [str(source)])

    assert result.exit_code != 0
    assert "unparsable" in result.output.lower()
    assert expected.read_text() == "previous expectation"
