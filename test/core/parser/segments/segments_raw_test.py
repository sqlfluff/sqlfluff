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
    from sqlfluff.core.parser.segments.keyword import LiteralKeywordSegment

    assert RawSegment._fast_from_result is True
    assert KeywordSegment._fast_from_result is True
    assert LiteralKeywordSegment._fast_from_result is True
    assert CustomRawSegment._fast_from_result is False

    kw_trimmed = KeywordSegment.from_result_segments(
        (
            RawSegment(
                raw='"foo""bar"',
                quoted_value=(r'^"(.*)"$', 1),
                escape_replacements=[(r'""', '"')],
                casefold=str.lower,
            ),
        ),
        {"instance_types": ("keyword",), "trim_chars": ('"',)},
    )
    assert isinstance(kw_trimmed, KeywordSegment)
    assert kw_trimmed.instance_types == ("keyword",)
    assert kw_trimmed.trim_chars == ('"',)
    assert kw_trimmed.raw_normalized() == 'foo"bar'

    kw = KeywordSegment.from_result_segments((base,), {"casefold": str.upper})
    assert isinstance(kw, KeywordSegment)
    assert kw.raw_normalized() == 'FOO"BAR'
    with pytest.raises(TypeError):
        KeywordSegment.from_result_segments((base,), {"type": "bad_kwarg"})

    class CustomKeywordSegment(KeywordSegment):
        def __init__(self, *args, **kwargs):
            self.custom_attr = "was_set"
            super().__init__(*args, **kwargs)

    assert CustomKeywordSegment._fast_from_result is False
    ck = CustomKeywordSegment.from_result_segments((base,), {})
    assert ck.custom_attr == "was_set"

    # Subclass overriding __new__ or _get_raw_segment_kwargs disables the fast path.
    class CustomNewRaw(RawSegment):
        def __new__(cls, *args, **kwargs):
            inst = super().__new__(cls)
            inst.from_custom_new = True
            return inst

    assert CustomNewRaw._fast_from_result is False
    new_seg = CustomNewRaw.from_result_segments((base,), {})
    assert new_seg.from_custom_new is True

    class CustomKwargsRaw(RawSegment):
        def _get_raw_segment_kwargs(self):
            kwargs = super()._get_raw_segment_kwargs()
            kwargs["casefold"] = str.upper
            return kwargs

    assert CustomKwargsRaw._fast_raw_source is False
    from_custom_kwargs = RawSegment.from_result_segments(
        (CustomKwargsRaw(raw="abc"),), {}
    )
    assert from_custom_kwargs.raw_normalized() == "ABC"

    # Subclass overriding normalize() is invoked in both __init__ and from_result_segments,
    # and remapping it to a base class recomputes _raw_value with the target normalizer.
    class CustomNormRaw(RawSegment):
        def normalize(self, value=None):
            return (value or self.raw).strip("!")

    assert CustomNormRaw._fast_from_result is False
    assert CustomNormRaw._fast_raw_source is False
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

    assert CustomRawProp._fast_from_result is False
    assert CustomRawProp._fast_raw_source is False
    raw_prop_seg = CustomRawProp(raw="abc")
    assert raw_prop_seg.raw_normalized() == "ABC"
    remapped_to_prop = CustomRawProp.from_result_segments((RawSegment(raw="def"),), {})
    assert remapped_to_prop.raw_normalized() == "DEF"
    remapped_from_prop = RawSegment.from_result_segments((raw_prop_seg,), {})
    assert remapped_from_prop.raw == "ABC"
    assert remapped_from_prop.raw_normalized() == "ABC"
