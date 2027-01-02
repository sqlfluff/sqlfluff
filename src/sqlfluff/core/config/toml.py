"""Methods for loading config from pyproject.toml files."""

import re
import sys
from typing import Any, TypeVar

if sys.version_info >= (3, 11):
    import tomllib
else:  # pragma: no cover
    import tomli as tomllib

from sqlfluff.core.errors import SQLFluffUserError
from sqlfluff.core.helpers.dict import (
    NestedDictRecord,
    iter_records_from_nested_dict,
    records_to_nested_dict,
)
from sqlfluff.core.types import ConfigMappingType, ConfigValueOrListType

T = TypeVar("T")

# The only filename which is parsed as toml. Anything else, whatever its
# extension, is parsed as ini. Both the loader (`_load_raw_file_as_dict`)
# and the migration warnings key off this, so they have to agree: a warning
# which quotes the toml spelling for a file loaded as ini sends the user to a
# section they cannot set.
PYPROJECT_FILENAME = "pyproject.toml"


def _condense_rule_record(record: NestedDictRecord[T]) -> NestedDictRecord[T]:
    """Helper function to condense the rule section of a toml config."""
    key, value = record
    if len(key) > 2:
        key = (".".join(key[:-1]), key[-1])
    return key, value


def _validate_structure(
    raw_config: dict[str, Any], path: tuple[str, ...] = ()
) -> ConfigMappingType:
    """Helper function to narrow types for use by SQLFluff.

    This is a recursive function on any dict keys found.
    """
    return {
        key: _validate_value(value, (*path, key)) for key, value in raw_config.items()
    }


def _validate_value(
    value: Any, path: tuple[str, ...]
) -> ConfigValueOrListType | ConfigMappingType:
    """Normalize a config value, including scalars nested inside context arrays."""
    if isinstance(value, dict):
        return _validate_structure(value, path)
    if isinstance(value, list):
        # Deliberately scoped to the Jinja/Python/dbt context sections.
        # Other templater selectors retain ordinary config-list coercion;
        # discovering plugins here would couple config loading to templater loading.
        if path[:3] in (
            ("templater", "jinja", "context"),
            ("templater", "python", "context"),
            ("templater", "dbt", "context"),
        ) or path in (
            ("extends",),
            ("core", "extends"),
        ):
            return [_validate_value(item, path) for item in value]
        # Coerce ordinary list items to strings, as with ini configs.
        return [str(item) for item in value]
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    # TOML date/time values are outside the supported config scalar types.
    return str(value)


def _format_toml_parse_error(
    filepath: str, raw_toml: str, err: tomllib.TOMLDecodeError
) -> str:
    """Build a user-facing TOML parsing error message."""
    raw_message = str(err)
    message = getattr(err, "msg", raw_message)
    line = getattr(err, "lineno", None)
    column = getattr(err, "colno", None)

    if not hasattr(err, "msg"):
        location_match = re.search(
            r" \(at line (?P<line>\d+), column (?P<column>\d+)\)$", raw_message
        )
        if location_match:
            message = raw_message[: location_match.start()]
            line = line or int(location_match.group("line"))
            column = column or int(location_match.group("column"))

    location = ""
    if line is not None and column is not None:
        location = f" at line {line}, column {column}"
    elif line is not None:
        location = f" at line {line}"

    hint = ""
    if raw_toml.startswith("\ufeff"):
        hint = " pyproject.toml contains a UTF-8 BOM; save it as UTF-8 without BOM."

    return f"Failed to parse TOML config file {filepath}: {message}{location}.{hint}"


def load_toml_file_config(filepath: str) -> ConfigMappingType:
    """Read the SQLFluff config section of a pyproject.toml file.

    We don't need to change any key names here, because the root
    section of the toml file format is `tool.sqlfluff.core`.

    NOTE: Toml files are always encoded in UTF-8. That is a necessary
    part of the toml spec: https://toml.io/en/v1.0.0
    """
    try:
        with open(filepath, mode="r", encoding="utf-8") as file:
            raw_toml = file.read()
    except UnicodeDecodeError as err:
        raise SQLFluffUserError(
            f"Config file {filepath} is not valid UTF-8: {err}. Save it as UTF-8."
        ) from None
    try:
        toml_dict = tomllib.loads(raw_toml)
    except tomllib.TOMLDecodeError as err:
        raise SQLFluffUserError(
            _format_toml_parse_error(filepath, raw_toml, err)
        ) from None
    tool_section = toml_dict.get("tool", {})
    if not isinstance(tool_section, dict):
        raise SQLFluffUserError(
            f"Config file {filepath} set an invalid `tool` value: "
            f"{tool_section!r}. Expected a `[tool]` table in `pyproject.toml`."
        )
    sqlfluff_section = tool_section.get("sqlfluff", {})
    if not isinstance(sqlfluff_section, dict):
        raise SQLFluffUserError(
            f"Config file {filepath} set an invalid `tool.sqlfluff` value: "
            f"{sqlfluff_section!r}. Expected a `[tool.sqlfluff]` table in "
            "`pyproject.toml`."
        )
    config_dict = _validate_structure(sqlfluff_section)

    # NOTE: For the "rules" section of the sqlfluff config,
    # rule names are often qualified with a dot ".". In the
    # toml scenario this can get interpreted as a nested
    # section, and we resolve that edge case here.
    if "rules" not in config_dict:
        # No rules section, so no need to resolve.
        return config_dict

    rules_section = config_dict["rules"]
    if not isinstance(rules_section, dict):
        raise SQLFluffUserError(
            f"Config file {filepath} set an invalid `rules` value: "
            f"{rules_section!r}. In `pyproject.toml`, per-rule config must be "
            "set with a table per rule, e.g. "
            "`[tool.sqlfluff.rules.<rule_name>]`, rather than as a plain value "
            "under `[tool.sqlfluff]`."
        )
    # Condense the rules section.
    config_dict["rules"] = records_to_nested_dict(
        _condense_rule_record(record)
        for record in iter_records_from_nested_dict(rules_section)
    )

    return config_dict
