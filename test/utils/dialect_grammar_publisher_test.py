"""Exercise the trusted PR resolver and publishers with mocked GitHub metadata."""

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest
import yaml

_NODE = shutil.which("node")
_GITHUB = Path(__file__).resolve().parents[2] / ".github"
_HARNESS = r"""
const assert = require('node:assert/strict');
const input = JSON.parse(require('node:fs').readFileSync(0, 'utf8'));
const file = 'src/sqlfluff/dialects/dialect_sqlite.py';
const headRepo = { id: 2, full_name: 'alice/sqlfluff', owner: { login: 'alice' } };
const pull = {
  number: 7, state: 'open', created_at: '2026-12-01', closed_at: null,
  base: { repo: { id: 1 }, sha: 'base' },
  head: { repo: { ...headRepo, id: input.repoId ?? 2 }, ref: input.ref ?? 'topic', sha: 'head' },
};
const run = {
  id: 9, run_attempt: 1, workflow_id: input.workflowId ?? 12,
  repository: { id: 1 }, head_repository: headRepo, head_branch: 'topic', head_sha: 'head',
  created_at: '2026-12-02', event: 'pull_request', conclusion: 'success',
  pull_requests: input.associated === false ? [] : [{ number: 7 }],
};
const candidate = {
  rule: input.rule ?? 'GL04', anchor: { file, line: input.line ?? 11 },
  finding: { file, line: 20 }, earlier: { file, line: 11 },
  pull_number: 999, body: '@untrusted https://example.com',
};
process.env.GRAMMAR_REPORT = Buffer.from(JSON.stringify({
  version: 1, pull_number: 999, findings: [candidate, candidate],
})).toString('base64');
process.env.REPORT_MAX_BYTES = '16384';
process.env.COVERAGE_REPORT_MAX_BYTES = '16384';
process.env.GITHUB_SERVER_URL = 'https://github.com';
process.env.EXPECTED_WORKFLOW = input.workflowFile;
let reads = 0;
const writes = [];
const verifyRepo = args => {
  assert.equal(args.owner, 'sqlfluff');
  assert.equal(args.repo, 'sqlfluff');
};
const verifyPull = args => {
  verifyRepo(args);
  assert.equal(args.pull_number, 7);
};
const github = {
  paginate: async (fn, args) => fn(args),
  rest: {
    actions: {
      getWorkflow: args => {
        verifyRepo(args);
        assert.equal(args.workflow_id, input.workflowFile);
        return { data: { id: 12 } };
      },
      listJobsForWorkflowRunAttempt: args => {
        verifyRepo(args);
        assert.equal(args.run_id, 9);
        assert.equal(args.attempt_number, 1);
        return [{ id: 5, name: 'Combine & check 100% coverage.', conclusion: 'failure' }];
      },
      listWorkflowRunArtifacts: args => {
        verifyRepo(args);
        assert.equal(args.run_id, 9);
        assert.equal(args.name, 'coverage-comment-1.json');
        return { data: { total_count: 0, artifacts: [] } };
      },
    },
    pulls: {
      list: args => {
        verifyRepo(args);
        assert.equal(args.head, 'alice:topic');
        return input.ambiguous ? [pull, { ...pull, number: 8 }] : [pull];
      },
      get: args => {
        verifyPull(args);
        reads += 1;
        const changed = input.staleHead ||
          (input.moveOnRefresh && reads > (input.coverage ? 1 : 2));
        return { data: changed ? { ...pull, head: { ...pull.head, sha: 'new' } } : pull };
      },
      listFiles: args => {
        verifyPull(args);
        return [{ filename: file, patch: '@@ -10,2 +10,3 @@\n context\n+added\n context' }];
      },
      listReviewComments: args => {
        verifyPull(args);
        return input.alreadyPosted ? [{
          user: { id: 41898282 }, line: 11, path: file,
          body: '<!-- sqlfluff-dialect-grammar:GL04 -->\nPreviously posted.',
        }] : [];
      },
      createReview: args => {
        verifyPull(args);
        writes.push(args);
      },
    },
    issues: {
      listComments: args => {
        verifyRepo(args);
        assert.equal(args.issue_number, 7);
        return [];
      },
      createComment: args => {
        verifyRepo(args);
        assert.equal(args.issue_number, 7);
        writes.push(args);
      },
    },
  },
};
const context = {
  repo: { owner: 'sqlfluff', repo: 'sqlfluff' },
  payload: { repository: { id: 1 }, workflow_run: run },
};
const AsyncFunction = Object.getPrototypeOf(async function () {}).constructor;
const runScript = script => new AsyncFunction('github', 'context', 'core', script)(
  github, context, { notice: () => {} },
);
(async () => {
  const number = await runScript(input.resolver);
  if (number) {
    process.env.PR_NUMBER = number;
    if (input.coverage) {
      process.env.COVERAGE_REPORT = await runScript(input.reader);
    }
    await runScript(input.publisher);
  }
  console.log(JSON.stringify({ number, writes }));
})().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
"""


pytestmark = pytest.mark.skipif(
    _NODE is None, reason="Node is required for the GitHub scripts"
)


def _run_publisher(*, coverage: bool = False, **scenario: Any) -> dict[str, Any]:
    assert _NODE is not None
    path = _GITHUB / "actions/resolve-comment-pr/action.yml"
    resolver = yaml.safe_load(path.read_text(encoding="utf-8"))["runs"]["steps"][0][
        "with"
    ]["script"]
    workflow_filename = (
        "ci-pr-comments.yml" if coverage else "dialect-grammar-comments.yml"
    )
    workflow = yaml.safe_load(
        (_GITHUB / "workflows" / workflow_filename).read_text(encoding="utf-8")
    )
    jobs = workflow["jobs"]
    publish_job = jobs["comment-on-pr" if coverage else "publish"]
    resolve_step = jobs["resolve-pr"]["steps"][0]
    assert resolve_step["uses"] == "$/.github/actions/resolve-comment-pr"
    result = subprocess.run(
        [_NODE, "-e", _HARNESS],
        input=json.dumps(
            {
                "resolver": resolver,
                "workflowFile": resolve_step["with"]["workflow-file"],
                "publisher": publish_job["steps"][0]["with"]["script"],
                "coverage": coverage,
                "reader": jobs["read-coverage"]["steps"][0]["with"]["script"]
                if coverage
                else None,
                **scenario,
            }
        ),
        capture_output=True,
        encoding="utf-8",
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
    output: dict[str, Any] = json.loads(result.stdout)
    return output


@pytest.mark.parametrize("coverage", [False, True], ids=["grammar", "coverage"])
@pytest.mark.parametrize(
    "scenario",
    [
        {"repoId": 3},
        {"ref": "another-branch"},
        {"associated": False, "ambiguous": True},
        {"staleHead": True},
        {"workflowId": 13},
    ],
)
def test_pr_comment_resolver_rejects_unverified_destination(
    coverage: bool, scenario: dict[str, Any]
) -> None:
    """Both workflows reject ambiguous, mismatched, and stale run metadata."""
    assert _run_publisher(coverage=coverage, **scenario) == {"number": "", "writes": []}


@pytest.mark.parametrize("coverage", [False, True], ids=["grammar", "coverage"])
def test_comment_publishers_recheck_the_head_before_writing(coverage: bool) -> None:
    """Suppress publication when the head moves after a successful resolution."""
    assert _run_publisher(coverage=coverage, moveOnRefresh=True) == {
        "number": "7",
        "writes": [],
    }


@pytest.mark.parametrize("scenario", [{"line": 10}, {"alreadyPosted": True}])
def test_grammar_publisher_skips_unchanged_lines_and_existing_threads(
    scenario: dict[str, Any],
) -> None:
    """Require an added line with no matching bot comment."""
    assert _run_publisher(**scenario) == {"number": "7", "writes": []}


def test_grammar_publisher_resolves_fork_and_posts_inline() -> None:
    """Use the GitHub fork association fallback and retain the diff anchor."""
    result = _run_publisher(associated=False)
    assert result["number"] == "7"
    (review,) = result["writes"]
    assert review["pull_number"] == 7
    assert review["commit_id"] == "head"
    assert review["event"] == "COMMENT"
    (comment,) = review["comments"]
    assert comment["side"] == "RIGHT" and comment["line"] == 11
    assert "Remove the later alternative." in comment["body"]
    assert "https://github.com/alice/sqlfluff/blob/head/" in comment["body"]
    assert "#L20" in comment["body"]
    assert "@untrusted" not in comment["body"]


def test_grammar_publisher_uses_keyword_shorthand_message() -> None:
    """Render GL06 from the trusted message template."""
    (review,) = _run_publisher(rule="GL06")["writes"]
    (comment,) = review["comments"]
    assert (
        "**GL06** Use a keyword string in place of this `Ref.keyword()` call."
        in (comment["body"])
    )
    assert "@untrusted" not in comment["body"]


def test_coverage_publisher_resolves_fork_with_missing_artifact() -> None:
    """Publish the coverage job status when the artifact reader finds nothing."""
    result = _run_publisher(coverage=True, associated=False)
    assert result["number"] == "7"
    (comment,) = result["writes"]
    assert comment["issue_number"] == 7
    assert "Coverage check **failed**." in comment["body"]
    assert "/actions/runs/9/job/5" in comment["body"]
    assert "CI-reported coverage" not in comment["body"]
