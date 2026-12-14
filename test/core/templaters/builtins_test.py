"""Test the templating builtins."""

import pytest

from sqlfluff.core.errors import SQLTemplaterError
from sqlfluff.core.templaters.builtins.common import FunctionWrapper
from sqlfluff.core.templaters.builtins.dbt import DBT_BUILTINS


def test_function_emulator():
    """Make sure the function wrapper works as expected."""

    def func(x):
        return "foo" + x

    wrapped = FunctionWrapper("test_name", func)

    assert str(wrapped("bar")) == "foobar"

    with pytest.raises(SQLTemplaterError):
        str(wrapped)


@pytest.mark.parametrize(
    "string,expected",
    [
        ('{"columns": ["a", "b"]}', {"columns": ["a", "b"]}),
        ('[1, true, null, "café"]', [1, True, None, "café"]),
        ('"hello"', "hello"),
        ("42", 42),
        ("1.5", 1.5),
        ("false", False),
        ("null", None),
    ],
)
def test_dbt_fromjson(string, expected):
    """Deserialize JSON objects, arrays and scalars."""
    assert DBT_BUILTINS["fromjson"](string=string) == expected


@pytest.mark.parametrize("string", ["", "not json", '{"a":}'])
def test_dbt_fromjson_default(string):
    """Invalid JSON returns the default without changing its type."""
    default = {"columns": ["fallback"]}
    assert DBT_BUILTINS["fromjson"](string) is None
    assert DBT_BUILTINS["fromjson"](string, default=default) is default


@pytest.mark.parametrize(
    "value,expected",
    [
        ({"columns": ["a", "b"]}, '{"columns": ["a", "b"]}'),
        ([1, True, None], "[1, true, null]"),
        ("hello", '"hello"'),
        (42, "42"),
        (1.5, "1.5"),
        (False, "false"),
        (None, "null"),
    ],
)
def test_dbt_tojson(value, expected):
    """Serialize Python primitives using JSON syntax."""
    assert DBT_BUILTINS["tojson"](value=value) == expected


def test_dbt_tojson_sort_keys():
    """Keep insertion order unless sorting is requested."""
    value = {"b": 2, "a": 1}
    assert DBT_BUILTINS["tojson"](value) == '{"b": 2, "a": 1}'
    assert DBT_BUILTINS["tojson"](value, sort_keys=True) == '{"a": 1, "b": 2}'


def test_dbt_tojson_default():
    """Circular data returns the default, matching dbt's ValueError handling."""
    value = []
    value.append(value)
    default = {"fallback": True}
    assert DBT_BUILTINS["tojson"](value) is None
    assert DBT_BUILTINS["tojson"](value, default=default) is default


@pytest.mark.parametrize("name,value", [("fromjson", None), ("tojson", object())])
def test_dbt_json_invalid_type(name, value):
    """Type errors propagate even when a default is supplied, as in dbt."""
    with pytest.raises(TypeError):
        DBT_BUILTINS[name](value, default="fallback")


@pytest.mark.parametrize("name", ["fromjson", "tojson"])
def test_dbt_json_uncalled(name):
    """Rendering a JSON helper without calling it gives a useful error."""
    with pytest.raises(SQLTemplaterError, match=f"builtin callable '{name}'"):
        str(DBT_BUILTINS[name])


@pytest.mark.parametrize(
    "value,expected",
    [
        ("columns: [a, b]", {"columns": ["a", "b"]}),
        ("- 1\n- true\n- null\n- café", [1, True, None, "café"]),
        ("hello", "hello"),
        ("42", 42),
        ("1.5", 1.5),
        ("false", False),
        ("null", None),
        ("", None),
    ],
)
def test_dbt_fromyaml(value, expected):
    """Deserialize YAML collections and scalars using dbt's value argument."""
    assert DBT_BUILTINS["fromyaml"](value=value) == expected


@pytest.mark.parametrize(
    "value", ["columns: [", "a: 1\n---\nb: 2", None, 42, [], object()]
)
def test_dbt_fromyaml_default(value):
    """Malformed YAML and unsupported inputs return the supplied fallback."""
    default = {"columns": ["fallback"]}
    assert DBT_BUILTINS["fromyaml"](value) is None
    assert DBT_BUILTINS["fromyaml"](value, default=default) is default


def test_dbt_fromyaml_safe_loader():
    """YAML object constructors are rejected instead of constructing objects."""
    value = "!!python/object:builtins.object {}"
    assert DBT_BUILTINS["fromyaml"](value, default="fallback") == "fallback"


@pytest.mark.parametrize(
    "value", [{"columns": ["a", "b"]}, [1, True, None], "hello", 42, 1.5, False, None]
)
def test_dbt_yaml_roundtrip(value):
    """YAML helpers preserve primitive values and nested collections."""
    assert DBT_BUILTINS["fromyaml"](DBT_BUILTINS["toyaml"](value=value)) == value


def test_dbt_toyaml_sort_keys():
    """Match dbt's insertion-order default and optional key sorting."""
    value = {"b": 2, "a": 1}
    assert DBT_BUILTINS["toyaml"](value) == "b: 2\na: 1\n"
    assert DBT_BUILTINS["toyaml"](value, sort_keys=True) == "a: 1\nb: 2\n"


def test_dbt_toyaml_default():
    """Values unsupported by the safe dumper return the supplied fallback."""
    default = "fallback"
    assert DBT_BUILTINS["toyaml"](object()) is None
    assert DBT_BUILTINS["toyaml"](object(), default=default) is default


@pytest.mark.parametrize("name", ["fromyaml", "toyaml"])
def test_dbt_yaml_uncalled(name):
    """Rendering a YAML helper without calling it gives a useful error."""
    with pytest.raises(SQLTemplaterError, match=f"builtin callable '{name}'"):
        str(DBT_BUILTINS[name])


def test_var_emulator_magic_methods():
    """Test the placeholder methods defined on the mocked dbt `var()` result."""
    var = DBT_BUILTINS["var"]("foo")

    assert str(var) == "item"
    assert var == "item"
    assert var + "_suffix" == "item_suffix"
    assert "prefix_" + var == "prefix_item"
    assert var.upper() == "ITEM"
    assert var[0] == "i"
    assert var[:2] == "it"
    assert var.something is var
    assert var["something"] is var
    assert var["something"]["else"] is var
    assert str(var.something) == "item"
    assert str(var["something"]) == "item"


def test_relation_emulator_magic_methods():
    """Test all the magic methods defined on RelationEmulator."""
    # tests for 'this'
    t = DBT_BUILTINS["this"]
    assert str(t) == "this_model"
    assert t.something is t
    assert str(t.database) == "this_database"
    assert str(t.schema) == "this_schema"
    assert str(t.name) == "this_model"
    assert str(t.identifier) == "this_model"
    assert str(t.type) == "this_model"
    assert str(t.something_new) == "this_model"
    assert t.is_table is True
    assert t.is_view is True
    assert t.is_materialized_view is True
    assert t.is_cte is True
    assert t.is_dynamic_table is True
    assert t.is_iceberg_format is True
    assert t.is_something_new is True
    assert t.something() is t
    assert t.something().something() is t
    assert t.something().something is t
    assert str(t.include()) == "this_model"
    assert str(t.include(database=False)) == "this_model"
    assert str(t.some_new_method()) == "this_model"
    assert str(t.something().something) == "this_model"

    # tests for 'ref'
    r = DBT_BUILTINS["ref"]("ref_model")
    assert str(r) == "ref_model"
    assert r.something is r
    assert str(r.database) == "this_database"
    assert str(r.schema) == "this_schema"
    assert str(r.name) == "ref_model"
    assert str(r.identifier) == "ref_model"
    assert str(r.type) == "ref_model"
    assert str(r.something_new) == "ref_model"
    assert r.is_table is True
    assert r.is_view is True
    assert r.is_materialized_view is True
    assert r.is_cte is True
    assert r.is_dynamic_table is True
    assert r.is_iceberg_format is True
    assert r.is_something_new is True
    assert r.something() is r
    assert r.something().something() is r
    assert r.something().something is r
    assert str(r.include()) == "ref_model"
    assert str(r.include(database=False)) == "ref_model"
    assert str(r.some_new_method()) == "ref_model"
    assert str(r.something().something) == "ref_model"

    # tests for versioned 'ref'
    r = DBT_BUILTINS["ref"]("ref_model", version=2)
    assert str(r) == "ref_model"
    assert r.something is r
    assert str(r.database) == "this_database"
    assert str(r.schema) == "this_schema"
    assert str(r.name) == "ref_model"
    assert str(r.identifier) == "ref_model"
    assert str(r.type) == "ref_model"
    assert str(r.something_new) == "ref_model"
    assert r.is_table is True
    assert r.is_view is True
    assert r.is_materialized_view is True
    assert r.is_cte is True
    assert r.is_dynamic_table is True
    assert r.is_iceberg_format is True
    assert r.is_something_new is True
    assert r.something() is r
    assert r.something().something() is r
    assert r.something().something is r
    assert str(r.include()) == "ref_model"
    assert str(r.include(database=False)) == "ref_model"
    assert str(r.some_new_method()) == "ref_model"
    assert str(r.something().something) == "ref_model"

    # tests for 'ref' from project/package
    r = DBT_BUILTINS["ref"]("package", "ref_model")
    assert str(r) == "ref_model"
    assert r.something is r
    assert str(r.database) == "this_database"
    assert str(r.schema) == "this_schema"
    assert str(r.name) == "ref_model"
    assert str(r.identifier) == "ref_model"
    assert str(r.type) == "ref_model"
    assert str(r.something_new) == "ref_model"
    assert r.is_table is True
    assert r.is_view is True
    assert r.is_materialized_view is True
    assert r.is_cte is True
    assert r.is_dynamic_table is True
    assert r.is_iceberg_format is True
    assert r.is_something_new is True
    assert r.something() is r
    assert r.something().something() is r
    assert r.something().something is r
    assert str(r.include()) == "ref_model"
    assert str(r.include(database=False)) == "ref_model"
    assert str(r.some_new_method()) == "ref_model"
    assert str(r.something().something) == "ref_model"

    # tests for versioned 'ref' from project/package
    r = DBT_BUILTINS["ref"]("package", "ref_model", version=2)
    assert str(r) == "ref_model"
    assert r.something is r
    assert str(r.database) == "this_database"
    assert str(r.schema) == "this_schema"
    assert str(r.name) == "ref_model"
    assert str(r.identifier) == "ref_model"
    assert str(r.type) == "ref_model"
    assert str(r.something_new) == "ref_model"
    assert r.is_table is True
    assert r.is_view is True
    assert r.is_materialized_view is True
    assert r.is_cte is True
    assert r.is_dynamic_table is True
    assert r.is_iceberg_format is True
    assert r.is_something_new is True
    assert r.something() is r
    assert r.something().something() is r
    assert r.something().something is r
    assert str(r.include()) == "ref_model"
    assert str(r.include(database=False)) == "ref_model"
    assert str(r.some_new_method()) == "ref_model"
    assert str(r.something().something) == "ref_model"

    # tests for 'source'
    s = DBT_BUILTINS["source"]("sourcename", "tablename")
    assert str(s) == "sourcename_tablename"
    assert s.something is s
    assert str(s.database) == "this_database"
    assert str(s.schema) == "this_schema"
    assert str(s.name) == "sourcename_tablename"
    assert str(s.identifier) == "sourcename_tablename"
    assert str(s.type) == "sourcename_tablename"
    assert str(s.something_new) == "sourcename_tablename"
    assert s.is_table is True
    assert s.is_view is True
    assert s.is_materialized_view is True
    assert s.is_cte is True
    assert s.is_dynamic_table is True
    assert s.is_iceberg_format is True
    assert s.is_something_new is True
    assert s.something() is s
    assert s.something().something() is s
    assert s.something().something is s
    assert str(s.include()) == "sourcename_tablename"
    assert str(s.include(database=False)) == "sourcename_tablename"
    assert str(s.some_new_method()) == "sourcename_tablename"
    assert str(s.something().something) == "sourcename_tablename"

    # tests for 'function'
    f = DBT_BUILTINS["function"]("my_udf")
    assert str(f) == "my_udf"
    assert f.something is f
    assert str(f.database) == "this_database"
    assert str(f.schema) == "this_schema"
    assert str(f.name) == "my_udf"
    assert str(f.identifier) == "my_udf"
    assert f.is_table is True
    assert str(f.something().something) == "my_udf"

    # tests for schema-qualified 'function'
    f = DBT_BUILTINS["function"]("my_schema", "my_udf")
    assert str(f) == "my_udf"
    assert str(f.name) == "my_udf"
    assert str(f.identifier) == "my_udf"


@pytest.mark.parametrize(
    "builtin,args,expected",
    [
        ("source", ("my-source", "my_table"), "my_source_my_table"),
        ("source", ("my_source", "my-table"), "my_source_my_table"),
        ("source", ("my source", "my.table"), "my_source_my_table"),
        ("ref", ("my-model",), "my_model"),
        ("ref", ("my_package", "my-model"), "my_model"),
        ("function", ("my-function",), "my_function"),
        # Not every dialect lexes non-ASCII letters in a bare identifier.
        ("source", ("café", "my_table"), "caf__my_table"),
        # Names which are already valid identifiers are unchanged.
        ("source", ("my_source", "my_table"), "my_source_my_table"),
        ("ref", ("my_model",), "my_model"),
    ],
)
def test_relation_emulator_renders_bare_identifier(builtin, args, expected):
    """Relation names always render as something parsable unquoted.

    dbt quotes the relations it renders, so characters like hyphens are
    valid in source and model names. The emulators don't quote, so those
    characters are replaced.
    """
    assert str(DBT_BUILTINS[builtin](*args)) == expected
