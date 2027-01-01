"""Tests for the repository's advisory grammar checks."""

import json
import sys
from dataclasses import asdict, replace
from difflib import unified_diff
from pathlib import Path

import pytest

from sqlfluff.core.dialects import Dialect
from sqlfluff.core.parser import BaseSegment, Indent, KeywordSegment, StringLexer
from sqlfluff.core.parser.grammar import (
    AnyNumberOf,
    AnySetOf,
    Bracketed,
    Delimited,
    OneOf,
    OptionallyBracketed,
    Ref,
    Sequence,
)
from sqlfluff.core.parser.matchable import Matchable
from sqlfluff.core.parser.parsers import RegexParser, StringParser
from sqlfluff.core.parser.types import DialectElementType, ParseMode
from utils.grammar_analysis.__main__ import main
from utils.grammar_analysis.review import ReviewFinding, review_findings
from utils.grammar_analysis.smells import GrammarFinding, find_smells
from utils.grammar_analysis.sources import GrammarSources, SourceLocation


def _dialect(**definitions: DialectElementType) -> Dialect:
    return Dialect(
        "test",
        "Root",
        lexer_matchers=[StringLexer("test", "A", KeywordSegment)],
        library=definitions,
    ).expand()


def _findings(grammar: Matchable) -> list[GrammarFinding]:
    return list(find_smells(_dialect(Root=grammar)))


@pytest.mark.parametrize(
    "grammar,rule",
    [
        (Sequence("A", Sequence("B")), "GL01"),
        (OneOf("A", OneOf("B")), "GL01"),
        (AnyNumberOf("A", OneOf("B")), "GL01"),
        (Sequence("A", Sequence("B", "C")), "GL02"),
        (AnyNumberOf("A", OneOf("B", "C")), "GL03"),
        (Delimited("A", OneOf("B", "C")), "GL03"),
        (OneOf("A", "B", Ref.keyword("A")), "GL04"),
        (AnySetOf("A", Ref.keyword("B", optional=True)), "GL05"),
        (Delimited("A", Ref.keyword("B", optional=True)), "GL05"),
    ],
)
def test_grammar_analysis_reports_expected_rule(grammar: Matchable, rule: str) -> None:
    """Report the rule at the positional child within the definition."""
    (finding,) = _findings(grammar)
    assert finding.rule_id == rule
    assert finding.dialect == "test"
    assert finding.grammar_name == "Root"
    assert finding.node_path == (
        "grammar",
        "elements[2]" if rule == "GL04" else "elements[1]",
    )
    if rule == "GL04":
        assert finding.evidence["first_path"] == "grammar.elements[0]"


@pytest.mark.parametrize(
    "grammar",
    [
        OneOf("A"),
        Sequence("A"),
        Sequence(Ref("A", optional=True), "B"),
        Sequence("A", Sequence(Ref("B", optional=True))),
        Sequence("A", Sequence(Ref("B", optional=True), Ref("C", optional=True))),
        Sequence("A", Sequence("B", "C", optional=True)),
        Sequence("A", Sequence("B", "C", allow_gaps=False)),
        Sequence("A", Sequence("B", "C", terminators=["END"])),
        Sequence("A", Sequence("B", "C", parse_mode=ParseMode.GREEDY)),
        Sequence("A", Sequence("B", "C"), allow_gaps=False),
        Sequence("A", Indent, Sequence("B", "C")),
        Sequence("A", Sequence(Indent, "B", "C")),
        Sequence("A", OneOf("B", exclude=Ref("C"))),
        Sequence("A", OneOf("B", "C")),
        AnySetOf("A", OneOf("B", "C")),
        AnyNumberOf("A", OneOf("B", "C"), max_times_per_element=2),
        AnyNumberOf("A", "A"),
        OneOf("A", AnyNumberOf("B")),
        Bracketed(OneOf("A", optional=True)),
        OptionallyBracketed(Ref("A", optional=True)),
    ],
)
def test_grammar_analysis_preserves_meaningful_structure(grammar: Matchable) -> None:
    """Skip wrappers and forms whose context or parameters matter."""
    assert not _findings(grammar)


@pytest.mark.parametrize(
    "parent,wrapper,rule", [(Sequence, Sequence, "GL02"), (AnyNumberOf, OneOf, "GL03")]
)
def test_preserves_named_helper_and_reports_anonymous_wrapper(
    parent: type[Sequence] | type[AnyNumberOf],
    wrapper: type[Sequence] | type[OneOf],
    rule: str,
) -> None:
    """Distinguish a single-use class helper from an identical inline wrapper."""

    class TestSegment(BaseSegment):
        """A segment with named and inline wrappers."""

        type = "test"
        _helper = wrapper("B", "C")
        match_grammar = parent("A", _helper, wrapper("B", "C"))

    (finding,) = find_smells(_dialect(Root=TestSegment))
    assert finding.rule_id == rule
    assert finding.node_path == ("match_grammar", "elements[2]")


@pytest.mark.parametrize(
    "parent,wrapper,rule", [(Bracketed, Sequence, "GL02"), (OneOf, OneOf, "GL03")]
)
def test_checks_inside_inherited_named_helper(
    parent: type[Bracketed] | type[OneOf],
    wrapper: type[Sequence] | type[OneOf],
    rule: str,
) -> None:
    """Keep the inherited helper and report an anonymous wrapper within it."""

    class BaseTestSegment(BaseSegment):
        """A segment defining a helper for subclasses."""

        type = "test"
        _helper = wrapper("B", wrapper("C", "D"))

    class TestSegment(BaseTestSegment):
        """A segment using the inherited helper."""

        match_grammar = parent(BaseTestSegment._helper)

    (finding,) = find_smells(_dialect(Root=TestSegment))
    assert finding.rule_id == rule
    assert finding.node_path == ("match_grammar", "elements[0]", "elements[1]")


@pytest.mark.parametrize("parent,wrapper", [(Sequence, Sequence), (OneOf, OneOf)])
def test_preserves_reused_segment_match_grammar(
    parent: type[Sequence] | type[OneOf],
    wrapper: type[Sequence] | type[OneOf],
) -> None:
    """Keep a sibling or base segment's match_grammar when composed in a wrapper."""

    class SharedSegment(BaseSegment):
        """A sibling segment whose match_grammar is reused."""

        type = "shared"
        match_grammar = wrapper("B", "C")

    class BaseSegmentWithMatch(BaseSegment):
        """A base segment whose match_grammar is reused by its subclass."""

        type = "composed"
        match_grammar = wrapper("D", "E")

    class ComposedSegment(BaseSegmentWithMatch):
        """A segment composing both sibling and base match_grammars."""

        match_grammar = parent(
            "A",
            SharedSegment.match_grammar,
            BaseSegmentWithMatch.match_grammar,
        )

    assert not list(
        find_smells(_dialect(Shared=SharedSegment, Composed=ComposedSegment))
    )


@pytest.mark.parametrize("wrapper", [Sequence, OneOf])
def test_gl01_still_reports_named_singleton_wrapper(
    wrapper: type[Sequence] | type[OneOf],
) -> None:
    """Keep reporting named singleton wrappers under GL01."""

    class TestSegment(BaseSegment):
        """A segment with a named singleton wrapper."""

        type = "test"
        _helper = wrapper("B")
        match_grammar = wrapper("A", _helper)

    (finding,) = find_smells(_dialect(Root=TestSegment))
    assert finding.rule_id == "GL01"
    assert finding.node_path == ("match_grammar", "elements[1]")


def test_grammar_analysis_handles_generated_branches() -> None:
    """Visit an optionally bracketed body once and honour copy modifications."""
    group = OptionallyBracketed(OneOf("A", "A"), "B")
    (finding,) = _findings(group)
    assert finding.rule_id == "GL04"
    assert finding.node_path == (
        "grammar",
        "elements[0]",
        "elements[0]",
        "elements[1]",
    )
    modified = group.copy(insert=[OneOf("C", "C")], at=0)
    assert [finding.node_path for finding in _findings(modified)] == [
        ("grammar", "elements[0]", "elements[1]"),
        ("grammar", "elements[1]", "elements[0]", "elements[1]"),
        ("grammar", "elements[2]", "elements[0]", "elements[1]"),
    ]


@pytest.mark.parametrize(
    "left,right",
    [
        (Sequence("A", "B"), Sequence("B", "A")),
        (Ref("A", terminators=["B"]), Ref("A", terminators=["C"])),
        (Ref("A", exclude=Ref("B")), Ref("A", exclude=Ref("C"))),
        (Ref("A", reset_terminators=True), Ref("A")),
        (Delimited("A", delimiter="B"), Delimited("A", delimiter="C")),
        (Bracketed("A", bracket_type="round"), Bracketed("A", bracket_type="square")),
        (
            Bracketed("A", start_bracket=Ref("B")),
            Bracketed("A", start_bracket=Ref("C")),
        ),
        (
            RegexParser("A", KeywordSegment),
            RegexParser("A", KeywordSegment, ignore_case=False),
        ),
        (
            StringParser("A", KeywordSegment, type="first"),
            StringParser("A", KeywordSegment, type="second"),
        ),
    ],
)
def test_duplicate_check_uses_matching_parameters(
    left: Matchable, right: Matchable
) -> None:
    """Avoid equality shortcuts that overlook matching behavior or output."""
    assert not _findings(OneOf(left, right))


def test_duplicate_check_skips_unknown_matcher_and_cache_collision() -> None:
    """An unrecognised matcher or cache collision can make equality unsafe."""

    class CustomSequence(Sequence):
        """A matcher the analyser does not understand."""

    first = Sequence("A", "B")
    modified = first.copy(insert=[Ref.keyword("C")])
    assert first.cache_key() == modified.cache_key()
    assert not _findings(
        OneOf(
            first,
            Sequence("A", "B"),
            modified,
            CustomSequence("D"),
            CustomSequence("D"),
        )
    )


def test_grammar_analysis_uses_named_definitions_and_auxiliary_paths() -> None:
    """Scan segment grammars separately and reach children of auxiliary matchers."""

    class TestSegment(BaseSegment):
        """A named segment for testing grammar paths."""

        type = "test"
        match_grammar = Ref("Self", exclude=OneOf("A", "A"))

    dialect = _dialect(TestSegment=TestSegment, Self=Ref("Self"))
    (finding,) = find_smells(dialect, "TestSegment")
    assert finding.node_path == ("match_grammar", "exclude", "elements[1]")
    assert not list(find_smells(dialect, "Self"))


def test_grammar_sources_locate_shorthand_and_shared_alternatives() -> None:
    """Locate later arguments even when they lack their own constructor call."""
    path = Path(__file__).resolve()
    sources = GrammarSources(path.parent)
    with sources.capture():
        shared = Ref("Shared")
        root = OneOf(
            "FIRST",
            shared,
            "FIRST",  # repeated shorthand
            shared,  # repeated reference
        )

    lines = path.read_text(encoding="utf-8").splitlines()
    findings = list(find_smells(_dialect(Root=root), sources=sources))
    assert len(findings) == 2
    for finding, marker in zip(findings, ("repeated shorthand", "repeated reference")):
        assert finding.rule_id == "GL04"
        assert finding.source is not None
        assert finding.source.file == "test/utils/grammar_analysis_test.py"
        assert marker in lines[finding.source.line - 1]


def test_grammar_sources_follow_copied_and_inserted_arguments() -> None:
    """Keep authored locations when a dialect moves the effective indices."""
    path = Path(__file__).resolve()
    sources = GrammarSources(path.parent)
    with sources.capture():

        class BaseTestSegment(BaseSegment):
            """A segment with a duplicate in its base grammar."""

            type = "test"
            match_grammar = OneOf(
                "FIRST",
                "REMOVED",
                "FIRST",  # inherited duplicate
            )

        class TestSegment(BaseTestSegment):
            """A segment adding its own duplicate."""

            match_grammar = BaseTestSegment.match_grammar.copy(
                insert=[
                    "INSERTED",
                    "INSERTED",  # inserted duplicate
                ],
                at=1,
                remove=["REMOVED"],
            )

    lines = path.read_text(encoding="utf-8").splitlines()
    inserted, inherited = find_smells(_dialect(Root=TestSegment), sources=sources)
    assert inserted.node_path == ("match_grammar", "elements[2]")
    assert inherited.node_path == ("match_grammar", "elements[3]")
    assert inserted.source is not None
    assert inherited.source is not None
    assert "inserted duplicate" in lines[inserted.source.line - 1]
    assert "inherited duplicate" in lines[inherited.source.line - 1]


def test_keyword_shorthand_in_string_accepting_arguments() -> None:
    """Find direct keyword calls, including the positions edited by copies."""
    path = Path(__file__).resolve()
    sources = GrammarSources(path.parent)
    with sources.capture():
        base = Sequence(
            Ref.keyword("SELECT"),
            "REMOVE_ME",
            "LAST",
            terminators=(Ref.keyword("STOP"),),
        )
        modified = base.copy(
            [Ref.keyword("FROM")],
            before=Ref.keyword("LAST"),
            remove=[Ref.keyword("REMOVE_ME")],
            terminators=[Ref.keyword("END")],
        )
        root = OneOf(
            modified.copy(),
            Delimited("A", delimiter=Ref.keyword("AND")),
            OptionallyBracketed(Ref.keyword(keyword="BETWEEN")),
        )

    findings = list(find_smells(_dialect(Root=root), sources=sources))
    assert {
        finding.evidence["keyword"]: finding.node_path[-1] for finding in findings
    } == {
        "SELECT": "elements[0]",
        "FROM": "elements[1]",
        "LAST": "before",
        "REMOVE_ME": "remove[0]",
        "STOP": "terminators[0]",
        "END": "terminators[1]",
        "AND": "delimiter",
        "BETWEEN": "elements[0]",
    }
    assert len(findings) == 8
    lines = path.read_text(encoding="utf-8").splitlines()
    for finding in findings:
        assert finding.rule_id == "GL06"
        assert finding.source is not None
        assert f'"{finding.evidence["keyword"]}"' in lines[finding.source.line - 1]


def test_keyword_shorthand_keeps_required_references() -> None:
    """Preserve options, indirect expressions, and slots that require matchers."""
    sources = GrammarSources(Path(__file__).resolve().parent)
    with sources.capture():
        name = "VARIABLE"
        shared = Ref.keyword("SHARED")
        root = OneOf(
            Sequence(
                "LITERAL",
                Ref.keyword("OPTIONAL", optional=True),
                Ref.keyword("EXPLICIT", optional=False),
                Ref.keyword("POSITIONAL", True),
                Ref.keyword(name),
                shared,
                Ref("ManuallyNamedKeywordSegment"),
            ),
            Ref("Value", exclude=Ref.keyword("EXCLUDED")),
            Bracketed("CONTENT", start_bracket=Ref.keyword("START")),
        )
        standalone = Ref.keyword("STANDALONE")
    assert not list(
        find_smells(_dialect(Root=root, Standalone=standalone), sources=sources)
    )


def _review_patch(tmp_path: Path, base: str, head: str) -> list[ReviewFinding]:
    sources_path = Path("src/sqlfluff/dialects/dialect_test.py")
    reports = []
    for label, text in (("base", base), ("head", head)):
        root = tmp_path / label
        path = root / sources_path
        path.parent.mkdir(parents=True)
        path.write_text(text, encoding="utf-8")
        sources = GrammarSources(root=root)
        namespace: dict[str, object] = {
            "Sequence": Sequence,
            "OneOf": OneOf,
            "Ref": Ref,
        }
        with sources.capture():
            exec(compile(text, str(path), "exec"), namespace)
        matcher = namespace["Root"]
        assert isinstance(matcher, Matchable)
        reports.append(list(find_smells(_dialect(Root=matcher), sources=sources)))

    diff = "\n".join(
        unified_diff(
            base.splitlines(),
            head.splitlines(),
            f"a/{sources_path.as_posix()}",
            f"b/{sources_path.as_posix()}",
            n=0,
            lineterm="",
        )
    )
    return review_findings(reports[0], reports[1], diff)


def test_review_anchors_new_keyword_shorthand_finding(tmp_path: Path) -> None:
    """Report the explicit call in the patch, including copy insertions."""
    base = 'Root = OneOf("A").copy(insert=["B"])\n'
    head = base.replace('"B"', 'Ref.keyword("B")')
    (item,) = _review_patch(tmp_path, base, head)
    assert item.finding.rule_id == "GL06"
    assert item.finding.source is not None
    assert item.finding.source.line == 1
    assert item.anchor == SourceLocation(item.finding.source.file, 1)
    assert item.finding.suggested_change == 'Use `"B"`.'


def test_review_anchors_duplicate_inserted_as_single_keyword(tmp_path: Path) -> None:
    """Keep the source location when a scalar string is inserted as one element."""
    base = 'Root = OneOf("A").copy(\n    insert="B"\n)\n'
    (item,) = _review_patch(tmp_path, base, base.replace('insert="B"', 'insert="A"'))
    assert item.finding.rule_id == "GL04"
    assert item.anchor == SourceLocation("src/sqlfluff/dialects/dialect_test.py", 2)


def test_review_anchors_gl02_inside_existing_wrapper(tmp_path: Path) -> None:
    """Report the changed child line when the sequence starts outside the patch."""
    base = 'Root = Sequence(\n    "A",\n    Sequence(\n        "B",\n    ),\n)\n'
    head = base.replace('        "B",\n', '        "B",\n        "C",\n')
    (item,) = _review_patch(tmp_path, base, head)
    assert item.finding.rule_id == "GL02"
    assert item.finding.source is not None
    assert item.finding.source.line == 3
    assert item.anchor is not None
    assert item.anchor.line == 5


@pytest.mark.parametrize("insert_before", [True, False])
def test_review_gl04_keeps_later_duplicate_and_anchors_changed_line(
    tmp_path: Path, insert_before: bool
) -> None:
    """Attribute both insertion orders to the line the PR actually changed."""
    base = (
        'Root = OneOf(\n    "A",  # existing\n    "B",\n'
        '    "B",  # pre-existing duplicate\n)\n'
    )
    existing = '    "A",  # existing\n'
    inserted = '    "A",  # added\n'
    head = base.replace(
        existing, inserted + existing if insert_before else existing + inserted
    )
    (item,) = _review_patch(tmp_path, base, head)
    assert item.finding.rule_id == "GL04"
    assert item.finding.first_source is not None
    assert item.finding.first_source.line == 2
    assert item.finding.source is not None
    assert item.finding.source.line == 3
    assert item.anchor is not None
    assert item.anchor.line == (2 if insert_before else 3)


def test_review_ignores_existing_duplicates_shifted_by_a_sibling(
    tmp_path: Path,
) -> None:
    """An unrelated added line can shift indices in an existing finding."""
    base = 'Root = OneOf(\n    "A",\n    "A",\n)\n'
    head = base.replace("Root = OneOf(\n", 'Root = OneOf(\n    "B",\n')
    assert not _review_patch(tmp_path, base, head)


@pytest.mark.skipif(sys.version_info < (3, 11), reason="Requires bytecode columns")
def test_review_anchors_shared_matcher_inserted_by_chained_copy(tmp_path: Path) -> None:
    """Use the edited insertion line when both copies start on the same line."""
    base = (
        'shared = Ref.keyword("A")\n'
        'other = Ref.keyword("D")\n'
        'Root = OneOf("A", "B").copy(insert=[Ref.keyword("C")]).copy(\n'
        "    insert=[\n"
        "        other,\n"
        "    ],\n"
        ")\n"
    )
    head = base.replace("        other,", "        shared,")
    (item,) = _review_patch(tmp_path, base, head)
    assert item.finding.rule_id == "GL04"
    assert item.finding.source is not None and item.finding.source.line == 5
    assert item.anchor is not None and item.anchor.line == 5


@pytest.mark.skipif(
    sys.version_info < (3, 11), reason="Requires distinct call positions"
)
def test_review_anchors_shared_matcher_inserted_by_multiline_copy(
    tmp_path: Path,
) -> None:
    """Find an insertion when the chained method starts on a different line."""
    base = (
        'shared = Ref.keyword("A")\n'
        'other = Ref.keyword("D")\n'
        "Root = (\n"
        '    OneOf("A", "B")\n'
        '    .copy(insert=[Ref.keyword("C")])\n'
        "    .copy(\n"
        "        insert=[\n"
        "            other,\n"
        "        ],\n"
        "    )\n"
        ")\n"
    )
    head = base.replace("            other,", "            shared,")
    (item,) = _review_patch(tmp_path, base, head)
    assert item.finding.rule_id == "GL04"
    assert item.finding.source is not None and item.finding.source.line == 8
    assert item.anchor is not None and item.anchor.line == 8


def test_review_reports_deletion_only_finding_in_summary(tmp_path: Path) -> None:
    """Keep a finding introduced by deletion with no added line to annotate."""
    base = 'Root = Sequence(\n    "A",\n    Sequence(\n        "B",\n        "C",\n        allow_gaps=False,\n    ),\n)\n'
    head = base.replace("        allow_gaps=False,\n", "")
    (item,) = _review_patch(tmp_path, base, head)
    assert item.finding.rule_id == "GL02"
    assert item.anchor is None


def test_review_reports_finding_caused_by_deletion_before_first_line(
    tmp_path: Path,
) -> None:
    """Attribute a zero-boundary deletion to the surviving first line."""
    head = (
        'Root = Sequence("A", Sequence("B", "C", '
        'allow_gaps=globals().get("allow_gaps", True)))\n'
    )
    (item,) = _review_patch(tmp_path, "allow_gaps = False\n" + head, head)
    assert item.finding.rule_id == "GL02"
    assert item.finding.source is not None and item.finding.source.line == 1
    assert item.anchor is None


@pytest.mark.parametrize("include_nested", [False, True])
def test_review_cli_formats_github_summary_and_notices(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    include_nested: bool,
) -> None:
    """Render source permalinks and code spans in the Markdown surface."""
    source_file = "src/sqlfluff/dialects/dialect_test.py"
    (duplicate,) = _findings(OneOf("A", "A"))
    (nested,) = _findings(Sequence("A", Sequence("B", "C")))
    findings = [
        replace(
            duplicate,
            source=SourceLocation(source_file, 8),
            first_source=SourceLocation(source_file, 2),
        ),
    ]
    if include_nested:
        findings.append(replace(nested, source=SourceLocation(source_file, 12)))
    advisory_count = "2 grammar advisories" if include_nested else "1 grammar advisory"
    base, head, diff = (tmp_path / name for name in ("base.json", "head.json", "diff"))
    base.write_text('{"schema_version": 1, "findings": []}', encoding="utf-8")
    head.write_text(
        json.dumps({"schema_version": 1, "findings": [asdict(f) for f in findings]}),
        encoding="utf-8",
    )
    diff.write_text(
        f"--- a/{source_file}\n+++ b/{source_file}\n"
        '@@ -1,0 +2 @@\n+    "A",\n'
        '@@ -10,0 +12 @@\n+    Sequence("B", "C"),\n',
        encoding="utf-8",
    )
    summary = tmp_path / "summary.md"
    comment_data = tmp_path / "comments.json"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    source_url = "https://github.com/sqlfluff/sqlfluff/blob/abc123"

    assert (
        main(
            [
                "review",
                str(base),
                str(head),
                str(diff),
                "--format",
                "github",
                "--source-url",
                source_url,
                "--comment-data",
                str(comment_data),
            ]
        )
        == 0
    )

    notices = capsys.readouterr().out
    assert f"::notice file={source_file},line=2,title=GL04::" in notices
    assert f"{advisory_count} in this PR." in notices
    assert "`" not in notices
    markdown = summary.read_text(encoding="utf-8")
    assert markdown.startswith(f"{advisory_count} in this PR.\n")
    assert f"[Finding at `{source_file}:8`]({source_url}/{source_file}#L8)" in markdown
    assert (
        f"[Earlier alternative at `{source_file}:2`]({source_url}/{source_file}#L2)"
        in markdown
    )
    report = json.loads(comment_data.read_text(encoding="utf-8"))
    assert report["version"] == 1
    assert len(report["findings"]) == len(findings)
    first = report["findings"][0]
    assert (first["rule"], first["anchor"]["line"], first["finding"]["line"]) == (
        "GL04",
        2,
        8,
    )
    assert set(first) == {"rule", "anchor", "finding", "earlier", "parent", "matcher"}
    if include_nested:
        assert "Unnecessary nested Sequence." in notices
        assert "Unnecessary nested `Sequence`." in markdown
        assert report["findings"][1]["rule"] == "GL02"


def test_grammar_analysis_cli(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Emit a versioned JSON report and exit successfully with findings."""
    dialect = _dialect(Root=OneOf("A", "A"), Other=OneOf("B", "B"))
    monkeypatch.setattr(
        "utils.grammar_analysis.__main__.dialect_selector", lambda label: dialect
    )
    path = tmp_path / "report.json"
    args = [
        "smells",
        "--dialect",
        "test",
        "--grammar",
        "Root",
        "--rule",
        "GL04",
        "--format",
        "json",
        "--output",
        str(path),
    ]
    assert main(args) == 0
    report = json.loads(path.read_text())
    assert report["schema_version"] == 1
    assert report["dialects"] == ["test"]
    assert {finding["rule_id"] for finding in report["findings"]} == {"GL04"}
    assert {finding["grammar_name"] for finding in report["findings"]} == {"Root"}
    assert report["findings"][0]["source"] is None


def test_grammar_analysis_cli_unknown_grammar(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Report a usage error for a misspelled definition."""
    with pytest.raises(SystemExit) as error:
        main(["smells", "--dialect", "ansi", "--grammar", "Missing"])
    assert error.value.code == 2
    assert "has no grammar named 'Missing'" in capsys.readouterr().err
