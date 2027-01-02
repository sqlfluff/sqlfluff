"""Tests for optional SELECT column contents indentation."""

from sqlfluff.core import FluffConfig, Linter
from sqlfluff.core.parser import KeywordSegment
from sqlfluff.core.parser.select_indent import (
    _indent_after_first_code,
    _indent_select_element,
    apply_select_contents_indent,
)


def _parse(sql: str, enabled: bool):
    """Parse ``sql`` with select contents indentation toggled."""
    config = FluffConfig(
        configs={
            "core": {"dialect": "ansi"},
            "indentation": {"indented_select_contents": enabled},
        }
    )
    parsed = Linter(config=config).parse_string(sql)
    assert parsed.tree is not None
    return parsed.tree


def test__select_indent__disabled_leaves_tree_unchanged():
    """Default parsing does not insert select contents indents."""
    tree = _parse("SELECT foo AND bar FROM t", enabled=False)
    element = next(tree.recursive_crawl("select_clause_element"))
    expression = element.segments[0]
    assert not any(seg.is_type("indent") for seg in expression.segments)


def test__select_indent__enabled_inserts_after_first_code():
    """Enabled parsing indents continuation lines of a select expression."""
    tree = _parse("SELECT foo AND bar AS baz FROM t", enabled=True)
    element = next(tree.recursive_crawl("select_clause_element"))
    expression = element.segments[0]
    types = [seg.get_type() for seg in expression.segments]
    assert types[0] == "column_reference"
    assert "indent" in types
    assert types[-1] == "dedent"
    alias = next(
        child for child in element.segments if child.is_type("alias_expression")
    )
    assert any(seg.is_type("indent") for seg in alias.segments)


def test__select_indent__wildcard_is_unchanged():
    """Wildcard select targets are left alone."""
    tree = _parse("SELECT * FROM t", enabled=True)
    element = next(tree.recursive_crawl("select_clause_element"))
    assert not any(
        seg.is_type("indent") for child in element.segments for seg in child.segments
    )


def test__select_indent__none_root():
    """A missing parse tree is returned unchanged."""
    assert apply_select_contents_indent(None, True) is None


def test__select_indent__alias_only_element_is_unchanged():
    """A select element with no expression content is left alone."""
    tree = _parse("SELECT foo AS baz FROM t", enabled=True)
    element = next(tree.recursive_crawl("select_clause_element"))
    alias = next(
        child for child in element.segments if child.is_type("alias_expression")
    )
    assert _indent_select_element((alias,)) == (alias,)


def test__select_indent__raw_content_is_unchanged():
    """A raw select target cannot take nested indent markers."""
    raw = KeywordSegment("foo")
    assert _indent_select_element((raw,)) == (raw,)
    assert _indent_after_first_code(raw) is raw


def test__select_indent__non_code_content_is_unchanged():
    """Whitespace-only content is left alone."""
    tree = _parse("SELECT foo FROM t", enabled=False)
    whitespace = next(seg for seg in tree.raw_segments if seg.is_type("whitespace"))
    holder = next(tree.recursive_crawl("select_clause_element")).copy(
        segments=(whitespace,)
    )
    assert _indent_after_first_code(holder) is holder
