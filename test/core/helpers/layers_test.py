"""Guard the helpers layer against upper-layer imports."""

import ast
from pathlib import Path

HELPERS_DIR = (
    Path(__file__).resolve().parents[3] / "src" / "sqlfluff" / "core" / "helpers"
)
FORBIDDEN_PREFIXES = (
    "sqlfluff.core.parser",
    "sqlfluff.core.rules",
    "sqlfluff.core.linter",
    "sqlfluff.api",
    "sqlfluff.cli",
    "sqlfluff.dialects",
    "sqlfluff.rules",
    "sqlfluff.utils",
)


def _imported_modules(path: Path) -> set[str]:
    """Return module names imported by a Python file."""
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module)
    return imported


def test__helpers__do_not_import_upper_layers():
    """`sqlfluff.core.helpers` must stay independent of upper layers."""
    violations: list[str] = []
    for path in sorted(HELPERS_DIR.glob("*.py")):
        for module in sorted(_imported_modules(path)):
            if module.startswith(FORBIDDEN_PREFIXES):
                violations.append(f"{path.name} imports {module}")
    assert violations == []
