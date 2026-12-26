"""Tests for PositionMarker."""

import pytest

from sqlfluff.core.parser.markers import PositionMarker
from sqlfluff.core.templaters import TemplatedFile
from sqlfluff.core.templaters.base import RawFileSlice, TemplatedFileSlice

try:
    from sqlfluffrs import RsPositionMarker
except ImportError:  # pragma: no cover
    RsPositionMarker = None  # type: ignore


@pytest.mark.parametrize(
    "raw,start_pos,end_pos",
    [
        ("fsaljk", (0, 0), (0, 6)),
        ("", (2, 2), (2, 2)),
        # NB: 1 indexed, not 0 indexed.
        ("\n", (2, 2), (3, 1)),
        ("boo\n", (2, 2), (3, 1)),
        ("boo\nfoo", (2, 2), (3, 4)),
        ("\nfoo", (2, 2), (3, 4)),
        ("a\nb\ncd", (1, 5), (3, 3)),
        ("\n\n", (1, 5), (3, 1)),
    ],
)
def test_markers__infer_next_position(raw, start_pos, end_pos):
    """Test that we can correctly infer positions from strings."""
    assert end_pos == PositionMarker.infer_next_position(raw, *start_pos)


def test_markers__setting_position_raw():
    """Test that we can correctly infer positions from strings & locations."""
    templ = TemplatedFile.from_string("foobar")
    # Check inference in the template
    assert templ.get_line_pos_of_char_pos(2, source=True) == (1, 3)
    assert templ.get_line_pos_of_char_pos(2, source=False) == (1, 3)
    # Now check it passes through
    pos = PositionMarker(slice(2, 5), slice(2, 5), templ)
    # Can we infer positions correctly?
    assert pos.working_loc == (1, 3)
    # Check other marker properties work too (i.e. source properties)
    assert pos.line_no == 1
    assert pos.line_pos == 3  # i.e. 2 + 1 (for 1-indexed)


def test_markers__setting_position_working():
    """Test that we can correctly set positions manually."""
    templ = TemplatedFile.from_string("foobar")
    pos = PositionMarker(slice(2, 5), slice(2, 5), templ, 4, 4)
    # Can we don't infer when we're explicitly told.
    assert pos.working_loc == (4, 4)


def test_markers__comparison():
    """Test that we can correctly compare markers."""
    templ = TemplatedFile.from_string("abc")
    # Make position markers for each of a, b & c
    # NOTE: We're not explicitly setting the working location, we
    # rely here on the marker inferring that correctly itself.
    a_pos = PositionMarker(slice(0, 1), slice(0, 1), templ)
    b_pos = PositionMarker(slice(1, 2), slice(1, 2), templ)
    c_pos = PositionMarker(slice(2, 3), slice(2, 3), templ)
    all_pos = (a_pos, b_pos, c_pos)
    # Check equality
    assert all(p == p for p in all_pos)
    # Check inequality
    assert a_pos != b_pos and a_pos != c_pos and b_pos != c_pos
    # Check less than
    assert a_pos < b_pos and b_pos < c_pos
    assert not c_pos < a_pos
    # Check greater than
    assert c_pos > a_pos and c_pos > b_pos
    assert not a_pos > c_pos
    # Check less than or equal
    assert all(a_pos <= p for p in all_pos)
    # Check greater than or equal
    assert all(c_pos >= p for p in all_pos)


def _jinja_file():
    """A Jinja-style file where `{{ cols }}` renders over two lines."""
    return TemplatedFile(
        "SELECT {{ cols }}\nFROM t",
        "test.sql",
        "SELECT a,\n\tb\nFROM t",
        [
            TemplatedFileSlice("literal", slice(0, 7), slice(0, 7)),
            TemplatedFileSlice("templated", slice(7, 17), slice(7, 12)),
            TemplatedFileSlice("literal", slice(17, 24), slice(12, 19)),
        ],
        [
            RawFileSlice("SELECT ", "literal", 0),
            RawFileSlice("{{ cols }}", "templated", 7),
            RawFileSlice("\nFROM t", "literal", 17),
        ],
    )


@pytest.mark.parametrize("tab_size", [2, 4, 8])
def test_markers__source_visual_column(tab_size):
    """Source and rendered columns use their own text and tab stops."""
    templ = _jinja_file()
    pos = PositionMarker.from_point(7, 11, templ)
    assert pos.source_visual_column(tab_size) == 7
    assert pos.working_visual_column(tab_size) == tab_size


@pytest.mark.skipif(RsPositionMarker is None, reason="Rust extension not available")
@pytest.mark.parametrize(
    "templ,source_point,templated_point",
    [
        # `x` after a tab.
        (TemplatedFile.from_string("SELECT\n\tx"), 8, 8),
        # `FROM`, after a placeholder that rendered over two lines.
        (_jinja_file(), 18, 13),
        # `b`, after a tab inside the rendered placeholder.
        (_jinja_file(), 7, 11),
    ],
)
@pytest.mark.parametrize("raw", ["ab", "é\nab", "ünï"])
def test_markers__rust_working_position_parity(
    templ, source_point, templated_point, raw
):
    """Rust markers report the same working positions as Python markers."""
    py = PositionMarker.from_point(source_point, templated_point, templ)
    rs = RsPositionMarker.from_point(source_point, templated_point, templ, None, None)
    assert rs.working_loc == py.working_loc
    for tab_size in (2, 4):
        assert rs.working_visual_column(tab_size) == py.working_visual_column(tab_size)
    assert rs.working_loc_after(raw) == py.working_loc_after(raw)


def test_markers__from_child_markers():
    """from_child_markers handles None entries and non-monotonic child spans."""
    templ = TemplatedFile.from_string("abcdef")
    late = PositionMarker(slice(3, 5), slice(4, 5), templ)
    early = PositionMarker(slice(1, 6), slice(1, 6), templ)

    combined = PositionMarker.from_child_markers([None, late, None, early])
    assert combined.source_slice == slice(1, 6)
    assert combined.templated_slice == slice(1, 6)
    assert combined.templated_file is templ
    assert combined.working_loc == (1, 2)

    # Custom __init__ still preserves frozen dataclass immutability, replace, and pickle.
    import copy
    import dataclasses
    import pickle

    with pytest.raises(AttributeError):
        combined.working_line_no = 99  # type: ignore[misc]
    replaced = dataclasses.replace(combined, working_line_no=5)
    assert replaced.working_line_no == 5
    assert copy.copy(combined) == combined
    unpickled = pickle.loads(pickle.dumps(combined))
    assert unpickled.source_slice == combined.source_slice
    assert unpickled.templated_slice == combined.templated_slice
    assert unpickled.working_loc == combined.working_loc
    assert unpickled.templated_file.source_str == combined.templated_file.source_str

    with pytest.raises(ValueError, match="empty markers"):
        PositionMarker.from_child_markers([None])

    other = TemplatedFile.from_string("other")
    with pytest.raises(ValueError, match="multiple files"):
        PositionMarker.from_child_markers(
            [late, PositionMarker(slice(0, 1), slice(0, 1), other)]
        )


def test_markers__with_working_position_and_comparisons():
    """with_working_position fast path preserves immutability, sentinels, subclasses."""
    import dataclasses
    import pickle

    templ = TemplatedFile.from_string("abc\ndef")
    pm = PositionMarker(slice(0, 3), slice(0, 3), templ)
    assert pm.working_loc == (1, 1)

    # Identical working position returns self (immutable fast path).
    assert pm.with_working_position(1, 1) is pm

    # Different working position returns new frozen PositionMarker.
    moved = pm.with_working_position(4, 7)
    assert moved is not pm
    assert type(moved) is PositionMarker
    assert moved.source_slice == pm.source_slice
    assert moved.templated_slice == pm.templated_slice
    assert moved.templated_file is pm.templated_file
    assert moved.working_loc == (4, 7)
    with pytest.raises(AttributeError):
        moved.working_line_no = 99  # type: ignore[misc]
    assert dataclasses.replace(moved, working_line_pos=2).working_loc == (4, 2)
    assert pickle.loads(pickle.dumps(moved)).working_loc == (4, 7)

    # Sentinel -1 falls back to PositionMarker.__init__ inference.
    inferred = moved.with_working_position(-1, -1)
    assert inferred.working_loc == (1, 1)

    # Multi-line and same-line comparisons match tuple ordering.
    p11 = pm
    p12 = pm.with_working_position(1, 2)
    p21 = pm.with_working_position(2, 1)
    assert p11 == p11
    assert p11 < p12 < p21
    assert p21 > p12 > p11
    assert p11 <= p11 <= p12 <= p21
    assert p21 >= p21 >= p12 >= p11
    assert not (p12 < p11)
    assert not (p11 > p12)

    # Subclass falls back to subclass constructor.
    class CustomMarker(PositionMarker):
        pass

    cm = CustomMarker(slice(0, 3), slice(0, 3), templ)
    cm_moved = cm.with_working_position(2, 3)
    assert type(cm_moved) is CustomMarker
    assert cm_moved.working_loc == (2, 3)
