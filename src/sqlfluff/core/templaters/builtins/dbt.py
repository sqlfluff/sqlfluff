"""Defines the jinja builtins for dbt."""

import copy
import json
import os
import re
from collections.abc import Mapping
from functools import lru_cache
from typing import Any, Callable, Union

import yaml
from jinja2.runtime import Context, Macro
from jinja2.sandbox import SandboxedEnvironment

from sqlfluff.core.errors import SQLFluffUserError
from sqlfluff.core.templaters.builtins.common import FunctionWrapper


class RelationEmulator:
    """A class which emulates the `this` class from dbt."""

    # Tell Jinja this object is safe to call and does not alter data.
    # https://jinja.palletsprojects.com/en/3.0.x/sandbox/#jinja2.sandbox.SandboxedEnvironment.is_safe_callable
    unsafe_callable = False
    alters_data = False

    identifier = "this_model"
    schema = "this_schema"
    database = "this_database"

    def __init__(self, identifier: str = "this_model") -> None:
        # dbt renders relations as quoted identifiers, so names such as
        # `my-source` are valid there. The emulator renders a bare
        # identifier instead, so replace anything which couldn't be part
        # of one, otherwise the rendered SQL is unparsable.
        self.identifier = re.sub(r"\W", "_", str(identifier), flags=re.ASCII)

    def __call__(self, *args: Any, **kwargs: Any) -> "RelationEmulator":
        """When relation(*) is called return self as another relation."""
        return self

    def __getattr__(self, name: str) -> Union["RelationEmulator", bool]:
        """When relation.attribute is called return self as another relation.

        NOTE: If the attribute begins with `is_`, then return a boolean True.
        """
        if name[0:3] == "is_":
            return True
        return self

    def __str__(self) -> str:
        return self.identifier


class VarEmulator(str):
    """A string-like class which emulates dbt's `var()` return value."""

    def __new__(cls, value: str = "item") -> "VarEmulator":
        """Construct a string-like placeholder for mocked dbt `var()` output."""
        return super().__new__(cls, value)

    def __getattr__(self, name: str) -> "VarEmulator":
        """When var.attribute is called return self as another placeholder."""
        return self

    def __getitem__(self, name: Any) -> str:
        """When var['key'] is called return a placeholder instead of failing."""
        if isinstance(name, (int, slice)):
            return super().__getitem__(name)
        return self


class MacroReturn(Exception):
    """Exception used to allow macros to return non-string values."""

    def __init__(self, value: Any) -> None:
        self.value = value


def _builtin_return(value: Any) -> None:
    raise MacroReturn(value)


def _builtin_fromjson(string: str, default: Any = None) -> Any:
    """Deserialize JSON, returning the default for ValueError as dbt does."""
    try:
        return json.loads(string)
    except ValueError:
        return default


def _builtin_tojson(value: Any, default: Any = None, sort_keys: bool = False) -> Any:
    """Serialize JSON, returning the default for ValueError as dbt does."""
    try:
        return json.dumps(value, sort_keys=sort_keys)
    except ValueError:
        return default


def _builtin_fromyaml(value: str, default: Any = None) -> Any:
    """Deserialize YAML safely, returning the default on dbt's handled errors."""
    try:
        return yaml.safe_load(value)
    except (AttributeError, ValueError, yaml.YAMLError):
        return default


def _builtin_toyaml(value: Any, default: Any = None, sort_keys: bool = False) -> Any:
    """Serialize YAML safely with dbt's fallback and key-order behavior."""
    try:
        return yaml.safe_dump(value, sort_keys=sort_keys)
    except (ValueError, yaml.YAMLError):
        return default


class DbtSandboxedEnvironment(SandboxedEnvironment):
    """Handle dbt returns at every macro call, including same-file calls."""

    def call(self, context: Context, obj: Any, /, *args: Any, **kwargs: Any) -> Any:
        """Catch a return only at the macro boundary that owns it."""
        try:
            return super().call(context, obj, *args, **kwargs)
        except MacroReturn as exc:
            if isinstance(obj, Macro):
                return exc.value
            # The return() builtin must unwind until its enclosing macro call.
            raise


class DbtMacroWrapper:
    """Class that wraps macros to catch MacroReturn exceptions during execution."""

    # Tell Jinja this object is safe to call and does not alter data.
    # https://jinja.palletsprojects.com/en/3.0.x/sandbox/#jinja2.sandbox.SandboxedEnvironment.is_safe_callable
    unsafe_callable = False
    alters_data = False

    def __init__(self, macro: Callable[..., Any]):
        self.macro = macro

    def __call__(self, *args: Any, **kwargs: Any) -> Any:
        """Wraps jinja macro calls to handle dbt's `return` jinja function."""
        try:
            return self.macro(*args, **kwargs)
        except MacroReturn as e:
            return e.value


_UNSET = object()


@lru_cache(maxsize=64)
def _parse_dbt_project_vars_cached(
    abs_path: str, mtime_ns: int, size: int
) -> dict[str, Any]:
    """Parse and resolve the `vars` mapping from a `dbt_project.yml` file."""
    try:
        with open(abs_path, encoding="utf-8") as f:
            data = yaml.safe_load(f)
    except (OSError, UnicodeDecodeError) as err:
        raise SQLFluffUserError(
            f"Unable to read dbt_project.yml at {abs_path!r}: {err}"
        ) from err
    except yaml.YAMLError as err:
        raise SQLFluffUserError(
            f"Unable to parse dbt_project.yml at {abs_path!r}: {err}"
        ) from err

    if data is None:
        return {}
    if not isinstance(data, dict):
        raise SQLFluffUserError(
            f"Expected a YAML mapping in {abs_path!r}, got {type(data).__name__}."
        )

    raw_vars = data.get("vars")
    if raw_vars is None:
        return {}
    if not isinstance(raw_vars, dict):
        raise SQLFluffUserError(
            f"Expected `vars` in {abs_path!r} to be a YAML mapping, "
            f"got {type(raw_vars).__name__}."
        )

    resolved: dict[str, Any] = dict(raw_vars)
    project_name = data.get("name")
    if isinstance(project_name, str) and isinstance(raw_vars.get(project_name), dict):
        # Project-scoped vars under `vars.<project_name>` override global vars in dbt.
        resolved.update(raw_vars[project_name])
    return resolved


def load_dbt_project_vars(project_yml_path: str) -> dict[str, Any]:
    """Load dbt variables from a `dbt_project.yml` file, returning an isolated copy."""
    abs_path = os.path.abspath(project_yml_path)
    try:
        stat = os.stat(abs_path)
    except OSError as err:
        raise SQLFluffUserError(
            f"Unable to read dbt_project.yml at {abs_path!r}: {err}"
        ) from err
    cached = _parse_dbt_project_vars_cached(abs_path, stat.st_mtime_ns, stat.st_size)
    return copy.deepcopy(cached)


def make_dbt_var_builtin(dbt_vars: Mapping[str, Any]) -> FunctionWrapper:
    """Create a dbt `var()` builtin backed by loaded `dbt_project.yml` variables."""

    def _var(variable: str, default: Any = _UNSET) -> Any:
        if variable in dbt_vars:
            # Return a fresh copy so in-template mutations (e.g. `{% do ... %}`)
            # cannot leak between JinjaTracer's trace render and final render.
            return copy.deepcopy(dbt_vars[variable])
        if default is not _UNSET:
            return default
        return VarEmulator()

    return FunctionWrapper("var", _var)


# NOTE: we use `FunctionWrapper` on all of the callable builtins here
# so that there's a sensible error message if someone tries to render
# them directly.
DBT_BUILTINS = {
    "ref": FunctionWrapper("ref", lambda *args, **kwargs: RelationEmulator(args[-1])),
    # In case of a cross project ref in dbt, model_ref is the second
    # argument. Otherwise it is the only argument.
    "source": FunctionWrapper(
        "source",
        lambda source_name, table: RelationEmulator(f"{source_name}_{table}"),
    ),
    "function": FunctionWrapper(
        "function",
        # Mirror `ref` handling: tolerate optional qualifier args and use the
        # last positional argument as the function identifier.
        lambda *args, **kwargs: RelationEmulator(args[-1]),
    ),
    "config": FunctionWrapper("config", lambda **kwargs: ""),
    "var": FunctionWrapper("var", lambda variable, default="": VarEmulator()),
    # `is_incremental()` renders as True, always in this case.
    # TODO: This means we'll never parse other parts of the query,
    # that are only reachable when `is_incremental()` returns False.
    # We should try to find a solution to that. Perhaps forcing the file
    # to be parsed TWICE if it uses this variable.
    "is_incremental": FunctionWrapper("is_incremental", lambda: True),
    "this": RelationEmulator(),
    "zip_strict": FunctionWrapper("zip_strict", zip),
    "zip": FunctionWrapper(
        "zip",
        lambda *args, default=None: (
            zip(*args) if all(hasattr(arg, "__iter__") for arg in args) else default
        ),
    ),
    "return": FunctionWrapper("return", _builtin_return),
    "fromjson": FunctionWrapper("fromjson", _builtin_fromjson),
    "tojson": FunctionWrapper("tojson", _builtin_tojson),
    "fromyaml": FunctionWrapper("fromyaml", _builtin_fromyaml),
    "toyaml": FunctionWrapper("toyaml", _builtin_toyaml),
}
