"""Defines the jinja builtins for dbt."""

import datetime
import json
import re
from copy import deepcopy
from importlib import import_module
from types import BuiltinMethodType
from typing import Any, Callable, Union

import yaml
from jinja2.runtime import Context, Macro
from jinja2.sandbox import SandboxedEnvironment

from sqlfluff.core.errors import SQLTemplaterError
from sqlfluff.core.templaters.builtins.common import FunctionWrapper


class DbtModules(dict[str, dict[str, Any]]):
    """Distinguish builtin exports from a user-provided modules namespace."""

    def __init__(self, modules: dict[str, dict[str, Any]]) -> None:
        super().__init__(modules)
        # Templates can mutate their namespaces. Only original exports count.
        self._namespaces = tuple(modules.values())
        self._exports = tuple(v for ns in self._namespaces for v in ns.values())
        pytz = modules.get("pytz", {})
        self._tz_type = pytz.get("BaseTzInfo")
        self._countries = tuple(
            pytz[name]
            for name in ("country_names", "country_timezones")
            if name in pytz
        )

    def snapshot_for_trace(self) -> Callable[[], None]:
        """Save builtin state after macro initialization for repeated renders."""
        # Only follow original containers. Macros can add user-owned values.
        mappings = [(ns, ns.copy()) for ns in (self, *self._namespaces)]
        lists = [(v, v.copy()) for v in self._exports if isinstance(v, list)]
        sets = [(v, v.copy()) for v in self._exports if isinstance(v, set)]

        # Reading .data leaves unused pytz mappings lazy. Already loaded country
        # dictionaries and timezone lists may be referenced by compiled macros.
        countries = [(mapping, mapping.data) for mapping in self._countries]
        for _, data in countries:
            if data is not None:
                mappings.append((data, data.copy()))
                lists.extend(
                    (v, v.copy()) for v in data.values() if isinstance(v, list)
                )

        def restore() -> None:
            for mapping, data in countries:
                mapping.data = data
            for namespace, original in mappings:
                namespace.clear()
                namespace.update(original)
            for sequence, items in lists:
                sequence[:] = items
            for collection, members in sets:
                collection.clear()
                collection.update(members)

        return restore

    def owns(self, obj: Any) -> bool:
        """Check actual exports and their methods, only on the error path."""
        owner = getattr(obj, "__self__", None)
        # pytz creates a different subclass for each timezone.
        if self._tz_type is not None and isinstance(owner, self._tz_type):
            return True
        cls = getattr(obj, "__objclass__", None)
        return any(
            obj is value or owner is value or cls is value or type(owner) is value
            for value in self._exports
        )


def get_dbt_modules() -> DbtModules:
    """Build fresh dbt module dictionaries only when builtins are enabled."""
    modules = {
        "datetime": {
            name: getattr(datetime, name)
            for name in ("date", "datetime", "time", "timedelta", "tzinfo")
        },
        "re": {name: getattr(re, name) for name in re.__all__},
    }
    try:
        pytz = import_module("pytz")
    except ModuleNotFoundError as exc:
        if exc.name != "pytz":
            raise
    else:
        # Country mappings contain mutable lists. Keep renders independent.
        modules["pytz"] = {name: deepcopy(getattr(pytz, name)) for name in pytz.__all__}
    return DbtModules(modules)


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
        # A native regex substitution otherwise invokes its replacement
        # outside Jinja. Only these calls need to adapt a callback.
        callback_error: Union[Exception, None] = None
        pos = None
        if (
            obj is re.sub
            or obj is re.subn
            or obj is re.Pattern.sub
            or obj is re.Pattern.subn
        ):
            pos = 1
        elif (
            isinstance(obj, BuiltinMethodType)
            and isinstance(obj.__self__, re.Pattern)
            and obj.__name__ in ("sub", "subn")
        ):
            pos = 0
        if pos is not None:
            repl = args[pos] if len(args) > pos else kwargs.get("repl")
            if callable(repl):
                for scope in ("_loop_vars", "_block_vars"):
                    if kwargs.get(scope):
                        context = context.derived(kwargs[scope])

                def replace(match: Any) -> Any:
                    nonlocal callback_error
                    try:
                        return self.call(context, repl, match)
                    except Exception as err:
                        callback_error = err
                        raise

                if len(args) > pos:
                    args = (*args[:pos], replace, *args[pos + 1 :])
                else:
                    kwargs["repl"] = replace
        try:
            return super().call(context, obj, *args, **kwargs)
        except MacroReturn as exc:
            if isinstance(obj, Macro):
                return exc.value
            # The return() builtin must unwind until its enclosing macro call.
            raise
        except Exception as exc:
            # Only inspect exports on failure. A user function can have the
            # same module name as a builtin without being a dbt export.
            if exc is callback_error or isinstance(exc, SQLTemplaterError):
                raise
            modules = context.get("modules")
            if isinstance(modules, DbtModules) and modules.owns(obj):
                name = getattr(obj, "__qualname__", type(obj).__name__)
                raise SQLTemplaterError(f"{name}: {exc}") from exc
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
