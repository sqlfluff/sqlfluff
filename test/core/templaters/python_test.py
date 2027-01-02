"""Tests for templaters."""

import logging
import time

import pytest

from sqlfluff.core import FluffConfig, SQLTemplaterError
from sqlfluff.core.errors import SQLFluffSkipFile
from sqlfluff.core.templaters import PythonTemplater
from sqlfluff.core.templaters.base import RawFileSlice, TemplatedFileSlice
from sqlfluff.core.templaters.python import IntermediateFileSlice

PYTHON_STRING = "SELECT * FROM {blah}"


def test__templater_python():
    """Test the python templater."""
    t = PythonTemplater(override_context=dict(blah="foo"))
    instr = PYTHON_STRING
    outstr, _ = t.process(in_str=instr, fname="test")
    assert str(outstr) == "SELECT * FROM foo"


def test__templater_python_error():
    """Test error handling in the python templater."""
    t = PythonTemplater(override_context=dict(noblah="foo"))
    instr = PYTHON_STRING
    with pytest.raises(SQLTemplaterError):
        t.process(in_str=instr, fname="test")


@pytest.mark.parametrize(
    "int_slice,templated_str,head_test,tail_test,int_test",
    [
        # Test Invariante
        (
            IntermediateFileSlice(
                "compound",
                slice(0, 5),
                slice(0, 5),
                [RawFileSlice("{{i}}", "templated", 0)],
            ),
            "foo",
            [],
            [],
            IntermediateFileSlice(
                "compound",
                slice(0, 5),
                slice(0, 5),
                [RawFileSlice("{{i}}", "templated", 0)],
            ),
        ),
        # Test Complete Trimming
        (
            IntermediateFileSlice(
                "compound",
                slice(0, 3),
                slice(0, 3),
                [RawFileSlice("foo", "literal", 0)],
            ),
            "foo",
            [TemplatedFileSlice("literal", slice(0, 3), slice(0, 3))],
            [],
            IntermediateFileSlice(
                "compound",
                slice(3, 3),
                slice(3, 3),
                [],
            ),
        ),
        # Test Basic Trimming.
        (
            IntermediateFileSlice(
                "compound",
                slice(0, 11),
                slice(0, 7),
                [
                    RawFileSlice("foo", "literal", 0),
                    RawFileSlice("{{i}}", "templated", 3),
                    RawFileSlice("bar", "literal", 8),
                ],
            ),
            "foo1bar",
            [TemplatedFileSlice("literal", slice(0, 3), slice(0, 3))],
            [TemplatedFileSlice("literal", slice(8, 11), slice(4, 7))],
            IntermediateFileSlice(
                "compound",
                slice(3, 8),
                slice(3, 4),
                [RawFileSlice("{{i}}", "templated", 3)],
            ),
        ),
        # Test stopping at blocks.
        (
            IntermediateFileSlice(
                "compound",
                slice(0, 34),
                slice(0, 24),
                [
                    RawFileSlice("foo", "literal", 0),
                    RawFileSlice("{{for}}", "block_start", 3),
                    RawFileSlice("foo", "literal", 10),
                    RawFileSlice("{{i}}", "literal", 13),
                    RawFileSlice("bar", "literal", 18),
                    RawFileSlice("{{endfor}}", "block_end", 21),
                    RawFileSlice("bar", "literal", 31),
                ],
            ),
            "foofoofoobarfoofoobarbar",
            [
                TemplatedFileSlice("literal", slice(0, 3), slice(0, 3)),
                TemplatedFileSlice("block_start", slice(3, 10), slice(3, 3)),
            ],
            [
                TemplatedFileSlice("block_end", slice(21, 31), slice(21, 21)),
                TemplatedFileSlice("literal", slice(31, 34), slice(21, 24)),
            ],
            IntermediateFileSlice(
                "compound",
                slice(10, 21),
                slice(3, 21),
                [
                    RawFileSlice("foo", "literal", 10),
                    RawFileSlice("{{i}}", "literal", 13),
                    RawFileSlice("bar", "literal", 18),
                ],
            ),
        ),
    ],
)
def test__templater_python_intermediate__trim(
    int_slice, templated_str, head_test, tail_test, int_test
):
    """Test trimming IntermediateFileSlice."""
    h, i, t = int_slice.trim_ends(templated_str=templated_str)
    assert h == head_test
    assert t == tail_test
    assert i == int_test


@pytest.mark.parametrize(
    "mainstr,substrings,positions",
    [
        ("", [], []),
        ("a", ["a"], [[0]]),
        ("foobar", ["o", "b"], [[1, 2], [3]]),
        ("bar foo bar foo", ["bar", "foo"], [[0, 8], [4, 12]]),
    ],
)
def test__templater_python_substring_occurrences(mainstr, substrings, positions):
    """Test _substring_occurrences."""
    occurrences = PythonTemplater._substring_occurrences(mainstr, substrings)
    assert isinstance(occurrences, dict)
    pos_test = [occurrences[substring] for substring in substrings]
    assert pos_test == positions


@pytest.mark.parametrize(
    "test,result",
    [
        ({}, []),
        ({"A": [1]}, [("A", 1)]),
        (
            {"A": [3, 2, 1], "B": [4, 2]},
            [("A", 1), ("A", 2), ("B", 2), ("A", 3), ("B", 4)],
        ),
    ],
)
def test__templater_python_sorted_occurrence_tuples(test, result):
    """Test _sorted_occurrence_tuples."""
    assert PythonTemplater._sorted_occurrence_tuples(test) == result


@pytest.mark.parametrize(
    "test,result",
    [
        ("", []),
        ("foo", [RawFileSlice("foo", "literal", 0)]),
        (
            "foo {bar} z {{ y",
            [
                RawFileSlice("foo ", "literal", 0),
                RawFileSlice("{bar}", "templated", 4),
                RawFileSlice(" z ", "literal", 9),
                RawFileSlice("{{", "escaped", 12),
                RawFileSlice(" y", "literal", 14),
            ],
        ),
    ],
)
def test__templater_python_slice_template(test, result):
    """Test _slice_template."""
    resp = list(PythonTemplater._slice_template(test))
    # check contiguous
    assert "".join(elem.raw for elem in resp) == test
    # check indices
    idx = 0
    for raw_file_slice in resp:
        assert raw_file_slice.source_idx == idx
        idx += len(raw_file_slice.raw)
    # Check total result
    assert resp == result


@pytest.mark.parametrize(
    "raw_sliced,literals,raw_occurrences,templated_occurrences,templated_length,result",
    [
        ([], [], {}, {}, 0, []),
        (
            [RawFileSlice("foo", "literal", 0)],
            ["foo"],
            {"foo": [0]},
            {"foo": [0]},
            3,
            [
                IntermediateFileSlice(
                    "invariant",
                    slice(0, 3, None),
                    slice(0, 3, None),
                    [RawFileSlice("foo", "literal", 0)],
                )
            ],
        ),
    ],
)
def test__templater_python_split_invariants(
    raw_sliced,
    literals,
    raw_occurrences,
    templated_occurrences,
    templated_length,
    result,
):
    """Test _split_invariants."""
    resp = list(
        PythonTemplater._split_invariants(
            raw_sliced,
            literals,
            raw_occurrences,
            templated_occurrences,
            templated_length,
        )
    )
    # check result
    assert resp == result


@pytest.mark.parametrize(
    "split_file,raw_occurrences,templated_occurrences,templated_str,result",
    [
        ([], {}, {}, "", []),
        (
            [
                IntermediateFileSlice(
                    "invariant",
                    slice(0, 3, None),
                    slice(0, 3, None),
                    [RawFileSlice("foo", "literal", 0)],
                )
            ],
            {"foo": [0]},
            {"foo": [0]},
            "foo",
            [TemplatedFileSlice("literal", slice(0, 3, None), slice(0, 3, None))],
        ),
        (
            [
                IntermediateFileSlice(
                    "invariant",
                    slice(0, 7, None),
                    slice(0, 7, None),
                    [RawFileSlice("SELECT ", "literal", 0)],
                ),
                IntermediateFileSlice(
                    "compound",
                    slice(7, 24, None),
                    slice(7, 22, None),
                    [
                        RawFileSlice("{blah}", "templated", 7),
                        RawFileSlice(", ", "literal", 13),
                        RawFileSlice("{foo:.2f}", "templated", 15),
                    ],
                ),
                IntermediateFileSlice(
                    "invariant",
                    slice(24, 33, None),
                    slice(22, 31, None),
                    [RawFileSlice(" as foo, ", "literal", 22)],
                ),
                IntermediateFileSlice(
                    "simple",
                    slice(33, 38, None),
                    slice(31, 35, None),
                    [RawFileSlice("{bar}", "templated", 33)],
                ),
                IntermediateFileSlice(
                    "invariant",
                    slice(38, 41, None),
                    slice(35, 38, None),
                    [RawFileSlice(", '", "literal", 35)],
                ),
                IntermediateFileSlice(
                    "compound",
                    slice(41, 45, None),
                    slice(38, 40, None),
                    [
                        RawFileSlice("{{", "escaped", 41),
                        RawFileSlice("}}", "escaped", 43),
                    ],
                ),
                IntermediateFileSlice(
                    "invariant",
                    slice(45, 76, None),
                    slice(40, 71, None),
                    [RawFileSlice("' as convertible from something", "literal", 40)],
                ),
            ],
            {
                "SELECT ": [0],
                ", ": [13, 31, 38],
                " as foo, ": [24],
                ", '": [38],
                "' as convertible from something": [45],
            },
            {
                "SELECT ": [0],
                ", ": [14, 29, 35],
                " as foo, ": [22],
                ", '": [35],
                "' as convertible from something": [40],
            },
            "SELECT nothing, 435.24 as foo, spam, '{}' as convertible from something",
            [
                TemplatedFileSlice("literal", slice(0, 7, None), slice(0, 7, None)),
                TemplatedFileSlice("templated", slice(7, 13, None), slice(7, 14, None)),
                TemplatedFileSlice("literal", slice(13, 15, None), slice(14, 16, None)),
                TemplatedFileSlice(
                    "templated", slice(15, 24, None), slice(16, 22, None)
                ),
                TemplatedFileSlice("literal", slice(24, 33, None), slice(22, 31, None)),
                TemplatedFileSlice(
                    "templated", slice(33, 38, None), slice(31, 35, None)
                ),
                TemplatedFileSlice("literal", slice(38, 41, None), slice(35, 38, None)),
                TemplatedFileSlice("escaped", slice(41, 45, None), slice(38, 40, None)),
                TemplatedFileSlice("literal", slice(45, 76, None), slice(40, 71, None)),
            ],
        ),
        # Check for recursion error in non-exact raw cases.
        (
            [
                IntermediateFileSlice(
                    "compound",
                    slice(0, 13, None),
                    slice(0, 9, None),
                    [
                        RawFileSlice("{foo}", "templated", 0),
                        RawFileSlice(" , ", "literal", 5),
                        RawFileSlice("{bar}", "templated", 8),
                    ],
                ),
            ],
            {",": [6]},
            {",": [4]},
            "foo , bar",
            [
                TemplatedFileSlice("templated", slice(0, 5, None), slice(0, 3, None)),
                # Alternate implementations which group these next three together
                # would also be fine.
                TemplatedFileSlice("literal", slice(5, 6, None), slice(3, 4, None)),
                TemplatedFileSlice("literal", slice(6, 7, None), slice(4, 5, None)),
                TemplatedFileSlice("literal", slice(7, 8, None), slice(5, 6, None)),
                TemplatedFileSlice("templated", slice(8, 13, None), slice(6, 9, None)),
            ],
        ),
    ],
)
def test__templater_python_split_uniques_coalesce_rest(
    split_file, raw_occurrences, templated_occurrences, templated_str, result, caplog
):
    """Test _split_uniques_coalesce_rest."""
    with caplog.at_level(logging.DEBUG, logger="sqlfluff.templater"):
        resp = list(
            PythonTemplater._split_uniques_coalesce_rest(
                split_file,
                raw_occurrences,
                templated_occurrences,
                templated_str,
            )
        )
    # Check contiguous
    prev_slice = None
    for elem in result:
        if prev_slice:
            assert elem[1].start == prev_slice[0].stop
            assert elem[2].start == prev_slice[1].stop
        prev_slice = (elem[1], elem[2])
    # check result
    assert resp == result


@pytest.mark.parametrize(
    "raw_file,templated_file,unwrap_wrapped,result",
    [
        ("", "", True, []),
        (
            "foo",
            "foo",
            True,
            [("literal", slice(0, 3, None), slice(0, 3, None))],
        ),
        (
            "SELECT {blah}, {foo:.2f} as foo, {bar}, '{{}}' as convertible from "
            "something",
            "SELECT nothing, 435.24 as foo, spam, '{}' as convertible from something",
            True,
            [
                ("literal", slice(0, 7, None), slice(0, 7, None)),
                ("templated", slice(7, 13, None), slice(7, 14, None)),
                ("literal", slice(13, 15, None), slice(14, 16, None)),
                ("templated", slice(15, 24, None), slice(16, 22, None)),
                ("literal", slice(24, 33, None), slice(22, 31, None)),
                ("templated", slice(33, 38, None), slice(31, 35, None)),
                ("literal", slice(38, 41, None), slice(35, 38, None)),
                ("escaped", slice(41, 45, None), slice(38, 40, None)),
                ("literal", slice(45, 76, None), slice(40, 71, None)),
            ],
        ),
        # Test a wrapped example. Given the default config is to unwrap any wrapped
        # queries, it should ignore the ends in the sliced file.
        (
            "SELECT {blah} FROM something",
            "WITH wrap AS (SELECT nothing FROM something) SELECT * FROM wrap",
            True,
            # The sliced version should have trimmed the ends
            [
                ("literal", slice(0, 7, None), slice(0, 7, None)),
                ("templated", slice(7, 13, None), slice(7, 14, None)),
                ("literal", slice(13, 28, None), slice(14, 29, None)),
            ],
        ),
        (
            "SELECT {blah} FROM something",
            "WITH wrap AS (SELECT nothing FROM something) SELECT * FROM wrap",
            False,  # Test NOT unwrapping it.
            # The sliced version should NOT have trimmed the ends
            [
                ("templated", slice(0, 0, None), slice(0, 14, None)),
                ("literal", slice(0, 7, None), slice(14, 21, None)),
                ("templated", slice(7, 13, None), slice(21, 28, None)),
                ("literal", slice(13, 28, None), slice(28, 43, None)),
                ("templated", slice(28, 28, None), slice(43, 63, None)),
            ],
        ),
    ],
)
def test__templater_python_slice_file(raw_file, templated_file, unwrap_wrapped, result):
    """Test slice_file."""
    _, resp, _ = PythonTemplater().slice_file(
        raw_file,
        # For the render_func we just use a function which just returns the
        # templated file from the test case.
        (lambda x: templated_file),
        config=FluffConfig(
            configs={"templater": {"unwrap_wrapped_queries": unwrap_wrapped}},
            overrides={"dialect": "ansi"},
        ),
    )
    # Check contiguous
    prev_slice = None
    for templated_slice in resp:
        if prev_slice:
            assert templated_slice.source_slice.start == prev_slice[0].stop
            assert templated_slice.templated_slice.start == prev_slice[1].stop
        prev_slice = (templated_slice.source_slice, templated_slice.templated_slice)
    # check result
    assert resp == result


def test__templater_python_large_file_check():
    """Test large file skipping.

    The check is separately called on each .process() method
    so it makes sense to test a few templaters.
    """
    # First check we can process the file normally without config.
    PythonTemplater().process(in_str="SELECT 1", fname="<string>")
    # Then check we raise a skip exception when config is set low.
    with pytest.raises(SQLFluffSkipFile) as excinfo:
        PythonTemplater().process(
            in_str="SELECT 1",
            fname="<string>",
            config=FluffConfig(
                overrides={"dialect": "ansi", "large_file_skip_char_limit": 2},
            ),
        )

    assert "Length of file" in str(excinfo.value)


@pytest.mark.parametrize(
    "raw_str,result",
    [
        ("", ""),
        (
            "SELECT * FROM {foo.bar}",
            "SELECT * FROM foobar",
        ),
        (
            "SELECT {foo} FROM {foo.bar}",
            "SELECT bar FROM foobar",
        ),
        (
            "SELECT {num:.2f} FROM blah",
            "SELECT 123.00 FROM blah",
        ),
        (
            "SELECT {self.number:.1f} FROM blah",
            "SELECT 42.0 FROM blah",
        ),
        (
            "SELECT * FROM {obj.schema}.{obj.table}",
            "SELECT * FROM my_schema.my_table",
        ),
        (
            "SELECT {foo!r}",
            "SELECT 'bar'",
        ),
        (
            "SELECT {foo.bar!s}",
            "SELECT foobar",
        ),
        (
            "SELECT {foo.bar!r}",
            "SELECT 'foobar'",
        ),
        (
            "SELECT {foo.label!a}",
            r"SELECT 'caf\xe9'",
        ),
        (
            "SELECT {foo.bar!r:>10}",
            "SELECT   'foobar'",
        ),
        (
            "SELECT {self.number!s:0>4}",
            "SELECT 0042",
        ),
        # Nested replacement fields in the format spec.
        (
            "SELECT {self.number:>{width}}",
            "SELECT    42",
        ),
        # Escaped braces are literals, not replacement fields.
        (
            "SELECT '{{foo.bar}}', {foo.bar}",
            "SELECT '{foo.bar}', foobar",
        ),
        (
            "SELECT '{{{foo.bar}}}'",
            "SELECT '{foobar}'",
        ),
    ],
)
def test__templater_python_dot_notation_variables(raw_str: str, result: str) -> None:
    """Test template variables that contain a dot character (`.`)."""
    context = {
        "foo": "bar",
        "num": 123,
        "width": 5,
        "sqlfluff": {
            "foo.bar": "foobar",
            "foo.label": "café",
            "self.number": 42,
            "obj.schema": "my_schema",
            "obj.table": "my_table",
        },
    }
    t = PythonTemplater(override_context=context)
    instr = raw_str
    outstr, _ = t.process(in_str=instr, fname="test")
    assert str(outstr) == result


@pytest.mark.parametrize(
    "context,error_string",
    [
        # No additional context (i.e. no sqlfluff key)
        (
            {},
            "magic key 'sqlfluff' missing from context.  This key is required "
            "for template variables containing '.'.",
        ),
        # No key missing within sqlfluff dict.
        (
            {"sqlfluff": {"a": "b"}},
            "'foo.bar' key missing from 'sqlfluff' dict in context. Template "
            "variables containing '.' are required to use the 'sqlfluff' magic "
            "fixed context key.",
        ),
    ],
)
def test__templater_python_dot_notation_fail(context, error_string):
    """Test failures with template variables that contain a dot character (`.`)."""
    t = PythonTemplater(override_context=context)
    with pytest.raises(SQLTemplaterError) as excinfo:
        outstr, _ = t.process(in_str="SELECT * FROM {foo.bar}", fname="test")
    assert error_string in excinfo.value.desc()


@pytest.mark.parametrize(
    "in_str,ignore,context,expected_templated_str,expected_violation",
    [
        # Without ignore=templating, a missing variable raises an error.
        (
            "SELECT * FROM {start_date}",
            "",
            None,
            None,
            SQLTemplaterError("Failure in Python templating: 'start_date'."),
        ),
        # With ignore=templating, the variable name is used as a placeholder and
        # linting can proceed on the rendered SQL.
        (
            "SELECT * FROM {start_date}",
            "templating",
            None,
            "SELECT * FROM start_date",
            None,
        ),
        # With ignore=templating and a dot-notation variable, the key name
        # (with dots replaced by underscores) is used as a placeholder.
        (
            "SELECT * FROM {foo.bar}",
            "templating",
            None,
            "SELECT * FROM foo_bar",
            None,
        ),
        (
            "SELECT * FROM {foo.bar!s}",
            "templating",
            None,
            "SELECT * FROM foo_bar",
            None,
        ),
        (
            "SELECT * FROM {foo.bar!r}",
            "templating",
            None,
            "SELECT * FROM foo_bar",
            None,
        ),
        (
            "SELECT * FROM {foo.bar!a}",
            "templating",
            None,
            "SELECT * FROM foo_bar",
            None,
        ),
        # With ignore=templating and a partial sqlfluff context, a missing nested
        # dot-notation key should still fall back rather than raising KeyError.
        (
            "SELECT * FROM {foo.bar}",
            "templating",
            {"sqlfluff": {"existing.key": "val"}},
            "SELECT * FROM foo_bar",
            None,
        ),
        (
            "SELECT * FROM {foo.bar!r}",
            "templating",
            {"sqlfluff": {"existing.key": "val"}},
            "SELECT * FROM foo_bar",
            None,
        ),
        (
            "SELECT * FROM {foo.bar!a}",
            "templating",
            {"sqlfluff": {"existing.key": "val"}},
            "SELECT * FROM foo_bar",
            None,
        ),
        (
            "SELECT * FROM {foo.bar!r:>10}",
            "templating",
            {"sqlfluff": {"existing.key": "val"}},
            "SELECT * FROM    foo_bar",
            None,
        ),
        (
            "SELECT * FROM {foo.bar!a:>10}",
            "templating",
            {"sqlfluff": {"existing.key": "val"}},
            "SELECT * FROM    foo_bar",
            None,
        ),
    ],
)
def test__templater_python_ignore_templating(
    in_str, ignore, context, expected_templated_str, expected_violation
):
    """Test that ignore=templating allows linting to proceed with missing variables.

    When ignore=templating is set and a template variable is missing, the
    Python templater should use the variable name as a fallback (rather than
    raising a fatal error), so that linting rules can still run on the output.
    """
    t = PythonTemplater(override_context=context)
    config = FluffConfig(overrides={"dialect": "ansi", "ignore": ignore})

    if expected_violation:
        with pytest.raises(SQLTemplaterError):
            t.process(in_str=in_str, fname="test", config=config)
    else:
        templated_file, violations = t.process(
            in_str=in_str, fname="test", config=config
        )
        assert templated_file is not None
        assert str(templated_file) == expected_templated_str
        assert len(violations) == 0


@pytest.mark.parametrize("ignore", ["", "templating"])
@pytest.mark.parametrize(
    "in_str,error_fragment",
    [
        ("SELECT {a", "expected '}' before end of string"),
        ("SELECT a}", "Single '}' encountered"),
        ("SELECT {foo.bar", "expected '}' before end of string"),
        ("SELECT {0}", "invalid template"),
        ("SELECT {}", "invalid template"),
        ("SELECT {foo!z}", "Unknown conversion specifier"),
    ],
)
def test__templater_python_invalid_template(in_str, error_fragment, ignore):
    """Malformed templates raise a templating error rather than crashing."""
    t = PythonTemplater(override_context={"foo": "bar"})
    config = FluffConfig(overrides={"dialect": "ansi", "ignore": ignore})
    with pytest.raises(SQLTemplaterError) as excinfo:
        t.process(in_str=in_str, fname="test", config=config)
    assert "Failure in Python templating" in excinfo.value.desc()
    assert error_fragment in excinfo.value.desc()


@pytest.mark.parametrize("name", ["foo", "sqlfluff"])
@pytest.mark.parametrize("ignore", ["", "templating"], ids=["strict", "ignore"])
def test__templater_python_missing_numeric_key(name, ignore):
    """A missing numeric mapping key follows the same policy as a string key."""
    t = PythonTemplater(override_context={name: {1: 42}})
    config = FluffConfig(overrides={"dialect": "ansi", "ignore": ignore})
    sql = f"SELECT {{{name}[0]}}, {{{name}[1]}}"
    if ignore:
        templated_file, violations = t.process(in_str=sql, fname="test", config=config)
        assert str(templated_file) == "SELECT 0, 42"
        assert violations == []
    else:
        with pytest.raises(SQLTemplaterError, match="Failure in Python templating: 0"):
            t.process(in_str=sql, fname="test", config=config)


def test__templater_python_ignore_templating_numeric_index():
    """Numeric indexes into missing variables don't crash with ignore=templating."""
    t = PythonTemplater(override_context={})
    config = FluffConfig(overrides={"dialect": "ansi", "ignore": "templating"})
    templated_file, violations = t.process(
        in_str="SELECT {foo[0]}", fname="test", config=config
    )
    assert str(templated_file) == "SELECT 0"
    assert violations == []


@pytest.mark.parametrize(
    "in_str",
    [
        # Unclosed field with a very long dotted name (quadratic previously).
        "{" + "." * 50_000,
        "{" + "a." * 25_000,
        # Many unclosed fields (cubic previously).
        "{." * 25_000,
        # Many unclosed format specs (quadratic previously).
        "{a.b:" * 10_000,
        "{a.b:{" * 8_000,
    ],
)
def test__templater_python_dot_notation_linear_time(in_str):
    """Pathological inputs are rejected quickly rather than backtracking.

    Each of these took from tens of seconds to hours on earlier versions. The
    time limit is deliberately generous (the fixed version takes milliseconds)
    so that this only fails on a genuine regression.
    """
    t = PythonTemplater(override_context={})
    start = time.perf_counter()
    with pytest.raises(SQLTemplaterError):
        t.process(in_str=in_str, fname="test")
    assert time.perf_counter() - start < 2


@pytest.mark.parametrize(
    "default,query,expected",
    [
        ("stub", "SELECT {missing}, {a.b}, {known}", "SELECT stub, stub, 7"),
        ("0", "SELECT {count:03d}", "SELECT 000"),
        ("False", "SELECT {flag}", "SELECT False"),
        ("None", "SELECT {missing}, {a.b!r}, {missing!s}", "SELECT None, None, None"),
    ],
)
def test_python_default_value(default, query, expected):
    """A configured default fills only missing fields, including dotted names."""
    config = FluffConfig.from_string(
        f"[sqlfluff]\ndialect = ansi\n[sqlfluff:templater:python]\ndefault_value = {default}\n"
    )
    result, errors = PythonTemplater(override_context={"known": 7}).process(
        in_str=query, fname="test", config=config
    )
    assert str(result) == expected
    assert not errors


def test_python_default_invalid_format():
    """An incompatible format spec is a templating error."""
    config = FluffConfig.from_string(
        "[sqlfluff]\ndialect = ansi\n[sqlfluff:templater:python]\ndefault_value = text\n"
    )
    with pytest.raises(SQLTemplaterError, match="invalid template"):
        PythonTemplater().process(
            in_str="SELECT {count:03d}", fname="test", config=config
        )


def test_python_default_preserves_explicit_values():
    """Missing lookups use the default even with a partially populated mapping."""
    config = FluffConfig.from_string(
        "[sqlfluff]\ndialect = ansi\nignore = templating\n"
        "[sqlfluff:templater:python]\ndefault_value = 12\n"
    )
    context = {"sqlfluff": {"a.b": 0}, "m": {"x": 5}}
    result, errors = PythonTemplater(override_context=context).process(
        in_str="SELECT {a.b}, {a.c}, {m[x]}, {m[y]}, {missing[0]}",
        fname="test",
        config=config,
    )
    assert str(result) == "SELECT 0, 12, 5, 12, 12"
    assert not errors


def test_python_default_with_linter():
    """The linter renders missing variables through the configured templater."""
    from sqlfluff.core import Linter

    config = FluffConfig.from_string(
        "[sqlfluff]\ndialect = ansi\ntemplater = python\n"
        "[sqlfluff:templater:python]\ndefault_value = orders\n"
    )
    parsed = Linter(config=config).parse_string("SELECT * FROM {table}")
    assert not parsed.violations
    assert parsed.tree.raw == "SELECT * FROM orders"
