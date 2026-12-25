"""Tests for the depthmap object."""

import pytest

from sqlfluff.core import Linter
from sqlfluff.utils.reflow.depthmap import DepthInfo, DepthMap, StackPosition


def parse_ansi_string(sql, config):
    """Parse an ansi sql string for testing."""
    linter = Linter(config=config)
    return linter.parse_string(sql).tree


def test_reflow_depthmap_from_parent(default_config):
    """Test map construction from a root segment."""
    sql = "SELECT 1"
    root = parse_ansi_string(sql, default_config)

    dm = DepthMap.from_parent(root)

    # We use UUIDS in the depth map so we can't assert their value.
    # What we can do is use them.

    # Check that we get the right depths.
    assert [dm.depth_info[seg.uuid].stack_depth for seg in root.raw_segments] == [
        4,
        4,
        4,
        5,
        4,
        1,
    ]
    # Check they all share the same first three hash and
    # class type elements (except the end of file marker at the end).
    # These should be the file, statement and select statement.
    expected = ({"file", "base"}, {"statement", "base"}, {"select_statement", "base"})
    assert all(
        dm.depth_info[seg.uuid].stack_class_types[:3] == expected
        for seg in root.raw_segments[:-1]
    )
    first_hashes = dm.depth_info[root.raw_segments[0].uuid].stack_hashes[:3]
    assert all(
        dm.depth_info[seg.uuid].stack_hashes[:3] == first_hashes
        for seg in root.raw_segments[:-1]
    )

    # While we're here, test the DepthInfo.common_with method
    select_keyword_di = dm.depth_info[root.raw_segments[0].uuid]
    numeric_one_di = dm.depth_info[root.raw_segments[3].uuid]
    assert len(select_keyword_di.common_with(numeric_one_di)) == 4


def test_reflow_depthinfo_common_with_empty_stacks_asserts():
    """Empty stack_hashes must not bypass the no-common-ancestor assertion."""
    empty = DepthInfo(
        stack_depth=0,
        stack_hashes=(),
        stack_hash_set=frozenset(),
        stack_class_types=(),
        stack_positions={},
    )
    with pytest.raises(AssertionError, match="no common ancestor"):
        empty.common_with(empty)


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT 1",
        "SELECT a, b + 1 AS c\nFROM (\n    SELECT a, b\n    FROM foo\n) AS sub\n",
        "WITH cte AS (SELECT 1 AS x)\nSELECT CASE WHEN x = 1 THEN 'a' END\nFROM cte;\n"
        "SELECT 2;\n",
        "SELECT {{ 'a' }} FROM tbl\n{% if true %}WHERE 1 = 1{% endif %}\n",
        # A file with no code in it.
        "/* comment */\n",
    ],
)
def test_reflow_depthmap_from_raws_and_root(default_config, sql):
    """Test that the indirect route is equivalent to the direct route."""
    root = parse_ansi_string(sql, default_config)

    # Direct route
    dm_direct = DepthMap.from_parent(root)

    # Indirect route.
    dm_indirect = DepthMap.from_raws_and_root(root.raw_segments, root)

    # The depth info dict depends on the sequence so we only need
    # to check those are equal.
    assert dm_direct.depth_info == dm_indirect.depth_info
    # Including the order of the stack positions.
    for uuid, depth_info in dm_indirect.depth_info.items():
        assert list(dm_direct.depth_info[uuid].stack_positions.items()) == list(
            depth_info.stack_positions.items()
        )


def test_reflow_depthmap_order_by(default_config):
    """Test depth mapping of an order by clause."""
    sql = "SELECT * FROM foo ORDER BY bar DESC\n"
    root = parse_ansi_string(sql, default_config)
    # Get the `ORDER` and `DESC` segments.
    order_seg = None
    desc_seg = None
    for raw in root.raw_segments:
        if raw.raw_upper == "ORDER":
            order_seg = raw
        elif raw.raw_upper == "DESC":
            desc_seg = raw
    # Make sure we find them
    assert order_seg
    assert desc_seg

    # Generate a depth map
    depth_map = DepthMap.from_parent(root)
    # Check their depth info
    order_seg_di = depth_map.get_depth_info(order_seg)
    desc_seg_di = depth_map.get_depth_info(desc_seg)
    # Make sure they both contain an order by clause.
    assert frozenset({"base", "orderby_clause"}) in order_seg_di.stack_class_types
    assert frozenset({"base", "orderby_clause"}) in desc_seg_di.stack_class_types
    # Get the ID of one and make sure it's in the other
    order_by_hash = order_seg_di.stack_hashes[
        order_seg_di.stack_class_types.index(frozenset({"base", "orderby_clause"}))
    ]
    assert order_by_hash in order_seg_di.stack_hashes
    assert order_by_hash in desc_seg_di.stack_hashes
    # Get the position information
    order_stack_pos = order_seg_di.stack_positions[order_by_hash]
    desc_stack_pos = desc_seg_di.stack_positions[order_by_hash]
    # Make sure the position information is correct
    print(order_stack_pos)
    print(desc_stack_pos)
    assert order_stack_pos == StackPosition(idx=0, len=9, type="start")
    # NOTE: Even though idx 7 is not the end, the _type_ of this location
    # is still an "end" because the following elements are non-code.
    assert desc_stack_pos == StackPosition(idx=7, len=9, type="end")


def test_reflow_depthmap_from_parent_distinct_position_dicts(default_config):
    """Each raw segment gets its own stack_positions dict despite last-child reuse."""
    sql = "SELECT (a + b) AS c, COALESCE(d, e) FROM t WHERE x = 1\n"
    root = parse_ansi_string(sql, default_config)
    dm_parent = DepthMap.from_parent(root)
    dm_raws = DepthMap.from_raws_and_root(root.raw_segments, root)
    assert dm_parent.depth_info == dm_raws.depth_info
    pos_dict_ids = [id(di.stack_positions) for di in dm_parent.depth_info.values()]
    assert len(pos_dict_ids) == len(set(pos_dict_ids))


def test_reflow_depthmap_from_parent_complex_parity(default_config):
    """Verify 1:1 DepthInfo parity across CTEs, brackets, comments, metas, and Jinja."""
    sql = (
        "-- leading comment\n"
        "WITH cte_a AS (\n"
        "    SELECT\n"
        "        /* inline comment */\n"
        "        a.id,\n"
        "        COALESCE(a.x, (1 + 2)) AS x,\n"
        "        {{ 'lit' }} AS t\n"
        "    FROM tbl_a AS a\n"
        "    {% if true %}\n"
        "    WHERE a.flag = TRUE\n"
        "    {% endif %}\n"
        ")\n"
        "SELECT * FROM cte_a ORDER BY 1 DESC;\n"
    )
    root = parse_ansi_string(sql, default_config)
    # Run DepthMap.from_parent BEFORE touching _code_indices on any node
    # (cold tree) and AFTER from_raws_and_root populates _code_indices (warm).
    dm_cold = DepthMap.from_parent(root)
    dm_ref = DepthMap.from_raws_and_root(root.raw_segments, root)
    dm_warm = DepthMap.from_parent(root)

    assert dm_cold.depth_info == dm_ref.depth_info
    assert dm_warm.depth_info == dm_ref.depth_info
    for uuid, expected in dm_ref.depth_info.items():
        assert list(dm_cold.depth_info[uuid].stack_positions.items()) == list(
            expected.stack_positions.items()
        )
        assert list(dm_warm.depth_info[uuid].stack_positions.items()) == list(
            expected.stack_positions.items()
        )


def test_reflow_depthmap_from_parent_non_code_containers(default_config):
    """DepthMap.from_parent handles warm non-code multi-child containers."""
    # Comment-only file: multi-child container with zero code children.
    comment_root = parse_ansi_string("-- just a comment\n", default_config)
    dm_ref = DepthMap.from_raws_and_root(comment_root.raw_segments, comment_root)
    # _code_indices is now warm (empty tuple) on comment_root.
    dm_warm = DepthMap.from_parent(comment_root)
    assert dm_warm.depth_info == dm_ref.depth_info
