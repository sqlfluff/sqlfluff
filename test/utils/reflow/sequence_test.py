"""Tests for the reflow module."""

import gc
import logging
import weakref
from unittest.mock import patch

import pytest

from sqlfluff.core import FluffConfig, Linter
from sqlfluff.core.parser import Indent, WhitespaceSegment
from sqlfluff.core.rules.base import LintFix, LintResult
from sqlfluff.utils.reflow.config import (
    _DEFAULT_BLOCK_CONFIG,
    _EMPTY_LIST_BLOCK_CONFIG,
    BlockConfig,
    ReflowConfig,
)
from sqlfluff.utils.reflow.elements import (
    _EMPTY_INDENT_STATS,
    IndentStats,
    ReflowBlock,
    ReflowPoint,
)
from sqlfluff.utils.reflow.sequence import ReflowSequence


def parse_ansi_string(sql, config):
    """Parse an ansi sql string for testing."""
    linter = Linter(config=config)
    return linter.parse_string(sql).tree


def assert_reflow_structure(sequence, StartClass, raw_elems):
    """Assert a ReflowSequence has the defined structure."""
    assert [
        [seg.raw for seg in elem.segments] for elem in sequence.elements
    ] == raw_elems
    # We can assert all the classes just by knowing which we should start with
    assert all(type(elem) is StartClass for elem in sequence.elements[::2])
    OtherClass = ReflowBlock if StartClass is ReflowPoint else ReflowPoint
    assert all(type(elem) is OtherClass for elem in sequence.elements[1::2])


def test_reflow_config_cached_per_fluff_config():
    """Reflow config is shared until the FluffConfig is mutated."""
    config = FluffConfig(overrides={"dialect": "ansi"})
    original = ReflowConfig.from_fluff_config(config)

    assert ReflowConfig.from_fluff_config(config) is original
    assert ReflowConfig.from_fluff_config(config.copy()) is original

    config.set_value(["indentation", "tab_space_size"], 8)
    changed = ReflowConfig.from_fluff_config(config)
    assert changed is not original
    assert changed.tab_space_size == 8


@pytest.mark.parametrize(
    "raw_sql,StartClass,raw_elems",
    [
        (
            "select 1 +2",
            ReflowBlock,
            [
                ["select"],
                # NOTE: The empty strings are indents and dedents
                ["", " "],
                ["1"],
                [" "],
                ["+"],
                [],
                ["2"],
                # indent (as point)
                [""],
                # end_of_file (as block)
                [""],
            ],
        )
    ],
)
def test_reflow_sequence_from_segments(
    raw_sql, StartClass, raw_elems, default_config, caplog
):
    """Test direct sequence construction from segments."""
    root = parse_ansi_string(raw_sql, default_config)
    with caplog.at_level(logging.DEBUG, logger="sqlfluff.rules.reflow"):
        result = ReflowSequence.from_raw_segments(
            root.raw_segments, root, config=default_config
        )
    assert_reflow_structure(result, StartClass, raw_elems)


@pytest.mark.parametrize(
    "raw_sql,sides,target_idx,target_raw,StartClass,raw_elems",
    [
        (
            "select 1 +2",
            "both",
            5,
            "+",
            ReflowBlock,
            [
                # We should have expanded as far as the blocks either side
                ["1"],
                [" "],
                ["+"],
                [],
                ["2"],
            ],
        ),
        (
            "select 1 +2",
            "before",
            5,
            "+",
            ReflowBlock,
            [
                ["1"],
                [" "],
                ["+"],
            ],
        ),
        (
            "select 1 +2",
            "after",
            5,
            "+",
            ReflowBlock,
            [
                ["+"],
                [],
                ["2"],
            ],
        ),
        (
            "select 1 +2",
            "before",
            6,
            "2",
            ReflowBlock,
            [
                ["+"],
                [],
                ["2"],
            ],
        ),
        (
            "select 1 +2",
            "both",
            4,
            " ",
            ReflowBlock,
            [
                # Even targeting whitespace, we should get points either side.
                ["1"],
                [" "],
                ["+"],
            ],
        ),
        (
            "select (1+2)",
            "both",
            5,
            "1",
            ReflowBlock,
            [
                # NOTE: We don't just stop at the indent, we go as far as code.
                ["("],
                # The indent sits in the point.
                [""],
                ["1"],
                [],
                ["+"],
            ],
        ),
        (
            "     SELECT 1     ",
            "both",
            1,
            "SELECT",
            ReflowPoint,
            [
                # We'll hit the edge of the file so start with a point.
                ["     "],
                ["SELECT"],
                ["", " "],
                ["1"],
            ],
        ),
    ],
)
def test_reflow_sequence_from_around_target(
    raw_sql,
    sides,
    target_idx,
    target_raw,
    StartClass,
    raw_elems,
    default_config,
    caplog,
):
    """Test direct sequence construction from a target."""
    root = parse_ansi_string(raw_sql, default_config)
    print("Raw Segments:", root.raw_segments)
    target = root.raw_segments[target_idx]
    # Check we're aiming at the right place
    assert target.raw == target_raw
    with caplog.at_level(logging.DEBUG, logger="sqlfluff.rules.reflow"):
        result = ReflowSequence.from_around_target(
            target, root, config=default_config, sides=sides
        )
    assert_reflow_structure(result, StartClass, raw_elems)


def test_reflow_sequence_from_around_target_non_raw(default_config, caplog):
    """Test direct sequence construction from a target.

    This time we use a target which isn't a RawSegment.
    """
    sql = "     SELECT 1     "
    root = parse_ansi_string(sql, default_config)
    # We should have a statement as a first level child.
    statement = root.segments[1]
    assert statement.is_type("statement")
    assert statement.raw == "SELECT 1"
    with caplog.at_level(logging.DEBUG, logger="sqlfluff.rules.reflow"):
        result = ReflowSequence.from_around_target(
            statement, root, config=default_config
        )
    # We should start with a point, because we hit the start of the file.
    # It should also hit the end of the file and effectively cover all
    # the raw segments of the file.
    assert_reflow_structure(
        result,
        ReflowPoint,
        [
            ["     "],
            ["SELECT"],
            ["", " "],
            ["1"],
            # dedent - ws
            ["", "     "],
            # end of file
            [""],
        ],
    )


@pytest.mark.parametrize(
    "raw_sql,filter,delete_indices,edit_indices",
    [
        # NOTE: These tests rely on the position of code *and non code* elements
        # in the parsed sequence, so may need to be altered if the parse structure
        # changes.
        ("SELECT      \n   4", "all", [2], []),
        ("SELECT \n 4, \n 6", "all", [2, 7], []),
        ("SELECT \n 4, \n 6  ", "all", [2, 7, 12], []),
        ("SELECT \n 4, 5,  6   ,    7 \n 6  ", "newline", [2, 17, 21], []),
        ("SELECT \n 4, 5,  6   ,    7 \n 6  ", "inline", [12], [10, 14]),
        ("SELECT \n 4, 5,  6    ,    7 \n 6  ", "all", [2, 12, 17, 21], [10, 14]),
    ],
)
def test_reflow_sequence_respace_filter(
    raw_sql, filter, delete_indices, edit_indices, default_config, caplog
):
    """Test iteration of trailing whitespace fixes."""
    root = parse_ansi_string(raw_sql, default_config)
    with caplog.at_level(logging.DEBUG, logger="sqlfluff.rules.reflow"):
        sequence = ReflowSequence.from_root(root, config=default_config)
    fixes = sequence.respace(filter=filter).get_fixes()

    # assert deletes
    assert [fix for fix in fixes if fix.edit_type == "delete"] == [
        LintFix("delete", root.raw_segments[idx]) for idx in delete_indices
    ]
    # assert edits (with slightly less detail)
    assert [
        root.raw_segments.index(fix.anchor)
        for fix in fixes
        if fix.edit_type == "replace"
    ] == edit_indices


class _SubclassedReflowSequence(ReflowSequence):
    """A subclass of ReflowSequence, which could build its elements differently."""


@pytest.fixture()
def empty_from_root_cache():
    """Start with nothing kept from earlier `ReflowSequence.from_root()` calls."""
    with patch("sqlfluff.utils.reflow.sequence._from_root_cache", None):
        yield


def test_reflow_sequence_from_root_shares_elements(
    default_config, empty_from_root_cache
):
    """Sequences of the same unchanged tree share elements, not lists or maps."""
    root = parse_ansi_string("select 1 +2", default_config)
    first = ReflowSequence.from_root(root, config=default_config)
    second = ReflowSequence.from_root(root, config=default_config)
    assert second.elements is not first.elements
    assert len(second.elements) == len(first.elements)
    assert all(a is b for a, b in zip(first.elements, second.elements))
    assert second.depth_map is not first.depth_map
    assert second.depth_map.depth_info == first.depth_map.depth_info


@pytest.mark.parametrize(
    "change",
    ["new_root", "root_edited", "config_edited", "layout_edited", "subclass"],
)
def test_reflow_sequence_from_root_rebuilds_after_change(
    change, default_config, empty_from_root_cache
):
    """Sequences aren't shared once the tree, the config or the class changes."""
    root = parse_ansi_string("select 1 +2", default_config)
    first = ReflowSequence.from_root(root, config=default_config)
    sequence_class = ReflowSequence
    if change == "new_root":
        # A fixed tree is always a new root object.
        root = root.copy()
    elif change == "root_edited":
        # As apply_fixes() does to the tree it is given.
        root.invalidate_caches()
    elif change == "config_edited":
        default_config.set_value(["indentation", "tab_space_size"], 2)
    elif change == "layout_edited":
        default_config.set_value(
            ["layout", "type", "comma", "spacing_before"], "single"
        )
    else:
        sequence_class = _SubclassedReflowSequence
    second = sequence_class.from_root(root, config=default_config)
    assert type(second) is sequence_class
    assert not any(a is b for a, b in zip(first.elements, second.elements))


def test_reflow_sequence_from_root_edits_stay_local(
    default_config, empty_from_root_cache
):
    """Editing one sequence's elements or depth map doesn't change another's."""
    root = parse_ansi_string("select 1 +2", default_config)
    first = ReflowSequence.from_root(root, config=default_config)
    second = ReflowSequence.from_root(root, config=default_config)
    new_segments = []
    for sequence in (first, second):
        sequence.elements.pop()
        # Edits such as insert() and replace() add depth info for new segments.
        new_segments.append(WhitespaceSegment())
        sequence.depth_map.copy_depth_info(
            root.raw_segments[0], new_segments[-1], trim=1
        )
    third = ReflowSequence.from_root(root, config=default_config)
    assert len(third.elements) == len(first.elements) + 1
    for new_segment in new_segments:
        assert new_segment.uuid not in third.depth_map.depth_info


def test_reflow_sequence_from_root_forgets_freed_tree(
    default_config, empty_from_root_cache
):
    """Nothing kept from a tree stays in memory once the tree is freed."""
    from sqlfluff.utils.reflow import sequence as seq_mod

    root = parse_ansi_string("select 1 +2", default_config)
    root_id = id(root)
    ReflowSequence.from_root(root, config=default_config)
    assert seq_mod._from_root_cache is not None
    assert root_id in seq_mod._from_root_cache
    raw_segment = weakref.ref(root.raw_segments[0])
    del root
    gc.collect()
    assert raw_segment() is None
    assert root_id not in seq_mod._from_root_cache


def test_reflow_sequence_from_root_multi_tree_cache_and_gc(
    default_config, empty_from_root_cache
):
    """Multiple live trees stay cached independently and evict cleanly on GC."""
    from sqlfluff.utils.reflow import sequence as seq_mod

    root_a = parse_ansi_string("SELECT 1 + 2", default_config)
    root_b = parse_ansi_string("SELECT 1 + 2", default_config)
    # Value-equal but distinct trees must not collide in the cache.
    assert root_a == root_b
    assert root_a is not root_b

    seq_a1 = ReflowSequence.from_root(root_a, config=default_config)
    seq_b1 = ReflowSequence.from_root(root_b, config=default_config)
    seq_a2 = ReflowSequence.from_root(root_a, config=default_config)
    seq_b2 = ReflowSequence.from_root(root_b, config=default_config)

    assert all(a is b for a, b in zip(seq_a1.elements, seq_a2.elements))
    assert all(a is b for a, b in zip(seq_b1.elements, seq_b2.elements))
    assert not any(a is b for a, b in zip(seq_a1.elements, seq_b1.elements))

    raw_a = weakref.ref(root_a.raw_segments[0])
    id_a = id(root_a)
    id_b = id(root_b)
    del root_a, seq_a1, seq_a2
    gc.collect()
    assert raw_a() is None
    assert seq_mod._from_root_cache is not None
    assert id_a not in seq_mod._from_root_cache
    assert id_b in seq_mod._from_root_cache

    # root_b still hits cache cleanly after root_a is evicted.
    seq_b3 = ReflowSequence.from_root(root_b, config=default_config)
    assert all(a is b for a, b in zip(seq_b1.elements, seq_b3.elements))


def test_reflow_sequence_from_around_target_reuses_cached_depth_map(
    default_config, empty_from_root_cache
):
    """from_around_target reuses cached DepthMap without calling path_to."""
    root = parse_ansi_string("SELECT a + b FROM tbl WHERE c = 1\n", default_config)
    full_seq = ReflowSequence.from_root(root, config=default_config)
    target = next(seg for seg in root.raw_segments if seg.raw == "+")

    with patch.object(
        root, "path_to", side_effect=AssertionError("path_to should not be called")
    ):
        around = ReflowSequence.from_around_target(target, root, config=default_config)

    assert [seg.raw for elem in around.elements for seg in elem.segments] == [
        "a",
        " ",
        "+",
        " ",
        "b",
    ]
    # Mutating the returned sequence's depth_map must not pollute the cached one.
    extra = WhitespaceSegment(" ")
    around.depth_map.copy_depth_info(target, extra)
    assert extra.uuid in around.depth_map.depth_info
    assert extra.uuid not in full_seq.depth_map.depth_info
    fresh = ReflowSequence.from_root(root, config=default_config)
    assert extra.uuid not in fresh.depth_map.depth_info


def test_reflow_element_class_types_frozenset_cached(default_config):
    """ReflowElement.class_types returns an immutable cached frozenset."""
    root = parse_ansi_string("SELECT\n    1\n", default_config)
    seq = ReflowSequence.from_root(root, config=default_config)
    for elem in seq.elements:
        ct1 = elem.class_types
        ct2 = elem.class_types
        assert isinstance(ct1, frozenset)
        assert ct1 is ct2
        expected = frozenset().union(*(seg.class_types for seg in elem.segments))
        assert ct1 == expected


def test_reflow_elements_parent_config_cache_matches_uncached(default_config):
    """Cached parent stack configs match uncached ReflowBlock.from_config()."""
    sql = (
        "WITH cte AS (\n"
        "    SELECT a + b AS x, COALESCE(c, d) AS y\n"
        "    FROM tbl\n"
        "    WHERE e = 1 AND f IN (1, 2, 3)\n"
        ")\n"
        "SELECT * FROM cte ORDER BY x DESC\n"
    )
    root = parse_ansi_string(sql, default_config)
    seq = ReflowSequence.from_root(root, config=default_config)
    blocks_by_raw: dict[str, ReflowBlock] = {}
    blocks_by_stack: dict[tuple[int, ...], ReflowBlock] = {}
    saw_shared_stack = False
    for elem in seq.elements:
        if isinstance(elem, ReflowBlock):
            uncached = ReflowBlock.from_config(
                segments=elem.segments,
                config=seq.reflow_config,
                depth_info=elem.depth_info,
            )
            assert elem == uncached
            blocks_by_raw.setdefault(elem.raw, elem)
            prior = blocks_by_stack.get(elem.depth_info.stack_hashes)
            if prior is None:
                blocks_by_stack[elem.depth_info.stack_hashes] = elem
            else:
                saw_shared_stack = True
                assert elem.stack_spacing_configs is prior.stack_spacing_configs
                assert elem.line_position_configs is prior.line_position_configs
                assert (
                    elem.keyword_line_position_configs
                    is prior.keyword_line_position_configs
                )
                assert (
                    elem.keyword_line_position_exclusions_configs
                    is prior.keyword_line_position_exclusions_configs
                )
    assert saw_shared_stack

    # Literal expected values under default config (including exclusions parity
    # and parent-inherited spacing on function brackets).
    assert blocks_by_raw["SELECT"].spacing_before == "single"
    assert blocks_by_raw["SELECT"].spacing_after == "single"
    assert blocks_by_raw["SELECT"].keyword_line_position_exclusions == []
    assert blocks_by_raw[","].spacing_before == "touch"
    assert blocks_by_raw[","].spacing_after == "single"
    assert blocks_by_raw[","].line_position == "trailing"
    assert blocks_by_raw[","].keyword_line_position_exclusions == []
    assert blocks_by_raw["+"].line_position == "leading"
    assert blocks_by_raw["a"].keyword_line_position_exclusions == []
    lparen_blocks = [
        elem
        for elem in seq.elements
        if isinstance(elem, ReflowBlock) and elem.raw == "("
    ]
    assert lparen_blocks[0].spacing_before == "single"
    assert lparen_blocks[0].spacing_after == "touch"
    assert lparen_blocks[1].spacing_before == "touch:inline"
    assert lparen_blocks[1].spacing_after == "touch"
    assert lparen_blocks[1].keyword_line_position_exclusions == []

    # Non-default layout config exercising keyword_line_position and exclusions.
    custom_cfg = FluffConfig(
        overrides={"dialect": "ansi"},
        configs={
            "layout": {
                "type": {
                    "from_clause": {
                        "keyword_line_position": "alone",
                        "keyword_line_position_exclusions": "where_clause,join_clause",
                    },
                    "where_clause": {"keyword_line_position": "leading"},
                }
            }
        },
    )
    custom_root = parse_ansi_string("SELECT a FROM t WHERE b = 1\n", custom_cfg)
    custom_seq = ReflowSequence.from_root(custom_root, config=custom_cfg)
    custom_blocks = {
        elem.raw: elem for elem in custom_seq.elements if isinstance(elem, ReflowBlock)
    }
    assert list(custom_blocks["FROM"].keyword_line_position_configs.values()) == [
        "alone"
    ]
    assert list(
        custom_blocks["FROM"].keyword_line_position_exclusions_configs.values()
    ) == [["where_clause", "join_clause"]]
    assert list(custom_blocks["WHERE"].keyword_line_position_configs.values()) == [
        "leading"
    ]
    for elem in custom_blocks.values():
        assert elem == ReflowBlock.from_config(
            segments=elem.segments,
            config=custom_seq.reflow_config,
            depth_info=elem.depth_info,
        )

    # Public get_block_config() and ReflowBlock.from_config() must return fresh
    # configs that callers can mutate without affecting shared read-only defaults.
    fresh_default = seq.reflow_config.get_block_config(set())
    assert fresh_default is not _DEFAULT_BLOCK_CONFIG
    fresh_default.incorporate(before="touch")
    assert _DEFAULT_BLOCK_CONFIG == BlockConfig()
    assert seq.reflow_config.get_block_config(set()) == BlockConfig()

    fresh_parent_default = seq.reflow_config.get_block_config(
        set(), depth_info=blocks_by_raw["a"].depth_info
    )
    assert fresh_parent_default is not _EMPTY_LIST_BLOCK_CONFIG
    assert isinstance(fresh_parent_default.keyword_line_position_exclusions, list)
    assert (
        fresh_parent_default.keyword_line_position_exclusions
        is not _EMPTY_LIST_BLOCK_CONFIG.keyword_line_position_exclusions
    )
    fresh_parent_default.keyword_line_position_exclusions.append("mutated")
    assert _EMPTY_LIST_BLOCK_CONFIG == BlockConfig(keyword_line_position_exclusions=[])

    fresh_block = ReflowBlock.from_config(
        segments=blocks_by_raw["a"].segments,
        config=seq.reflow_config,
        depth_info=blocks_by_raw["a"].depth_info,
    )
    assert (
        fresh_block.keyword_line_position_exclusions
        is not _EMPTY_LIST_BLOCK_CONFIG.keyword_line_position_exclusions
    )


def test_reflow_point_lazy_indent_stats():
    """ReflowPoint computes _stats lazily without affecting repr, ==, or hash."""
    ws_segs = (WhitespaceSegment(" "),)
    pt_a = ReflowPoint(ws_segs)
    pt_b = ReflowPoint(ws_segs)
    assert pt_a._stats is None
    assert "_stats" not in repr(pt_a)

    stats = pt_a.get_indent_impulse()
    assert stats is _EMPTY_INDENT_STATS
    assert pt_a._stats is _EMPTY_INDENT_STATS
    assert pt_b._stats is None
    assert pt_a == pt_b
    assert hash(pt_a) == hash(pt_b)

    indent_segs = (Indent(), WhitespaceSegment("    "))
    indent_a = ReflowPoint(indent_segs)
    indent_b = ReflowPoint(indent_segs)
    assert indent_a._stats is None
    assert indent_a.get_indent_impulse() == IndentStats(1, 0)
    assert indent_b._stats is None
    assert indent_a == indent_b
    assert hash(indent_a) == hash(indent_b)


@pytest.mark.parametrize("marker", ["indent", "dedent"])
@pytest.mark.parametrize("api", ["sequence", "point", "mutable_point"])
def test_reflow_respace_preserves_trailing_indent_marker(marker, api, default_config):
    """A focused sequence ending in a grammar marker must not gain a space."""
    root = parse_ansi_string("SELECT foo", default_config)
    before = root.stringify()
    end = next(
        index + 1
        for index, raw in enumerate(root.raw_segments)
        if raw.get_type() == marker
    )
    sequence = ReflowSequence.from_raw_segments(
        root.raw_segments[:end], root, config=default_config
    )
    if api != "sequence":
        point = sequence.elements[-1]
        existing = [LintResult(anchor=root, description="Existing result")]
        method = point.respace_point if api == "point" else point._respace_point
        kwargs = {} if api == "point" else {"mutate_results": True}
        results, new_point = method(
            prev_block=sequence.elements[-2],
            next_block=None,
            root_segment=root,
            lint_results=existing,
            **kwargs,
        )
        assert results == existing
        assert (results is existing) == (api == "mutable_point")
        assert new_point is point
        assert root.stringify() == before
        return
    result = sequence.respace()
    assert result.get_raw() == sequence.get_raw()
    assert not result.get_fixes()
    assert result.elements[-1].segments == sequence.elements[-1].segments
    assert root.stringify() == before


def test_reflow_sequence_respace_single_block_and_leading_point(default_config):
    """respace() handles single-block and point-leading sequences correctly."""
    # Single ReflowBlock (EOF only) produces an empty sequence.
    empty_root = parse_ansi_string("", default_config)
    empty_seq = ReflowSequence.from_root(empty_root, config=default_config)
    assert len(empty_seq.elements) == 1
    assert isinstance(empty_seq.elements[0], ReflowBlock)
    respaced_empty = empty_seq.respace()
    assert respaced_empty.elements == []
    assert respaced_empty.get_results() == []

    # Leading whitespace starts the sequence with a ReflowPoint (start_idx=0).
    leading_root = parse_ansi_string("  SELECT  1", default_config)
    leading_seq = ReflowSequence.from_root(leading_root, config=default_config)
    assert isinstance(leading_seq.elements[0], ReflowPoint)
    respaced_leading = leading_seq.respace(filter="inline")
    assert isinstance(respaced_leading.elements[0], ReflowPoint)
    assert respaced_leading.get_raw() == " SELECT 1"
    assert len(respaced_leading.get_results()) == 2


def test_reflow_block_type_config_cache_parent_spacing_parity(default_config):
    """_from_config_cached() with type_config_cache matches from_config()."""
    from sqlfluff.utils.reflow import elements as elements_mod

    # Covers both a parent claiming spacing_before (function_contents bracket)
    # and a configured parent without spacing_before/spacing_after
    # (_EMPTY_LIST_BLOCK_CONFIG path).
    root = parse_ansi_string("SELECT COALESCE(a, b) FROM t\n", default_config)
    seq = ReflowSequence.from_root(root, config=default_config)
    parent_config_cache = {(): ({}, {}, {}, {})}
    type_config_cache = {}
    with patch.object(
        elements_mod,
        "_populate_type_config_cache",
        wraps=elements_mod._populate_type_config_cache,
    ) as spy_populate:
        for elem in seq.elements:
            if not isinstance(elem, ReflowBlock):
                continue
            expected = ReflowBlock.from_config(
                segments=elem.segments,
                config=seq.reflow_config,
                depth_info=elem.depth_info,
            )
            # First call populates type_config_cache; second must reuse it.
            first = ReflowBlock._from_config_cached(
                segments=elem.segments,
                config=seq.reflow_config,
                depth_info=elem.depth_info,
                parent_config_cache=parent_config_cache,
                block_class_types=elem.class_types,
                type_config_cache=type_config_cache,
            )
            calls_after_first = spy_populate.call_count
            second = ReflowBlock._from_config_cached(
                segments=elem.segments,
                config=seq.reflow_config,
                depth_info=elem.depth_info,
                parent_config_cache=parent_config_cache,
                block_class_types=elem.class_types,
                type_config_cache=type_config_cache,
            )
            assert spy_populate.call_count == calls_after_first
            assert first == expected
            assert second == expected
            assert first.class_types is elem.class_types
            assert second.class_types is elem.class_types
    assert spy_populate.call_count == len(type_config_cache) > 0


def test_reflow_sequence_edge_cases_for_cache_validation_and_respace(
    default_config, empty_from_root_cache
):
    """Cover validation, subclass caching, partial-cache fallback, and respace_point."""
    from sqlfluff.utils.reflow import sequence as seq_mod

    # Empty elements pass validation cleanly.
    ReflowSequence._validate_reflow_sequence([])

    # Subclass of ReflowSequence caches and hits without bypassing validation.
    class _SubSequence(ReflowSequence):
        pass

    root = parse_ansi_string("SELECT a + b FROM t\n", default_config)
    sub1 = _SubSequence.from_root(root, config=default_config)
    sub2 = _SubSequence.from_root(root, config=default_config)
    assert isinstance(sub1, _SubSequence)
    assert isinstance(sub2, _SubSequence)
    assert all(a is b for a, b in zip(sub1.elements, sub2.elements))

    # If the cached DepthMap is missing a target segment UUID, from_around_target
    # falls back cleanly to DepthMap.from_raws_and_root().
    target = next(seg for seg in root.raw_segments if seg.raw == "+")
    assert seq_mod._from_root_cache is not None
    cached_entry = seq_mod._from_root_cache[id(root)]
    cached_entry.depth_map.depth_info.pop(target.uuid)
    around = ReflowSequence.from_around_target(target, root, config=default_config)
    assert any(
        target in elem.segments
        for elem in around.elements
        if isinstance(elem, ReflowBlock)
    )

    # ReflowPoint.respace_point with next_block=None and with a multi-segment block.
    blocks = [e for e in sub1.elements if isinstance(e, ReflowBlock)]
    pt = ReflowPoint((WhitespaceSegment(" "),))
    results_none, new_pt_none = pt.respace_point(
        prev_block=blocks[0],
        next_block=None,
        root_segment=root,
        lint_results=[],
    )
    assert results_none == []
    assert new_pt_none is pt

    multi_block = ReflowBlock.from_config(
        segments=(blocks[0].segments[0], blocks[1].segments[0]),
        config=sub1.reflow_config,
        depth_info=blocks[0].depth_info,
    )
    results_multi, new_pt_multi = pt.respace_point(
        prev_block=blocks[0],
        next_block=multi_block,
        root_segment=root,
        lint_results=[],
    )
    assert results_multi == []
    assert new_pt_multi is pt
