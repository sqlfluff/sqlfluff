"""Test the RawSegment class."""

import pytest

from sqlfluff.core.parser.segments.base import PathStep
from sqlfluff.core.parser.segments.raw import RawSegment


def test__parser__raw_get_raw_segments(raw_segments):
    """Test niche case of calling get_raw_segments on a raw segment."""
    for s in raw_segments:
        assert s.get_raw_segments() == [s]


def test__parser__raw_segments_with_ancestors(
    raw_segments, DummySegment, DummyAuxSegment
):
    """Test raw_segments_with_ancestors.

    This is used in the reflow module to assess parse depth.
    """
    test_seg = DummySegment([DummyAuxSegment(raw_segments[:1]), raw_segments[1]])
    # Result should be the same raw segment, but with appropriate parents
    assert test_seg.raw_segments_with_ancestors == [
        (
            raw_segments[0],
            [
                PathStep(test_seg, 0, 2, (0, 1)),
                PathStep(test_seg.segments[0], 0, 1, (0,)),
            ],
        ),
        (raw_segments[1], [PathStep(test_seg, 1, 2, (0, 1))]),
    ]


def test__parser__raw_class_types_merge_cache():
    """RawSegment.class_types returns _class_types directly or caches merged types."""
    plain = RawSegment(raw="a")
    assert plain.class_types is plain._class_types

    seg_a = RawSegment(raw="a", instance_types=("custom_a", "custom_b"))
    seg_b = RawSegment(raw="b", instance_types=("custom_a", "custom_b"))
    expected = frozenset(("custom_a", "custom_b")) | seg_a._class_types
    assert seg_a.class_types == expected
    assert seg_a.class_types is seg_b.class_types


def test__parser__raw_from_result_segments():
    """RawSegment.from_result_segments handles fast path and custom subclasses."""
    base = RawSegment(
        raw='"foo""bar"',
        quoted_value=(r'^"(.*)"$', 1),
        escape_replacements=[(r'""', '"')],
    )
    assert base.raw_normalized() == 'foo"bar'

    # Inherited quoted_value/escape_replacements reuses precomputed _raw_value.
    retyped = RawSegment.from_result_segments((base,), {"type": "quoted_identifier"})
    assert retyped.instance_types == ("quoted_identifier",)
    assert retyped.raw_normalized() == 'foo"bar'

    # Overridden quoted_value re-normalizes.
    overridden = RawSegment.from_result_segments(
        (base,), {"quoted_value": None, "escape_replacements": None}
    )
    assert overridden.raw_normalized() == '"foo""bar"'

    # Custom __init__ subclass falls back to cls(...) via _get_raw_segment_kwargs.
    class CustomRawSegment(RawSegment):
        def __init__(self, *args, custom_flag=False, **kwargs):
            self.custom_flag = custom_flag
            super().__init__(*args, **kwargs)

    custom = CustomRawSegment.from_result_segments((base,), {"custom_flag": True})
    assert custom.custom_flag is True
    assert custom.raw_normalized() == 'foo"bar'

    # KeywordSegment uses the fast path for valid kwargs, rejects unsupported
    # kwargs, and subclasses overriding __init__ fall back to their own __init__.
    from sqlfluff.core.parser.segments import KeywordSegment

    kw = KeywordSegment.from_result_segments((base,), {"casefold": str.upper})
    assert isinstance(kw, KeywordSegment)
    assert kw.raw_normalized() == 'FOO"BAR'
    with pytest.raises(TypeError):
        KeywordSegment.from_result_segments((base,), {"type": "bad_kwarg"})

    class CustomKeywordSegment(KeywordSegment):
        def __init__(self, *args, **kwargs):
            self.custom_attr = "was_set"
            super().__init__(*args, **kwargs)

    ck = CustomKeywordSegment.from_result_segments((base,), {})
    assert ck.custom_attr == "was_set"

    # Subclass overriding normalize() is invoked in both __init__ and from_result_segments,
    # and remapping it to a base class recomputes _raw_value with the target normalizer.
    class CustomNormRaw(RawSegment):
        def normalize(self, value=None):
            return (value or self.raw).strip("!")

    norm_seg = CustomNormRaw(raw="!hello!")
    assert norm_seg.raw_normalized() == "hello"
    norm_retyped = CustomNormRaw.from_result_segments((RawSegment(raw="!world!"),), {})
    assert norm_retyped.raw_normalized() == "world"
    remapped_from_norm = RawSegment.from_result_segments((norm_seg,), {})
    assert remapped_from_norm.raw_normalized() == "!hello!"

    # Subclass overriding the raw property still runs normalize() in __init__
    # and falls back cleanly in from_result_segments (both as target and source).
    class CustomRawProp(RawSegment):
        @property
        def raw(self) -> str:
            return self._raw.upper()

    raw_prop_seg = CustomRawProp(raw="abc")
    assert raw_prop_seg.raw_normalized() == "ABC"
    remapped_to_prop = CustomRawProp.from_result_segments((RawSegment(raw="def"),), {})
    assert remapped_to_prop.raw_normalized() == "DEF"
    remapped_from_prop = RawSegment.from_result_segments((raw_prop_seg,), {})
    assert remapped_from_prop.raw == "ABC"
    assert remapped_from_prop.raw_normalized() == "ABC"


def test__parser__raw_is_type_fast_path_and_overrides():
    """RawSegment.is_type handles 0/1/N args, instance_types, and overrides."""
    plain = RawSegment(raw="x")
    assert not plain.is_type()
    assert plain.is_type("raw")
    assert plain.is_type("base")
    assert not plain.is_type("identifier")
    assert plain.is_type("foo", "raw")
    assert not plain.is_type("foo", "bar")

    inst = RawSegment(raw="x", instance_types=("naked_identifier", "column"))
    assert not inst.is_type()
    assert inst.is_type("naked_identifier")
    assert inst.is_type("column")
    assert inst.is_type("raw")
    assert not inst.is_type("keyword")
    assert inst.is_type("keyword", "column")
    assert not inst.is_type("keyword", "whitespace")

    class CustomClassIsTypeRaw(RawSegment):
        @classmethod
        def class_is_type(cls, *seg_type: str) -> bool:
            return "virtual_type" in seg_type or super().class_is_type(*seg_type)

    custom = CustomClassIsTypeRaw(raw="x", instance_types=("inst_only",))
    assert custom.is_type("virtual_type")
    assert custom.is_type("other", "virtual_type")
    assert custom.is_type("inst_only")
    assert custom.is_type("other", "inst_only")
    assert not custom.is_type("nope")

    class PropInstanceTypesRaw(RawSegment):
        @property
        def instance_types(self) -> tuple[str, ...]:  # type: ignore[override]
            return ("dynamic_type",)

    prop_raw = PropInstanceTypesRaw(raw="x")
    assert prop_raw.is_type("dynamic_type")
    assert prop_raw.is_type("other", "dynamic_type")
    assert not prop_raw.is_type("other")


def test__parser__raw_copy_semantics(DummySegment):
    """RawSegment.copy preserves uuid, source_fixes, isolation, parent, and subclass."""
    from sqlfluff.core.parser.markers import PositionMarker
    from sqlfluff.core.parser.segments.base import SourceFix
    from sqlfluff.core.templaters import TemplatedFile

    tf = TemplatedFile.from_string("foobar")
    pm1 = PositionMarker(slice(0, 6), slice(0, 6), tf)
    pm2 = PositionMarker(slice(0, 6), slice(0, 6), tf, 3, 2)
    fixes = [SourceFix("FOOBAR", slice(0, 6), slice(0, 6))]
    seg = RawSegment(
        raw="foobar",
        pos_marker=pm1,
        instance_types=("naked_identifier",),
        source_fixes=fixes,
    )
    orig_repr = repr(seg)
    orig_hash = seg._hash

    copied = seg.copy()
    assert copied is not seg
    assert type(copied) is RawSegment
    assert copied.uuid == seg.uuid
    assert copied.source_fixes == fixes
    assert copied.instance_types == ("naked_identifier",)
    assert copied.pos_marker is pm1

    # Reassigning pos_marker invalidates representation and _hash cleanly.
    copied.pos_marker = pm2
    assert "representation" not in copied.__dict__
    assert "_hash" not in copied.__dict__
    assert seg.pos_marker is pm1
    assert seg._hash == orig_hash
    assert repr(seg) == orig_repr

    # Parent linking and validation.
    parent = DummySegment((seg,))
    with_parent = seg.copy(parent=parent, parent_idx=0)
    assert with_parent.get_parent() == (parent, 0)
    with pytest.raises(AssertionError):
        seg.copy(parent=parent)
    with pytest.raises(AssertionError):
        seg.copy(segments=(seg,))

    # Subclass with custom __new__ is respected.
    class CustomNewRaw(RawSegment):
        new_calls = 0

        def __new__(cls, *args, **kwargs):
            cls.new_calls += 1
            return super().__new__(cls)

    cn = CustomNewRaw(raw="abc", pos_marker=pm1)
    assert CustomNewRaw.new_calls == 1
    cn_copy = cn.copy()
    assert isinstance(cn_copy, CustomNewRaw)
    assert CustomNewRaw.new_calls == 2
