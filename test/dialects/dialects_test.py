"""Automated tests for all dialects.

Any files in the test/fixtures/dialects/ directory will be picked up
and automatically tested against the appropriate dialect.
"""

from typing import Any, Optional

import pytest

from sqlfluff.core import FluffConfig, Linter
from sqlfluff.core.linter import ParsedString, RenderedFile
from sqlfluff.core.parser.segments.base import BaseSegment
from sqlfluff.core.templaters import TemplatedFile
from sqlfluff.utils.testing.fixes import check_fix

from ..conftest import (
    compute_parse_tree_hash,
    config_overrides_for_fixture,
    get_parse_fixtures,
    load_file,
    make_dialect_path,
    parse_example_file,
)

parse_success_examples, parse_structure_examples = get_parse_fixtures(
    fail_on_missing_yml=True
)


def lex_and_parse(config_overrides: dict[str, Any], raw: str) -> Optional[ParsedString]:
    """Performs a Lex and Parse, with cacheable inputs within fixture."""
    # Load the right dialect
    config = FluffConfig(overrides=config_overrides)
    # Construct rendered file (to skip the templater)
    templated_file = TemplatedFile.from_string(raw)
    rendered_file = RenderedFile(
        [templated_file],
        [],
        config,
        {},
        templated_file.fname,
        "utf8",
        raw,
    )
    # Parse (which includes lexing)
    linter = Linter(config=config)
    parsed_file = linter.parse_rendered(rendered_file)
    if not raw:  # Empty file case
        # We're just checking there aren't exceptions in this case.
        return None
    # Check we managed to parse
    assert parsed_file.tree
    # From just the initial parse, check we're all there
    assert "".join(token.raw for token in parsed_file.tree.raw_segments) == raw
    # Check we don't have lexing or parsing issues
    assert not parsed_file.violations
    return parsed_file


@pytest.mark.parametrize("dialect", ["ansi", "hive"])
def test__dialect__rejects_trailing_comma_after_final_cte(dialect):
    """Ensure a trailing comma after the final CTE raises a parse error."""
    parsed = Linter(dialect=dialect).parse_string(
        "WITH cte AS (SELECT 1 AS x),\nSELECT x FROM cte;"
    )
    parsing_errors = [v for v in parsed.violations if v.rule_code() == "PRS"]
    assert parsing_errors


@pytest.mark.integration
@pytest.mark.parse_suite
@pytest.mark.parametrize("dialect,file", parse_success_examples)
def test__dialect__base_file_parse(dialect, file):
    """For given test examples, check successful parsing."""
    raw = load_file(dialect, file)
    config_overrides = config_overrides_for_fixture(dialect, file)
    # Use the helper function to avoid parsing twice
    parsed: Optional[ParsedString] = lex_and_parse(config_overrides, raw)
    if not parsed:  # Empty file case
        return

    # Check we're all there.
    assert parsed.tree.raw == raw
    # Check that there's nothing unparsable
    types = parsed.tree.type_set()
    assert "unparsable" not in types
    # When testing the validity of fixes we re-parse sections of the file.
    # To ensure this is safe - here we re-parse the unfixed file to ensure
    # it's still valid even in the case that no fixes have been applied.
    assert parsed.tree.validate_segment_with_reparse(
        parsed.config.get("dialect_obj"),
        max_parse_depth=parsed.config.get("max_parse_depth"),
        max_parse_nodes=parsed.config.get("max_parse_nodes"),
    )
    _assert_quoted_names_keep_their_quote_type(parsed)


# The lexer token types that quote something, across all dialects.
_QUOTE_TOKEN_TYPES = frozenset(
    {
        "back_quote",
        "bytes_double_quote",
        "bytes_single_quote",
        "double_quote",
        "raw_double_quote",
        "raw_single_quote",
        "single_quote",
        "single_quote_with_n",
        "square_quote",
        "unicode_double_quote",
        "unicode_single_quote",
    }
)


def _assert_quoted_names_keep_their_quote_type(parsed: ParsedString) -> None:
    """Check every quoted name carries the type of its quote token.

    A quoted name matched by its token type keeps that type (square_quote,
    back_quote, ...), so a rule can tell how it was quoted. One matched by
    its text has to keep it too, or the same quoting reads differently in
    different places.
    """
    for segment in parsed.tree.raw_segments:
        if segment.is_type("quoted_identifier"):
            assert segment.class_types & _QUOTE_TOKEN_TYPES, (
                f"{segment.raw!r} at {segment.pos_marker} is a quoted_identifier "
                "with no quote token type: it has "
                f"{', '.join(sorted(segment.class_types))}. If grammar matched it "
                "by its text, give it a raw class carrying the quote type, as "
                "tsql's SquareQuotedIdentifierSegment does. If it's a new kind "
                "of quote token, add it to _QUOTE_TOKEN_TYPES."
            )


@pytest.mark.integration
@pytest.mark.fix_suite
@pytest.mark.parametrize("dialect,file", parse_success_examples)
def test__dialect__base_broad_fix(
    dialect, file, raise_critical_errors_after_fix, caplog
):
    """Run a full fix with all rules, in search of critical errors.

    NOTE: This suite does all of the same things as the above test
    suite (the `parse_suite`), but also runs fix. In CI, we run
    the above tests _with_ coverage tracking, but these we run
    _without_.

    The purpose of this test is as a more stretching run through
    a wide range of test sql examples, and the full range of rules
    to find any potential critical errors raised by any interactions
    between different dialects and rules.

    We also do not use DEBUG logging here because it gets _very_
    noisy.
    """
    raw = load_file(dialect, file)
    config_overrides = config_overrides_for_fixture(dialect, file)

    parsed: Optional[ParsedString] = lex_and_parse(config_overrides, raw)
    if not parsed:  # Empty file case
        return
    print(parsed.tree.stringify())

    config = FluffConfig(overrides=config_overrides)
    linter = Linter(config=config)
    rule_pack = linter.get_rulepack()
    # Due to "raise_critical_errors_after_fix" fixture "fix",
    # will now throw.
    linted = linter.lint_parsed(
        parsed,
        rule_pack,
        fix=True,
    )
    # Check the fixes kept what the SQL says. The fixture was parsed without
    # templating, so the fixed SQL is too. All the rules ran, including the
    # structure rules, which may move whole parts of a query and their
    # strings with them, so the strings may be in a different order.
    fixed, _ = linted.fix_string()
    raw_config = FluffConfig(overrides={**config_overrides, "templater": "raw"})
    assert not check_fix(
        raw, fixed, raw_config, before_tree=parsed.tree, strings_in_order=False
    )


@pytest.mark.integration
@pytest.mark.parse_suite
@pytest.mark.parametrize("dialect,sqlfile,code_only,yamlfile", parse_structure_examples)
def test__dialect__base_parse_struct(
    dialect,
    sqlfile,
    code_only,
    yamlfile,
    yaml_loader,
):
    """For given test examples, check parsed structure against yaml."""
    parsed: Optional[BaseSegment] = parse_example_file(
        dialect,
        sqlfile,
        config_overrides=config_overrides_for_fixture(dialect, sqlfile),
    )
    actual_hash = compute_parse_tree_hash(parsed)
    # Load the YAML
    expected_hash, res = yaml_loader(make_dialect_path(dialect, yamlfile))
    if not parsed:
        assert parsed == res
        return

    # Verify the current parse tree matches the historic parse tree.
    parsed_tree = parsed.to_tuple(code_only=code_only, show_raw=True)
    # The parsed tree consists of a tuple of "File:", followed by the
    # statements. So only compare when there is at least one statement.
    if parsed_tree[1] or res[1]:
        assert parsed_tree == res
    # Verify the current hash matches the historic hash. The main purpose of
    # this check is to force contributors to use the generator script to
    # create these files. New contributors have sometimes been unaware of
    # this tool and have attempted to craft the YAML files manually. This
    # can lead to slight differences, confusion, and errors.
    assert expected_hash == actual_hash, (
        "Parse tree hash does not match. Please run "
        "'python test/generate_parse_fixture_yml.py' to create YAML files "
        "in test/fixtures/dialects."
    )


@pytest.mark.parametrize("dialect", ["mysql", "mariadb"])
def test_mysql_family_dual_cannot_be_qualified(dialect: str) -> None:
    """`DUAL` should only parse as a standalone pseudo-table."""
    parsed = Linter(dialect=dialect).parse_string("SELECT 1 FROM schema.DUAL")

    assert parsed.violations


@pytest.mark.parametrize(
    "sql",
    [
        "DELETE LOW_PRIORITY HISTORY FROM t BEFORE SYSTEM_TIME '2020-01-01';",
        "DELETE QUICK HISTORY FROM t BEFORE SYSTEM_TIME '2020-01-01';",
        "DELETE IGNORE HISTORY FROM t BEFORE SYSTEM_TIME '2020-01-01';",
    ],
)
def test_mariadb_delete_history_rejects_delete_modifiers(sql: str) -> None:
    """`DELETE HISTORY` does not accept LOW_PRIORITY/QUICK/IGNORE.

    The purge-only ``BEFORE SYSTEM_TIME`` syntax cannot attach to a standard
    ``DELETE`` (which is what a modifier forces), so these are parse errors.
    (Bare ``DELETE QUICK HISTORY FROM t`` remains valid: there ``history`` is
    just an ordinary target table name.)
    """
    parsed = Linter(dialect="mariadb").parse_string(sql)
    parsing_errors = [v for v in parsed.violations if v.rule_code() == "PRS"]

    assert parsing_errors


@pytest.mark.parametrize(
    "sql",
    [
        "DECLARE cur_into CURSOR FOR SELECT 1 INTO dbo.t;",
        "DECLARE cur_browse CURSOR FOR SELECT 1 FOR BROWSE;",
    ],
)
def test_tsql_cursor_rejects_disallowed_select_clauses(sql: str) -> None:
    """Cursor declarations should reject documented invalid SELECT clauses."""
    parsed = Linter(dialect="tsql").parse_string(sql)
    parsing_errors = [v for v in parsed.violations if v.rule_code() == "PRS"]

    assert parsing_errors


@pytest.mark.parametrize(
    "sql",
    [
        # `FOR` is mandatory (real MariaDB rejects `NEXT VALUE OF s`).
        "SELECT NEXT VALUE OF s;",
        # The sequence name is mandatory.
        "SELECT NEXT VALUE FOR;",
    ],
)
def test_mariadb_sequence_value_for_requires_sequence(sql: str) -> None:
    """`NEXT/PREVIOUS VALUE FOR` needs the `FOR` keyword and a sequence name."""
    parsed = Linter(dialect="mariadb").parse_string(sql)
    parsing_errors = [v for v in parsed.violations if v.rule_code() == "PRS"]

    assert parsing_errors


@pytest.mark.parametrize("source", ["VALUES (1, 2)", "SELECT 1, 2 WHERE true"])
@pytest.mark.parametrize(
    "clauses",
    [
        "ON CONFLICT DO NOTHING ON CONFLICT (a) DO NOTHING",
        "ON CONFLICT DO UPDATE SET b = excluded.b ON CONFLICT (a) DO NOTHING",
        "ON CONFLICT (a) DO NOTHING ON CONFLICT DO NOTHING ON CONFLICT (b) DO NOTHING",
    ],
)
def test_sqlite_targetless_upsert_must_be_last(source: str, clauses: str) -> None:
    """Only the last ON CONFLICT clause may omit its conflict target."""
    parsed = Linter(dialect="sqlite").parse_string(
        f"INSERT INTO t1 (a, b) {source} {clauses};"
    )
    assert any(v.rule_code() == "PRS" for v in parsed.violations)
