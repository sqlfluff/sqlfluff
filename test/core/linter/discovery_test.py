"""Tests the path routines from the Linter class."""

import os

import pytest

from sqlfluff.core import FluffConfig, Linter
from sqlfluff.core.errors import SQLFluffUserError
from sqlfluff.core.linter.discovery import (
    _load_configfile,
    _load_specs_from_lines,
    paths_from_path,
)


def normalise_paths(paths):
    """Test normalising paths.

    NB Paths on difference platforms might look different, so this
    makes them comparable.
    """
    return {pth.replace("/", ".").replace("\\", ".") for pth in paths}


def test__linter__path_from_paths__dir():
    """Test extracting paths from directories."""
    paths = paths_from_path("test/fixtures/lexer")
    assert normalise_paths(paths) == {
        "test.fixtures.lexer.block_comment.sql",
        "test.fixtures.lexer.inline_comment.sql",
        "test.fixtures.lexer.basic.sql",
    }


def test__linter__path_from_paths__default():
    """Test .sql files are found by default."""
    paths = normalise_paths(paths_from_path("test/fixtures/linter"))
    assert "test.fixtures.linter.passing.sql" in paths
    assert "test.fixtures.linter.passing_cap_extension.SQL" in paths
    assert "test.fixtures.linter.discovery_file.txt" not in paths


def test__linter__path_from_paths__exts():
    """Test configuration of file discovery."""
    paths = normalise_paths(
        paths_from_path("test/fixtures/linter", target_file_exts=[".txt", ".txt.j2"])
    )
    assert "test.fixtures.linter.passing.sql" not in paths
    assert "test.fixtures.linter.passing_cap_extension.SQL" not in paths
    assert "test.fixtures.linter.discovery_file.txt" in paths
    assert "test.fixtures.linter.discovery_file.txt.j2" in paths


def test__linter__path_from_paths__file():
    """Test extracting paths from a file path."""
    paths = paths_from_path("test/fixtures/linter/indentation_errors.sql")
    assert normalise_paths(paths) == {"test.fixtures.linter.indentation_errors.sql"}


def test__linter__path_from_paths__not_exist():
    """Test that the right errors are raise when a file doesn't exist."""
    with pytest.raises(SQLFluffUserError):
        paths_from_path("asflekjfhsakuefhse")


def test__linter__path_from_paths__not_exist_ignore():
    """Test extracting paths from a file path."""
    paths = paths_from_path("asflekjfhsakuefhse", ignore_non_existent_files=True)
    assert len(paths) == 0


def test__linter__path_from_paths__explicit_ignore():
    """Test ignoring files that were passed explicitly."""
    paths = paths_from_path(
        "test/fixtures/linter/sqlfluffignore/path_a/query_a.sql",
        ignore_non_existent_files=True,
        ignore_files=True,
        working_path="test/fixtures/linter/sqlfluffignore/",
    )
    assert len(paths) == 0


def test__linter__path_from_paths__sqlfluffignore_current_directory():
    """Test that .sqlfluffignore in the current directory is read when dir given."""
    oldcwd = os.getcwd()
    try:
        os.chdir("test/fixtures/linter/sqlfluffignore")
        paths = paths_from_path(
            "path_a/",
            ignore_non_existent_files=True,
            ignore_files=True,
            working_path="test/fixtures/linter/sqlfluffignore/",
        )
        assert len(paths) == 0
    finally:
        os.chdir(oldcwd)


def test__linter__path_from_paths__dot():
    """Test extracting paths from a dot."""
    # Use set theory to check that we get AT LEAST these files
    assert normalise_paths(paths_from_path(".")) >= {
        "test.fixtures.lexer.block_comment.sql",
        "test.fixtures.lexer.inline_comment.sql",
        "test.fixtures.lexer.basic.sql",
    }


@pytest.mark.parametrize(
    "path",
    [
        "test/fixtures/linter/sqlfluffignore",
        "test/fixtures/linter/sqlfluffignore/",
        "test/fixtures/linter/sqlfluffignore/.",
    ],
)
def test__linter__path_from_paths__ignore(path):
    """Test extracting paths from a dot."""
    # We should only get query_b, because of the sqlfluffignore files.
    assert normalise_paths(paths_from_path(path)) == {
        "test.fixtures.linter.sqlfluffignore.path_b.query_b.sql"
    }


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig"])
def test__linter__path_from_paths__ignore_utf8(tmp_path, cp949_locale, encoding):
    """Test that ignore files are read as UTF-8, whatever the locale."""
    (tmp_path / "모델").mkdir()
    (tmp_path / "모델" / "ignored.sql").write_text("SELECT 1\n", encoding="utf-8")
    (tmp_path / "found.sql").write_text("SELECT 1\n", encoding="utf-8")
    (tmp_path / ".sqlfluffignore").write_text(
        "모델/\n# 모델 폴더는 제외\n", encoding=encoding
    )

    paths = paths_from_path(str(tmp_path))

    assert [os.path.basename(path) for path in paths] == ["found.sql"]


@pytest.mark.parametrize(
    ("case_insensitive", "expected"),
    [
        (True, {"KEEP.sql", "other.sql"}),
        (False, {"KEEP.sql", "other.sql", "Skip.sql", "query.sql"}),
    ],
)
@pytest.mark.parametrize(
    ("ignore_filename", "ignore_content"),
    [
        (".sqlfluffignore", "database/*.SQL\n!Database/keep.sql\nARCHIVE/\n"),
        (
            ".sqlfluff",
            "[sqlfluff]\nignore_paths = database/*.SQL, !Database/keep.sql, ARCHIVE/\n",
        ),
    ],
)
def test__linter__path_from_paths__ignore_case(
    tmp_path, ignore_filename, ignore_content, case_insensitive, expected
):
    """Test that ignore patterns only ignore case when configured to."""
    for name in (
        "Database/Skip.sql",
        "Database/KEEP.sql",
        "Archive/query.sql",
        "other.sql",
    ):
        sql_file = tmp_path / name
        sql_file.parent.mkdir(exist_ok=True)
        sql_file.write_text("SELECT 1\n", encoding="utf-8")
    (tmp_path / ignore_filename).write_text(ignore_content, encoding="utf-8")

    # Test both walking the directory, and passing each file explicitly.
    walked = paths_from_path(
        str(tmp_path), ignore_paths_case_insensitive=case_insensitive
    )
    explicit = [
        path
        for sql_file in tmp_path.rglob("*.sql")
        for path in paths_from_path(
            str(sql_file), ignore_paths_case_insensitive=case_insensitive
        )
    ]

    assert {os.path.basename(path) for path in walked} == expected
    assert {os.path.basename(path) for path in explicit} == expected


@pytest.mark.parametrize(
    ("pattern", "filename"),
    [
        # Sigma has two lowercase forms, so lowercasing is not enough.
        ("Σ.sql", "ς.sql"),
        ("ΟΔΟΣ*", "ΟΔΟΣ.sql"),
    ],
)
def test__linter__path_from_paths__ignore_case_unicode(tmp_path, pattern, filename):
    """Test that case-insensitive ignore patterns use Unicode case folding."""
    (tmp_path / filename).write_text("SELECT 1\n", encoding="utf-8")
    (tmp_path / ".sqlfluffignore").write_text(pattern, encoding="utf-8")

    assert paths_from_path(str(tmp_path), ignore_paths_case_insensitive=True) == []


@pytest.mark.parametrize(("setting", "n_files"), [("", 1), ("True", 0), ("False", 1)])
def test__linter__ignore_paths_case_insensitive__config(tmp_path, setting, n_files):
    """Test that the config option reaches every way of finding files."""
    config = "[sqlfluff]\ndialect = ansi\n"
    if setting:
        config += f"ignore_paths_case_insensitive = {setting}\n"
    (tmp_path / ".sqlfluff").write_text(config, encoding="utf-8")
    (tmp_path / ".sqlfluffignore").write_text("database/*.SQL\n", encoding="utf-8")
    sql_file = tmp_path / "Database" / "skip.sql"
    sql_file.parent.mkdir()
    sql_file.write_text("SELECT 1\n", encoding="utf-8")
    linter = Linter(config=FluffConfig.from_path(str(tmp_path)))

    assert len(linter.lint_paths((str(tmp_path),)).get_violations()) == 0
    assert len(linter.lint_paths((str(tmp_path),)).as_records()) == n_files
    assert len(list(linter.parse_path(str(tmp_path)))) == n_files
    stdin = linter.lint_string_wrapped("SELECT 1\n", stdin_filename=str(sql_file))
    assert len(stdin.as_records()) == n_files


def test__linter__path_from_paths__specific_bad_ext():
    """Test we get no match if a path with the wrong extension is passed."""
    assert paths_from_path("README.md") == []


def test__linter__load_configfile__ignore_paths_with_spaces(tmp_path):
    """Test that ini ignore_paths entries after ", " are honoured.

    The natural spelling "a.sql, sub/, c.sql" in a .sqlfluff file
    previously only honoured the first pattern, because the split
    results were not stripped before building the ignore spec.
    """
    (tmp_path / ".sqlfluff").write_text(
        "[sqlfluff]\nignore_paths = a.sql, sub/, c.sql\n", encoding="utf-8"
    )
    record = _load_configfile(str(tmp_path), ".sqlfluff")
    assert record is not None
    _, _, spec = record
    assert spec.match_file("a.sql")
    assert spec.match_file("sub/query.sql")
    assert spec.match_file("c.sql")
    assert not spec.match_file("other.sql")


@pytest.mark.parametrize(
    ("lines", "expected_msg"),
    [
        (12345, "Error parsing ignore patterns in <test>"),
        (["\\"], r"Error parsing ignore patterns in <test>: ['\\']"),
    ],
)
def test__linter__load_specs_from_lines(lines, expected_msg):
    """Test the unhappy path of _load_specs_from_lines.

    This is typically if we pass something un-iterable,
    or an invalid pattern.
    """
    with pytest.raises(SQLFluffUserError) as exc_info:
        _load_specs_from_lines(lines, "<test>")
    assert str(exc_info.value) == expected_msg


@pytest.mark.parametrize(
    "lines",
    [
        ["ignored.sql", "!"],
        # As read from an ignore file, the line keeps its newline,
        # and trailing whitespace does not change the meaning.
        ["ignored.sql", "! \n"],
    ],
)
def test__linter__load_specs_from_lines__bare_exclamation(lines):
    """A bare "!" is a no-op, as in gitignore.

    pathspec>=1.2 treats it that way, older versions raise an error,
    so _load_specs_from_lines drops it for consistent behaviour.
    """
    spec = _load_specs_from_lines(lines, "<test>")
    assert not spec.match_file("query.sql")
    assert spec.match_file("ignored.sql")


def test_discovery_globs(tmp_path, monkeypatch):
    """Expand file globs with the usual extension and nested ignore checks."""
    monkeypatch.chdir(tmp_path)
    sub = tmp_path / "nested"
    sub.mkdir()
    (sub / ".sqlfluffignore").write_text("skip.sql")
    for name in ("a.sql", "a.txt", "nested/b.sql", "nested/skip.sql"):
        (tmp_path / name).touch()
    assert paths_from_path("*.sql", working_path=str(tmp_path)) == ["a.sql"]
    assert paths_from_path("**/*.*", working_path=str(tmp_path)) == [
        "a.sql",
        os.path.join("nested", "b.sql"),
    ]
    assert paths_from_path(str(sub / "?.sql"), working_path=str(tmp_path)) == [
        str(sub / "b.sql")
    ]
    (tmp_path / "[a].sql").touch()
    assert paths_from_path("[a].sql") == ["[a].sql"]
    with pytest.raises(SQLFluffUserError):
        paths_from_path("*.sql" + os.sep)
    with pytest.raises(SQLFluffUserError):
        paths_from_path("missing*.sql")
    assert paths_from_path("missing*.sql", ignore_non_existent_files=True) == []


def test_glob_uses_configured_extensions_and_ignore_settings(tmp_path):
    """A glob respects custom suffixes and an opt-out of ignore processing."""
    (tmp_path / "a.ddl").touch()
    (tmp_path / "b.sql").touch()
    (tmp_path / ".sqlfluffignore").write_text("a.ddl")
    pattern = str(tmp_path / "*.*")
    assert paths_from_path(pattern, target_file_exts=(".ddl",)) == []
    assert paths_from_path(pattern, target_file_exts=(".ddl",), ignore_files=False) == [
        str(tmp_path / "a.ddl")
    ]


def test_recursive_glob_skips_directory_symlinks(tmp_path):
    """Never follow a link outside the tree or back to a parent directory."""
    root = tmp_path / "models"
    nested = root / "nested"
    nested.mkdir(parents=True)
    (nested / "inside.sql").touch()
    (tmp_path / "other").mkdir()
    (tmp_path / "other" / "outside.sql").touch()
    try:
        (nested / "loop").symlink_to(root, target_is_directory=True)
        (root / "external").symlink_to(tmp_path / "other", target_is_directory=True)
    except OSError:
        pytest.skip("Directory symlinks unavailable")
    assert paths_from_path(str(root / "**" / "*.sql")) == [str(nested / "inside.sql")]
