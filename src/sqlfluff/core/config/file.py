"""Lower level routines for config file loading and caching.

Functions in this module load config from *individual* files and
resources. While some are cached, they are cached on the basis of
not processing individual files more than once.

For the cached functions it is VERY recommended to make sure they
are copied before any edits happen to them, as those edits may
propagate back up into the cache. Typically the results are passed
to `nested_combine` either immediately, or eventually after returning
which should negate this effect.
"""

import glob
import os.path
from functools import cache
from typing import Optional

from sqlfluff.core.config.ini import load_ini_string
from sqlfluff.core.config.toml import PYPROJECT_FILENAME, load_toml_file_config
from sqlfluff.core.config.validate import validate_config_dict
from sqlfluff.core.errors import SQLFluffUserError
from sqlfluff.core.helpers.string import (
    split_comma_separated_string,
)
from sqlfluff.core.types import ConfigMappingType

COMMA_SEPARATED_PATH_KEYS = (
    "load_macros_from_path",
    "loader_search_path",
    "exclude_macros_from_path",
)
RESOLVE_PATH_SUFFIXES = ("_path", "_dir")
# Values in this section are arbitrary user data for templating, so the path
# heuristics below must not be applied to them.
OPAQUE_SECTION_KEY_PATH = ("templater", "jinja", "context")


def _load_raw_file_as_dict(filepath: str) -> ConfigMappingType:
    """Loads the raw dict object from file without interpolation."""
    filename = os.path.basename(filepath)
    if filename == PYPROJECT_FILENAME:
        return load_toml_file_config(filepath)
    # If it's not a pyproject file, assume that it's an ini file.
    # NOTE: Like toml files, always read them as UTF-8 rather than in the
    # locale encoding, which on Windows is usually something else. Using
    # `utf-8-sig` also skips the BOM which some editors on Windows add.
    try:
        with open(filepath, mode="r", encoding="utf-8-sig") as file:
            cfg_content = file.read()
    except UnicodeDecodeError as err:
        raise SQLFluffUserError(
            f"Config file {filepath} is not valid UTF-8: {err}. Save it as UTF-8."
        ) from None
    return load_ini_string(cfg_content, filepath)


def _resolve_path(filepath: str, val: str) -> list[str]:
    """Resolves a path relative to the directory of filepath.

    Handles both exact paths and wildcard patterns.
    """
    directory = os.path.dirname(filepath)

    # Use glob which handles both wildcard patterns and exact matches.
    # The directory is passed as the search root rather than joined into
    # the pattern, so characters like square brackets in the directory
    # name are treated literally instead of as glob syntax. Wildcards
    # in the configured value itself still work as patterns.
    matches = glob.glob(val, root_dir=directory or None)

    # Return the matches if any were found, as full paths.
    return [os.path.join(directory, match) for match in matches]


def _resolve_paths_in_config(
    config: ConfigMappingType,
    filepath: str,
    logging_reference: Optional[str] = None,
    key_path: tuple[str, ...] = (),
) -> None:
    """Attempt to resolve any paths found in the config file.

    NOTE: This method is recursive to crawl the whole config object,
    and also mutates the underlying config object rather than returning it.
    """
    log_filename: str = logging_reference or filepath
    for key, val in config.items():
        # If it's a dict, recurse.
        if isinstance(val, dict):
            if key_path + (key.lower(),) != OPAQUE_SECTION_KEY_PATH:
                _resolve_paths_in_config(
                    val,
                    filepath,
                    logging_reference=logging_reference,
                    key_path=key_path + (key.lower(),),
                )
        # If it's a potential multi-path, split, resolve and join
        if key.lower() in COMMA_SEPARATED_PATH_KEYS:
            if not isinstance(val, str):
                raise SQLFluffUserError(
                    f"Value for {key} in {log_filename} must be a string not "
                    f"{type(val).__name__}."
                )
            paths = split_comma_separated_string(val)
            resolved_paths = [
                resolved_path
                for path in paths
                for resolved_path in _resolve_path(filepath, path)
            ]
            # If no paths resolved, keep the original patterns
            config[key] = ",".join(resolved_paths) if resolved_paths else val
        # If it's a single path key, resolve it.
        elif key.lower().endswith(RESOLVE_PATH_SUFFIXES):
            if not isinstance(val, str):
                raise SQLFluffUserError(
                    f"Value for {key} in {log_filename} must be a string not "
                    f"{type(val).__name__}."
                )
            resolved_paths = _resolve_path(filepath, val)
            config[key] = resolved_paths[0] if resolved_paths else val


@cache
def load_config_file_as_dict(filepath: str) -> ConfigMappingType:
    """Load the given config file into a dict and validate.

    This method is cached to mitigate being called multiple times.

    This doesn't manage the combination of config files within a nested
    structure, that happens further up the stack.
    """
    raw_config = _load_raw_file_as_dict(filepath)

    # The raw loaded files have some path interpolation which is necessary.
    _resolve_paths_in_config(raw_config, filepath)
    # Validate
    validate_config_dict(raw_config, filepath)

    # Return dict object (which will be cached)
    return raw_config


@cache
def load_config_string_as_dict(
    config_string: str, working_path: str, logging_reference: str
) -> ConfigMappingType:
    """Load the given config string and validate.

    This method is cached to mitigate being called multiple times.

    This doesn't manage the combination of config files within a nested
    structure, that happens further up the stack. The working path is
    necessary to resolve any paths in the config file.
    """
    raw_config = load_ini_string(config_string, logging_reference)

    # The raw loaded files have some path interpolation which is necessary.
    _resolve_paths_in_config(
        raw_config, working_path, logging_reference=logging_reference
    )
    # Validate
    validate_config_dict(raw_config, logging_reference)

    # Return dict object (which will be cached)
    return raw_config
