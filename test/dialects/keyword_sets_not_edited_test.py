"""Tests that no dialect edits its reserved_keywords or unreserved_keywords.

A dialect's reserved_keywords and unreserved_keywords sets are published from
its keyword declaration. Dialects used to set keywords by editing those sets,
and code written that way still arrives. An edit before the dialect declares is
silently lost, because declaring replaces the sets; one after makes parsing,
which reads the declaration, disagree with lint rules, which read the sets.
Nothing at run time can stop the edit (see Dialect._publish_keywords()), so
this reads the dialect source instead, and fails on the old way of doing it.

The keyword audit also fails a dialect whose sets don't match its declaration,
which catches edits after declaring that this can't see, such as one made
through another name for the set.

This scan could go if the dialects, segment generators and lint rules in this
repository read dialect.keyword_resolution instead: the two sets would then be
only a read view for plugins, with nothing here that could edit them.
"""

import ast
from pathlib import Path

import pytest

DIALECTS_DIR = Path(__file__).parents[2] / "src" / "sqlfluff" / "dialects"

# The sets published from a dialect's keyword declaration.
KEYWORD_SET_LABELS = frozenset({"reserved_keywords", "unreserved_keywords"})

# The set methods that change the set they're called on.
EDITING_METHODS = frozenset(
    {
        "add",
        "clear",
        "difference_update",
        "discard",
        "intersection_update",
        "pop",
        "remove",
        "symmetric_difference_update",
        "update",
    }
)


def _label_argument(call: ast.Call) -> str:
    """The label the call is given, if it's reserved_keywords or unreserved_keywords.

    Either as the first positional argument or by keyword: sets(label=...)
    and update_keywords_set_from_multiline_string(set_label=...).
    """
    candidates = call.args[:1] + [keyword.value for keyword in call.keywords]
    for candidate in candidates:
        if (
            isinstance(candidate, ast.Constant)
            and candidate.value in KEYWORD_SET_LABELS
        ):
            return str(candidate.value)
    return ""


def keyword_set_edits(source: str) -> list[tuple[int, str]]:
    """Each line that edits reserved_keywords or unreserved_keywords, and which.

    An edit is a set-changing method called straight on
    something.sets("reserved_keywords") or .sets("unreserved_keywords"), or
    update_keywords_set_from_multiline_string() given one of those labels.
    Reading the sets is fine.
    """
    edits = []
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
            continue
        method = node.func
        if method.attr == "update_keywords_set_from_multiline_string":
            label = _label_argument(node)
            if label:
                edits.append((node.lineno, label))
            continue
        if method.attr not in EDITING_METHODS:
            continue
        target = method.value
        if (
            isinstance(target, ast.Call)
            and isinstance(target.func, ast.Attribute)
            and target.func.attr == "sets"
        ):
            label = _label_argument(target)
            if label:
                edits.append((node.lineno, label))
    return sorted(edits)


def test_the_scan_finds_edits_and_ignores_reads() -> None:
    """Test the scan on each kind of edit, and on reads it must allow."""
    source = """
d.sets("reserved_keywords").add("FOO")
d.sets("unreserved_keywords").update(["BAR"])
d.sets("reserved_keywords").clear()
d.update_keywords_set_from_multiline_string("unreserved_keywords", words)
d.sets(label="reserved_keywords").discard("FOO")
d.update_keywords_set_from_multiline_string(set_label="reserved_keywords", values=w)
words = set(ansi.sets("reserved_keywords")) - {"X"}
d.sets("datetime_units").update(["DAY"])
d.update_keywords_set_from_multiline_string("bare_functions", words)
"""

    assert keyword_set_edits(source) == [
        (2, "reserved_keywords"),
        (3, "unreserved_keywords"),
        (4, "reserved_keywords"),
        (5, "unreserved_keywords"),
        (6, "reserved_keywords"),
        (7, "reserved_keywords"),
    ]


@pytest.mark.parametrize(
    "path", sorted(DIALECTS_DIR.glob("dialect_*.py")), ids=lambda path: path.stem
)
def test_no_dialect_edits_its_keyword_sets(path: Path) -> None:
    """Test that the dialect declares its keywords, not editing the two sets."""
    edits = keyword_set_edits(path.read_text(encoding="utf-8"))

    assert not edits, "\n".join(
        f"{path.name}:{line} edits {label} by hand. Declare keywords with "
        "set_keywords() or extend_keywords() instead: declaring replaces the "
        "sets, so an edit before it is silently lost, and one after makes "
        "parsing and linting disagree."
        for line, label in edits
    )
