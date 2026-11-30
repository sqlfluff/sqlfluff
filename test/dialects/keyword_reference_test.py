"""The keyword audit's checks, run for every dialect.

The audit itself is utils/keyword_audit.py; its docstring explains the
keyword statuses and what each check means.
"""

import pytest

from utils.keyword_audit import (
    ALL_DIALECTS,
    _keyword_names_taken_by_classes,
    _keyword_names_taken_by_classes_message,
    _keyword_parsers_accepting_unimplemented,
    _keyword_parsers_accepting_unimplemented_message,
    _keywords_without_a_parser,
    _keywords_without_a_parser_message,
    _misnamed_keyword_parsers,
    _misnamed_keyword_parsers_message,
    _missing_keywords_message,
    _missing_segments_message,
    _non_word_keywords,
    _non_word_keywords_message,
    _overlaps,
    _overlaps_message,
    _present_keywords,
    _report_dialect,
    _undeclared_present_keywords,
    _unimplemented_in_own_grammar,
    _unimplemented_in_own_grammar_message,
    _unimplemented_with_own_segment,
    _unimplemented_with_own_segment_message,
    _unmatchable_keywords,
    _unmatchable_keywords_message,
    _unresolved_references,
)


@pytest.mark.parametrize("dialect_name", ALL_DIALECTS)
def test_grammar_keywords_can_match(dialect_name: str) -> None:
    """Test that every keyword the grammar uses is one token to the lexer."""
    dialect = _report_dialect(dialect_name)
    found = _unmatchable_keywords(dialect)

    assert not found, _unmatchable_keywords_message(dialect, found)


@pytest.mark.parametrize("dialect_name", ALL_DIALECTS)
def test_keyword_parsers_match_their_word(dialect_name: str) -> None:
    """Test that every <Word>KeywordSegment parser matches its word.

    A misnamed one makes the word unparsable wherever grammar uses it.
    """
    dialect = _report_dialect(dialect_name)
    found = _misnamed_keyword_parsers(dialect)

    assert not found, _misnamed_keyword_parsers_message(dialect, found)


@pytest.mark.parametrize("dialect_name", ALL_DIALECTS)
def test_unimplemented_keywords_have_no_own_segment(dialect_name: str) -> None:
    """Test that no unimplemented word also has a hand-written keyword segment.

    The two contradict each other.
    """
    dialect = _report_dialect(dialect_name)
    found = _unimplemented_with_own_segment(dialect)

    assert not found, _unimplemented_with_own_segment_message(dialect, found)


@pytest.mark.parametrize("dialect_name", ALL_DIALECTS)
def test_keyword_names_are_not_taken_by_classes(dialect_name: str) -> None:
    """Test that no keyword's segment name is a segment class.

    Grammar using such a keyword would get the class, not a parser.
    """
    dialect = _report_dialect(dialect_name)
    found = _keyword_names_taken_by_classes(dialect)

    assert not found, _keyword_names_taken_by_classes_message(dialect, found)


@pytest.mark.parametrize("dialect_name", ALL_DIALECTS)
def test_keywords_have_a_parser(dialect_name: str) -> None:
    """Test that every reserved or unreserved word's segment is a parser.

    A Nothing() or other grammar under a keyword's name means the keyword
    never parses.
    """
    dialect = _report_dialect(dialect_name)
    found = _keywords_without_a_parser(dialect)

    assert not found, _keywords_without_a_parser_message(dialect, found)


@pytest.mark.parametrize("dialect_name", ALL_DIALECTS)
def test_keyword_parsers_accept_no_unimplemented_word(dialect_name: str) -> None:
    """Test that no parser making a KeywordSegment accepts an unimplemented word.

    The two contradict each other.
    """
    dialect = _report_dialect(dialect_name)
    found = _keyword_parsers_accepting_unimplemented(dialect)

    assert not found, _keyword_parsers_accepting_unimplemented_message(dialect, found)


@pytest.mark.parametrize("dialect_name", ALL_DIALECTS)
def test_keyword_lists_hold_only_words(dialect_name: str) -> None:
    """Test that every keyword set entry is a single word."""
    dialect = _report_dialect(dialect_name)
    found = _non_word_keywords(dialect)

    assert not found, _non_word_keywords_message(dialect, found)


@pytest.mark.parametrize("dialect_name", ALL_DIALECTS)
def test_unimplemented_keywords_are_not_in_own_grammar(dialect_name: str) -> None:
    """Test that no unimplemented keyword is used by the dialect's own grammar."""
    dialect = _report_dialect(dialect_name)
    found = _unimplemented_in_own_grammar(dialect)

    assert not found, _unimplemented_in_own_grammar_message(dialect, found)


@pytest.mark.parametrize("dialect_name", ALL_DIALECTS)
def test_keyword_statuses_are_disjoint(dialect_name: str) -> None:
    """Test that no word has two statuses that can't go together."""
    dialect = _report_dialect(dialect_name)
    overlaps = _overlaps(dialect)

    assert not overlaps, _overlaps_message(dialect, overlaps)


@pytest.mark.parametrize("dialect_name", ALL_DIALECTS)
def test_grammar_references_resolve(dialect_name: str) -> None:
    """Test that every reference the dialect's grammar can reach resolves."""
    dialect = _report_dialect(dialect_name)
    unresolved = _unresolved_references(dialect)
    keywords = {
        name[: -len("KeywordSegment")].upper(): owners
        for name, owners in unresolved.items()
        if name.endswith("KeywordSegment")
    }
    segments = {
        name: owners
        for name, owners in unresolved.items()
        if not name.endswith("KeywordSegment")
    }

    assert not keywords, _missing_keywords_message(dialect, keywords)
    assert not segments, _missing_segments_message(dialect, segments)


@pytest.mark.parametrize("dialect_name", ALL_DIALECTS)
def test_undeclared_keywords_are_present_and_not_declared(dialect_name: str) -> None:
    """Test the undeclared set on every real dialect against its definition."""
    dialect = _report_dialect(dialect_name)
    undeclared = _undeclared_present_keywords(dialect)
    declared = dialect._declared_present_keywords or frozenset()

    assert undeclared <= _present_keywords(dialect)
    assert not undeclared & declared
