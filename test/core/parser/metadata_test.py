"""Accepted match metadata must support optional grammar inserts immutably."""

from itertools import groupby
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from sqlfluff.core import FluffConfig, Linter
from sqlfluff.core.parser import BaseSegment, Dedent, ImplicitIndent, Indent, Lexer
from sqlfluff.core.parser.context import ParseContext
from sqlfluff.core.parser.match_result import MatchResult
from sqlfluff.core.parser.metadata import match_bounds, match_class_name
from sqlfluff.core.parser.parser import Parser


class ParentSegment(BaseSegment):
    """A container used to check metadata selection independently of SQL."""

    type = "parent"


class ChildSegment(BaseSegment):
    """A matched child with a distinct class name."""

    type = "child"


def test_parse_context_metadata_without_dialect():
    """A dialect-free context retains the generic indentation configuration."""
    config = FluffConfig(
        require_dialect=False, configs={"indentation": {"indented_joins": True}}
    )
    context = ParseContext.from_config(config)
    assert context.dialect is None
    assert context.indentation_config["indented_joins"] is True


def test_parser_preserves_existing_root_parse_extension_signature(monkeypatch):
    """A custom file root can keep the existing root_parse entry point."""
    config = FluffConfig(overrides={"dialect": "ansi", "use_rust_parser": False})
    parser = Parser(config=config)

    class CustomFileSegment(parser.RootSegment):
        """A dialect extension implementing the original root parse signature."""

        @classmethod
        def root_parse(cls, segments, parse_context, fname=None):
            return super().root_parse(segments, parse_context, fname=fname)

    monkeypatch.setattr(parser, "RootSegment", CustomFileSegment)
    sql = "SELECT foo;\n"
    tokens, errors = Lexer(config=config).lex(sql)
    assert not errors
    tree = parser.parse(tokens, fname="custom-root.sql")
    assert isinstance(tree, CustomFileSegment)
    assert tree.raw == sql
    assert tree.file_path == "custom-root.sql"
    assert not list(tree.iter_unparsables())


def test_match_metadata_filters_only_selected_inserts():
    """Filtering must retain unrelated markers, children and the cached original."""
    child = MatchResult(slice(0, 1), matched_class=ChildSegment)
    match = MatchResult(
        slice(0, 2),
        matched_class=ParentSegment,
        child_matches=(child,),
        insert_segments=((0, ImplicitIndent), (0, Indent), (0, Indent), (2, Dedent)),
    )
    assert match.matches_with_child_class("ChildSegment") == [match]
    assert not match.matches_with_child_class("MissingSegment")
    assert match.without_meta_inserts({}) is match
    filtered = match.without_meta_inserts(
        {("ParentSegment", 0, 2): ((0, "Indent"), (2, "Dedent"))}
    )
    assert filtered.insert_segments == ((0, ImplicitIndent), (0, Indent))
    assert filtered.child_matches[0] is child
    assert len(match.insert_segments) == 4
    assert match.without_meta_inserts({("Other", 0, 2): ((0, "Indent"),)}) is match


def test_match_metadata_traversal_does_not_add_recursion_limits():
    """Deep accepted matches can be queried and filtered without recursive copies."""
    match = MatchResult(
        slice(0, 1), matched_class=ChildSegment, insert_segments=((0, Indent),)
    )
    for _ in range(1500):
        match = MatchResult(
            slice(0, 1), matched_class=ParentSegment, child_matches=(match,)
        )
    assert len(match.matches_with_child_class("ChildSegment")) == 1
    filtered = match.without_meta_inserts({("ChildSegment", 0, 1): ((0, "Indent"),)})
    for _ in range(1500):
        filtered = filtered.child_matches[0]
    assert not filtered.insert_segments


@pytest.mark.parametrize(
    "cls,expected",
    [(None, ""), (ParentSegment, "ParentSegment"), ("ParentSegment", "ParentSegment")],
)
@pytest.mark.parametrize("span", [slice(2, 5), (2, 5)])
def test_match_metadata_reads_both_backend_shapes(cls, expected, span):
    """Native names/tuples and Python classes/slices expose the same metadata."""
    match = SimpleNamespace(matched_class=cls, matched_slice=span)
    assert match_class_name(match) == expected
    assert match_bounds(match) == (2, 5)


@pytest.mark.parametrize("offset", [0, 2])
@pytest.mark.parametrize(
    "gap,separate_groups",
    [
        (" ", False),
        ("\n    ", False),
        (" /* boundary */ ", False),
        (" || (bar)", True),
    ],
)
def test_chain_metadata_groups_respect_raw_code_gaps(offset, gap, separate_groups):
    """Raw operators split chain indentation groups; whitespace and comments do not."""
    config = FluffConfig(overrides={"dialect": "bigquery", "use_rust_parser": False})
    sql = "\n" * offset + "(foo).LOWER()" + gap + ".UPPER()"
    tokens, errors = Lexer(config=config).lex(sql)
    assert not errors
    first, second = [
        index - offset for index, raw in enumerate(tokens) if raw.raw == "."
    ]
    stop = len(tokens) - offset
    call_class = config.get("dialect_obj").get_segment("ChainedFunctionCallSegment")
    # Match metadata can leave intervening raw tokens outside its child matches.
    match = MatchResult(
        slice(0, stop),
        matched_class=ParentSegment,
        child_matches=(
            MatchResult(slice(0, first), matched_class=ChildSegment),
            MatchResult(slice(first, first + 4), matched_class=call_class),
            MatchResult(slice(second, stop), matched_class=call_class),
        ),
    )
    expected = ((first, "Indent"), (stop, "Dedent"))
    if separate_groups:
        expected = (
            (first, "Indent"),
            (first + 4, "Dedent"),
            (second, "Indent"),
            (stop, "Dedent"),
        )
    assert Parser(config=config).RootSegment.get_meta_exclusions(
        match, tokens, config, offset=offset
    ) == {("ParentSegment", 0, stop): expected}


@pytest.mark.parametrize("backend", ["python", "native", "legacy", "lazy"])
@pytest.mark.parametrize(
    "style,sql",
    [
        ("indented", "SELECT (foo).LOWER().TRIM();"),
        ("consistent", "    SELECT (foo)\n    .LOWER().TRIM();"),
        ("consistent", "\n\n    SELECT (foo)\n        .LOWER().TRIM();"),
        ("consistent", "SELECT ((foo)\n    .LOWER()).TRIM();"),
    ],
)
def test_parser_grammar_metadata_backend_parity(backend, style, sql, monkeypatch):
    """Eager and lazy parsers must build trees with the same grammar metadata."""
    config = FluffConfig(
        overrides={"dialect": "bigquery", "use_rust_parser": False},
        configs={"rules": {"bigquery.chained_functions": {"writing_style": style}}},
    )
    tokens, errors = Lexer(config=config).lex(sql)
    assert not errors
    expected = Parser(config=config).parse(tokens)
    assert expected is not None and not list(expected.iter_unparsables())
    if backend == "python":
        tree = expected
    else:
        from sqlfluff.core.parser import rust_parser

        if rust_parser.RustParser is None:
            pytest.skip("sqlfluffrs unavailable")
        config.set_value(("core", "use_rust_parser"), True)
        # The arena is now opt-in; this test verifies its metadata too.
        config.set_value(("core", "use_rust_rules"), True)
        monkeypatch.setattr(rust_parser, "_NATIVE_AST_ENABLED", backend != "legacy")
        tokens, errors = Lexer(config=config).lex(sql)
        assert not errors
        parser = rust_parser.RustParser(config=config)
        if backend == "lazy":
            tree, rs_tree, materialize = parser.parse_lazy(tokens)
            assert tree is None and rs_tree is not None and materialize is not None
            tree = materialize(rs_tree)
        else:
            tree = parser.parse(tokens)
        assert tree is not None
        assert tree.to_tuple(show_raw=True, include_meta=True) == expected.to_tuple(
            show_raw=True, include_meta=True
        )
        assert tree._rs_tree is not None
        arena_leaves = tree._rs_tree._debug_leaves()
        assert [(raw, type_name) for raw, type_name, *_ in arena_leaves] == [
            (raw.raw, raw.get_type()) for raw in tree.raw_segments
        ]
    assert tree.raw == sql
    assert config.get("indented_chained_functions", ["indentation"]) is None


def test_consistent_grammar_metadata_does_not_leak_between_files():
    """Reusing one parser must resolve each accepted file independently."""
    config = FluffConfig(overrides={"dialect": "bigquery"})
    parser = Parser(config=config)
    indented = "SELECT\n    (foo)\n        .LOWER();\n"
    aligned = "SELECT\n    (foo)\n    .LOWER();\n"
    counts = []
    for sql in (indented, aligned, indented):
        tokens, errors = Lexer(config=config).lex(sql)
        assert not errors
        tree = parser.parse(tokens)
        assert tree is not None
        counts.append(sum(raw.is_type("indent") for raw in tree.raw_segments))
    assert counts[0] == counts[2] == counts[1] + 2
    assert not Linter(config=config).parse_string(indented).violations


@pytest.mark.parametrize(
    "sql,indented",
    [
        ("    SELECT (foo)\n    .LOWER().TRIM();", False),
        ("\n\n    SELECT (foo)\n        .LOWER().TRIM();", True),
        ("SELECT ((foo)\n    .LOWER()).TRIM();", True),
        ("SELECT ((foo).LOWER())\n    .TRIM();", False),
    ],
)
@pytest.mark.parametrize("anonymous_wrappers", [False, True])
def test_consistent_metadata_uses_one_match_and_native_token_offsets(
    sql, indented, anonymous_wrappers, monkeypatch
):
    """Inference must survive native coordinates without a second grammar pass."""
    config = FluffConfig(overrides={"dialect": "bigquery", "use_rust_parser": False})
    parser = Parser(config=config)
    grammar = parser.RootSegment.match_grammar
    original_match = grammar.match
    accepted = []

    def record_match(*args, **kwargs):
        result = original_match(*args, **kwargs)
        accepted.append(result)
        return result

    matching = Mock(side_effect=record_match)
    monkeypatch.setattr(grammar, "match", matching)
    tokens, errors = Lexer(config=config).lex(sql)
    assert not errors
    tree = parser.parse(tokens)
    assert tree is not None and not list(tree.iter_unparsables())
    matching.assert_called_once()
    match = accepted[0]
    offset = next(index for index, token in enumerate(tokens) if token.is_code)

    def native_view(node):
        """Expose native coordinates and optional anonymous accessor wrappers."""
        children = tuple(native_view(child) for child in node.child_matches)
        if anonymous_wrappers:
            grouped = []
            for is_chain, group in groupby(
                children,
                key=lambda child: child.matched_class == "ChainedFunctionCallSegment",
            ):
                matches = tuple(group)
                if is_chain:
                    grouped.append(
                        SimpleNamespace(
                            matched_class=None,
                            matched_slice=(
                                matches[0].matched_slice[0],
                                matches[-1].matched_slice[1],
                            ),
                            child_matches=matches,
                        )
                    )
                else:
                    grouped.extend(matches)
            children = tuple(grouped)
        return SimpleNamespace(
            matched_class=match_class_name(node) or None,
            matched_slice=tuple(index - offset for index in match_bounds(node)),
            child_matches=children,
        )

    native = native_view(match)

    def parents_with_child_class(name):
        pending = [native]
        found = []
        while pending:
            node = pending.pop()
            if any(child.matched_class == name for child in node.child_matches):
                found.append(node)
            pending.extend(node.child_matches)
        return found

    native.matches_with_child_class = parents_with_child_class
    policy = parser.RootSegment.get_meta_exclusions
    python_exclusions = policy(match, tokens, config)
    native_exclusions = policy(native, tokens, config, offset=offset)
    assert bool(python_exclusions) is not indented
    if anonymous_wrappers:
        # Wrapper ownership differs; the omitted tokens must still be identical.
        assert sorted(
            (index + offset, cls)
            for inserts in native_exclusions.values()
            for index, cls in inserts
        ) == sorted(item for inserts in python_exclusions.values() for item in inserts)
        return
    assert {
        (name, start + offset, stop + offset): tuple(
            (index + offset, cls) for index, cls in inserts
        )
        for (name, start, stop), inserts in native_exclusions.items()
    } == python_exclusions
