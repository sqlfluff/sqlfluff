"""Run the advisory grammar checks from the repository root."""

import argparse
import json
import sys
from collections.abc import Sequence
from dataclasses import asdict
from pathlib import Path

from sqlfluff.core.dialects import dialect_readout, dialect_selector
from sqlfluff.core.errors import SQLFluffUserError
from utils.grammar_analysis.review import report_review
from utils.grammar_analysis.smells import RULES, GrammarFinding, find_smells
from utils.grammar_analysis.sources import GrammarSources


def main(argv: Sequence[str] | None = None) -> int:
    """Report findings, returning success even when the checks find issues."""
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    smells = commands.add_parser("smells", help="Check the expanded Python grammar.")
    scope = smells.add_mutually_exclusive_group(required=True)
    scope.add_argument("--dialect", action="append", metavar="NAME")
    scope.add_argument("--all-dialects", action="store_true")
    smells.add_argument(
        "--grammar", metavar="NAME", help="Limit to one named definition."
    )
    smells.add_argument(
        "--rule", action="append", choices=RULES, help="Limit to a rule."
    )
    smells.add_argument("--format", choices=("text", "json"), default="text")
    smells.add_argument("--output", type=Path, help="Write the report to a file.")
    smells.add_argument(
        "--source-root", type=Path, help="Checkout providing the dialects."
    )
    review = commands.add_parser(
        "review", help="Report grammar advisories introduced by a patch."
    )
    review.add_argument("base", type=Path, help="Base JSON snapshot.")
    review.add_argument("head", type=Path, help="Head JSON snapshot.")
    review.add_argument("diff", type=Path, help="Git diff with zero lines of context.")
    review.add_argument("--format", choices=("text", "json", "github"), default="text")
    review.add_argument(
        "--source-url", help="Blob URL at the head revision for summary links."
    )
    review.add_argument(
        "--comment-data", type=Path, help="Write candidate inline comments as JSON."
    )
    options = parser.parse_args(argv)
    if options.command == "review":
        try:
            report_review(
                options.base,
                options.head,
                options.diff,
                options.format,
                source_url=options.source_url,
                comment_data=options.comment_data,
            )
        except (OSError, ValueError, KeyError, TypeError) as error:
            review.error(str(error))
        return 0

    sources = (
        GrammarSources(root=options.source_root)
        if options.source_root
        else GrammarSources()
    )
    expanded = []
    with sources.capture():
        dialects = (
            [entry.label for entry in dialect_readout()]
            if options.all_dialects
            else sorted(set(options.dialect))
        )
        if options.grammar and len(dialects) != 1:
            smells.error("--grammar requires a single dialect.")
        for label in dialects:
            try:
                expanded.append(dialect_selector(label))
            except KeyError:
                smells.error(f"Unknown dialect {label!r}.")
            except SQLFluffUserError as error:
                smells.error(str(error))

    findings: list[GrammarFinding] = []
    for dialect in expanded:
        try:
            findings.extend(
                finding
                for finding in find_smells(dialect, options.grammar, sources=sources)
                if options.rule is None or finding.rule_id in options.rule
            )
        except ValueError as error:
            smells.error(str(error))

    if options.format == "json":
        report = json.dumps(
            {
                "schema_version": 1,
                "dialects": dialects,
                "findings": [asdict(finding) for finding in findings],
            },
            indent=2,
        )
    else:
        lines = []
        for finding in findings:
            location = ".".join(
                (finding.dialect, finding.grammar_name, *finding.node_path)
            )
            description = finding.description.replace("`", "")
            lines.append(f"{finding.rule_id} {location}\n  {description}")
            if finding.source:
                lines.append(f"  Source at {finding.source.file}:{finding.source.line}")
            if first_path := finding.evidence.get("first_path"):
                lines.append(f"  Earlier alternative at {first_path}")
        count = len(findings)
        lines.append(f"{count} advisory {'finding' if count == 1 else 'findings'}.")
        report = "\n".join(lines)

    if options.output is None:
        sys.stdout.write(report + "\n")
    else:
        try:
            options.output.write_text(report + "\n", encoding="utf-8")
        except OSError as error:
            smells.error(str(error))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
