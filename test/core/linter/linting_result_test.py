"""Tests for LintingResult encoding behavior."""

import builtins
import csv
import os
from unittest.mock import MagicMock

from sqlfluff.core.linter.linting_result import LintingResult


def test_persist_timing_records_uses_utf8(tmp_path, monkeypatch):
    """Ensure persist_timing_records writes UTF-8 even under non-UTF-8 defaults."""
    csv_path = tmp_path / "timings.csv"
    unicode_filepath = "queries/café_résumé.sql"

    record = {
        "filepath": unicode_filepath,
        "statistics": {
            "source_chars": 10,
            "templated_chars": 10,
            "segments": 2,
            "raw_segments": 2,
        },
        "timings": {
            "templating": 0.1,
            "lexing": 0.1,
            "parsing": 0.1,
            "linting": 0.1,
        },
    }
    linted_dir = MagicMock()
    linted_dir.as_records.return_value = [record]

    result = LintingResult()
    result.paths = [linted_dir]

    real_open = builtins.open

    def open_with_ascii_default(file, mode="r", *args, **kwargs):
        is_target = isinstance(file, (str, os.PathLike)) and os.fspath(file) == os.fspath(
            csv_path
        )
        if is_target and "b" not in mode and kwargs.get("encoding") is None:
            kwargs["encoding"] = "ascii"
        return real_open(file, mode, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", open_with_ascii_default)

    result.persist_timing_records(str(csv_path))

    with real_open(csv_path, encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))

    assert len(rows) == 1
    assert rows[0]["path"] == unicode_filepath
