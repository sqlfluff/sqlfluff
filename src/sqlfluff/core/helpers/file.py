"""File Helpers for the parser module."""

import codecs
import os.path
from collections.abc import Iterator
from pathlib import Path
from typing import Optional

import chardet


def get_encoding(fname: str, config_encoding: str = "autodetect") -> str:
    """Get the encoding of the file (autodetect)."""
    if config_encoding != "autodetect":
        return config_encoding

    with open(fname, "rb") as f:
        data = f.read()

    if data.startswith((codecs.BOM_UTF32_BE, codecs.BOM_UTF32_LE)):
        return "utf-32"
    if data.startswith((codecs.BOM_UTF16_BE, codecs.BOM_UTF16_LE)):
        return "utf-16"
    if data.startswith(codecs.BOM_UTF8):
        return "utf-8-sig"

    if data.isascii():
        return "ascii"

    detected_encoding = chardet.detect(data).get("encoding")
    if not detected_encoding:
        return "utf-8"
    return detected_encoding


def iter_intermediate_paths(inner_path: Path, outer_path: Path) -> Iterator[Path]:
    """Iterate paths between two given paths.

    If the `inner_path` is a subdirectory of the `outer_path` then all steps
    in between the two are yielded as Path objects, from outer to inner including
    the two at each end. If not, then the just the `outer_path` and `inner_path`
    are returned (in that order).

    NOTE: The current behaviour is not currently precisely as described above.
    Instead, we look for the lowest *common path* between the inner and outer
    paths. This is a superset of the originally intended logic, but is convenient
    until we have a good solution for the dbt templater project root path.

    * If there is no common path (e.g. different drives on Windows), the outer
      path is yielded first, then the paths from the root of the inner path's
      drive down to the inner path.
    * If there is a common path, then that common path is yielded first, and then
      paths leading up to the inner path are yielded. Unless the inner path is a
      subdirectory of the outer path, the *outer path is not yielded*.

    In both scenarios, the inner path is always the last path to be yielded.
    """
    inner_path = inner_path.absolute()
    outer_path = outer_path.absolute()

    # If we've been passed a file and not a directory,
    # then go straight to the directory.
    # NOTE: We only check this for the inner path.
    if not inner_path.is_dir():
        inner_path = inner_path.parent

    common_path: Optional[Path]
    try:
        common_path = Path(os.path.commonpath([inner_path, outer_path])).absolute()
    except ValueError:
        # Getting a value error means that we're likely on a windows system
        # and have been provided a `inner_path` and `outer_path` which are
        # in different drives. In this situation, there's no shared path,
        # so we can't walk between the two. Instead we walk the inner
        # path's own drive (see below), so that config files on that drive
        # are still picked up.
        # https://github.com/sqlfluff/sqlfluff/issues/7091
        common_path = None

    # NOTE: I think the following logic here isn't correct. It is too expansive
    # in the search locations for config files. Correcting that without access
    # to the root project location for a dbt project and therefore allowing a
    # a more accurate search is not feasible. In future that path should somehow
    # be made available here.

    if not common_path:
        # There's no shared path (e.g. different drives on Windows), so we
        # can't walk between the two paths. Still yield the outer path (it
        # may hold relevant config, e.g. the working directory), then walk
        # from the root of the inner path's drive down to the inner path, so
        # that config files in intermediate directories on that drive are
        # also found.
        # https://github.com/sqlfluff/sqlfluff/issues/7091
        yield outer_path.resolve()
        path_to_visit = Path(inner_path.anchor)
    else:
        # we have a sub path! We can load nested paths
        path_to_visit = common_path

    while path_to_visit != inner_path:
        yield path_to_visit.resolve()
        next_path_to_visit = (
            path_to_visit / inner_path.relative_to(path_to_visit).parts[0]
        )
        if next_path_to_visit == path_to_visit:  # pragma: no cover
            # we're not making progress...
            # [prevent infinite loop]
            break
        path_to_visit = next_path_to_visit

    yield inner_path.resolve()
