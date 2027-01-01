"""Tests for the jinja templater.

These tests also test much of the core lexer, especially
the treatment of templated sections which only really make
sense to test in the context of a templater which supports
loops and placeholders.
"""

import logging
import random
import re
import sys
from collections import defaultdict
from copy import deepcopy
from pathlib import Path
from typing import NamedTuple, Union

import pytest
from jinja2 import Environment, TemplateSyntaxError, Undefined, nodes, pass_context
from jinja2.compiler import CodeGenerator
from jinja2.defaults import DEFAULT_FILTERS, DEFAULT_POLICIES
from jinja2.exceptions import SecurityError, UndefinedError
from jinja2.ext import Extension
from jinja2.nodes import Node
from jinja2.parser import Parser
from jinja2.sandbox import SandboxedEnvironment

from sqlfluff.core import FluffConfig, Linter
from sqlfluff.core.errors import SQLFluffSkipFile, SQLFluffUserError, SQLTemplaterError
from sqlfluff.core.parser import BaseSegment
from sqlfluff.core.templaters import JinjaTemplater
from sqlfluff.core.templaters.base import RawFileSlice, TemplatedFile
from sqlfluff.core.templaters.jinja import DummyUndefined, UndefinedRecorder
from sqlfluff.core.templaters.slicers.tracer import (
    JinjaAnalyzer,
    JinjaTagConfiguration,
    JinjaTracer,
    RawSliceInfo,
)

JINJA_STRING = (
    "SELECT * FROM {% for c in blah %}{{c}}{% if not loop.last %}, "
    "{% endif %}{% endfor %} WHERE {{condition}}\n\n"
)

JINJA_MACRO_CALL_SQL = (
    "{% macro render_name(title) %}\n"
    "  '{{ title }}. foo' as {{ caller() }}\n"
    "{% endmacro %}\n"
    "SELECT\n"
    "    {% call render_name('Sir') %}\n"
    "        bar\n"
    "    {% endcall %}\n"
    "FROM baz\n"
)


def get_parsed(path: str) -> BaseSegment:
    """Testing helper to parse paths."""
    linter = Linter()
    # Get the first file matching the path string
    first_path = next(linter.parse_path(path))
    # Delegate parse assertions to the `.tree` property
    return first_path.tree


@pytest.mark.parametrize(
    "instr, expected_outstr",
    [
        (
            JINJA_STRING,
            "SELECT * FROM f, o, o WHERE a < 10\n\n",
        ),
        # Test for issue #968. This was previously raising an UnboundLocalError.
        (
            """
{% set event_columns = ['campaign', 'click_item'] %}

SELECT
    event_id
    {% for event_column in event_columns %}
    , {{ event_column }}
    {% endfor %}
FROM events
            """,
            (
                "\n\n\nSELECT\n    event_id\n    \n    , campaign\n    \n    , "
                "click_item\n    \nFROM events\n            "
            ),
        ),
    ],
    ids=["simple", "unboundlocal_bugfix"],
)
def test__templater_jinja(instr, expected_outstr):
    """Test jinja templating and the treatment of whitespace."""
    t = JinjaTemplater(override_context=dict(blah="foo", condition="a < 10"))
    outstr, _ = t.process(
        in_str=instr, fname="test", config=FluffConfig(overrides={"dialect": "ansi"})
    )
    assert str(outstr) == expected_outstr


class RawTemplatedTestCase(NamedTuple):
    """Instances of this object are test cases for test__templater_jinja_slices."""

    name: str
    instr: str
    templated_str: str

    # These fields are used to check TemplatedFile.sliced_file.
    expected_templated_sliced__source_list: list[str]
    expected_templated_sliced__templated_list: list[str]

    # This field is used to check TemplatedFile.raw_sliced.
    expected_raw_sliced__source_list: list[str]


@pytest.mark.parametrize(
    "case",
    [
        RawTemplatedTestCase(
            name="basic_block",
            instr="\n\n{% set x = 42 %}\nSELECT 1, 2\n",
            templated_str="\n\n\nSELECT 1, 2\n",
            expected_templated_sliced__source_list=[
                "\n\n",
                "{% set x = 42 %}",
                "\nSELECT 1, 2\n",
            ],
            expected_templated_sliced__templated_list=[
                "\n\n",
                "",
                "\nSELECT 1, 2\n",
            ],
            expected_raw_sliced__source_list=[
                "\n\n",
                "{% set x = 42 %}",
                "\nSELECT 1, 2\n",
            ],
        ),
        RawTemplatedTestCase(
            name="strip_left_block",
            instr="\n\n{%- set x = 42 %}\nSELECT 1, 2\n",
            templated_str="\nSELECT 1, 2\n",
            expected_templated_sliced__source_list=[
                "\n\n",
                "{%- set x = 42 %}",
                "\nSELECT 1, 2\n",
            ],
            expected_templated_sliced__templated_list=[
                "",
                "",
                "\nSELECT 1, 2\n",
            ],
            expected_raw_sliced__source_list=[
                "\n\n",
                "{%- set x = 42 %}",
                "\nSELECT 1, 2\n",
            ],
        ),
        RawTemplatedTestCase(
            name="strip_both_block",
            instr="\n\n{%- set x = 42 -%}\nSELECT 1, 2\n",
            templated_str="SELECT 1, 2\n",
            expected_templated_sliced__source_list=[
                "\n\n",
                "{%- set x = 42 -%}",
                "\n",
                "SELECT 1, 2\n",
            ],
            expected_templated_sliced__templated_list=[
                "",
                "",
                "",
                "SELECT 1, 2\n",
            ],
            expected_raw_sliced__source_list=[
                "\n\n",
                "{%- set x = 42 -%}",
                "\n",
                "SELECT 1, 2\n",
            ],
        ),
        RawTemplatedTestCase(
            name="strip_and_templated_whitespace",
            instr="SELECT {{- '  ' -}} 1{{ ' , 2' -}}\n",
            templated_str="SELECT  1 , 2",
            expected_templated_sliced__source_list=[
                "SELECT",
                " ",
                "{{- '  ' -}}",
                " ",
                "1",
                "{{ ' , 2' -}}",
                "\n",
            ],
            expected_templated_sliced__templated_list=[
                "SELECT",
                "",  # Placeholder for consumed whitespace
                "  ",  # Placeholder for templated whitespace
                "",  # Placeholder for consumed whitespace
                "1",
                " , 2",
                "",  # Placeholder for consumed newline
            ],
            expected_raw_sliced__source_list=[
                "SELECT",
                " ",
                "{{- '  ' -}}",
                " ",
                "1",
                "{{ ' , 2' -}}",
                "\n",
            ],
        ),
        RawTemplatedTestCase(
            name="strip_both_block_hard",
            instr="SELECT {%- set x = 42 %} 1 {%- if true -%} , 2{% endif -%}\n",
            templated_str="SELECT 1, 2",
            expected_templated_sliced__source_list=[
                "SELECT",
                # NB: Even though the jinja tag consumes whitespace, we still
                # get it here as a placeholder.
                " ",
                "{%- set x = 42 %}",
                " 1",
                # This whitespace is a separate from the 1 because it's consumed.
                " ",
                "{%- if true -%}",
                " ",
                ", 2",
                "{% endif -%}",
                "\n",
            ],
            expected_templated_sliced__templated_list=[
                "SELECT",
                "",  # Consumed whitespace placeholder
                "",  # Jinja block placeholder
                " 1",
                "",  # Consumed whitespace
                "",  # Jinja block placeholder
                "",  # More consumed whitespace
                ", 2",
                "",  # Jinja block
                "",  # Consumed final newline.
            ],
            expected_raw_sliced__source_list=[
                "SELECT",
                " ",
                "{%- set x = 42 %}",
                " 1",
                " ",
                "{%- if true -%}",
                " ",
                ", 2",
                "{% endif -%}",
                "\n",
            ],
        ),
        RawTemplatedTestCase(
            name="basic_data",
            instr="""select
    c1,
    {{ 'c' }}2 as user_id
""",
            templated_str="""select
    c1,
    c2 as user_id
""",
            expected_templated_sliced__source_list=[
                "select\n    c1,\n    ",
                "{{ 'c' }}",
                "2 as user_id\n",
            ],
            expected_templated_sliced__templated_list=[
                "select\n    c1,\n    ",
                "c",
                "2 as user_id\n",
            ],
            expected_raw_sliced__source_list=[
                "select\n    c1,\n    ",
                "{{ 'c' }}",
                "2 as user_id\n",
            ],
        ),
        # Note this is basically identical to the "basic_data" case above.
        # "Right strip" is not actually a thing in Jinja.
        RawTemplatedTestCase(
            name="strip_right_data",
            instr="""SELECT
  {{ 'col1,' -}}
  col2
""",
            templated_str="""SELECT
  col1,col2
""",
            expected_templated_sliced__source_list=[
                "SELECT\n  ",
                "{{ 'col1,' -}}",
                "\n  ",
                "col2\n",
            ],
            expected_templated_sliced__templated_list=[
                "SELECT\n  ",
                "col1,",
                "",
                "col2\n",
            ],
            expected_raw_sliced__source_list=[
                "SELECT\n  ",
                "{{ 'col1,' -}}",
                "\n  ",
                "col2\n",
            ],
        ),
        RawTemplatedTestCase(
            name="strip_both_data",
            instr="""select
    c1,
    {{- 'c' -}}
2 as user_id
""",
            templated_str="""select
    c1,c2 as user_id
""",
            expected_templated_sliced__source_list=[
                "select\n    c1,",
                "\n    ",
                "{{- 'c' -}}",
                "\n",
                "2 as user_id\n",
            ],
            expected_templated_sliced__templated_list=[
                "select\n    c1,",
                "",
                "c",
                "",
                "2 as user_id\n",
            ],
            expected_raw_sliced__source_list=[
                "select\n    c1,",
                "\n    ",
                "{{- 'c' -}}",
                "\n",
                "2 as user_id\n",
            ],
        ),
        RawTemplatedTestCase(
            name="strip_both_comment",
            instr="""select
    c1,
    {#- Column 2 -#} c2 as user_id
""",
            templated_str="""select
    c1,c2 as user_id
""",
            expected_templated_sliced__source_list=[
                "select\n    c1,",
                "\n    ",
                "{#- Column 2 -#}",
                " ",
                "c2 as user_id\n",
            ],
            expected_templated_sliced__templated_list=[
                "select\n    c1,",
                "",
                "",
                "",
                "c2 as user_id\n",
            ],
            expected_raw_sliced__source_list=[
                "select\n    c1,",
                "\n    ",
                "{#- Column 2 -#}",
                " ",
                "c2 as user_id\n",
            ],
        ),
        RawTemplatedTestCase(
            name="union_all_loop1",
            instr="""{% set products = [
  'table1',
  'table2',
  ] %}

{% for product in products %}
SELECT
  brand
FROM
  {{ product }}
{% if not loop.last -%} UNION ALL {%- endif %}
{% endfor %}
""",
            templated_str=(
                "\n\n\nSELECT\n  brand\nFROM\n  table1\nUNION ALL\n\nSELECT\n  "
                "brand\nFROM\n  table2\n\n\n"
            ),
            expected_templated_sliced__source_list=[
                "{% set products = [\n  'table1',\n  'table2',\n  ] %}",
                "\n\n",
                "{% for product in products %}",
                "\nSELECT\n  brand\nFROM\n  ",
                "{{ product }}",
                "\n",
                "{% if not loop.last -%}",
                " ",
                "UNION ALL",
                " ",
                "{%- endif %}",
                "\n",
                "{% endfor %}",
                "\nSELECT\n  brand\nFROM\n  ",
                "{{ product }}",
                "\n",
                "{% if not loop.last -%}",
                "{%- endif %}",
                "\n",
                "{% endfor %}",
                "\n",
            ],
            expected_templated_sliced__templated_list=[
                "",
                "\n\n",
                "",
                "\nSELECT\n  brand\nFROM\n  ",
                "table1",
                "\n",
                "",
                "",
                "UNION ALL",
                "",
                "",
                "\n",
                "",
                "\nSELECT\n  brand\nFROM\n  ",
                "table2",
                "\n",
                "",
                "",
                "\n",
                "",
                "\n",
            ],
            expected_raw_sliced__source_list=[
                "{% set products = [\n  'table1',\n  'table2',\n  ] %}",
                "\n\n",
                "{% for product in products %}",
                "\nSELECT\n  brand\nFROM\n  ",
                "{{ product }}",
                "\n",
                "{% if not loop.last -%}",
                " ",
                "UNION ALL",
                " ",
                "{%- endif %}",
                "\n",
                "{% endfor %}",
                "\n",
            ],
        ),
        RawTemplatedTestCase(
            "set_multiple_variables_and_define_macro",
            """{% macro echo(text) %}
{{text}}
{% endmacro %}

{% set a, b = 1, 2 %}

SELECT
    {{ echo(a) }},
    {{ echo(b) }}""",
            "\n\n\n\nSELECT\n    \n1\n,\n    \n2\n",
            [
                "{% macro echo(text) %}",
                "\n",
                "{{text}}",
                "\n",
                "{% endmacro %}",
                "\n\n",
                "{% set a, b = 1, 2 %}",
                "\n\nSELECT\n    ",
                "{{ echo(a) }}",
                ",\n    ",
                "{{ echo(b) }}",
            ],
            [
                "",
                "",
                "",
                "",
                "",
                "\n\n",
                "",
                "\n\nSELECT\n    ",
                "\n1\n",
                ",\n    ",
                "\n2\n",
            ],
            [
                "{% macro echo(text) %}",
                "\n",
                "{{text}}",
                "\n",
                "{% endmacro %}",
                "\n\n",
                "{% set a, b = 1, 2 %}",
                "\n\nSELECT\n    ",
                "{{ echo(a) }}",
                ",\n    ",
                "{{ echo(b) }}",
            ],
        ),
    ],
    ids=lambda case: case.name,
)
def test__templater_jinja_slices(case: RawTemplatedTestCase):
    """Test that Jinja templater slices raw and templated file correctly."""
    t = JinjaTemplater()
    templated_file, _ = t.process(
        in_str=case.instr,
        fname="test",
        config=FluffConfig(overrides={"dialect": "ansi"}),
    )
    assert templated_file is not None
    assert templated_file.source_str == case.instr
    assert templated_file.templated_str == case.templated_str
    # Build and check the list of source strings referenced by "sliced_file".
    actual_ts_source_list = [
        case.instr[ts.source_slice] for ts in templated_file.sliced_file
    ]
    assert actual_ts_source_list == case.expected_templated_sliced__source_list

    # Build and check the list of templated strings referenced by "sliced_file".
    actual_ts_templated_list = [
        templated_file.templated_str[ts.templated_slice]
        for ts in templated_file.sliced_file
    ]
    assert actual_ts_templated_list == case.expected_templated_sliced__templated_list

    # Build and check the list of source strings referenced by "raw_sliced".
    previous_rs = None
    actual_rs_source_list: list[RawFileSlice] = []
    for rs in templated_file.raw_sliced + [None]:  # type: ignore
        if previous_rs:
            if rs:
                actual_source = case.instr[previous_rs.source_idx : rs.source_idx]
            else:
                actual_source = case.instr[previous_rs.source_idx :]
            actual_rs_source_list.append(actual_source)
        previous_rs = rs
    assert actual_rs_source_list == case.expected_raw_sliced__source_list


def test_templater_set_block_handling():
    """Test handling of literals in {% set %} blocks.

    Specifically, verify they are not modified in the alternate template.
    """

    def run_query(sql):
        # Prior to the bug fix, this assertion failed. This was bad because,
        # inside JinjaTracer, dbt templates similar to the one in this test
        # would call the database with funky SQL (including weird strings it
        # uses internally like: 00000000000000000000000000000002.
        assert sql == "\n\nselect 1 from foobarfoobarfoobarfoobar_dev\n\n"
        return sql

    t = JinjaTemplater(override_context=dict(run_query=run_query))
    instr = """{% set my_query1 %}
select 1 from foobarfoobarfoobarfoobar_{{ "dev" }}
{% endset %}
{% set my_query2 %}
{{ my_query1 }}
{% endset %}

{{ run_query(my_query2) }}
"""
    outstr, vs = t.process(
        in_str=instr, fname="test", config=FluffConfig(overrides={"dialect": "ansi"})
    )
    assert str(outstr) == "\n\n\n\n\nselect 1 from foobarfoobarfoobarfoobar_dev\n\n\n"
    assert len(vs) == 0


def test__templater_jinja_error_variable():
    """Test missing variable error handling in the jinja templater."""
    t = JinjaTemplater(override_context=dict(blah="foo"))
    instr = JINJA_STRING
    outstr, vs = t.process(
        in_str=instr, fname="test", config=FluffConfig(overrides={"dialect": "ansi"})
    )
    assert str(outstr) == "SELECT * FROM f, o, o WHERE \n\n"
    # Check we have violations.
    assert len(vs) > 0
    # Check one of them is a templating error on line 1
    assert any(v.rule_code() == "TMP" and v.line_no == 1 for v in vs)


@pytest.mark.parametrize(
    ("file_encoding", "config_encoding"),
    [
        ("utf-8", "utf-8"),
        ("utf-16", "utf-16"),
        ("utf-8", "autodetect"),
    ],
)
def test__templater_jinja_macro_path_configured_encoding(
    tmp_path, monkeypatch, file_encoding, config_encoding
):
    """Macro files are read with the encoding from the configuration.

    See #6633: on platforms whose default text encoding is not UTF-8 (e.g.
    Windows cp1252), a macro containing a non-ASCII character used to raise a
    ``UnicodeDecodeError`` when loaded from ``load_macros_from_path``.
    """
    macro_file = tmp_path / "macros.sql"
    macro_file.write_text(
        "{% macro square(n) %}-- Á\n{{ n * n }}{% endmacro %}",
        encoding=file_encoding,
    )

    real_open = open

    def cp1252_default_open(file, mode="r", *args, encoding=None, **kwargs):
        # Emulate a platform whose default text encoding is cp1252.
        if encoding is None and "b" not in mode:
            encoding = "cp1252"
        return real_open(file, mode, *args, encoding=encoding, **kwargs)

    monkeypatch.setattr("builtins.open", cp1252_default_open)

    config = FluffConfig(
        configs={
            "core": {
                "dialect": "ansi",
                "encoding": config_encoding,
                "templater": "jinja",
            },
            "templater": {
                "jinja": {"load_macros_from_path": str(macro_file)},
            },
        }
    )
    macros = JinjaTemplater()._extract_macros(config, env=Environment(), ctx={})
    assert "square" in macros


def test__templater_jinja_dynamic_variable_no_violations():
    """Test no templater violation for variable defined within template."""
    t = JinjaTemplater(override_context=dict(blah="foo"))
    instr = """{% if True %}
    {% set some_var %}1{% endset %}
    SELECT {{some_var}}
{% endif %}
"""
    outstr, vs = t.process(
        in_str=instr, fname="test", config=FluffConfig(overrides={"dialect": "ansi"})
    )
    assert str(outstr) == "\n    \n    SELECT 1\n\n"
    # Check we have no violations.
    assert len(vs) == 0


@pytest.mark.parametrize(
    "instr,expected",
    [
        (
            '{% set columns = fromjson(\'["a", "b"]\') %}'
            "SELECT {{ columns | join(', ') }} FROM my_table",
            "SELECT a, b FROM my_table",
        ),
        (
            "SELECT {{ fromjson('invalid', default=[1]) | join(', ') }}",
            "SELECT 1",
        ),
        (
            "SELECT '{{ tojson({'b': 2, 'a': 1}, sort_keys=True) }}'",
            'SELECT \'{"a": 1, "b": 2}\'',
        ),
        (
            "SELECT {{ fromjson(tojson([1, 2])) | join(', ') }}",
            "SELECT 1, 2",
        ),
    ],
)
def test__templater_jinja_dbt_json(instr, expected):
    """JSON helpers render SQL through the Jinja templater."""
    config = FluffConfig(overrides={"dialect": "ansi"})
    outstr, violations = JinjaTemplater().process(
        in_str=instr, fname="test.sql", config=config
    )
    assert str(outstr) == expected
    assert not violations


@pytest.mark.parametrize(
    "instr,expected",
    [
        (
            "{% set columns = fromyaml('- a\\n- b') %}"
            "SELECT {{ columns | join(', ') }} FROM my_table",
            "SELECT a, b FROM my_table",
        ),
        (
            "SELECT {{ fromyaml('[invalid', default=[1]) | join(', ') }}",
            "SELECT 1",
        ),
        (
            "SELECT '{{ toyaml({'b': 2, 'a': 1}, sort_keys=True) | trim }}'",
            "SELECT 'a: 1\nb: 2'",
        ),
        (
            "SELECT {{ fromyaml(toyaml([1, 2])) | join(', ') }}",
            "SELECT 1, 2",
        ),
    ],
)
def test__templater_jinja_dbt_yaml(instr, expected):
    """YAML helpers render SQL through the Jinja templater."""
    config = FluffConfig(overrides={"dialect": "ansi"})
    outstr, violations = JinjaTemplater().process(
        in_str=instr, fname="test.sql", config=config
    )
    assert str(outstr) == expected
    assert not violations


@pytest.mark.parametrize("apply_dbt_builtins", [True, False])
def test__templater_jinja_dbt_conversion_enabled(apply_dbt_builtins):
    """Conversion helpers respect the existing builtin configuration switch."""
    config = FluffConfig(
        configs={
            "core": {"dialect": "ansi"},
            "templater": {"jinja": {"apply_dbt_builtins": apply_dbt_builtins}},
        }
    )
    _, context, _ = JinjaTemplater().construct_render_func(config=config)
    assert ("fromjson" in context) is apply_dbt_builtins
    assert ("tojson" in context) is apply_dbt_builtins
    assert ("fromyaml" in context) is apply_dbt_builtins
    assert ("toyaml" in context) is apply_dbt_builtins


@pytest.mark.parametrize("name", ["fromjson", "tojson", "fromyaml", "toyaml"])
def test__templater_jinja_dbt_conversion_override(name):
    """Configured macros take precedence over conversion builtins."""
    config = FluffConfig(
        configs={
            "core": {"dialect": "ansi"},
            "templater": {
                "jinja": {
                    "apply_dbt_builtins": True,
                    "macros": {
                        "custom_json": f"{{% macro {name}(value) %}}42{{% endmacro %}}"
                    },
                }
            },
        }
    )
    outstr, violations = JinjaTemplater().process(
        in_str=f"SELECT {{{{ {name}('input') }}}}", fname="test.sql", config=config
    )
    assert str(outstr) == "SELECT 42"
    assert not violations


@pytest.mark.parametrize("name", ["fromjson", "tojson", "fromyaml", "toyaml"])
@pytest.mark.parametrize(
    "override,call",
    [(42, ""), (lambda value: 42, "('input')")],
    ids=["value", "callable"],
)
def test__templater_jinja_dbt_conversion_context_override(name, override, call):
    """Context values and callables take precedence over conversion builtins."""
    config = FluffConfig(
        configs={
            "core": {"dialect": "ansi"},
            "templater": {"jinja": {"apply_dbt_builtins": True}},
        }
    )
    outstr, violations = JinjaTemplater(override_context={name: override}).process(
        in_str=f"SELECT {{{{ {name}{call} }}}}", fname="test.sql", config=config
    )
    assert str(outstr) == "SELECT 42"
    assert not violations


@pytest.mark.parametrize(
    "expression,expected",
    [
        ("modules.datetime.date(2024, 2, 29).isoformat()", "2024-02-29"),
        (
            "modules.datetime.datetime(2024, 1, 2, 3, 4, 5).isoformat()",
            "2024-01-02T03:04:05",
        ),
        ("modules.datetime.time(3, 4, 5).isoformat()", "03:04:05"),
        (
            "(modules.datetime.date(2024, 1, 2) - modules.datetime.timedelta(days=1)).isoformat()",
            "2024-01-01",
        ),
        ("modules.re.sub('[0-9]+', 'x', 'abc123')", "abcx"),
        ("modules.re.match('ABC', 'abc', modules.re.IGNORECASE).group()", "abc"),
    ],
)
def test__templater_jinja_dbt_modules(expression, expected):
    """Documented dbt modules render through the public templater."""
    config = FluffConfig(overrides={"dialect": "ansi"})
    outstr, violations = JinjaTemplater().process(
        in_str="SELECT '{{ " + expression + " }}'", fname="test.sql", config=config
    )
    assert str(outstr) == f"SELECT '{expected}'"
    assert not violations


def test__templater_jinja_dbt_modules_optional_pytz(monkeypatch):
    """The other modules render even when pytz is unavailable."""
    monkeypatch.setitem(sys.modules, "pytz", None)
    config = FluffConfig(overrides={"dialect": "ansi"})
    _, context, render = JinjaTemplater().construct_render_func(config=config)
    assert set(context["modules"]) == {"datetime", "re"}
    assert render("{{ modules.datetime.date(2024, 2, 29) }}") == "2024-02-29"


def test__templater_jinja_dbt_modules_broken_pytz(monkeypatch):
    """Only suppress the absence of pytz itself, not broken dependencies."""
    error = ModuleNotFoundError(name="pytz.tzinfo")

    def broken_import(name):
        assert name == "pytz"
        raise error

    monkeypatch.setattr(
        "sqlfluff.core.templaters.builtins.dbt.import_module", broken_import
    )
    with pytest.raises(ModuleNotFoundError) as caught:
        JinjaTemplater().construct_render_func(
            config=FluffConfig(overrides={"dialect": "ansi"})
        )
    assert caught.value is error


def test__templater_jinja_dbt_modules_timezone():
    """A project that installed pytz can use dbt timezone lookups."""
    pytest.importorskip("pytz")
    _, _, render = JinjaTemplater().construct_render_func(
        config=FluffConfig(overrides={"dialect": "ansi"})
    )
    assert (
        render(
            "{{ modules.pytz.timezone('US/Eastern').localize("
            "modules.datetime.datetime(2002, 10, 27, 6)).isoformat() }}"
        )
        == "2002-10-27T06:00:00-05:00"
    )


@pytest.mark.parametrize("enabled", [True, False])
def test__templater_jinja_dbt_modules_enabled(enabled):
    """The namespace follows the existing dbt builtin switch."""
    config = FluffConfig(
        configs={
            "core": {"dialect": "ansi"},
            "templater": {"jinja": {"apply_dbt_builtins": enabled}},
        }
    )
    _, context, _ = JinjaTemplater().construct_render_func(config=config)
    assert ("modules" in context) is enabled


@pytest.mark.parametrize("source", ["config", "path"])
@pytest.mark.parametrize("enabled", [False, True])
def test__templater_jinja_macro_initialization_stable(source, enabled, tmp_path):
    """Trace and final SQL reuse initialized values, including random values."""
    config = FluffConfig(
        configs={
            "core": {"dialect": "ansi"},
            "templater": {"jinja": {"apply_dbt_builtins": enabled}},
        }
    )
    macro = (
        "{% set v = ['1', '1000'] | random %}"
        "{% macro captured() %}{{ v }}{% endmacro %}"
    )
    if source == "config":
        config.set_value(("templater", "jinja", "macros", "capture"), macro)
    else:
        (tmp_path / "capture.sql").write_text(macro)
        config.set_value(("templater", "jinja", "load_macros_from_path"), str(tmp_path))
    templater = JinjaTemplater()
    random_state = random.getstate()
    try:
        for _ in range(2):
            random.seed(1)
            outstr, violations = templater.process(
                in_str="SELECT {{ captured() }}\n", fname="test.sql", config=config
            )
            assert str(outstr) == "SELECT 1\n"
            assert not violations
    finally:
        random.setstate(random_state)


@pytest.mark.parametrize("source", ["config", "path"])
@pytest.mark.parametrize("enabled", [False, True])
def test__templater_jinja_macro_initialization_per_construction(
    source, enabled, tmp_path
):
    """New constructions initialize macros; internal renders do not reload them."""
    calls = []

    def next_value():
        calls.append(len(calls) + 1)
        return str(len(calls))

    config = FluffConfig(
        configs={
            "core": {"dialect": "ansi"},
            "templater": {"jinja": {"apply_dbt_builtins": enabled}},
        }
    )
    macro = "{% set v = next_value() %}{% macro captured() %}{{ v }}{% endmacro %}"
    if source == "config":
        config.set_value(("templater", "jinja", "macros", "capture"), macro)
    else:
        (tmp_path / "capture.sql").write_text(macro)
        config.set_value(("templater", "jinja", "load_macros_from_path"), str(tmp_path))
    templater = JinjaTemplater(override_context={"next_value": next_value})
    # Keep the existing two-pass binding for cross-macro references. Each
    # process() constructs a new renderer, rather than caching initialized values.
    for expected in ("SELECT 2\n", "SELECT 4\n"):
        outstr, violations = templater.process(
            in_str="SELECT {{ captured() }}\n", fname="test.sql", config=config
        )
        assert str(outstr) == expected
        assert not violations
    assert calls == [1, 2, 3, 4]


@pytest.mark.parametrize("source", ["config", "path"])
def test__templater_jinja_dbt_modules_macro_discovery(source, tmp_path):
    """Only the binding pass should consume the date constructor."""
    config = FluffConfig(overrides={"dialect": "ansi"})
    macro = (
        "{% set date = modules.datetime.pop('date') %}"
        "{% macro as_date() %}{{ date(2024, 1, 2) }}{% endmacro %}"
    )
    if source == "config":
        config.set_value(("templater", "jinja", "macros", "as_date"), macro)
    else:
        (tmp_path / "date.sql").write_text(macro, encoding="utf-8")
        config.set_value(("templater", "jinja", "load_macros_from_path"), str(tmp_path))

    rendered, violations = JinjaTemplater().process(
        in_str="SELECT '{{ as_date() }}', {{ 'date' in modules.datetime }}",
        fname="test.sql",
        config=config,
    )
    assert not violations
    assert str(rendered) == "SELECT '2024-01-02', False"


def test__templater_jinja_dbt_modules_context_override():
    """A user-supplied namespace takes precedence over dbt defaults."""
    outstr, violations = JinjaTemplater(
        override_context={"modules": {"custom": lambda: 42}}
    ).process(
        in_str="SELECT {{ modules.custom() }}",
        fname="test.sql",
        config=FluffConfig(overrides={"dialect": "ansi"}),
    )
    assert str(outstr) == "SELECT 42"
    assert not violations


@pytest.mark.parametrize(
    "sql",
    [
        "{% set date = modules.datetime.pop('date') %}SELECT '{{ date(2024, 1, 2) }}'",
        "SELECT '{{ modules.pop('datetime').date(2024, 1, 2) }}'",
        "SELECT '{{ consume_date() }}'",
    ],
)
def test__templater_jinja_dbt_modules_trace(sql):
    """Trace and final SQL can consume the same builtin, including macro aliases."""
    config = FluffConfig(overrides={"dialect": "ansi"})
    config.set_value(
        ("templater", "jinja", "macros", "consume_date"),
        "{% set dates = modules.datetime %}"
        "{% macro consume_date() %}{{ dates.pop('date')(2024, 1, 2) }}{% endmacro %}",
    )
    outstr, violations = JinjaTemplater().process(
        in_str=sql, fname="test.sql", config=config
    )
    assert str(outstr) == "SELECT '2024-01-02'"
    assert not violations


@pytest.mark.parametrize("name", ["all_timezones", "all_timezones_set"])
def test__templater_jinja_dbt_modules_trace_collections(name):
    """Trace and final SQL see the same collections captured by a macro."""
    pytz = pytest.importorskip("pytz")
    expected = len(getattr(pytz, name))
    config = FluffConfig(overrides={"dialect": "ansi"})
    config.set_value(
        ("templater", "jinja", "macros", "count_zones"),
        "{% set zones = modules.pytz." + name + " %}"
        "{% macro count_zones() %}{{ zones | length }}"
        "{% do zones.clear() %}{% endmacro %}",
    )
    outstr, violations = JinjaTemplater().process(
        in_str="SELECT {{ count_zones() }}", fname="test.sql", config=config
    )
    assert str(outstr) == f"SELECT {expected}"
    assert not violations


@pytest.mark.parametrize("warm", [False, True])
@pytest.mark.parametrize(
    "sql, expected",
    [
        (
            "SELECT {{ modules.pytz.country_timezones['NZ'] | length }}"
            "{% do modules.pytz.country_timezones['NZ'].clear() %}",
            "SELECT 2",
        ),
        (
            "SELECT '{{ modules.pytz.country_names['NZ'] }}'"
            "{% do modules.pytz.country_names.data.clear() %}",
            "SELECT 'New Zealand'",
        ),
        ("SELECT '{{ last_zone() }}'", "SELECT 'Pacific/Chatham'"),
    ],
)
def test__templater_jinja_dbt_modules_trace_countries(monkeypatch, warm, sql, expected):
    """Country mappings can load before or during a render, including in macros."""
    pytz = pytest.importorskip("pytz")
    for name in ("country_timezones", "country_names"):
        countries = deepcopy(getattr(pytz, name))
        countries.data = None
        if warm:
            list(countries)
        monkeypatch.setattr(pytz, name, countries)
    config = FluffConfig(overrides={"dialect": "ansi"})
    if "last_zone()" in sql:
        config.set_value(
            ("templater", "jinja", "macros", "last_zone"),
            "{% set zones = modules.pytz.country_timezones('nz') %}"
            "{% macro last_zone() %}{{ zones.pop() }}{% endmacro %}",
        )
    outstr, violations = JinjaTemplater().process(
        in_str=sql, fname="test.sql", config=config
    )
    assert str(outstr) == expected
    assert not violations


def test__templater_jinja_dbt_modules_isolated():
    """Template-side dictionary updates cannot leak into other constructions."""
    config = FluffConfig(overrides={"dialect": "ansi"})
    templater = JinjaTemplater()
    _, first, _ = templater.construct_render_func(config=config)
    _, second, _ = templater.construct_render_func(config=config)
    first["modules"]["datetime"].clear()
    first["modules"].clear()
    assert {"datetime", "re"} <= set(second["modules"])
    assert "itertools" not in second["modules"]
    assert second["modules"]["datetime"]["date"](2024, 1, 2).isoformat() == "2024-01-02"


@pytest.mark.parametrize("flag", ["unsafe_callable", "alters_data"])
@pytest.mark.parametrize(
    "expression",
    [
        "callback()",
        "modules.re.sub('.', callback, 'x')",
        "modules.re.subn(pattern='.', repl=callback, string='x')",
        "modules.re.compile('.').sub(callback, 'x')",
        "modules.re.compile('.').subn(repl=callback, string='x')",
        "modules.re.Pattern.sub(modules.re.compile('.'), callback, 'x')",
        "modules.re.Pattern.sub(modules.re.compile('.'), repl=callback, string='x')",
        "modules.re.Pattern.subn(modules.re.compile('.'), callback, 'x')",
        "modules.re.Pattern.subn(modules.re.compile('.'), repl=callback, string='x')",
    ],
)
def test__templater_jinja_dbt_modules_unsafe_callbacks(flag, expression):
    """Native callbacks must respect the same sandbox as direct calls."""
    calls = []

    def callback(*args):
        calls.append(args)
        return "unsafe result"

    setattr(callback, flag, True)
    with pytest.raises(SQLTemplaterError, match="not safely callable"):
        JinjaTemplater(override_context={"callback": callback}).process(
            in_str="SELECT {{ " + expression + " }}",
            fname="test.sql",
            config=FluffConfig(overrides={"dialect": "ansi"}),
        )
    assert not calls


@pytest.mark.parametrize(
    "expression,expected",
    [
        ("modules.re.sub('.', callback, 'xy')", "zz"),
        ("modules.re.subn('.', callback, 'xy')", "('zz', 2)"),
        ("modules.re.compile('.').sub(repl=callback, string='xy')", "zz"),
        ("modules.re.compile('.').subn(callback, 'xy')", "('zz', 2)"),
        ("modules.re.Pattern.sub(modules.re.compile('.'), callback, 'xy')", "zz"),
        (
            "modules.re.Pattern.subn(modules.re.compile('.'), repl=callback, string='xy')",
            "('zz', 2)",
        ),
    ],
)
def test__templater_jinja_dbt_modules_context_callbacks(expression, expected):
    """Safe callbacks keep Jinja context injection through native APIs."""

    @pass_context
    def callback(context, *args):
        assert context["sentinel"] == "context available"
        return "z"

    outstr, violations = JinjaTemplater(
        override_context={"callback": callback, "sentinel": "context available"}
    ).process(
        in_str="SELECT {{ " + expression + " }}",
        fname="test.sql",
        config=FluffConfig(overrides={"dialect": "ansi"}),
    )
    assert str(outstr) == "SELECT " + expected
    assert not violations


def test__templater_jinja_dbt_modules_macro_callbacks():
    """A replacement macro can return without unwinding the caller."""
    outstr, violations = JinjaTemplater().process(
        in_str=(
            "{% macro repl(m) %}{{ return(m.group() | upper) }}{% endmacro %}"
            "SELECT {{ modules.re.sub('.', repl, 'ab') }}"
        ),
        fname="test.sql",
        config=FluffConfig(overrides={"dialect": "ansi"}),
    )
    assert str(outstr) == "SELECT AB"
    assert not violations


@pytest.mark.parametrize(
    "error_type", [TypeError, ValueError, KeyboardInterrupt, SystemExit]
)
@pytest.mark.parametrize(
    "expression",
    [
        "modules.re.sub('.', callback, 'x')",
        "modules.re.compile('.').sub(callback, 'x')",
        "modules.re.Pattern.sub(modules.re.compile('.'), callback, 'x')",
        "modules.re.Pattern.subn(modules.re.compile('.'), repl=callback, string='x')",
    ],
)
def test__templater_jinja_dbt_modules_callback_errors(error_type, expression):
    """Callback failures keep public templater errors and preserve interrupts."""

    def callback(*args):
        raise error_type("callback failed")

    expected = (
        SQLTemplaterError if error_type in (TypeError, ValueError) else error_type
    )
    with pytest.raises(expected) as caught:
        JinjaTemplater(override_context={"callback": callback}).process(
            in_str="SELECT {{ " + expression + " }}",
            fname="test.sql",
            config=FluffConfig(overrides={"dialect": "ansi"}),
        )
    if expected is SQLTemplaterError:
        assert caught.value.rule_code() == "TMP"
    else:
        assert str(caught.value) == "callback failed"


@pytest.mark.parametrize("error_type", [OverflowError, IndexError, re.error])
@pytest.mark.parametrize(
    "expression",
    [
        "callback()",
        "modules.re.sub('.', callback, 'x')",
        "modules.re.subn('.', callback, 'x')",
        "modules.re.compile('.').sub(callback, 'x')",
        "modules.re.compile('.').subn(callback, 'x')",
        "modules.re.Pattern.sub(modules.re.compile('.'), callback, 'x')",
        "modules.re.Pattern.subn(modules.re.compile('.'), repl=callback, string='x')",
    ],
)
def test__templater_jinja_dbt_modules_callback_error_origin(error_type, expression):
    """A callback's exception is preserved through native calls."""

    class CallbackError(error_type):
        pass

    error = CallbackError("callback failed")

    def callback(*args):
        raise error

    with pytest.raises(CallbackError) as caught:
        JinjaTemplater(override_context={"callback": callback}).process(
            in_str="SELECT {{ " + expression + " }}",
            fname="test.sql",
            config=FluffConfig(overrides={"dialect": "ansi"}),
        )
    assert caught.value is error


@pytest.mark.parametrize("scope", ["for item in [1]", "block example"])
@pytest.mark.parametrize(
    "expression,expected",
    [
        ("modules.re.sub('.', callback, 'x')", "local"),
        ("modules.re.compile('.').sub(callback, 'x')", "local"),
        ("modules.re.Pattern.sub(modules.re.compile('.'), callback, 'x')", "local"),
    ],
)
def test__templater_jinja_dbt_modules_scoped_callbacks(scope, expression, expected):
    """Native callbacks see the same loop and block locals as direct calls."""

    @pass_context
    def callback(context, *args):
        return context.get("marker", "missing")

    template = (
        "{% " + scope + " %}{% set marker = 'local' %}"
        "{{ callback() }}|{{ " + expression + " }}"
        "{% end" + scope.split()[0] + " %}"
    )
    outstr, violations = JinjaTemplater(
        override_context={"callback": callback}
    ).process(
        in_str=template,
        fname="test.sql",
        config=FluffConfig(overrides={"dialect": "ansi"}),
    )
    assert str(outstr) == "local|" + expected
    assert not violations


@pytest.mark.parametrize(
    "expression, name, detail",
    [
        ("modules.re.compile('[')", "compile", "unterminated character set"),
        ("modules.datetime.date(2024, 2, 31)", "date", "range"),
        ("modules.datetime.date.fromisoformat('bad')", "fromisoformat", "bad"),
        ("modules.datetime.timedelta(days=1000000000)", "timedelta", "magnitude"),
        ("modules.pytz.timezone('No/Such')", "timezone", "No/Such"),
        (
            "modules.pytz.timezone('US/Eastern').localize("
            "modules.datetime.datetime(2024, 11, 3, 1, 30), is_dst=none)",
            "localize",
            "2024-11-03 01:30:00",
        ),
        (
            "modules.pytz.timezone('US/Eastern').localize("
            "modules.datetime.datetime(2024, 3, 10, 2, 30), is_dst=none)",
            "localize",
            "2024-03-10 02:30:00",
        ),
    ],
)
@pytest.mark.parametrize("source", ["inline", "config", "path"])
def test__templater_jinja_dbt_modules_input_errors(
    expression, name, detail, source, tmp_path
):
    """Report the failing function and the native error for SQL and macros."""
    if "pytz" in expression:
        pytest.importorskip("pytz")
    config = FluffConfig(overrides={"dialect": "ansi"})
    template = "SELECT {{ " + expression + " }}"
    if source != "inline":
        macro = (
            "{% set value = " + expression + " %}"
            "{% macro example() %}{{ value }}{% endmacro %}"
        )
        if source == "config":
            config.set_value(("templater", "jinja", "macros", "example"), macro)
        else:
            (tmp_path / "example.sql").write_text(macro)
            config.set_value(
                ("templater", "jinja", "load_macros_from_path"), str(tmp_path)
            )
        template = "SELECT {{ example() }}"
    with pytest.raises(SQLTemplaterError) as caught:
        JinjaTemplater().process(
            in_str=template,
            fname="test.sql",
            config=config,
        )
    assert caught.value.rule_code() == "TMP"
    assert name in caught.value.desc()
    assert detail in caught.value.desc()


@pytest.mark.parametrize("setup", ["", "{% do modules.re.update({'extra': custom}) %}"])
def test__templater_jinja_user_module_function(setup):
    """A context function's module name does not change its error handling."""

    def custom():
        raise LookupError("context error")

    custom.__module__ = "datetime"
    with pytest.raises(LookupError, match="context error"):
        JinjaTemplater(override_context={"custom": custom}).process(
            in_str=setup + "{{ custom() }}",
            fname="test.sql",
            config=FluffConfig(overrides={"dialect": "ansi"}),
        )


@pytest.mark.parametrize("source", ["direct", "config", "path"])
def test__templater_jinja_dbt_modules_renderer_lifecycle(source, tmp_path):
    """A renderer shares module aliases; other constructions remain independent."""
    config = FluffConfig(overrides={"dialect": "ansi"})
    pytz = pytest.importorskip("pytz")
    if source != "direct":
        macro = (
            "{% set zones = modules.pytz.all_timezones %}"
            "{% macro read_zones() %}{{ zones | length }}{% endmacro %}"
            "{% macro clear_zones() %}{% do zones.clear() %}{% endmacro %}"
        )
        if source == "config":
            config.set_value(("templater", "jinja", "macros", "timezones"), macro)
        else:
            (tmp_path / "timezones.sql").write_text(macro)
            config.set_value(
                ("templater", "jinja", "load_macros_from_path"), str(tmp_path)
            )
        template = "{{ read_zones() }}{{ clear_zones() }}"
        read_template = "{{ read_zones() }}"
    else:
        template = (
            "{{ modules.pytz.all_timezones | length }}"
            "{% do modules.pytz.all_timezones.clear() %}"
        )
        read_template = "{{ modules.pytz.all_timezones | length }}"
    templater = JinjaTemplater()
    _, _, render = templater.construct_render_func(config=config)
    _, _, independent_render = templater.construct_render_func(config=config)
    expected = str(len(pytz.all_timezones))
    assert render(template) == expected
    assert render(template) == "0"
    assert independent_render(template) == expected
    assert independent_render(template) == "0"
    outstr, violations = templater.process(
        in_str=read_template, fname="test.sql", config=config
    )
    assert str(outstr) == expected
    assert not violations


@pytest.mark.parametrize(
    "expression,name",
    [
        ("modules.pytz.all_timezones.clear()", "all_timezones"),
        ("modules.pytz.common_timezones.clear()", "common_timezones"),
        ("modules.pytz.all_timezones_set.clear()", "all_timezones_set"),
        ("modules.pytz.common_timezones_set.clear()", "common_timezones_set"),
        ("modules.pytz.country_timezones['NZ'].clear()", "country_timezones"),
        ("modules.pytz.country_timezones('nz').clear()", "country_timezones"),
        ("modules.pytz.country_names.data.clear()", "country_names"),
    ],
)
def test__templater_jinja_dbt_modules_pytz_isolated(monkeypatch, expression, name):
    """Mutations cannot affect another render or process-wide pytz data."""
    # Isolate the global export too, so the failing regression cannot pollute tests.
    pytz = pytest.importorskip("pytz")
    original = getattr(pytz, name)
    if name.startswith("country_"):
        list(original)  # Exercise already-initialized lazy dictionaries as well.
    monkeypatch.setattr(pytz, name, deepcopy(original))
    config = FluffConfig(overrides={"dialect": "ansi"})
    templater = JinjaTemplater()
    _, existing, _ = templater.construct_render_func(config=config)
    templater.process(
        in_str="{% do " + expression + " %}SELECT 1",
        fname="test.sql",
        config=config,
    )
    _, later, _ = templater.construct_render_func(config=config)
    for namespace in (existing["modules"]["pytz"], later["modules"]["pytz"]):
        value = namespace[name]
        if name == "country_timezones":
            assert value["nz"] == ["Pacific/Auckland", "Pacific/Chatham"]
            assert value("NZ") == value["nz"]
        elif name == "country_names":
            assert value["nz"] == "New Zealand"
        else:
            assert "UTC" in value
    value = getattr(pytz, name)
    assert value["nz"] if name.startswith("country_") else "UTC" in value


def test__templater_jinja_dbt_builtin_function():
    """Test that dbt's `function()` builtin mock is available in Jinja templater."""
    config = FluffConfig.from_string(
        "[sqlfluff]\n"
        "dialect = bigquery\n"
        "templater = jinja\n"
        "[sqlfluff:templater:jinja]\n"
        "apply_dbt_builtins = True\n"
    )
    instr = (
        "SELECT {{ function('my_dataset_my_udf') }}(some_column, other_column) AS result\n"
        "FROM {{ ref('my_model') }}\n"
    )
    outstr, vs = JinjaTemplater().process(in_str=instr, fname="test.sql", config=config)
    assert (
        str(outstr)
        == "SELECT my_dataset_my_udf(some_column, other_column) AS result\nFROM my_model\n"
    )
    assert len(vs) == 0


@pytest.mark.parametrize(
    "tag,macro_name,languages",
    [
        # Without supported_languages, dbt defaults it to ['sql'].
        (
            "{% materialization my_mat, default %}",
            "materialization_my_mat_default",
            "sql",
        ),
        (
            "{% materialization my_mat, adapter='snowflake' %}",
            "materialization_my_mat_snowflake",
            "sql",
        ),
        (
            "{% materialization my_mat, adapter = 'bigquery',"
            " supported_languages=['sql', 'python'] %}",
            "materialization_my_mat_bigquery",
            "sql,python",
        ),
        (
            "{% materialization my_mat, supported_languages=['python'], default %}",
            "materialization_my_mat_default",
            "python",
        ),
    ],
)
def test__templater_jinja_dbt_materialization(tag, macro_name, languages):
    """Test that dbt's `materialization` block is defined like dbt does it."""
    config = FluffConfig(overrides={"dialect": "ansi"})
    body = (
        "{% if supported_languages is defined %}"
        "{{ supported_languages | join(',') }}"
        "{% endif %}"
    )
    instr = f"{tag}{body}{{% endmaterialization %}}\nSELECT 1\n"
    outstr, vs = JinjaTemplater().process(in_str=instr, fname="test.sql", config=config)
    # The block only defines a macro, so it renders to nothing.
    assert str(outstr) == "\nSELECT 1\n"
    assert len(vs) == 0
    # The macro gets the name and the supported_languages default dbt gives it.
    env = JinjaTemplater()._get_jinja_env(config)
    module = env.from_string(instr).module
    assert str(getattr(module, macro_name)()) == languages


@pytest.mark.parametrize(
    "instr,error",
    [
        (
            "{% materialization my_mat, foo='bar' %}{% endmaterialization %}",
            "Unexpected argument 'foo' for materialization 'my_mat'.",
        ),
        (
            "{% materialization my_mat, adapter=foo %}{% endmaterialization %}",
            "The adapter of a materialization must be a literal.",
        ),
        (
            "{% materialization my_mat, adapter=123 %}{% endmaterialization %}",
            "Invalid adapter name 123 for materialization 'my_mat'.",
        ),
        (
            "{% materialization my_mat, adapter=True %}{% endmaterialization %}",
            "Invalid adapter name True for materialization 'my_mat'.",
        ),
        (
            "{% materialization my_mat, adapter='' %}{% endmaterialization %}",
            "Invalid adapter name '' for materialization 'my_mat'.",
        ),
        (
            "{% materialization my_mat, adapter='123' %}{% endmaterialization %}",
            "Invalid adapter name '123' for materialization 'my_mat'.",
        ),
        (
            "{% materialization my_mat, adapter='my-adapter' %}{% endmaterialization %}",
            "Invalid adapter name 'my-adapter' for materialization 'my_mat'.",
        ),
        (
            "{% materialization my_mat, adapter='foo\\nbar' %}{% endmaterialization %}",
            "Invalid adapter name 'foo\\nbar' for materialization 'my_mat'.",
        ),
        (
            "{% materialization my_mat, adapter='foo=1' %}{% endmaterialization %}",
            "Invalid adapter name 'foo=1' for materialization 'my_mat'.",
        ),
        (
            "{% materialization my_mat, adapter='snowflake\\n' %}{% endmaterialization %}",
            "Invalid adapter name 'snowflake\\n' for materialization 'my_mat'.",
        ),
        (
            "{% materialization my_mat, default %}SELECT 1",
            "Unexpected end of template",
        ),
    ],
)
def test__templater_jinja_dbt_materialization_invalid(instr, error):
    """Test that invalid `materialization` arguments are reported."""
    with pytest.raises(SQLTemplaterError) as excinfo:
        JinjaTemplater().process(
            in_str=instr,
            fname="test.sql",
            config=FluffConfig(overrides={"dialect": "ansi"}),
        )
    assert excinfo.value.rule_code() == "TMP"
    assert error in str(excinfo.value)


@pytest.mark.parametrize("macro_source", ["path", "config", "inline"])
@pytest.mark.parametrize(
    "return_tag", ["{{ return(value) }}", "{% do return(value) %}"]
)
def test__templater_jinja_nested_macro_return(tmp_path, macro_source, return_tag):
    """Returning from a same-file macro must not return from its caller (#8729)."""
    macros = (
        "{% macro inner(value, context, obj) %}"
        + return_tag
        + "unreachable{% endmacro %}"
        "{% macro middle(value) %}"
        "{% do return(inner(value, context='context', obj='obj')) %}"
        "unreachable{% endmacro %}"
        "{% macro outer() %}"
        "{% set values = middle({'a': 'x', 'b': 'y'}) %}"
        "CASE input_col"
        "{% for key, value in values.items() %}"
        " WHEN '{{ key }}' THEN '{{ value }}'"
        "{% endfor %} END AS output_col"
        "{% endmacro %}"
    )
    jinja_config = {"apply_dbt_builtins": True}
    query = "SELECT {{ outer() }} FROM my_table\n"
    if macro_source == "path":
        macro_file = tmp_path / "macros.sql"
        macro_file.write_text(macros, encoding="utf-8")
        jinja_config["load_macros_from_path"] = str(macro_file)
    elif macro_source == "config":
        jinja_config["macros"] = {"nested_macros": macros}
    else:
        query = macros + query

    config = FluffConfig(
        configs={
            "core": {"dialect": "ansi", "templater": "jinja"},
            "templater": {"jinja": jinja_config},
        }
    )
    rendered, violations = JinjaTemplater().process(
        in_str=query, fname="test.sql", config=config
    )
    assert not violations
    assert str(rendered) == (
        "SELECT CASE input_col WHEN 'a' THEN 'x' WHEN 'b' THEN 'y'"
        " END AS output_col FROM my_table\n"
    )


def test__templater_jinja_error_syntax():
    """Test syntax problems in the jinja templater."""
    t = JinjaTemplater()
    instr = "SELECT {{foo} FROM jinja_error\n"
    with pytest.raises(SQLTemplaterError) as excinfo:
        t.process(
            in_str=instr,
            fname="test",
            config=FluffConfig(overrides={"dialect": "ansi"}),
        )
    templater_exception = excinfo.value
    assert templater_exception.rule_code() == "TMP"
    assert templater_exception.line_no == 1
    assert "Failed to parse Jinja syntax" in str(templater_exception)


def test__templater_jinja_error_catastrophic():
    """Test error handling in the jinja templater."""
    t = JinjaTemplater(override_context=dict(blah=7))
    instr = JINJA_STRING
    with pytest.raises(SQLTemplaterError) as excinfo:
        t.process(
            in_str=instr,
            fname="test",
            config=FluffConfig(overrides={"dialect": "ansi"}),
        )
    templater_exception = excinfo.value
    assert templater_exception.rule_code() == "TMP"
    assert templater_exception.line_no == 1
    assert "Unrecoverable failure in Jinja templating" in str(templater_exception)


def test__templater_jinja_error_macro_path_does_not_exist():
    """Tests that an error is raised if macro path doesn't exist."""
    with pytest.raises(ValueError) as e:
        JinjaTemplater().construct_render_func(
            config=FluffConfig.from_path(
                "test/fixtures/templater/jinja_macro_path_does_not_exist"
            )
        )
    assert str(e.value).startswith("Path does not exist")


def test__templater_jinja_error_macro_invalid():
    """Tests that an error is raised if a macro is invalid."""
    invalid_macro_config_string = (
        "[sqlfluff]\n"
        "templater = jinja\n"
        "dialect = ansi\n"
        "[sqlfluff:templater:jinja:macros]\n"
        "a_macro_def = {% macro pkg.my_macro() %}pass{% endmacro %}\n"
    )
    config = FluffConfig.from_string(invalid_macro_config_string)
    with pytest.raises(SQLFluffUserError) as e:
        JinjaTemplater().construct_render_func(config=config)
    error_string = str(e.value)
    assert error_string.startswith("Error loading user provided macro")
    assert "{% macro pkg.my_macro() %}pass{% endmacro %}" in error_string


def test__templater_jinja_fast_path_library_path_error(tmp_path):
    """A broken library import must still raise on a literal-only file.

    The fast path added to `process()` should only skip work that cannot
    change observable behaviour. `library_path` loading can raise (e.g. on
    a broken import), and that must not be bypassed just because the input
    has no Jinja markers.
    """
    lib_dir = tmp_path / "libs"
    lib_dir.mkdir()
    (lib_dir / "broken.py").write_text("import this_module_does_not_exist_at_all\n")

    config = FluffConfig(
        configs={
            "core": {
                "dialect": "ansi",
                "templater": "jinja",
            },
            "templater": {
                "jinja": {"library_path": str(lib_dir)},
            },
        }
    )

    with pytest.raises(ModuleNotFoundError):
        JinjaTemplater().process(
            in_str="SELECT 1\n",
            fname="test.sql",
            config=config,
        )


def _macro_path_config(macro_file: Path) -> FluffConfig:
    return FluffConfig(
        configs={
            "core": {"dialect": "ansi", "templater": "jinja"},
            "templater": {"jinja": {"load_macros_from_path": str(macro_file)}},
        }
    )


def test__templater_jinja_macro_compiled_once(tmp_path, monkeypatch):
    """A macro file is compiled once, then reused for every rendered file."""
    macro_file = tmp_path / "macros.sql"
    macro_file.write_text("{% macro double(n) %}{{ n * 2 }}{% endmacro %}")
    config = _macro_path_config(macro_file)

    compiled = []
    real_compile = Environment.compile

    def recording_compile(self, source, *args, **kwargs):
        compiled.append(source)
        return real_compile(self, source, *args, **kwargs)

    monkeypatch.setattr("sqlfluff.core.templaters.jinja._MACRO_CODE_CACHE", {})
    monkeypatch.setattr(Environment, "compile", recording_compile)
    for _ in range(3):
        outstr, _ = JinjaTemplater().process(
            in_str="SELECT {{ double(21) }}\n", fname="test.sql", config=config
        )
        assert str(outstr) == "SELECT 42\n"
    assert compiled.count(macro_file.read_text()) == 1


def test__templater_jinja_macro_error_raised_every_time(tmp_path):
    """An invalid macro file fails every file that loads it, not just the first."""
    macro_file = tmp_path / "macros.sql"
    macro_file.write_text("{% macro broken( %}{% endmacro %}")
    config = _macro_path_config(macro_file)
    for _ in range(2):
        with pytest.raises(SQLTemplaterError, match="Error in Jinja macro file"):
            JinjaTemplater().process(
                in_str="SELECT 1\n", fname="test.sql", config=config
            )


class _CountExtension(Extension):
    """Outputs the result of calling the ``count`` global while parsing."""

    tags = {"count"}

    def parse(self, parser: Parser) -> Node:
        """Parse the count tag."""
        lineno = next(parser.stream).lineno
        count = self.environment.globals["count"]()
        return nodes.Output([nodes.Const(count)], lineno=lineno)


class _CountEnvironment(Environment):
    """Replaces COUNT with the result of calling the ``count`` global."""

    def preprocess(self, source, name=None, filename=None):
        """Preprocess the template text before lexing."""
        return source.replace("COUNT", str(self.globals["count"]()))


class _CountUndefined(Undefined):
    """Renders as the result of calling the class's ``count`` function."""

    def __str__(self):
        return str(type(self).count())


class _CountGenerator(CodeGenerator):
    """Calls the ``count`` global each time it generates code for a template."""

    def visit_Template(self, node, frame=None):
        """Generate the code for a template."""
        self.environment.globals["count"]()
        super().visit_Template(node, frame)


def _count_env(kind, count):
    """Make an environment that calls ``count`` while compiling."""
    if kind == "environment":
        env = _CountEnvironment()
    elif kind == "code_generator":
        env = Environment()
        env.code_generator_class = _CountGenerator
    elif kind == "extension":
        env = Environment(extensions=[_CountExtension])
    elif kind == "undefined":
        _CountUndefined.count = count
        env = Environment(undefined=_CountUndefined)
    elif kind in ("finalize", "autoescape"):
        env = Environment(**{kind: count})
    else:
        env = Environment()
        getattr(env, f"{kind}s")["count"] = count
    env.globals["count"] = count
    return env


@pytest.mark.parametrize(
    ("kind", "body"),
    [
        ("filter", "{{ 'x' | count }}"),
        ("test", "{{ 'x' is count }}"),
        ("finalize", "{{ 'x' }}"),
        ("autoescape", "{{ '<' }}"),
        ("undefined", "{{ [] | first }}"),
        ("extension", "{% count %}"),
        ("environment", "COUNT"),
        ("code_generator", "x"),
    ],
)
def test__templater_jinja_macro_recompiled_with_custom_code(kind, body):
    """Macros are compiled every time if compiling them runs custom code.

    Jinja runs filters, tests, ``finalize``, ``autoescape`` and the ``undefined``
    class to fold constants, extensions to parse tags, environment methods to
    read the template and the code generator to write the code. Loading a macro
    twice must run that code as often, and give the same output, as compiling it
    from scratch both times.
    """
    calls = []

    def count(*args):
        calls.append(args)
        return len(calls)

    template = "{% macro counted() %}" + body + "{% endmacro %}"
    results = []
    for load in (
        lambda env: JinjaTemplater._extract_macros_from_template(template, env, {}),
        lambda env: env.from_string(template).module.__dict__,
    ):
        calls.clear()
        outputs = [load(_count_env(kind, count))["counted"]() for _ in range(2)]
        results.append((outputs, len(calls)))
    assert results[0] == results[1]
    # Check that compiling alone runs the custom code, so the comparison counts.
    calls.clear()
    _count_env(kind, count).compile(template)
    assert calls


@pytest.mark.parametrize(
    ("mapping", "key", "value"),
    [
        (DEFAULT_FILTERS, "upper", str.title),
        (DEFAULT_POLICIES["json.dumps_kwargs"], "sort_keys", False),
    ],
)
def test__templater_jinja_macro_code_not_shared_after_jinja_defaults_change(
    monkeypatch, mapping, key, value
):
    """Macro code is not reused after Jinja's own defaults change in place."""
    template = (
        "{% macro m() %}{{ 'abc' | upper }} {{ {'b': 1, 'a': 2} | tojson }}"
        "{% endmacro %}"
    )
    macros = JinjaTemplater._extract_macros_from_template(template, Environment(), {})
    before = macros["m"]()
    monkeypatch.setitem(mapping, key, value)
    after = JinjaTemplater._extract_macros_from_template(template, Environment(), {})
    expected = Environment().from_string(template).module.m()
    assert after["m"]() == expected != before


def test__templater_jinja_macro_config_section_error():
    """A nested section under the macros config raises Jinja's own error."""
    config = FluffConfig(
        configs={
            "core": {"dialect": "ansi", "templater": "jinja"},
            "templater": {"jinja": {"macros": {"nested": {"a": "b"}}}},
        }
    )
    with pytest.raises(TypeError, match="Can't compile non template nodes"):
        JinjaTemplater().construct_render_func(config=config)


def test__templater_jinja_macro_code_not_shared_across_policies():
    """Macro code is not reused when policies differ, because filters read them."""
    template = "{% macro dump() %}{{ {'b': 1, 'a': 2} | tojson }}{% endmacro %}"
    outputs = []
    for sort_keys in (True, False):
        env = Environment()
        env.policies["json.dumps_kwargs"] = {"sort_keys": sort_keys}
        macros = JinjaTemplater._extract_macros_from_template(template, env, {})
        outputs.append(macros["dump"]())
    assert outputs == ['{"a": 2, "b": 1}', '{"b": 1, "a": 2}']


@pytest.mark.parametrize(
    "env_kwargs",
    [
        {"block_start_string": "<%", "block_end_string": "%>"},
        {"variable_start_string": "<<", "variable_end_string": ">>"},
        {"comment_start_string": "<#", "comment_end_string": "#>"},
        {"trim_blocks": True},
        {"lstrip_blocks": True},
        {"newline_sequence": "\r\n"},
        {"line_statement_prefix": "%"},
        {"line_comment_prefix": "##"},
        {"autoescape": True},
    ],
)
def test__templater_jinja_macro_code_not_shared_across_settings(env_kwargs):
    """Macro code is only reused by environments that compile it the same way."""
    template = (
        "{% macro show() %}\n"
        "  {% if true %}\n"
        "    {{ '<b>' }} << 'x' >> <# c #>\n"
        "% if true\n"
        "    y\n"
        "% endif\n"
        "    ## note\n"
        "  {% endif %}\n"
        "{% endmacro %}\n"
        "<% macro show() %>other delimiters<% endmacro %>\n"
    )
    default = JinjaTemplater._extract_macros_from_template(template, Environment(), {})
    custom = JinjaTemplater._extract_macros_from_template(
        template, Environment(**env_kwargs), {}
    )
    expected = Environment(**env_kwargs).from_string(template).module.show()
    assert expected != default["show"]()
    assert custom["show"]() == expected


def test__templater_jinja_macro_code_not_shared_across_extensions():
    """Macro code compiled with an extension is not reused without it."""
    template = "{% macro add(items) %}{% do items.append(1) %}{% endmacro %}"
    env = Environment(extensions=["jinja2.ext.do"])
    assert "add" in JinjaTemplater._extract_macros_from_template(template, env, {})
    with pytest.raises(TemplateSyntaxError):
        JinjaTemplater._extract_macros_from_template(template, Environment(), {})


def test__templater_jinja_macro_code_not_shared_with_sandbox():
    """Macro code compiled outside a sandbox is not reused inside one."""

    def unsafe():
        return "ran"

    unsafe.unsafe_callable = True
    template = "{% macro run(f) %}{{ f() }}{% endmacro %}"
    macros = JinjaTemplater._extract_macros_from_template(template, Environment(), {})
    assert macros["run"](unsafe) == "ran"
    macros = JinjaTemplater._extract_macros_from_template(
        template, SandboxedEnvironment(), {}
    )
    with pytest.raises(SecurityError):
        macros["run"](unsafe)


def test__templater_jinja_macro_code_cache_is_capped(monkeypatch):
    """The macro code cache is cleared when it is full."""
    cache = {}
    monkeypatch.setattr("sqlfluff.core.templaters.jinja._MACRO_CODE_CACHE", cache)
    monkeypatch.setattr("sqlfluff.core.templaters.jinja._MACRO_CODE_CACHE_MAX_SIZE", 2)
    for name in ("a", "b", "c"):
        JinjaTemplater._extract_macros_from_template(
            f"{{% macro {name}() %}}{{% endmacro %}}", Environment(), {}
        )
    assert len(cache) == 1


def test__templater_jinja_lint_empty():
    """Check that parsing a file which renders to an empty string.

    No exception should be raised, and we should get a single templated element.
    """
    lntr = Linter(dialect="ansi")
    parsed = lntr.parse_string(in_str='{{ "" }}')
    parsed_variant = parsed.parsed_variants[0]
    assert parsed_variant.templated_file.source_str == '{{ "" }}'
    assert parsed_variant.templated_file.templated_str == ""
    # Get the types of the segments
    print(f"Segments: {parsed_variant.tree.raw_segments}")
    seg_types = [seg.get_type() for seg in parsed_variant.tree.raw_segments]
    assert seg_types == ["placeholder", "end_of_file"]


def assert_structure(yaml_loader, path, code_only=True, include_meta=False):
    """Check that a parsed sql file matches the yaml file with the same name."""
    parsed = get_parsed(path + ".sql")
    # Whitespace is important here to test how that's treated
    tpl = parsed.to_tuple(code_only=code_only, show_raw=True, include_meta=include_meta)
    # Check nothing unparsable
    if "unparsable" in parsed.type_set():
        print(parsed.stringify())
        raise ValueError("Input file is unparsable.")
    _, expected = yaml_loader(path + ".yml")
    assert tpl == expected


@pytest.mark.parametrize(
    "subpath,code_only,include_meta",
    [
        # Config Scalar
        ("jinja_a/jinja", True, False),
        # Macros
        ("jinja_b/jinja", False, False),
        # dbt builtins
        ("jinja_c_dbt/dbt_builtins_cross_ref", True, False),
        ("jinja_c_dbt/dbt_builtins_config", True, False),
        ("jinja_c_dbt/dbt_builtins_is_incremental", True, False),
        ("jinja_c_dbt/dbt_builtins_ref", True, False),
        ("jinja_c_dbt/dbt_builtins_source", True, False),
        ("jinja_c_dbt/dbt_builtins_source_hyphen", True, False),
        ("jinja_c_dbt/dbt_builtins_this", True, False),
        ("jinja_c_dbt/dbt_builtins_this_callable", True, False),
        ("jinja_c_dbt/dbt_builtins_var_default", True, False),
        ("jinja_c_dbt/dbt_builtins_test", True, False),
        ("jinja_c_dbt/dbt_builtins_materialization", True, False),
        ("jinja_c_dbt/dbt_builtins_zip", True, False),
        ("jinja_c_dbt/dbt_builtins_zip_strict", True, False),
        ("jinja_c_dbt/dbt_builtins_return", True, False),
        # do directive
        ("jinja_e/jinja", True, False),
        # case sensitivity and python literals
        ("jinja_f/jinja", True, False),
        # Macro loading from a folder
        ("jinja_g_macros/jinja", True, False),
        # Excluding macros
        ("jinja_exclude_macro_path/jinja", True, False),
        # Excluding macros with running from subdirectory
        ("jinja_exclude_macro_path/model_directory/jinja_sub_directory", True, False),
        # jinja raw tag
        ("jinja_h_macros/jinja", True, False),
        ("jinja_i_raw/raw_tag", True, False),
        ("jinja_i_raw/raw_tag_2", True, False),
        # Library Loading from a folder
        ("jinja_j_libraries/jinja", True, False),
        # Priority of macros
        ("jinja_k_config_override_path_macros/jinja", True, False),
        # Placeholders and metas
        ("jinja_l_metas/001", False, True),
        ("jinja_l_metas/002", False, True),
        ("jinja_l_metas/003", False, True),
        ("jinja_l_metas/004", False, True),
        ("jinja_l_metas/005", False, True),
        ("jinja_l_metas/006", False, True),
        ("jinja_l_metas/007", False, True),
        ("jinja_l_metas/008", False, True),
        ("jinja_l_metas/009", False, True),
        ("jinja_l_metas/010", False, True),
        ("jinja_l_metas/011", False, True),
        # Library Loading from a folder when library is module
        ("jinja_m_libraries_module/jinja", True, False),
        ("jinja_n_nested_macros/explicit_import", True, False),
        ("jinja_n_nested_macros/implicit_import", True, False),
        # Test more dbt configurations
        ("jinja_o_config_override_dbt_builtins/override_dbt_builtins", True, False),
        ("jinja_p_disable_dbt_builtins/disable_dbt_builtins", True, False),
        # Load all the macros
        ("jinja_q_multiple_path_macros/jinja", True, False),
        ("jinja_s_filters_in_library/jinja", True, False),
        # Jinja loader search path, without also loading macros into global namespace
        ("jinja_t_loader_search_path/jinja", True, False),
    ],
)
def test__templater_full(subpath, code_only, include_meta, yaml_loader, caplog):
    """Check structure can be parsed from jinja templated files."""
    # Log the templater and lexer throughout this test
    caplog.set_level(logging.DEBUG, logger="sqlfluff.templater")
    caplog.set_level(logging.DEBUG, logger="sqlfluff.lexer")

    assert_structure(
        yaml_loader,
        "test/fixtures/templater/" + subpath,
        code_only=code_only,
        include_meta=include_meta,
    )


def test__templater_jinja_library_path_none_overrides_project_config():
    """A global ``library_path`` override of ``None`` disables project libraries.

    Regression test for GHSA-g4w3-ff5h-3c7q. The documented ``--library-path
    none`` safety flag is converted into an explicit ``None`` override on the
    ``core`` section (mirrored here by ``overrides={"library_path": None}``).
    Previously the templater resolved the effective path with truthiness
    (``config.get("library_path") or config.get_section(...)``), so the falsy
    ``None`` silently fell back to the project-controlled
    ``[sqlfluff:templater:jinja] library_path`` — importing and executing
    attacker-supplied Python despite the flag. The override must win and
    disable library loading entirely.
    """
    templater = JinjaTemplater()
    fixture = "test/fixtures/templater/jinja_j_libraries"

    # Positive control: without any override, the project library loads.
    config = FluffConfig.from_path(fixture, overrides={"dialect": "ansi"})
    libraries = templater._extract_libraries_from_config(config)
    assert "foo" in libraries
    assert "bar" in libraries

    # An explicit ``None`` override (as produced by ``--library-path none``)
    # must take precedence over the project value and load nothing.
    disabled_config = FluffConfig.from_path(
        fixture, overrides={"dialect": "ansi", "library_path": None}
    )
    assert templater._extract_libraries_from_config(disabled_config) == {}


def test__templater_jinja_block_matching(caplog):
    """Test the block UUID matching works with a complicated case."""
    caplog.set_level(logging.DEBUG, logger="sqlfluff.lexer")
    path = "test/fixtures/templater/jinja_l_metas/002.sql"
    # Parse the file.
    parsed = get_parsed(path)
    # We only care about the template elements
    template_segments = [
        seg
        for seg in parsed.raw_segments
        if seg.is_type("template_loop")
        or (
            seg.is_type("placeholder")
            and seg.block_type in ("block_start", "block_end", "block_mid")
        )
    ]

    # Group them together by block UUID
    assert all(seg.block_uuid for seg in template_segments), (
        "All templated segments should have a block uuid!"
    )
    grouped = defaultdict(list)
    for seg in template_segments:
        grouped[seg.block_uuid].append(seg.pos_marker.working_loc)

    print(grouped)

    # Now the matching block IDs should be found at the following positions.
    # NOTE: These are working locations in the rendered file.
    groups = {
        "for actions clause 1": [(6, 5), (9, 5), (12, 5), (15, 5)],
        "for actions clause 2": [(17, 5), (21, 5), (29, 5), (37, 5)],
        # NOTE: all the if loop clauses are grouped together.
        "if loop.first": [
            (18, 9),
            (20, 9),
            (20, 9),
            (22, 9),
            (22, 9),
            (28, 9),
            (30, 9),
            (30, 9),
            (36, 9),
        ],
    }

    # Check all are accounted for:
    for clause in groups.keys():
        for block_uuid, locations in grouped.items():
            if groups[clause] == locations:
                print(f"Found {clause}, locations with UUID: {block_uuid}")
                break
        else:
            raise ValueError(f"Couldn't find appropriate grouping of blocks: {clause}")


class DerivedJinjaAnalyzer(JinjaAnalyzer):
    """An analyzer that includes some custom Jinja tags.

    This is used for tests that show the analyzer can be extended for custom plugin
    templaters that support custom tags.
    """

    @classmethod
    def _get_tag_configuration(cls, tag: str) -> JinjaTagConfiguration:
        tag_map = {
            "up": JinjaTagConfiguration(
                block_type="block_start",
                block_tracking=True,
            ),
            "down": JinjaTagConfiguration(
                block_type="block_mid",
                block_tracking=True,
            ),
            "end": JinjaTagConfiguration(
                block_type="block_end",
                block_tracking=True,
            ),
        }
        return tag_map.get(tag, super()._get_tag_configuration(tag))


@pytest.mark.parametrize(
    "test,result,analyzer_class",
    [
        ("", [], JinjaAnalyzer),
        ("foo", [("foo", "literal", 0)], JinjaAnalyzer),
        (
            "foo {{bar}} z ",
            [
                ("foo ", "literal", 0),
                ("{{bar}}", "templated", 4),
                (" z ", "literal", 11),
            ],
            JinjaAnalyzer,
        ),
        (
            (
                "SELECT {# A comment #} {{field}} {% for i in [1, 3]%}, "
                "fld_{{i}}{% endfor %} FROM my_schema.{{my_table}} "
            ),
            [
                ("SELECT ", "literal", 0),
                ("{# A comment #}", "comment", 7),
                (" ", "literal", 22),
                ("{{field}}", "templated", 23),
                (" ", "literal", 32),
                ("{% for i in [1, 3]%}", "block_start", 33, 1, "for"),
                (", fld_", "literal", 53, 1),
                ("{{i}}", "templated", 59, 1),
                ("{% endfor %}", "block_end", 64, 1, "endfor"),
                (" FROM my_schema.", "literal", 76, 2),
                ("{{my_table}}", "templated", 92, 2),
                (" ", "literal", 104, 2),
            ],
            JinjaAnalyzer,
        ),
        (
            "{% set thing %}FOO{% endset %} BAR",
            [
                ("{% set thing %}", "block_start", 0, 1, "set"),
                ("FOO", "literal", 15, 1),
                ("{% endset %}", "block_end", 18, 1, "endset"),
                (" BAR", "literal", 30, 2),
            ],
            JinjaAnalyzer,
        ),
        (
            # Tests Jinja "block assignment" syntax. Also tests the use of
            # template substitution within the block: {{ "dev" }}.
            """{% set my_query %}
select 1 from foobarfoobarfoobarfoobar_{{ "dev" }}
{% endset %}
{{ my_query }}
""",
            [
                ("{% set my_query %}", "block_start", 0, 1, "set"),
                ("\nselect 1 from foobarfoobarfoobarfoobar_", "literal", 18, 1),
                ('{{ "dev" }}', "templated", 58, 1),
                ("\n", "literal", 69, 1),
                ("{% endset %}", "block_end", 70, 1, "endset"),
                ("\n", "literal", 82, 2),
                ("{{ my_query }}", "templated", 83, 2),
                ("\n", "literal", 97, 2),
            ],
            JinjaAnalyzer,
        ),
        # Tests for jinja blocks that consume whitespace.
        (
            """SELECT 1 FROM {%+if true-%} {{ref('foo')}} {%-endif%}""",
            [
                ("SELECT 1 FROM ", "literal", 0),
                ("{%+if true-%}", "block_start", 14, 1, "if"),
                (" ", "literal", 27, 1),
                ("{{ref('foo')}}", "templated", 28, 1),
                (" ", "literal", 42, 1),
                ("{%-endif%}", "block_end", 43, 1, "endif"),
            ],
            JinjaAnalyzer,
        ),
        (
            """{% for item in some_list -%}
    SELECT *
    FROM some_table
{{ "UNION ALL\n" if not loop.last }}
{%- endfor %}""",
            [
                ("{% for item in some_list -%}", "block_start", 0, 1, "for"),
                # This gets consumed in the templated file, but it's still here.
                ("\n    ", "literal", 28, 1),
                ("SELECT *\n    FROM some_table\n", "literal", 33, 1),
                ('{{ "UNION ALL\n" if not loop.last }}', "templated", 62, 1),
                ("\n", "literal", 97, 1),
                ("{%- endfor %}", "block_end", 98, 1, "endfor"),
            ],
            JinjaAnalyzer,
        ),
        (
            JINJA_MACRO_CALL_SQL,
            [
                ("{% macro render_name(title) %}", "block_start", 0, 1, "macro"),
                ("\n  '", "literal", 30, 1),
                ("{{ title }}", "templated", 34, 1),
                (". foo' as ", "literal", 45, 1),
                ("{{ caller() }}", "templated", 55, 1),
                ("\n", "literal", 69, 1),
                ("{% endmacro %}", "block_end", 70, 1, "endmacro"),
                ("\nSELECT\n    ", "literal", 84, 2),
                ("{% call render_name('Sir') %}", "block_start", 96, 3, "call"),
                ("\n        bar\n    ", "literal", 125, 3),
                ("{% endcall %}", "block_end", 142, 3, "endcall"),
                ("\nFROM baz\n", "literal", 155, 4),
            ],
            JinjaAnalyzer,
        ),
        (
            # Test of tag heuristics in the default _get_tag_configuration
            """{% randomtagstart %}
    SELECT 1;
{% elphony %}
    SELECT 2;
{% endsomethingweird %}""",
            [
                ("{% randomtagstart %}", "block_start", 0, 1, "randomtagstart"),
                ("\n    SELECT 1;\n", "literal", 20, 1),
                ("{% elphony %}", "block_mid", 35, 1, "elphony"),
                ("\n    SELECT 2;\n", "literal", 48, 1),
                ("{% endsomethingweird %}", "block_end", 63, 1, "endsomethingweird"),
            ],
            JinjaAnalyzer,
        ),
        (
            # Basic test with a derived JinjaAnalyzer that supports some custom tags
            """{% up 'create table xyz' %}
    CREATE TABLE xyz (id int);
{% down %}
    DROP TABLE xyz;
{% end %}""",
            [
                ("{% up 'create table xyz' %}", "block_start", 0, 1, "up"),
                ("\n    CREATE TABLE xyz (id int);\n", "literal", 27, 1),
                ("{% down %}", "block_mid", 59, 1, "down"),
                ("\n    DROP TABLE xyz;\n", "literal", 69, 1),
                ("{% end %}", "block_end", 90, 1, "end"),
            ],
            DerivedJinjaAnalyzer,
        ),
    ],
)
def test__templater_jinja_slice_template(test, result, analyzer_class):
    """Test _slice_template."""
    templater = JinjaTemplater()
    env, _, render_func = templater.construct_render_func()

    analyzer = analyzer_class(test, env)
    analyzer.analyze(render_func=render_func)
    resp = analyzer.raw_sliced
    # check contiguous (unless there's a comment in it)
    if "{#" not in test:
        assert "".join(elem.raw for elem in resp) == test
        # check indices
        idx = 0
        for raw_slice in resp:
            assert raw_slice.source_idx == idx
            idx += len(raw_slice.raw)
    # Check total result
    assert resp == [RawFileSlice(*args) for args in result]


class DBMigrationExtension(Extension):
    """Example of a hypothetical custom Jinja extension.

    This extension might ostensibly be used to represent up/down database migrations.
    """

    tags = {"up"}

    def parse(self, parser: Parser) -> Union[Node, list[Node]]:
        """Parse the up/down blocks."""
        # {% up 'migration name' %}
        next(parser.stream)  # skip the "up" token
        parser.parse_expression()  # skip the name of this migration
        up_body = parser.parse_statements(("name:down",))
        # {% down %}
        next(parser.stream)  # skip the "down" token
        down_body = parser.parse_statements(("name:end",))
        # {% end %}
        next(parser.stream)

        # This is just a test, so output the blocks verbatim one after the other:
        return [nodes.Scope(up_body), nodes.Scope(down_body)]


class DerivedJinjaTemplater(JinjaTemplater):
    """A templater that includes some custom Jinja tags.

    This is used for tests that show the templater can be extended for custom plugin
    templaters that support custom tags.
    """

    name = "derivedtemplater"

    def _get_jinja_env(self, config=None):
        env = super()._get_jinja_env(config)
        env.add_extension(DBMigrationExtension)
        return env

    def _get_jinja_analyzer(self, raw_str: str, env: Environment) -> JinjaAnalyzer:
        return DerivedJinjaAnalyzer(raw_str, env)


def _statement(*args, **kwargs):
    # NOTE: The standard dbt statement() call returns nothing.
    return ""


def _load_result(*args, **kwargs):
    return "_load_result"


@pytest.mark.parametrize(
    "raw_file,override_context,result,templater_class",
    [
        ("", None, [], JinjaTemplater),
        (
            "foo",
            None,
            [("literal", slice(0, 3, None), slice(0, 3, None))],
            JinjaTemplater,
        ),
        # Example with no loops
        (
            "SELECT {{blah}}, boo {# comment #} from something",
            dict(blah="foobar"),
            [
                ("literal", slice(0, 7, None), slice(0, 7, None)),
                ("templated", slice(7, 15, None), slice(7, 13, None)),
                ("literal", slice(15, 21, None), slice(13, 19, None)),
                ("comment", slice(21, 34, None), slice(19, 19, None)),
                ("literal", slice(34, 49, None), slice(19, 34, None)),
            ],
            JinjaTemplater,
        ),
        # Example with loops
        (
            (
                "SELECT {# A comment #} {{field}} {% for i in [1, 3, 7]%}, "
                "fld_{{i}}_x{% endfor %} FROM my_schema.{{my_table}} "
            ),
            dict(field="foobar", my_table="barfoo"),
            [
                ("literal", slice(0, 7, None), slice(0, 7, None)),
                ("comment", slice(7, 22, None), slice(7, 7, None)),
                ("literal", slice(22, 23, None), slice(7, 8, None)),
                ("templated", slice(23, 32, None), slice(8, 14, None)),
                ("literal", slice(32, 33, None), slice(14, 15, None)),
                ("block_start", slice(33, 56, None), slice(15, 15, None)),
                ("literal", slice(56, 62, None), slice(15, 21, None)),
                ("templated", slice(62, 67, None), slice(21, 22, None)),
                ("literal", slice(67, 69, None), slice(22, 24, None)),
                ("block_end", slice(69, 81, None), slice(24, 24, None)),
                ("literal", slice(56, 62, None), slice(24, 30, None)),
                ("templated", slice(62, 67, None), slice(30, 31, None)),
                ("literal", slice(67, 69, None), slice(31, 33, None)),
                ("block_end", slice(69, 81, None), slice(33, 33, None)),
                ("literal", slice(56, 62, None), slice(33, 39, None)),
                ("templated", slice(62, 67, None), slice(39, 40, None)),
                ("literal", slice(67, 69, None), slice(40, 42, None)),
                ("block_end", slice(69, 81, None), slice(42, 42, None)),
                ("literal", slice(81, 97, None), slice(42, 58, None)),
                ("templated", slice(97, 109, None), slice(58, 64, None)),
                ("literal", slice(109, 110, None), slice(64, 65, None)),
            ],
            JinjaTemplater,
        ),
        # Example with loops (and utilising the end slice code)
        (
            (
                "SELECT {# A comment #} {{field}} {% for i in [1, 3, 7]%}, "
                "fld_{{i}}{% endfor %} FROM my_schema.{{my_table}} "
            ),
            dict(field="foobar", my_table="barfoo"),
            [
                ("literal", slice(0, 7, None), slice(0, 7, None)),
                ("comment", slice(7, 22, None), slice(7, 7, None)),
                ("literal", slice(22, 23, None), slice(7, 8, None)),
                ("templated", slice(23, 32, None), slice(8, 14, None)),
                ("literal", slice(32, 33, None), slice(14, 15, None)),
                ("block_start", slice(33, 56, None), slice(15, 15, None)),
                ("literal", slice(56, 62, None), slice(15, 21, None)),
                ("templated", slice(62, 67, None), slice(21, 22, None)),
                ("block_end", slice(67, 79, None), slice(22, 22, None)),
                ("literal", slice(56, 62, None), slice(22, 28, None)),
                ("templated", slice(62, 67, None), slice(28, 29, None)),
                ("block_end", slice(67, 79, None), slice(29, 29, None)),
                ("literal", slice(56, 62, None), slice(29, 35, None)),
                ("templated", slice(62, 67, None), slice(35, 36, None)),
                ("block_end", slice(67, 79, None), slice(36, 36, None)),
                ("literal", slice(79, 95, None), slice(36, 52, None)),
                ("templated", slice(95, 107, None), slice(52, 58, None)),
                ("literal", slice(107, 108, None), slice(58, 59, None)),
            ],
            JinjaTemplater,
        ),
        # Test a trailing split, and some variables which don't refer anything.
        (
            "{{ config(materialized='view') }}\n\nSELECT 1 FROM {{ source('finance', "
            "'reconciled_cash_facts') }}\n\n",
            dict(
                config=lambda *args, **kwargs: "",
                source=lambda *args, **kwargs: "finance_reconciled_cash_facts",
            ),
            [
                ("templated", slice(0, 33, None), slice(0, 0, None)),
                ("literal", slice(33, 49, None), slice(0, 16, None)),
                ("templated", slice(49, 97, None), slice(16, 45, None)),
                ("literal", slice(97, 99, None), slice(45, 47, None)),
            ],
            JinjaTemplater,
        ),
        # Test splitting with a loop.
        (
            "SELECT\n    "
            "{% for i in [1, 2, 3] %}\n        , "
            "c_{{i}}+42 AS the_meaning_of_li{{ 'f' * i }}\n    "
            "{% endfor %}\n"
            "FROM my_table",
            None,
            [
                ("literal", slice(0, 11, None), slice(0, 11, None)),
                ("block_start", slice(11, 35, None), slice(11, 11, None)),
                ("literal", slice(35, 48, None), slice(11, 24, None)),
                ("templated", slice(48, 53, None), slice(24, 25, None)),
                ("literal", slice(53, 77, None), slice(25, 49, None)),
                ("templated", slice(77, 90, None), slice(49, 50, None)),
                ("literal", slice(90, 95, None), slice(50, 55, None)),
                ("block_end", slice(95, 107, None), slice(55, 55, None)),
                ("literal", slice(35, 48, None), slice(55, 68, None)),
                ("templated", slice(48, 53, None), slice(68, 69, None)),
                ("literal", slice(53, 77, None), slice(69, 93, None)),
                ("templated", slice(77, 90, None), slice(93, 95, None)),
                ("literal", slice(90, 95, None), slice(95, 100, None)),
                ("block_end", slice(95, 107, None), slice(100, 100, None)),
                ("literal", slice(35, 48, None), slice(100, 113, None)),
                ("templated", slice(48, 53, None), slice(113, 114, None)),
                ("literal", slice(53, 77, None), slice(114, 138, None)),
                ("templated", slice(77, 90, None), slice(138, 141, None)),
                ("literal", slice(90, 95, None), slice(141, 146, None)),
                ("block_end", slice(95, 107, None), slice(146, 146, None)),
                ("literal", slice(107, 121, None), slice(146, 160, None)),
            ],
            JinjaTemplater,
        ),
        # Test an example where a block is removed entirely.
        (
            "{% set thing %}FOO{% endset %} SELECT 1",
            None,
            [
                ("block_start", slice(0, 15, None), slice(0, 0, None)),
                ("literal", slice(15, 18, None), slice(0, 0, None)),
                ("block_end", slice(18, 30, None), slice(0, 0, None)),
                ("literal", slice(30, 39, None), slice(0, 9, None)),
            ],
            JinjaTemplater,
        ),
        (
            # Tests Jinja "include" directive.
            """{% include 'subdir/include_comment.sql' %}

SELECT 1
""",
            None,
            [
                ("templated", slice(0, 42, None), slice(0, 18, None)),
                ("literal", slice(42, 53, None), slice(18, 29, None)),
            ],
            JinjaTemplater,
        ),
        (
            # Tests Jinja "import" directive.
            """{% import 'echo.sql' as echo %}

SELECT 1
""",
            None,
            [
                ("templated", slice(0, 31, None), slice(0, 0, None)),
                ("literal", slice(31, 42, None), slice(0, 11, None)),
            ],
            JinjaTemplater,
        ),
        (
            # Tests Jinja "from import" directive..
            """{% from 'echo.sql' import echo %}
{% from 'echoecho.sql' import echoecho %}

SELECT
    {{ echo("foo") }},
    {{ echoecho("bar") }}
""",
            None,
            [
                ("templated", slice(0, 33, None), slice(0, 0, None)),
                ("literal", slice(33, 34, None), slice(0, 1, None)),
                ("templated", slice(34, 75, None), slice(1, 1, None)),
                ("literal", slice(75, 88, None), slice(1, 14, None)),
                ("templated", slice(88, 105, None), slice(14, 19, None)),
                ("literal", slice(105, 111, None), slice(19, 25, None)),
                ("templated", slice(111, 132, None), slice(25, 34, None)),
                ("literal", slice(132, 133, None), slice(34, 35, None)),
            ],
            JinjaTemplater,
        ),
        (
            # Tests Jinja "do" directive. Should be treated as a
            # templated instead of block - issue 4603.
            """{% do true %}

{% if true %}
    select 1
{% endif %}""",
            None,
            [
                ("templated", slice(0, 13, None), slice(0, 0, None)),
                ("literal", slice(13, 15, None), slice(0, 2, None)),
                ("block_start", slice(15, 28, None), slice(2, 2, None)),
                ("literal", slice(28, 42, None), slice(2, 16, None)),
                ("block_end", slice(42, 53, None), slice(16, 16, None)),
            ],
            JinjaTemplater,
        ),
        (
            # Tests issue 2541, a bug where the {%- endfor %} was causing
            # IndexError: list index out of range.
            """{% for x in ['A', 'B'] %}
    {% if x != 'A' %}
    SELECT 'E'
    {% endif %}
{%- endfor %}
""",
            None,
            [
                ("block_start", slice(0, 25, None), slice(0, 0, None)),
                ("literal", slice(25, 30, None), slice(0, 5, None)),
                ("block_start", slice(30, 47, None), slice(5, 5, None)),
                ("block_end", slice(67, 78, None), slice(5, 5, None)),
                ("literal", slice(78, 79, None), slice(5, 5, None)),
                ("block_end", slice(79, 92, None), slice(5, 5, None)),
                ("literal", slice(25, 30, None), slice(5, 10, None)),
                ("block_start", slice(30, 47, None), slice(10, 10, None)),
                ("literal", slice(47, 67, None), slice(10, 30, None)),
                ("block_end", slice(67, 78, None), slice(30, 30, None)),
                ("literal", slice(78, 79, None), slice(30, 30, None)),
                ("block_end", slice(79, 92, None), slice(30, 30, None)),
                ("literal", slice(92, 93, None), slice(30, 31, None)),
            ],
            JinjaTemplater,
        ),
        (
            # Similar to the test above for issue 2541, but it's even trickier:
            # whitespace control everywhere and NO NEWLINES or other characters
            # between Jinja segments. In order to get a thorough-enough trace,
            # JinjaTracer has to build the alternate template with whitespace
            # control removed, as this increases the amount of trace output.
            "{%- for x in ['A', 'B'] -%}"
            "{%- if x == 'B' -%}"
            "SELECT 'B';"
            "{%- endif -%}"
            "{%- if x == 'A' -%}"
            "SELECT 'A';"
            "{%- endif -%}"
            "{%- endfor -%}",
            None,
            [
                ("block_start", slice(0, 27, None), slice(0, 0, None)),
                ("block_start", slice(27, 46, None), slice(0, 0, None)),
                ("block_end", slice(57, 70, None), slice(0, 0, None)),
                ("block_start", slice(70, 89, None), slice(0, 0, None)),
                ("literal", slice(89, 100, None), slice(0, 11, None)),
                ("block_end", slice(100, 113, None), slice(11, 11, None)),
                ("block_end", slice(113, 127, None), slice(11, 11, None)),
                ("block_start", slice(27, 46, None), slice(11, 11, None)),
                ("literal", slice(46, 57, None), slice(11, 22, None)),
                ("block_end", slice(57, 70, None), slice(22, 22, None)),
                ("block_start", slice(70, 89, None), slice(22, 22, None)),
                ("block_end", slice(100, 113, None), slice(22, 22, None)),
                ("block_end", slice(113, 127, None), slice(22, 22, None)),
            ],
            JinjaTemplater,
        ),
        (
            # Test for issue 2786. Also lots of whitespace control. In this
            # case, removing whitespace control alone wasn't enough. In order
            # to get a good trace, JinjaTracer had to be updated so the
            # alternate template included output for the discarded whitespace.
            """select
    id,
    {%- for features in ["value4", "value5"] %}
        {%- if features in ["value7"] %}
            {{features}}
            {%- if not loop.last -%},{% endif %}
        {%- else -%}
            {{features}}
            {%- if not loop.last -%},{% endif %}
        {%- endif -%}
    {%- endfor %}
from my_table
""",
            None,
            [
                ("literal", slice(0, 14, None), slice(0, 14, None)),
                ("literal", slice(14, 19, None), slice(14, 14, None)),
                ("block_start", slice(19, 62, None), slice(14, 14, None)),
                ("literal", slice(62, 71, None), slice(14, 14, None)),
                ("block_start", slice(71, 103, None), slice(14, 14, None)),
                ("block_mid", slice(186, 198, None), slice(14, 14, None)),
                ("literal", slice(198, 211, None), slice(14, 14, None)),
                ("templated", slice(211, 223, None), slice(14, 20, None)),
                ("literal", slice(223, 236, None), slice(20, 20, None)),
                ("block_start", slice(236, 260, None), slice(20, 20, None)),
                ("literal", slice(260, 261, None), slice(20, 21, None)),
                ("block_end", slice(261, 272, None), slice(21, 21, None)),
                ("literal", slice(272, 281, None), slice(21, 21, None)),
                ("block_end", slice(281, 294, None), slice(21, 21, None)),
                ("literal", slice(294, 299, None), slice(21, 21, None)),
                ("block_end", slice(299, 312, None), slice(21, 21, None)),
                ("literal", slice(62, 71, None), slice(21, 21, None)),
                ("block_start", slice(71, 103, None), slice(21, 21, None)),
                ("block_mid", slice(186, 198, None), slice(21, 21, None)),
                ("literal", slice(198, 211, None), slice(21, 21, None)),
                ("templated", slice(211, 223, None), slice(21, 27, None)),
                ("literal", slice(223, 236, None), slice(27, 27, None)),
                ("block_start", slice(236, 260, None), slice(27, 27, None)),
                ("block_end", slice(261, 272, None), slice(27, 27, None)),
                ("literal", slice(272, 281, None), slice(27, 27, None)),
                ("block_end", slice(281, 294, None), slice(27, 27, None)),
                ("literal", slice(294, 299, None), slice(27, 27, None)),
                ("block_end", slice(299, 312, None), slice(27, 27, None)),
                ("literal", slice(312, 327, None), slice(27, 42, None)),
            ],
            JinjaTemplater,
        ),
        (
            # Test for issue 2835. There's no space between "col" and "=".
            # Also tests for issue 3750 that self contained set statements
            # are parsed as "templated" and not "block_start".
            """{% set col= "col1" %}
SELECT {{ col }}
""",
            None,
            [
                ("templated", slice(0, 21, None), slice(0, 0, None)),
                ("literal", slice(21, 29, None), slice(0, 8, None)),
                ("templated", slice(29, 38, None), slice(8, 12, None)),
                ("literal", slice(38, 39, None), slice(12, 13, None)),
            ],
            JinjaTemplater,
        ),
        (
            # Another test for issue 2835. The {% for %} loop inside the
            # {% set %} caused JinjaTracer to think the {% set %} ended
            # at the {% endfor %}
            """{% set some_part_of_the_query %}
    {% for col in ["col1"] %}
    {{col}}
    {% endfor %}
{% endset %}

SELECT {{some_part_of_the_query}}
FROM SOME_TABLE
""",
            None,
            [
                ("block_start", slice(0, 32, None), slice(0, 0, None)),
                ("literal", slice(32, 37, None), slice(0, 0, None)),
                ("block_start", slice(37, 62, None), slice(0, 0, None)),
                ("literal", slice(62, 67, None), slice(0, 0, None)),
                ("templated", slice(67, 74, None), slice(0, 0, None)),
                ("literal", slice(74, 79, None), slice(0, 0, None)),
                ("block_end", slice(79, 91, None), slice(0, 0, None)),
                ("literal", slice(91, 92, None), slice(0, 0, None)),
                ("block_end", slice(92, 104, None), slice(0, 0, None)),
                ("literal", slice(104, 113, None), slice(0, 9, None)),
                ("templated", slice(113, 139, None), slice(9, 29, None)),
                ("literal", slice(139, 156, None), slice(29, 46, None)),
            ],
            JinjaTemplater,
        ),
        (
            # Third test for issue 2835. This was the original SQL provided in
            # the issue report.
            # Also tests for issue 3750 that self contained set statements
            # are parsed as "templated" and not "block_start".
            """{% set whitelisted= [
    {'name': 'COL_1'},
    {'name': 'COL_2'},
    {'name': 'COL_3'}
] %}

{% set some_part_of_the_query %}
    {% for col in whitelisted %}
    {{col.name}}{{ ", " if not loop.last }}
    {% endfor %}
{% endset %}

SELECT {{some_part_of_the_query}}
FROM SOME_TABLE
""",
            None,
            [
                ("templated", slice(0, 94, None), slice(0, 0, None)),
                ("literal", slice(94, 96, None), slice(0, 2, None)),
                ("block_start", slice(96, 128, None), slice(2, 2, None)),
                ("literal", slice(128, 133, None), slice(2, 2, None)),
                ("block_start", slice(133, 161, None), slice(2, 2, None)),
                ("literal", slice(161, 166, None), slice(2, 2, None)),
                ("templated", slice(166, 178, None), slice(2, 2, None)),
                ("templated", slice(178, 205, None), slice(2, 2, None)),
                ("literal", slice(205, 210, None), slice(2, 2, None)),
                ("block_end", slice(210, 222, None), slice(2, 2, None)),
                ("literal", slice(222, 223, None), slice(2, 2, None)),
                ("block_end", slice(223, 235, None), slice(2, 2, None)),
                ("literal", slice(235, 244, None), slice(2, 11, None)),
                ("templated", slice(244, 270, None), slice(11, 66, None)),
                ("literal", slice(270, 287, None), slice(66, 83, None)),
            ],
            JinjaTemplater,
        ),
        (
            # Test for issue 2822: Handle slicing when there's no newline after
            # the Jinja block end.
            "{% if true %}\nSELECT 1 + 1\n{%- endif %}",
            None,
            [
                ("block_start", slice(0, 13, None), slice(0, 0, None)),
                ("literal", slice(13, 26, None), slice(0, 13, None)),
                ("literal", slice(26, 27, None), slice(13, 13, None)),
                ("block_end", slice(27, 39, None), slice(13, 13, None)),
            ],
            JinjaTemplater,
        ),
        (
            # Test for issue 3434: Handle {% block %}.
            "SELECT {% block table_name %}block_contents{% endblock %} "
            "FROM {{ self.table_name() }}\n",
            None,
            [
                ("literal", slice(0, 7, None), slice(0, 7, None)),
                ("literal", slice(29, 43, None), slice(7, 21, None)),
                ("block_start", slice(7, 29, None), slice(21, 21, None)),
                ("literal", slice(29, 43, None), slice(21, 21, None)),
                ("block_end", slice(43, 57, None), slice(21, 21, None)),
                ("literal", slice(57, 63, None), slice(21, 27, None)),
                ("templated", slice(63, 86, None), slice(27, 27, None)),
                ("literal", slice(29, 43, None), slice(27, 41, None)),
                ("literal", slice(86, 87, None), slice(41, 42, None)),
            ],
            JinjaTemplater,
        ),
        (
            # Another test for issue 3434: Similar to the first, but uses
            # the block inside a loop.
            """{% block table_name %}block_contents{% endblock %}
SELECT
{% for j in [4, 5, 6] %}
FROM {{ j }}{{ self.table_name() }}
{% endfor %}
""",
            None,
            [
                ("literal", slice(22, 36, None), slice(0, 14, None)),
                ("block_start", slice(0, 22, None), slice(14, 14, None)),
                ("literal", slice(22, 36, None), slice(14, 14, None)),
                ("block_end", slice(36, 50, None), slice(14, 14, None)),
                ("literal", slice(50, 58, None), slice(14, 22, None)),
                ("block_start", slice(58, 82, None), slice(22, 22, None)),
                ("literal", slice(82, 88, None), slice(22, 28, None)),
                ("templated", slice(88, 95, None), slice(28, 29, None)),
                ("templated", slice(95, 118, None), slice(29, 29, None)),
                ("literal", slice(22, 36, None), slice(29, 43, None)),
                ("literal", slice(118, 119, None), slice(43, 44, None)),
                ("block_end", slice(119, 131, None), slice(44, 44, None)),
                ("literal", slice(82, 88, None), slice(44, 50, None)),
                ("templated", slice(88, 95, None), slice(50, 51, None)),
                ("templated", slice(95, 118, None), slice(51, 51, None)),
                ("literal", slice(22, 36, None), slice(51, 65, None)),
                ("literal", slice(118, 119, None), slice(65, 66, None)),
                ("block_end", slice(119, 131, None), slice(66, 66, None)),
                ("literal", slice(82, 88, None), slice(66, 72, None)),
                ("templated", slice(88, 95, None), slice(72, 73, None)),
                ("templated", slice(95, 118, None), slice(73, 73, None)),
                ("literal", slice(22, 36, None), slice(73, 87, None)),
                ("literal", slice(118, 119, None), slice(87, 88, None)),
                ("block_end", slice(119, 131, None), slice(88, 88, None)),
                ("literal", slice(131, 132, None), slice(88, 89, None)),
            ],
            JinjaTemplater,
        ),
        (
            "{{ statement('variables', fetch_result=true) }}\n",
            dict(
                statement=_statement,
                load_result=_load_result,
            ),
            [
                ("templated", slice(0, 47, None), slice(0, 0, None)),
                ("literal", slice(47, 48, None), slice(0, 1, None)),
            ],
            JinjaTemplater,
        ),
        (
            "{% call statement('variables', fetch_result=true) %}\n"
            "select 1 as test\n"
            "{% endcall %}\n"
            "select 2 as foo\n",
            dict(
                statement=_statement,
                load_result=_load_result,
            ),
            [
                ("block_start", slice(0, 52, None), slice(0, 0, None)),
                ("literal", slice(52, 70, None), slice(0, 0, None)),
                ("block_end", slice(70, 83, None), slice(0, 0, None)),
                ("literal", slice(83, 100, None), slice(0, 17, None)),
            ],
            JinjaTemplater,
        ),
        (
            JINJA_MACRO_CALL_SQL,
            None,
            [
                # First all of this is the call block.
                ("block_start", slice(0, 30, None), slice(0, 0, None)),
                ("literal", slice(30, 34, None), slice(0, 0, None)),
                ("templated", slice(34, 45, None), slice(0, 0, None)),
                ("literal", slice(45, 55, None), slice(0, 0, None)),
                ("templated", slice(55, 69, None), slice(0, 0, None)),
                ("literal", slice(69, 70, None), slice(0, 0, None)),
                ("block_end", slice(70, 84, None), slice(0, 0, None)),
                # Then the actual query.
                ("literal", slice(84, 96, None), slice(0, 12, None)),
                # The block_start (call) contains the actual content.
                ("block_start", slice(96, 125, None), slice(12, 47, None)),
                # The middle and end of the call, have zero length in the template
                ("literal", slice(125, 142, None), slice(47, 47, None)),
                ("block_end", slice(142, 155, None), slice(47, 47, None)),
                ("literal", slice(155, 165, None), slice(47, 57, None)),
            ],
            JinjaTemplater,
        ),
        (
            # Simple test of a derived templater with custom tags
            """{% up 'create table xyz' %}
    CREATE TABLE xyz (id int);
{% down %}
    DROP TABLE xyz;
{% end %}""",
            None,
            [
                ("block_start", slice(0, 27, None), slice(0, 0, None)),
                ("literal", slice(27, 59, None), slice(0, 32, None)),
                ("block_mid", slice(59, 69, None), slice(32, 32, None)),
                ("literal", slice(69, 90, None), slice(32, 53, None)),
                ("block_end", slice(90, 99, None), slice(53, 53, None)),
            ],
            DerivedJinjaTemplater,
        ),
        (
            # test for issue 6121: The first rendered element
            # inside the loop is far from the start position of the loop.
            """
{% for i in range(2) %}{% set a = 0 %}{% set b = 0 %}{% set c = 0 %}
SELECT 1;
{% endfor %}
""",
            None,
            [
                ("literal", slice(0, 1, None), slice(0, 1, None)),
                ("block_start", slice(1, 24, None), slice(1, 1, None)),
                ("templated", slice(24, 39, None), slice(1, 1, None)),
                ("templated", slice(39, 54, None), slice(1, 1, None)),
                ("templated", slice(54, 69, None), slice(1, 1, None)),
                ("literal", slice(69, 80, None), slice(1, 12, None)),
                ("block_end", slice(80, 92, None), slice(12, 12, None)),
                ("templated", slice(24, 39, None), slice(12, 12, None)),
                ("templated", slice(39, 54, None), slice(12, 12, None)),
                ("templated", slice(54, 69, None), slice(12, 12, None)),
                ("literal", slice(69, 80, None), slice(12, 23, None)),
                ("block_end", slice(80, 92, None), slice(23, 23, None)),
                ("literal", slice(92, 93, None), slice(23, 24, None)),
            ],
            JinjaTemplater,
        ),
    ],
)
def test__templater_jinja_slice_file(
    raw_file, override_context, result, templater_class, caplog
):
    """Test slice_file."""
    templater = templater_class(override_context=override_context)
    _, _, render_func = templater.construct_render_func(
        config=FluffConfig.from_path(
            "test/fixtures/templater/jinja_slice_template_macros"
        )
    )

    with caplog.at_level(logging.DEBUG, logger="sqlfluff.templater"):
        raw_sliced, sliced_file, templated_str = templater.slice_file(
            raw_file, render_func=render_func
        )
    # Create a TemplatedFile from the results. This runs some useful sanity
    # checks.
    _ = TemplatedFile(raw_file, "<<DUMMY>>", templated_str, sliced_file, raw_sliced)
    # Check contiguous on the TEMPLATED VERSION
    print(sliced_file)
    prev_slice = None
    for elem in sliced_file:
        print(elem)
        if prev_slice:
            assert elem[2].start == prev_slice.stop
        prev_slice = elem[2]
    # Check that all literal segments have a raw slice
    for elem in sliced_file:
        if elem[0] == "literal":
            assert elem[1] is not None
    # check result
    actual = [
        (
            templated_file_slice.slice_type,
            templated_file_slice.source_slice,
            templated_file_slice.templated_slice,
        )
        for templated_file_slice in sliced_file
    ]
    assert actual == result


def test__templater_jinja_large_file_check():
    """Test large file skipping.

    The check is separately called on each .process() method
    so it makes sense to test a few templaters.
    """
    # First check we can process the file normally without specific config.
    # i.e. check the defaults work and the default is high.
    JinjaTemplater().process(
        in_str="SELECT 1",
        fname="<string>",
        config=FluffConfig(overrides={"dialect": "ansi"}),
    )
    # Second check setting the value low disables the check
    JinjaTemplater().process(
        in_str="SELECT 1",
        fname="<string>",
        config=FluffConfig(
            overrides={"dialect": "ansi", "large_file_skip_char_limit": 0}
        ),
    )
    # Finally check we raise a skip exception when config is set low.
    with pytest.raises(SQLFluffSkipFile) as excinfo:
        JinjaTemplater().process(
            in_str="SELECT 1",
            fname="<string>",
            config=FluffConfig(
                overrides={"dialect": "ansi", "large_file_skip_char_limit": 2},
            ),
        )

    assert "Length of file" in str(excinfo.value)


@pytest.mark.parametrize(
    "in_str, ignore, expected_violation",
    [
        (
            """WITH a AS ({{  b(c=d, e=f) }}) SELECT * FROM final""",
            "",
            SQLTemplaterError("Undefined jinja template variable: 'b'"),
        ),
        ("""WITH a AS ({{  b(c=d, e=f) }}) SELECT * FROM final""", "templating", None),
        (
            # https://github.com/sqlfluff/sqlfluff/issues/6360
            """{% for tbl in tbl_list %}SELECT a FROM {{ tbl }};{% endfor %}""",
            "",
            SQLTemplaterError("Undefined jinja template variable: 'tbl_list'"),
        ),
        (
            """SELECT a FROM {{ tbl['name'] }};""",
            "",
            SQLTemplaterError("Undefined jinja template variable: 'tbl'"),
        ),
    ],
)
def test_jinja_undefined_callable(in_str, ignore, expected_violation):
    """Test undefined callable returns TemplatedFile and sensible error."""
    templater = JinjaTemplater()
    templated_file, violations = templater.process(
        in_str=in_str,
        fname="test.sql",
        config=FluffConfig(overrides={"dialect": "ansi", "ignore": ignore}),
    )
    # This was previously failing to process, due to UndefinedRecorder not
    # supporting __call__(), also Jinja thinking it was not *safe* to call.
    assert templated_file is not None
    if expected_violation:
        assert len(violations) == 1
        isinstance(violations[0], type(expected_violation))
        assert str(violations[0]) == str(expected_violation)
    else:
        assert len(violations) == 0


def test_dummy_undefined_fail_with_undefined_error():
    """Tests that a recursion error bug no longer occurs."""
    ud = DummyUndefined("name")
    with pytest.raises(UndefinedError):
        # This was previously causing a recursion error.
        ud._fail_with_undefined_error()


def test_undefined_magic_methods():
    """Test all the magic methods defined on DummyUndefined."""
    ud = DummyUndefined("name")

    # _self_impl
    assert ud + ud is ud
    assert ud - ud is ud
    assert ud / ud is ud
    assert ud // ud is ud
    assert ud % ud is ud
    assert ud**ud is ud
    assert +ud is ud
    assert -ud is ud
    assert ud << ud is ud
    assert ud[ud] is ud
    assert ~ud is ud
    assert ud(ud) is ud

    # _bool_impl
    assert ud and ud
    assert ud or ud
    assert ud ^ ud
    assert bool(ud)
    assert ud < ud
    assert ud <= ud
    assert ud == ud
    assert ud != ud
    assert ud >= ud
    assert ud > ud

    assert ud + ud is ud


def test_undefined_recorder_iter_records_name():
    """Regression guard: UndefinedRecorder.__iter__ yields one element and records the name.

    The __iter__ behaviour is intentionally unchanged. The fix for multi-variable
    for-loop crashes (ValueError: not enough values to unpack) is handled by
    catching ValueError in the templater exception handler, not by emptying the
    iterator here.
    """
    undefined_set: set[str] = set()
    ur = UndefinedRecorder("my_var", undefined_set)
    assert len(list(ur)) == 1
    assert "my_var" in undefined_set


def test_jinja_undefined_multivar_for_loop_user_friendly_error():
    """Test that multi-variable for loops over undefined vars raise a user-friendly error.

    Reproduces: ValueError: not enough values to unpack (expected 2, got 1)
    when a Jinja template has {% for key, value in undefined.items() %}.
    The fix catches the ValueError and raises SQLTemplaterError instead of crashing.
    """
    t = JinjaTemplater()
    with pytest.raises(SQLTemplaterError, match="Unrecoverable failure"):
        t.process(
            in_str=(
                "SELECT 1\n"
                "{% for field, conditions in undefined_dict.items() %}\n"
                "AND {{ field }} = '{{ conditions }}'\n"
                "{% endfor %}\n"
            ),
            fname="test.sql",
            config=FluffConfig(overrides={"templater": "jinja", "dialect": "ansi"}),
        )


@pytest.mark.parametrize(
    "sql_path, expected_renderings",
    [
        pytest.param(
            "simple_if_true.sql",
            [
                "\nSELECT 1\n\n",
                "\nSELECT 2\n\n",
            ],
            id="simple_if_true",
        ),
        pytest.param(
            "simple_if_false.sql",
            [
                "\nSELECT 2\n\n",
                "\nSELECT 1\n\n",
            ],
            id="simple_if_false",
        ),
        pytest.param(
            "if_elif_else.sql",
            [
                "\nSELECT 1\n\n",
                "\nSELECT 2\n\n",
                "\nSELECT 3\n\n",
            ],
            id="if_elif_else",
        ),
        pytest.param(
            "if_else_if_nested.sql",
            [
                "\nSELECT 1\n\n",
                "\n\nSELECT 2\n\n\n",
                "\n\nSELECT 3\n\n\n",
            ],
            id="if_else_if_nested",
        ),
        # This test case exercises the scoring function. Generates up to 10
        # variants, but only the top 5 are returned.
        pytest.param(
            "if_elif_else_chain_scoring.sql",
            [
                "\nSELECT 1\n\n",
                "\nSELECT 100000000\n\n",
                "\nSELECT 10000000\n\n",
                "\nSELECT 1000000\n\n",
                "\nSELECT 100000\n\n",
                "\nSELECT 10000\n\n",
            ],
            id="if_elif_else_chain_scoring",
        ),
        # This test case results in a TypeError executing the variant. This
        # should be ignored, and only the primary should be returned.
        pytest.param(
            "if_true_elif_type_error_else.sql",
            [
                "\nSELECT 1\n\n",
                "\nSELECT 2\n\n",
            ],
            id="if_true_elif_type_error_else",
        ),
        # https://github.com/sqlfluff/sqlfluff/issues/5803
        pytest.param(
            "inline_select.sql",
            [
                "select 2\n",
                "select 1\n",
            ],
            id="inline_select",
        ),
        pytest.param(
            "trim_adjacent_whitespace_loop.sql",
            [
                "select\n    foo,\n    \n        i as col1,\n        i as col2\nfrom foo\n",
            ],
            id="trim_adjacent_whitespace_loop",
        ),
    ],
)
def test__templater_lint_unreached_code(sql_path: str, expected_renderings):
    """Test that Jinja templater slices raw and templated file correctly."""
    test_dir = Path("test/fixtures/templater/jinja_lint_unreached_code")
    t = JinjaTemplater()
    renderings = []
    raw_slicings = []
    final_source_slices = []
    for templated_file, _ in t.process_with_variants(
        in_str=(test_dir / sql_path).read_text(),
        fname=str(sql_path),
        config=FluffConfig.from_path(str(test_dir)),
    ):
        renderings.append(templated_file.templated_str)
        raw_slicings.append(templated_file.raw_sliced)
        # Capture the final slice for all of them.
        final_source_slices.append(templated_file.sliced_file[-1].source_slice)
    assert renderings == expected_renderings
    # Compare all of the additional raw slicings to make sure they're the
    # same as the root.
    root_slicing = raw_slicings[0]
    for additional_slicing in raw_slicings[1:]:
        assert additional_slicing == root_slicing
    # Check that the final source slices also line up in the templated files.
    # NOTE: Clearly the `templated_slice` values _won't_ be the same.
    # We're doing the _final_ slice, because it's very likely to be the same
    # _type_ and if it's in the right place, we can assume that all of the
    # others probably are.
    root_final_slice = final_source_slices[0]
    for additional_final_slice in final_source_slices[1:]:
        assert additional_final_slice == root_final_slice


def test__templater_jinja_dotted_context_config():
    """Test that dotted notation in Jinja context config creates nested structures.

    This is a regression test for issue #7318 where dotted keys like
    'namespace.projectname' in the config file should create a nested
    structure {'namespace': {'projectname': 'value'}} rather than a
    flat key 'namespace.projectname': 'value'.
    """
    # Create a config with dotted notation in the context section
    config = FluffConfig(
        configs={
            "core": {"dialect": "bigquery"},
            "templater": {
                "jinja": {
                    "context": {
                        "namespace": {
                            "projectname": "myproject",
                            "env": "prod",
                        },
                    },
                },
            },
        }
    )

    t = JinjaTemplater()
    outstr, _ = t.process(
        in_str=(
            "SELECT * FROM `{{ namespace.projectname }}.{{ namespace.env }}_test.table`"
        ),
        fname="test.sql",
        config=config,
    )

    # The template should render with the nested values
    assert str(outstr) == "SELECT * FROM `myproject.prod_test.table`"


def test__templater_jinja_custom_variable_delimiters():
    """Test custom variable delimiters (e.g. Snowflake CLI <% var %>)."""
    config = FluffConfig.from_string(
        "[sqlfluff]\n"
        "dialect = snowflake\n"
        "templater = jinja\n"
        "[sqlfluff:templater:jinja]\n"
        "variable_start_string = <%\n"
        "variable_end_string = %>\n"
    )
    t = JinjaTemplater(override_context=dict(table_name="my_table", identifier="42"))
    instr = "SELECT * FROM <% table_name %> WHERE id = <% identifier %>\n"
    outstr, vs = t.process(in_str=instr, fname="test.sql", config=config)
    assert str(outstr) == "SELECT * FROM my_table WHERE id = 42\n"
    assert len(vs) == 0


def test__templater_jinja_custom_block_delimiters():
    """Test custom block delimiters for control flow."""
    config = FluffConfig.from_string(
        "[sqlfluff]\n"
        "dialect = ansi\n"
        "templater = jinja\n"
        "[sqlfluff:templater:jinja]\n"
        "block_start_string = <%\n"
        "block_end_string = %>\n"
        "variable_start_string = <<\n"
        "variable_end_string = >>\n"
    )
    t = JinjaTemplater(override_context=dict(cols=["a", "b", "c"]))
    instr = "<% for c in cols %> << c >><% if not loop.last %>, <% endif %><% endfor %>"
    outstr, vs = t.process(in_str=instr, fname="test.sql", config=config)
    assert str(outstr) == " a,  b,  c"
    assert len(vs) == 0


def test__templater_jinja_custom_block_delimiters_variants():
    """Test variant generation respects custom block delimiters."""
    config = FluffConfig.from_string(
        "[sqlfluff]\n"
        "dialect = ansi\n"
        "templater = jinja\n"
        "[sqlfluff:templater:jinja]\n"
        "block_start_string = <%\n"
        "block_end_string = %>\n"
        "variable_start_string = <<\n"
        "variable_end_string = >>\n"
    )
    t = JinjaTemplater(override_context=dict(flag=False))
    instr = "<% if flag %>SELECT 1<% else %>SELECT 2<% endif %>"
    variants = list(
        t.process_with_variants(in_str=instr, fname="test.sql", config=config)
    )
    assert str(variants[0][0]) == "SELECT 2"
    variant_outputs = {str(v[0]) for v in variants}
    assert "SELECT 1" in variant_outputs
    assert "SELECT 2" in variant_outputs


@pytest.mark.parametrize("macro_source", ["config", "path"])
def test__templater_jinja_library_available_in_macro(tmp_path, macro_source):
    """Libraries must be available when macros are compiled, not only rendered."""
    library_path = tmp_path / "libs"
    library_path.mkdir()
    (library_path / "helper.py").write_text(
        "def answer():\n    return 42\n", encoding="utf-8"
    )
    macro = "{% macro answer_macro() %}{{ helper.answer() }}{% endmacro %}"
    jinja_config = {"library_path": str(library_path)}
    if macro_source == "path":
        macro_path = tmp_path / "macros.sql"
        macro_path.write_text(macro, encoding="utf-8")
        jinja_config["load_macros_from_path"] = str(macro_path)
    else:
        jinja_config["macros"] = {"answer_macro": macro}
    config = FluffConfig(
        configs={"templater": {"jinja": jinja_config}},
        overrides={"dialect": "ansi"},
    )

    templated, violations = JinjaTemplater().process(
        in_str="SELECT {{ answer_macro() }} AS result;\n",
        fname="test.sql",
        config=config,
    )
    assert not violations
    assert str(templated) == "SELECT 42 AS result;\n"


def test__jinja_analyzer_avoids_recompiling_set_and_block_tags(monkeypatch):
    """JinjaAnalyzer classifies set/block/macro/call tags without env.from_string."""
    env = SandboxedEnvironment(keep_trailing_newline=True)

    def fail_from_string(*args, **kwargs):
        raise AssertionError("JinjaAnalyzer should not call env.from_string")

    def fail_parse(*args, **kwargs):
        raise AssertionError(
            "JinjaAnalyzer should not call env.parse for standard tags"
        )

    monkeypatch.setattr(env, "from_string", fail_from_string)
    monkeypatch.setattr(env, "parse", fail_parse)

    sql = (
        "{% set x = 1 %}\n"
        "{%- set tight=2 -%}\n"
        "{% set a, b = 1, 2 %}\n"
        "{% set (c, d) = (3, 4) %}\n"
        "{% set ns = namespace(v=0) %}\n"
        "{% set ns.v = 5 %}\n"
        "{% set filtered | default(default_value='ok') %}hello{% endset %}\n"
        "{% set plain_block %}world{% endset %}\n"
        "{% macro m() %}{{ caller() }}{% endmacro %}\n"
        "{% call m() %}SELECT {{ x }}{% endcall %}\n"
        "{% block b %}SELECT 1{% endblock %}\n"
    )
    tracer = JinjaAnalyzer(sql, env).analyze(lambda s: s)
    tag_types = {
        rs.raw.strip(): rs.slice_type
        for rs in tracer.raw_sliced
        if rs.slice_type != "literal"
    }
    assert tag_types["{% set x = 1 %}"] == "templated"
    assert tag_types["{%- set tight=2 -%}"] == "templated"
    assert tag_types["{% set a, b = 1, 2 %}"] == "templated"
    assert tag_types["{% set (c, d) = (3, 4) %}"] == "templated"
    assert tag_types["{% set ns = namespace(v=0) %}"] == "templated"
    assert tag_types["{% set ns.v = 5 %}"] == "templated"
    assert (
        tag_types["{% set filtered | default(default_value='ok') %}"] == "block_start"
    )
    assert tag_types["{% set plain_block %}"] == "block_start"
    assert tag_types["{% macro m() %}"] == "block_start"
    assert tag_types["{% call m() %}"] == "block_start"
    assert tag_types["{% block b %}"] == "block_start"

    # Verify stateful side effects: block body marks inside_block=True, call
    # tag tracks alternate code while suppressing tracking inside its body.
    by_raw = {rs.raw: rs for rs in tracer.raw_sliced}
    assert tracer.raw_slice_info[by_raw["SELECT 1"]].inside_block is True
    assert tracer.raw_slice_info[by_raw["{% call m() %}"]].unique_alternate_id
    assert tracer.raw_slice_info[by_raw["SELECT "]].unique_alternate_id is None


def test__jinja_analyzer_set_fallback_and_tracer_index():
    """Fallback handles edge-case set tokens and JinjaTracer indexes slices in O(1)."""
    env = SandboxedEnvironment(keep_trailing_newline=True)
    analyzer = JinjaAnalyzer("", env)
    assert JinjaAnalyzer._is_inline_set_statement(["set", ")"]) is None
    assert JinjaAnalyzer._is_inline_set_statement(["set", "x=1"]) is None
    assert JinjaAnalyzer._is_inline_set_statement(["set", "x", "!"]) is None

    # Valid empty-tuple set hits the env.parse fallback through analyze().
    empty_tuple_tracer = JinjaAnalyzer("{% set () = () %}", env).analyze(lambda s: s)
    assert empty_tuple_tracer.raw_sliced[0].slice_type == "templated"

    # Fallback parses an unsplit inline set as templated.
    _, block_type = analyzer.update_inside_set_call_macro_or_block(
        "block_start", ["set", "x=1"], None, None, ["set", "x=1"]
    )
    assert block_type == "templated"

    # Fallback parses an unsplit filtered block set as block_start.
    _, block_type = analyzer.update_inside_set_call_macro_or_block(
        "block_start", ["set", "x|upper"], None, None, ["set", "x|upper"]
    )
    assert block_type == "block_start"
    assert analyzer.inside_set_macro_or_call is True

    # JinjaTracer.find_slice_index returns unique indices and rejects duplicates/missing.
    rs0 = RawFileSlice("a", "literal", 0, 0)
    rs1 = RawFileSlice("b", "literal", 1, 0)
    rs2 = RawFileSlice("c", "literal", 2, 0)
    rs3 = RawFileSlice("d", "literal", 3, 0)
    rs4 = RawFileSlice("e", "literal", 4, 0)
    tracer = JinjaTracer(
        "abcde",
        [rs0, rs1, rs2, rs3, rs4],
        {
            rs0: RawSliceInfo("id0", None),
            rs1: RawSliceInfo("dup", None),
            rs2: RawSliceInfo("dup", None),
            rs3: RawSliceInfo("dup", None),
            rs4: RawSliceInfo(None, None),
        },
        [],
        lambda s: s,
    )
    assert tracer.find_slice_index("id0") == 0
    with pytest.raises(ValueError, match="Unable to locate slice"):
        tracer.find_slice_index("missing")
    with pytest.raises(ValueError, match="Unable to locate slice"):
        tracer.find_slice_index("dup")


def test__templater_jinja_single_pass_compile_reuses_generated_source(monkeypatch):
    """process() compiles in_str once and preserves trace-first render order."""
    cfg = FluffConfig(overrides={"dialect": "ansi"})
    raw_sql = "SELECT {{ 1 + 1 }}, {{ missing_var }} FROM t;\n"
    from_string_calls: list[str] = []
    orig_from_string = Environment.from_string

    def spy_from_string(self, source, *args, **kwargs):
        from_string_calls.append(source)
        return orig_from_string(self, source, *args, **kwargs)

    monkeypatch.setattr(Environment, "from_string", spy_from_string)

    templated, violations = JinjaTemplater().process(
        in_str=raw_sql,
        fname="test.sql",
        config=cfg,
    )
    assert str(templated) == "SELECT 2,  FROM t;\n"
    assert len(violations) == 1
    assert "missing_var" in violations[0].desc()
    # Only the instrumented trace template is compiled via from_string; raw_sql
    # reuses the single-pass generated source.
    assert len(from_string_calls) == 1
    assert from_string_calls[0] != raw_sql

    # Trace-first render order is preserved for stateful callables.
    calls = iter(["100", "200"])
    stateful_templater = JinjaTemplater(
        override_context={"next_id": lambda: next(calls)}
    )
    out_stateful, viols_stateful = stateful_templater.process(
        in_str="SELECT {{ next_id() }};\n",
        fname="test.sql",
        config=cfg,
    )
    assert not viols_stateful
    assert str(out_stateful) == "SELECT 200;\n"

    # Templates with no literals/outputs (trace_template_str == in_str) reuse
    # the cached CodeType across both renders without error.
    out_set, viols_set = JinjaTemplater().process(
        in_str="{% set x = 1 %}",
        fname="test.sql",
        config=cfg,
    )
    assert not viols_set
    assert str(out_set) == ""


def test__templater_jinja_single_pass_compile_errors_and_overrides():
    """Compile errors keep line numbers; custom env and render hooks still run."""
    from jinja2.compiler import CodeGenerator

    cfg = FluffConfig(overrides={"dialect": "ansi"})

    # Unknown filter raises TemplateAssertionError with line number preserved.
    with pytest.raises(SQLTemplaterError, match="no_such_filter") as exc_info:
        JinjaTemplater().process(
            in_str="SELECT 1,\n{{ x | no_such_filter }};\n",
            fname="test.sql",
            config=cfg,
        )
    assert exc_info.value.line_no == 2

    # Custom Environment._generate, compile, and from_string hooks must still
    # run for both the trace template and raw in_str (2 calls each).
    class CustomGenEnv(SandboxedEnvironment):
        generate_calls = 0

        def _generate(self, source, name, filename, defer_init=False):
            self.generate_calls += 1
            return super()._generate(source, name, filename, defer_init=defer_init)

    custom_gen_env = CustomGenEnv(keep_trailing_newline=True)

    class CustomGenTemplater(JinjaTemplater):
        def _get_jinja_env(self, config=None):
            return custom_gen_env

    out_env, viols_env = CustomGenTemplater().process(
        in_str="SELECT {{ 1 + 2 }};\n",
        fname="test.sql",
        config=cfg,
    )
    assert custom_gen_env.generate_calls == 2
    assert not viols_env
    assert str(out_env) == "SELECT 3;\n"

    class CustomCompileEnv(SandboxedEnvironment):
        saw_raw = False

        def compile(self, source, *args, **kwargs):
            if source == "SELECT {{ 1 + 2 }};\n":
                self.saw_raw = True
            return super().compile(source, *args, **kwargs)

    custom_compile_env = CustomCompileEnv(keep_trailing_newline=True)

    class CustomCompileTemplater(JinjaTemplater):
        def _get_jinja_env(self, config=None):
            return custom_compile_env

    out_cc, viols_cc = CustomCompileTemplater().process(
        in_str="SELECT {{ 1 + 2 }};\n",
        fname="test.sql",
        config=cfg,
    )
    assert custom_compile_env.saw_raw
    assert not viols_cc
    assert str(out_cc) == "SELECT 3;\n"

    # Custom code_generator_class runs through the single-pass tracking subclass.
    custom_codegen_visits = 0

    class CustomCodeGenerator(CodeGenerator):
        def visit_Template(self, node, frame=None):
            nonlocal custom_codegen_visits
            custom_codegen_visits += 1
            super().visit_Template(node, frame)

    class CustomCodegenEnv(SandboxedEnvironment):
        code_generator_class = CustomCodeGenerator

    class CustomCodegenTemplater(JinjaTemplater):
        def _get_jinja_env(self, config=None):
            return CustomCodegenEnv(keep_trailing_newline=True)

    out_cg, viols_cg = CustomCodegenTemplater().process(
        in_str="SELECT {{ missing_custom }};\n",
        fname="test.sql",
        config=cfg,
    )
    # Visited once for in_str (single pass) and once for trace_template_str.
    assert custom_codegen_visits == 2
    assert len(viols_cg) == 1
    assert "missing_custom" in viols_cg[0].desc()
    assert str(out_cg) == "SELECT ;\n"

    # Subclass overriding construct_render_func keeps its wrapped render_func.
    class CustomRenderTemplater(JinjaTemplater):
        raw_calls = 0

        def construct_render_func(self, fname=None, config=None):
            env, live_context, render_func = super().construct_render_func(
                fname=fname, config=config
            )

            def wrapped(s):
                if s == "SELECT {{ 2 + 3 }};\n":
                    self.raw_calls += 1
                return render_func(s)

            return env, live_context, wrapped

    custom_render = CustomRenderTemplater()
    out_r, viols_r = custom_render.process(
        in_str="SELECT {{ 2 + 3 }};\n",
        fname="test.sql",
        config=cfg,
    )
    assert custom_render.raw_calls == 1
    assert not viols_r
    assert str(out_r) == "SELECT 5;\n"


def test__jinja_analyzer_track_call_preserves_right_trim():
    """track_call() keeps `-%}` right-trimming without breaking `-`-prefixed delimiters."""
    cfg = FluffConfig(overrides={"dialect": "ansi"})
    templater = JinjaTemplater()

    out_ws, viols_ws = templater.process(
        in_str=(
            "{% macro wrap() %}[{{ caller() }}]{% endmacro %}"
            "{% call wrap() -%}\n  SELECT 1\n{% endcall %}"
        ),
        fname="test.sql",
        config=cfg,
    )
    assert not viols_ws
    assert str(out_ws) == "[SELECT 1\n]"

    out_len, viols_len = templater.process(
        in_str=(
            "{% macro wrap() %}{{ caller() | length }}{% endmacro %}"
            "{% call wrap() -%}\nSELECT 1234567890{% endcall %}"
        ),
        fname="test.sql",
        config=cfg,
    )
    assert not viols_len
    assert str(out_len) == "17"

    # A custom closing delimiter starting with `-` must not be mistaken for a
    # whitespace-trim modifier.
    class DashDelimTemplater(JinjaTemplater):
        def _get_jinja_env(self, config=None):
            return SandboxedEnvironment(
                keep_trailing_newline=True,
                block_start_string="<%",
                block_end_string="-%>",
            )

    out_dash, viols_dash = DashDelimTemplater().process(
        in_str=(
            "<% macro wrap() -%>[{{ caller() }}]<% endmacro -%>"
            "<% call wrap() -%>  SELECT 1<% endcall -%>"
        ),
        fname="test.sql",
        config=cfg,
    )
    assert not viols_dash
    assert str(out_dash) == "[  SELECT 1]"
