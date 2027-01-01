"""Tests for respacing methods.

These are mostly on the ReflowPoint class.
"""

import logging

import pytest

from sqlfluff.core import FluffConfig, Linter
from sqlfluff.core.parser import WhitespaceSegment
from sqlfluff.core.rules import LintResult
from sqlfluff.utils.reflow.elements import ReflowBlock, ReflowPoint
from sqlfluff.utils.reflow.helpers import fixes_from_results
from sqlfluff.utils.reflow.respace import (
    _boundary_allows_word_join,
    _find_alignment_siblings,
    _is_numeric_literal_size_prefix_boundary,
    determine_constraints,
    handle_respace__inline_without_space,
    process_spacing,
)
from sqlfluff.utils.reflow.sequence import ReflowSequence


def test_reflow__process_spacing_duplicate_whitespace_fix_anchors():
    """Each duplicate-whitespace fix must anchor the whitespace it removes.

    The "Removing duplicate whitespace" fixes anchored the leaked loop variable
    (the last segment of the buffer) instead of each ``ws`` being removed, so
    for three adjacent whitespaces both deletes targeted the final segment and
    the middle one was never fixed.
    """
    w1, w2, w3 = WhitespaceSegment(" "), WhitespaceSegment(" "), WhitespaceSegment(" ")
    buffer, _, results = process_spacing([w1, w2, w3], strip_newlines=False)

    # w1 is kept; w2 and w3 are pruned from the returned buffer.
    assert len(buffer) == 1 and buffer[0] is w1
    # Each pruned whitespace is the anchor of exactly one delete fix, and the
    # kept one is never targeted.
    anchors = [fix.anchor for result in results for fix in result.fixes]
    assert sum(anchor is w2 for anchor in anchors) == 1
    assert sum(anchor is w3 for anchor in anchors) == 1
    assert all(anchor is not w1 for anchor in anchors)


def test_reflow__process_spacing_equal_whitespace_kept_by_identity():
    """Pruning a duplicate whitespace must keep the retained one.

    Distinct whitespace segments compare equal when they share a raw and a
    position, as a literal space and an adjacent templated space can. Only
    the duplicate is removed, and the returned ``last_whitespace`` remains in
    the buffer.
    """
    # Two distinct segments sharing a position marker compare equal.
    tree = Linter(dialect="ansi").parse_string("select 1\n").tree
    pos = next(seg for seg in tree.raw_segments if seg.is_type("whitespace")).pos_marker
    w1 = WhitespaceSegment(" ", pos_marker=pos)
    w2 = WhitespaceSegment(" ", pos_marker=pos)
    assert w1 == w2 and w1 is not w2
    buffer, last_whitespace, results = process_spacing([w1, w2])

    assert last_whitespace is w1
    assert len(buffer) == 1 and buffer[0] is w1
    # w1 == w2, so check the anchor by identity.
    anchors = [fix.anchor for r in results for fix in r.fixes]
    assert len(anchors) == 1 and anchors[0] is w2


def parse_ansi_string(sql, config):
    """Parse an ansi sql string for testing."""
    linter = Linter(config=config)
    return linter.parse_string(sql).tree


def _constraints_between_types(config, sql, left_type, right_type):
    """Return constraints for the first adjacent block pair with given types."""
    prev_block, next_block = _blocks_between_types(config, sql, left_type, right_type)
    return determine_constraints(prev_block, next_block)


def _blocks_between_types(config, sql, left_type, right_type):
    """Return the first adjacent block pair with the given segment types."""
    root = Linter(config=config).parse_string(sql).tree
    sequence = ReflowSequence.from_root(root, config=config)
    blocks = [
        element for element in sequence.elements if isinstance(element, ReflowBlock)
    ]
    for prev_block, next_block in zip(blocks, blocks[1:]):
        if prev_block.segments[-1].is_type(left_type) and next_block.segments[
            0
        ].is_type(right_type):
            return prev_block, next_block
    raise AssertionError(f"No adjacent {left_type!r} and {right_type!r} blocks found")


def test_reflow_boundary_allows_word_join():
    """Only explicit word-join exceptions allow adjacent word-like blocks."""
    config = FluffConfig(overrides={"dialect": "oracle"})
    assert _boundary_allows_word_join(
        *_blocks_between_types(
            config,
            "CREATE TABLE t (id NUMBER) STORAGE (INITIAL 140 K);",
            "numeric_literal",
            "size_prefix",
        )
    )
    assert not _boundary_allows_word_join(
        *_blocks_between_types(
            config,
            "SELECT 1 foo FROM t",
            "numeric_literal",
            "naked_identifier",
        )
    )


def test_reflow_size_suffix_touch_overrides_word_join_guard():
    """Numeric size suffixes touch despite being separate word segments."""
    config = FluffConfig(overrides={"dialect": "oracle"})
    assert _constraints_between_types(
        config,
        "CREATE TABLE t (id NUMBER) STORAGE (INITIAL 140 K);",
        "numeric_literal",
        "size_prefix",
    ) == ("single", "touch", True)
    assert not _is_numeric_literal_size_prefix_boundary(None, None)


def test_reflow_other_word_pairs_keep_word_join_guard():
    """Ordinary adjacent words still require a space under a touch constraint."""
    config = FluffConfig(
        overrides={"dialect": "oracle"},
        configs={"layout": {"type": {"naked_identifier": {"spacing_before": "touch"}}}},
    )
    assert _constraints_between_types(
        config,
        "SELECT 1 foo FROM t",
        "numeric_literal",
        "naked_identifier",
    ) == ("single", "single", False)


def test_reflow_size_suffix_respects_user_spacing_override():
    """A user-configured single space still overrides the size suffix default."""
    config = FluffConfig(
        overrides={"dialect": "oracle"},
        configs={"layout": {"type": {"size_prefix": {"spacing_before": "single"}}}},
    )
    sql = "CREATE TABLE t (id NUMBER) STORAGE (INITIAL 140k);"
    assert _constraints_between_types(
        config, sql, "numeric_literal", "size_prefix"
    ) == ("single", "single", False)
    assert Linter(config=config).lint_string(sql, fix=True).fix_string()[0] == (
        "CREATE TABLE t (id NUMBER) STORAGE (INITIAL 140 k);\n"
    )


def test_reflow__respace_does_not_strip_newline_before_comment():
    """A newline directly before a comment must survive strip_newlines=True.

    Regression test: when a parent constraint (e.g. `spacing_within =
    single:inline` on `expression`) requests stripped newlines between a
    binary operator like `AND` and the following token, and that following
    token is a comment, the newline separating them must NOT be removed.
    Removing it would glue the operator to the `--` comment marker and
    change the meaning/formatting of the statement.
    """
    config = FluffConfig(
        overrides={"dialect": "ansi"},
        configs={
            "layout": {"type": {"expression": {"spacing_within": "single:inline"}}}
        },
    )
    sql = "SELECT * FROM t WHERE a AND\n-- comment\nb\n"
    root = parse_ansi_string(sql, config)
    seq = ReflowSequence.from_root(root, config=config)
    new_seq = seq.respace()
    assert new_seq.get_raw() == sql


def test_reflow__respace_align_ignores_predecessor_on_another_line():
    """Aligning must ignore a preceding code segment from an earlier line.

    Regression test for #8256. With leading commas and the T-SQL ``=`` alias
    syntax, the first aliased column is the first code on its line, so the
    code preceding it is the trailing token of an *earlier* line (``SELECT``).
    Its column bore no relation to where that alias starts, but it was still
    counted when picking the alignment target, inflating the target column and
    padding every *other* line to match. That produced two spaces after the
    leading comma on aliased rows while non-aliased rows kept one.

    The commas must keep a single following space; alignment is achieved by
    padding before the ``=`` instead.
    """
    config = FluffConfig(
        overrides={"dialect": "tsql"},
        configs={
            "layout": {
                "type": {
                    "comma": {"line_position": "leading"},
                    "alias_operator": {
                        "spacing_before": "align",
                        "align_within": "select_clause",
                        "align_scope": "bracketed",
                    },
                    "alias_expression": {
                        "spacing_before": "align",
                        "align_within": "select_clause",
                        "align_scope": "bracketed",
                    },
                }
            }
        },
    )
    sql = (
        "SELECT\n"
        "    FirstCol = 'a'\n"
        "    , SecondCol = 'b'\n"
        "    , ThirdCol = 'c'\n"
        "    , t.NonaliasedCol\n"
        "FROM TestTable AS t\n"
    )
    linter = Linter(config=config)
    root = linter.parse_string(sql).tree
    seq = ReflowSequence.from_root(root, config=config)
    result = seq.respace().get_raw()

    # Every leading comma keeps exactly one following space.
    assert ",  " not in result
    # Alignment is still achieved, via padding before the `=`.
    operator_columns = {line.index("=") for line in result.splitlines() if "=" in line}
    assert len(operator_columns) == 1


def test_reflow__respace_handles_zero_length_blocks():
    """A zero length block next to a `touch` constraint must not raise.

    Regression test: placeholders render to an empty raw. Their spacing
    defaults to `any`, but that is user configurable, so the check for a
    would-be `--` comment marker must not assume that both sides of the
    point have at least one character to inspect.
    """
    config = FluffConfig(
        overrides={"dialect": "ansi", "templater": "jinja"},
        configs={
            "layout": {
                "type": {
                    "placeholder": {
                        "spacing_before": "touch",
                        "spacing_after": "touch",
                    }
                }
            }
        },
    )
    sql = "SELECT 1 + {{ '' }} 2\n"
    root = parse_ansi_string(sql, config)
    seq = ReflowSequence.from_root(root, config=config)
    # The placeholder has no characters of its own, so it can't build a
    # marker either side of it and the spacing is resolved as normal.
    assert seq.respace().get_raw() == "SELECT 1 +2\n"


@pytest.mark.parametrize(
    "raw_sql_in,kwargs,raw_sql_out",
    [
        # Basic cases
        ("select 1+2", {}, "select 1 + 2"),
        ("select    1   +   2    ", {}, "select 1 + 2"),
        # Check newline handling
        ("select\n    1   +   2", {}, "select\n    1 + 2"),
        ("select\n  1   +   2", {}, "select\n  1 + 2"),
        ("select\n  1   +   2", {"strip_newlines": True}, "select 1 + 2"),
        # Check filtering
        ("select  \n  1   +   2 \n ", {}, "select\n  1 + 2\n"),
        ("select  \n  1   +   2 \n ", {"filter": "all"}, "select\n  1 + 2\n"),
        ("select  \n  1   +   2 \n ", {"filter": "inline"}, "select  \n  1 + 2 \n "),
        ("select  \n  1   +   2 \n ", {"filter": "newline"}, "select\n  1   +   2\n"),
    ],
)
def test_reflow__sequence_respace(
    raw_sql_in, kwargs, raw_sql_out, default_config, caplog
):
    """Test the ReflowSequence.respace() method directly."""
    root = parse_ansi_string(raw_sql_in, default_config)
    seq = ReflowSequence.from_root(root, config=default_config)

    with caplog.at_level(logging.DEBUG, logger="sqlfluff.rules.reflow"):
        new_seq = seq.respace(**kwargs)

    assert new_seq.get_raw() == raw_sql_out


@pytest.mark.parametrize(
    "raw_sql_in,point_idx,kwargs,raw_point_sql_out,fixes_out",
    [
        # Basic cases
        ("select    1", 1, {}, " ", {("replace", "    ")}),
        ("select 1+2", 3, {}, " ", {("create_after", "1")}),
        ("select (1+2)", 3, {}, "", set()),
        ("select (  1+2)", 3, {}, "", {("delete", "  ")}),
        # Newline handling
        ("select\n1", 1, {}, "\n", set()),
        ("select\n  1", 1, {}, "\n  ", set()),
        ("select  \n  1", 1, {}, "\n  ", {("delete", "  ")}),
        (
            "select  \n 1",
            1,
            {"strip_newlines": True},
            " ",
            {("delete", "\n"), ("delete", " "), ("replace", "  ")},
        ),
        (
            "select ( \n  1)",
            3,
            {"strip_newlines": True},
            "",
            {("delete", "\n"), ("delete", " "), ("delete", "  ")},
        ),
    ],
)
def test_reflow__point_respace_point(
    raw_sql_in, point_idx, kwargs, raw_point_sql_out, fixes_out, default_config, caplog
):
    """Test the ReflowPoint.respace_point() method directly.

    NOTE: This doesn't check any pre-existing fixes.
    That should be a separate more specific test.
    """
    root = parse_ansi_string(raw_sql_in, default_config)
    seq = ReflowSequence.from_root(root, config=default_config)
    pnt = seq.elements[point_idx]
    assert isinstance(pnt, ReflowPoint)

    with caplog.at_level(logging.DEBUG, logger="sqlfluff.rules.reflow"):
        results, new_pnt = pnt.respace_point(
            prev_block=seq.elements[point_idx - 1],
            next_block=seq.elements[point_idx + 1],
            root_segment=root,
            lint_results=[],
            **kwargs,
        )

    assert new_pnt.raw == raw_point_sql_out
    # NOTE: We use set comparison, because ordering isn't important for fixes.
    assert {
        (fix.edit_type, fix.anchor.raw) for fix in fixes_from_results(results)
    } == fixes_out


@pytest.mark.parametrize(
    "raw_sql",
    [
        "SELECT a AS x, b AS y, (SELECT c AS z FROM t2) AS w FROM t1\n",
        "CREATE TABLE t (a INT, b VARCHAR(10), c DECIMAL(18, 5))\n",
        "SELECT\n    a AS x,\n    (b + c) AS y,\n    COALESCE(d, (e)) AS z\nFROM t\n",
        "SELECT ((a + (b)) * (c)) AS x, ((d)) AS y FROM t\n",
    ],
)
@pytest.mark.parametrize(
    "segment_type,align_within",
    [
        ("alias_expression", "select_clause"),
        ("alias_expression", "statement"),
        ("data_type", "statement"),
        ("data_type", "bracketed"),
        # The parent can itself be a candidate, and candidates can be nested.
        ("bracketed", "bracketed"),
        ("bracketed", "select_clause"),
    ],
)
@pytest.mark.parametrize("align_scope", [None, "bracketed", "file"])
def test_reflow__find_alignment_siblings_matches_path_to(
    raw_sql, segment_type, align_within, align_scope, default_config
):
    """The single walk must agree with a `path_to()` check per candidate.

    `_find_alignment_siblings` replaced a `path_to()` call for every candidate,
    which made alignment quadratic in the number of candidates. The siblings
    found, and their order, must stay the same.
    """
    root = parse_ansi_string(raw_sql, default_config)
    # Not every combination of segment type and alignment scope has a match,
    # which is fine: the assertions below then hold trivially.
    for parent in root.recursive_crawl(align_within):
        expected = [
            sibling
            for sibling in parent.recursive_crawl(segment_type)
            if not align_scope
            or not any(
                step.segment.is_type(align_scope) for step in parent.path_to(sibling)
            )
        ]
        actual = _find_alignment_siblings(parent, segment_type, align_scope)
        assert [id(s) for s in actual] == [id(s) for s in expected]


def test_reflow__inline_without_space_requires_a_block():
    """Without either neighbouring block there is nothing to anchor a fix on.

    That case must raise `NotImplementedError` rather than fall through to an
    `UnboundLocalError` on the result that was never created.
    """
    with pytest.raises(NotImplementedError, match="missing _after_ and _before_"):
        handle_respace__inline_without_space(
            pre_constraint="single",
            post_constraint="single",
            prev_block=None,
            next_block=None,
            segment_buffer=[],
            existing_results=[],
        )


def test_reflow_respace_point_preserves_caller_results_and_identity(default_config):
    """respace_point() leaves caller lint_results untouched and reuses clean points."""
    root = parse_ansi_string("SELECT a+b, c +  d  \nFROM t\n", default_config)
    seq = ReflowSequence.from_root(root, config=default_config)
    sentinel = LintResult(anchor=root.raw_segments[0], description="sentinel")
    saw_clean = False
    saw_dirty_with_space = False
    saw_dirty_without_space = False
    for idx, elem in enumerate(seq.elements):
        if not isinstance(elem, ReflowPoint):
            continue
        prev_block = seq.elements[idx - 1] if idx > 0 else None
        next_block = seq.elements[idx + 1] if idx + 1 < len(seq.elements) else None
        caller_results = [sentinel]
        out_results, new_point = elem.respace_point(
            prev_block,
            next_block,
            root_segment=root,
            lint_results=caller_results,
            strip_newlines=False,
        )
        assert caller_results == [sentinel]
        assert out_results is not caller_results
        assert out_results[0] is sentinel
        if len(out_results) == 1:
            assert new_point is elem
            saw_clean = True
        else:
            assert new_point is not elem
            if elem.segments:
                saw_dirty_with_space = True
            else:
                saw_dirty_without_space = True
                mutable_results = [sentinel]
                mut_out, _ = elem._respace_point(
                    prev_block,
                    next_block,
                    root_segment=root,
                    lint_results=mutable_results,
                    strip_newlines=False,
                    mutate_results=True,
                )
                assert mut_out is mutable_results
                assert len(mutable_results) > 1
    assert saw_clean and saw_dirty_with_space and saw_dirty_without_space

    def _sig(results):
        return [
            (
                r.description,
                str(r.anchor.pos_marker) if r.anchor else None,
                tuple(
                    (
                        f.edit_type,
                        str(f.anchor.pos_marker) if f.anchor else None,
                        tuple((seg.get_type(), seg.raw) for seg in f.edit)
                        if f.edit
                        else (),
                    )
                    for f in r.fixes
                ),
            )
            for r in results
        ]

    # Filtered and unfiltered respace must preserve pre-existing sequence
    # results without mutating the source sequence's list.
    seeded_seq = ReflowSequence(
        elements=seq.elements,
        root_segment=seq.root_segment,
        reflow_config=seq.reflow_config,
        depth_map=seq.depth_map,
        lint_results=[sentinel],
    )
    assert seeded_seq.get_results() == [sentinel]
    res_inline = seeded_seq.respace(filter="inline")
    assert seeded_seq.get_results() == [sentinel]
    res_newline = seeded_seq.respace(filter="newline")
    assert seeded_seq.get_results() == [sentinel]
    res_all_first = seeded_seq.respace(filter="all")
    assert seeded_seq.get_results() == [sentinel]
    res_all_second = seeded_seq.respace(filter="all")
    assert seeded_seq.get_results() == [sentinel]

    for res in (res_inline, res_newline, res_all_first, res_all_second):
        assert res.get_results()[0] is sentinel

    assert _sig(res_inline.get_results()[1:])
    assert _sig(res_newline.get_results()[1:])
    assert sorted(
        _sig(res_inline.get_results()[1:]) + _sig(res_newline.get_results()[1:])
    ) == sorted(_sig(res_all_first.get_results()[1:]))
    assert _sig(res_all_first.get_results()) == _sig(res_all_second.get_results())
    assert res_all_first.get_raw() == res_all_second.get_raw()
