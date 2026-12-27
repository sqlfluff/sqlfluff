"""Compare grammar findings and locate them on changed pull request lines."""

import json
import os
import re
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from urllib.parse import quote

from utils.grammar_analysis.smells import GrammarFinding
from utils.grammar_analysis.sources import SourceLocation

_HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")
_MAX_COMMENT_CANDIDATES = 10


@dataclass(frozen=True)
class _Hunk:
    old_start: int
    old_count: int
    new_start: int
    new_count: int

    def changes(self, line: int) -> bool:
        return self.new_start <= line < self.new_start + self.new_count


@dataclass(frozen=True)
class _FileDiff:
    old_file: str | None
    hunks: tuple[_Hunk, ...]

    def previous_line(self, line: int) -> int | None:
        offset = 0
        for hunk in self.hunks:
            if hunk.changes(line):
                return None
            if line < hunk.new_start or (line == hunk.new_start and not hunk.new_count):
                break
            offset += hunk.old_count - hunk.new_count
        return line + offset

    def changed_line(self, source: SourceLocation) -> int | None:
        end = source.end_line or source.line
        for hunk in self.hunks:
            first = max(source.line, hunk.new_start)
            if first <= end and hunk.changes(first):
                return first
        return None

    def touches(self, source: SourceLocation) -> bool:
        return self.changed_line(source) is not None or any(
            not hunk.new_count
            and source.line
            <= max(1, hunk.new_start)
            <= (source.end_line or source.line)
            for hunk in self.hunks
        )


@dataclass(frozen=True)
class ReviewFinding:
    """A new finding and its optional annotation on a changed head line."""

    finding: GrammarFinding
    anchor: SourceLocation | None
    dialects: tuple[str, ...]


def _read_diff(diff: str) -> dict[str, _FileDiff]:
    files: dict[str, _FileDiff] = {}
    old_file, new_file = None, None
    hunks: list[_Hunk] = []
    for line in diff.splitlines():
        if line.startswith("diff --git "):
            if new_file is not None:
                files[new_file] = _FileDiff(old_file, tuple(hunks))
            old_file, new_file, hunks = None, None, []
        elif match := _HUNK.match(line):
            old, old_count, new, new_count = match.groups()
            hunks.append(
                _Hunk(int(old), int(old_count or "1"), int(new), int(new_count or "1"))
            )
        elif not hunks:
            if line.startswith("--- "):
                path = line[4:].split("\t", 1)[0]
                old_file = path.removeprefix("a/") if path != "/dev/null" else None
            elif line.startswith("+++ "):
                path = line[4:].split("\t", 1)[0]
                new_file = path.removeprefix("b/") if path != "/dev/null" else None
            elif line.startswith("rename from "):
                old_file = line.removeprefix("rename from ")
            elif line.startswith("rename to "):
                new_file = line.removeprefix("rename to ")
    if new_file is not None:
        files[new_file] = _FileDiff(old_file, tuple(hunks))
    return files


def _read_report(path: Path) -> list[GrammarFinding]:
    report = json.loads(path.read_text(encoding="utf-8"))
    if report["schema_version"] != 1:
        raise ValueError(f"Unsupported grammar report schema in {path}.")
    findings = []
    for row in report["findings"]:
        row["node_path"] = tuple(row["node_path"])
        for field in ("source", "first_source", "parent_source"):
            if row.get(field) is not None:
                row[field] = SourceLocation(**row[field])
        findings.append(GrammarFinding(**row))
    return findings


def _existing_findings(
    base: Sequence[GrammarFinding],
    head: Sequence[GrammarFinding],
    files: dict[str, _FileDiff],
) -> set[int]:
    by_structure: dict[tuple[str, str, str, str | None], list[int]] = defaultdict(list)
    for index, finding in enumerate(base):
        key = (
            finding.rule_id,
            finding.dialect,
            finding.grammar_name,
            finding.fingerprint,
        )
        by_structure[key].append(index)
    used: set[int] = set()
    existing: set[int] = set()
    for replacement in (False, True):
        # Match unchanged lines first. A replacement hunk may contain several
        # identical occurrences, so each base occurrence can be used only once.
        for index, finding in enumerate(head):
            if index in existing:
                continue
            key = (
                finding.rule_id,
                finding.dialect,
                finding.grammar_name,
                finding.fingerprint,
            )
            source = finding.source
            diff = (
                files.get(source.file, _FileDiff(source.file, ())) if source else None
            )
            for candidate in by_structure.get(key, ()):
                if candidate in used:
                    continue
                previous = base[candidate]
                old = previous.source
                if source is None or old is None or diff is None:
                    matches = (
                        not replacement
                        and source is old
                        and previous.node_path == finding.node_path
                    )
                elif old.file != diff.old_file:
                    matches = False
                elif replacement:
                    matches = any(
                        hunk.changes(source.line)
                        and hunk.old_start <= old.line < hunk.old_start + hunk.old_count
                        for hunk in diff.hunks
                    )
                else:
                    matches = diff.previous_line(source.line) == old.line
                if matches:
                    existing.add(index)
                    used.add(candidate)
                    break
    return existing


def review_findings(
    base: Sequence[GrammarFinding], head: Sequence[GrammarFinding], diff: str
) -> list[ReviewFinding]:
    """Return new or changed findings that can be attributed to the patch."""
    files = _read_diff(diff)
    existing = _existing_findings(base, head, files)
    grouped: dict[tuple[object, ...], ReviewFinding] = {}
    for index, finding in enumerate(head):
        if index in existing:
            continue
        sources = (finding.source, finding.first_source, finding.parent_source)
        anchor = None
        touched = False
        for offset, source in enumerate(sources):
            if source and (file_diff := files.get(source.file)):
                touched |= file_diff.touches(source)
                if offset < 2 and (line := file_diff.changed_line(source)) is not None:
                    anchor = SourceLocation(source.file, line)
                    break
        if not touched:
            continue
        key = (
            finding.rule_id,
            finding.grammar_name,
            finding.source,
            finding.first_source,
            finding.fingerprint,
            anchor,
        )
        if key in grouped:
            previous = grouped[key]
            dialects = tuple(sorted({*previous.dialects, finding.dialect}))
            grouped[key] = replace(previous, dialects=dialects)
        else:
            grouped[key] = ReviewFinding(finding, anchor, (finding.dialect,))
    return list(grouped.values())


def _describe(item: ReviewFinding) -> str:
    finding = item.finding
    text = finding.description.replace("`", "")
    if finding.source and item.anchor != SourceLocation(
        finding.source.file, finding.source.line
    ):
        text += f" Finding at {finding.source.file}:{finding.source.line}."
    if first := finding.first_source:
        text += f" Earlier alternative at {first.file}:{first.line}."
    return text


def _describe_markdown(item: ReviewFinding, source_url: str | None) -> str:
    finding = item.finding
    references = [("Finding", finding.source)]
    if item.anchor and (
        not finding.source
        or item.anchor.file != finding.source.file
        or item.anchor.line != finding.source.line
    ):
        references.append(("Changed line", item.anchor))
    references.append(("Earlier alternative", finding.first_source))
    parts = [finding.description]
    for label, location in references:
        if location:
            reference = f"{label} at `{location.file}:{location.line}`"
            if source_url:
                url = (
                    f"{source_url.rstrip('/')}/{quote(location.file)}#L{location.line}"
                )
                reference = f"[{reference}]({url})"
            parts.append(reference + ".")
    return " ".join(parts)


def _escape(text: str) -> str:
    return text.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")


def report_review(
    base: Path,
    head: Path,
    diff: Path,
    output_format: str,
    *,
    source_url: str | None = None,
    comment_data: Path | None = None,
) -> None:
    """Render patch findings for local review or GitHub Actions."""
    items = review_findings(
        _read_report(base), _read_report(head), diff.read_text(encoding="utf-8")
    )
    if comment_data is not None:
        candidates = []
        for item in items:
            if item.anchor is None:
                continue
            finding = item.finding
            candidates.append(
                {
                    "rule": finding.rule_id,
                    "anchor": asdict(item.anchor),
                    "finding": asdict(finding.source) if finding.source else None,
                    "earlier": asdict(finding.first_source)
                    if finding.first_source
                    else None,
                    "parent": finding.evidence.get("parent"),
                    "matcher": finding.evidence.get("matcher"),
                }
            )
            if len(candidates) == _MAX_COMMENT_CANDIDATES:
                break
        comment_data.write_text(
            json.dumps({"version": 1, "findings": candidates}), encoding="utf-8"
        )
    if output_format == "json":
        print(json.dumps([asdict(item) for item in items], indent=2))
        return

    noun = "advisory" if len(items) == 1 else "advisories"
    count = f"{len(items)} grammar {noun} in this PR."
    lines = [count]
    markdown = [count, ""]
    for item in items:
        finding = item.finding
        dialects = ", ".join(item.dialects)
        if output_format == "github" and (anchor := item.anchor):
            file = _escape(anchor.file).replace(":", "%3A").replace(",", "%2C")
            message = _escape(_describe(item))
            print(
                f"::notice file={file},line={anchor.line},title={finding.rule_id}::{message}"
            )
        lines.append(f"- {finding.rule_id} ({dialects}) {_describe(item)}")
        if output_format == "github":
            markdown.append(
                f"- **{finding.rule_id}** ({dialects}) "
                f"{_describe_markdown(item, source_url)}"
            )
    summary = "\n".join(lines) + "\n"
    if output_format == "github" and (
        summary_path := os.environ.get("GITHUB_STEP_SUMMARY")
    ):
        with Path(summary_path).open("a", encoding="utf-8") as output:
            output.write("\n".join(markdown) + "\n")
    print(summary, end="")
