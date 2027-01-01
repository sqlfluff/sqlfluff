# Dialect grammar checks

Run from the repository root with the checkout installed in your Python
environment.

```sh
python -m utils.grammar_analysis smells --dialect postgres
python -m utils.grammar_analysis smells --dialect postgres --grammar StatementSegment --rule GL04
python -m utils.grammar_analysis smells --all-dialects --format json --output grammar-report.json
```

| Rule | What it checks |
| --- | --- |
| GL01 | A singleton `Sequence` or `OneOf` wrapper that may be removable |
| GL02 | An anonymous nested sequence that may be flattenable |
| GL03 | An anonymous nested choice that may be flattenable |
| GL04 | Structurally identical alternatives in a plain `OneOf` |
| GL05 | `optional=True` on an alternative whose parent ignores it |
| GL06 | An explicit `Ref.keyword("...")` where a keyword string works |

The checks inspect the expanded Python grammar. Paths identify positions within
a named grammar or a segment's `match_grammar`. Findings in inherited definitions
can appear in multiple dialects. GL02 and GL03 recognise named `Sequence` and
`OneOf` helpers (class attributes, reused `match_grammar` definitions, and
named library grammars) and still check their contents. GL04 skips alternatives
that contain unsupported matcher types or custom case-folding functions.

GL06 checks literal keyword references used directly in grammar arguments that
accept strings, including `.copy(insert=..., before=..., remove=...)`.
Calls with matching options such as `optional=True` retain their explicit
reference. The check uses the authored source to distinguish explicit calls
from references generated from string shorthand.

Findings are advisory and produce exit status zero. Review any proposed changes
in the context of the surrounding grammar. The JSON report includes a schema
version, rule IDs, paths and supporting evidence. Each finding has a `source`
field with a repository-relative POSIX path and a one-based line number when
the location is available.

```json
"source": {
  "file": "src/sqlfluff/dialects/dialect_postgres.py",
  "line": 6036
}
```

Use `source.file` and `source.line` to match findings against the diff in a
review. An inherited finding may point to a base dialect's file. Locations are
captured when the CLI loads the dialects, and the field is `null` for locations
that could not be recovered.

## Pull request review

The advisory workflow runs the same analyser against the PR's merge base and
head. It matches findings using source lines and matcher structure, then uses
the patch to choose an annotation line. Unchanged findings are filtered out.
Findings caused by a deletion can appear in the job summary without an inline
annotation. A duplicate always identifies the later alternative as the finding
and can annotate the earlier alternative when that is the line added by the PR.

Given snapshots from both checkouts, pass a zero-context Git diff to reproduce
the workflow's finding set as a text report.

```sh
git diff --unified=0 BASE HEAD -- src/sqlfluff/dialects/ > grammar.diff
python -m utils.grammar_analysis review grammar-base.json grammar-head.json grammar.diff
```

When running the head analyser against a different checkout, point
`PYTHONPATH` at that checkout's `src` directory and pass its root to
`smells --source-root`. Use `--format github` for plain-text Actions annotations
and a Markdown workflow summary. Pass `--source-url` with the GitHub blob URL
prefix at the head revision to link source lines in that summary. Use
`--format json` for the finding and review anchor as separate fields.

### Native review comments

The read-only PR workflow uploads up to ten candidate comments as raw JSON.
The default-branch `Publish dialect grammar review` workflow reads that
artifact from the successful run attempt. A read-only action shared with the
coverage workflow identifies the PR from GitHub's run metadata. The publisher
rechecks the head repository, branch and commit and verifies added lines
before submitting a single advisory review. The publisher builds
Markdown from its own templates and skips findings already posted at the same
line by the bot. The Actions summary includes findings beyond the inline cap
and findings with no added line.

GitHub loads the publishing workflow from the default branch. After merging
it, test with a PR from a fork that adds a grammar advisory. Confirm the native
review appears only on that PR and rerunning the analysis produces one thread
per finding.
