"""Exercise the trusted review publisher with mocked GitHub metadata."""

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest
import yaml

_NODE = shutil.which("node")
_WORKFLOW = (
    Path(__file__).resolve().parents[2]
    / ".github/workflows/dialect-grammar-comments.yml"
)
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
  repository: { id: 1 }, head_repository: headRepo, head_branch: 'topic', head_sha: 'head',
  created_at: '2026-12-02', event: 'pull_request', conclusion: 'success',
  pull_requests: input.associated === false ? [] : [{ number: 7 }],
};
const candidate = {
  rule: 'GL04', anchor: { file, line: input.line ?? 11 },
  finding: { file, line: 20 }, earlier: { file, line: 11 },
  pull_number: 999, body: '@untrusted https://example.com',
};
process.env.GRAMMAR_REPORT = Buffer.from(JSON.stringify({
  version: 1, pull_number: 999, findings: [candidate, candidate],
})).toString('base64');
process.env.REPORT_MAX_BYTES = '16384';
process.env.GITHUB_SERVER_URL = 'https://github.com';
let reads = 0;
const reviews = [];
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
    pulls: {
      list: args => {
        verifyRepo(args);
        assert.equal(args.head, 'alice:topic');
        return input.ambiguous ? [pull, { ...pull, number: 8 }] : [pull];
      },
      get: args => {
        verifyPull(args);
        reads += 1;
        const changed = input.moveOnRefresh && reads > 1;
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
        reviews.push(args);
      },
    },
  },
};
const context = {
  repo: { owner: 'sqlfluff', repo: 'sqlfluff' },
  payload: { repository: { id: 1 }, workflow_run: run },
};
const AsyncFunction = Object.getPrototypeOf(async function () {}).constructor;
new AsyncFunction('github', 'context', 'core', input.script)(
  github, context, { notice: () => {} },
).then(() => console.log(JSON.stringify(reviews))).catch(error => {
  console.error(error);
  process.exitCode = 1;
});
"""


@pytest.mark.skipif(_NODE is None, reason="Node is required for the GitHub script")
@pytest.mark.parametrize(
    "scenario, posts",
    [
        ({}, True),
        ({"associated": False}, True),
        ({"repoId": 3}, False),
        ({"ref": "another-branch"}, False),
        ({"associated": False, "ambiguous": True}, False),
        ({"line": 10}, False),
        ({"moveOnRefresh": True}, False),
        ({"alreadyPosted": True}, False),
    ],
)
def test_grammar_publisher_limits_writes_to_matching_pr(
    scenario: dict[str, Any], posts: bool
) -> None:
    """Only post to a uniquely identified current PR and its added lines."""
    assert _NODE is not None
    workflow = yaml.safe_load(_WORKFLOW.read_text(encoding="utf-8"))
    script = workflow["jobs"]["publish"]["steps"][0]["with"]["script"]
    result = subprocess.run(
        [_NODE, "-e", _HARNESS],
        input=json.dumps({"script": script, **scenario}),
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert result.returncode == 0, result.stderr
    reviews = json.loads(result.stdout)
    if not posts:
        assert reviews == []
        return
    (review,) = reviews
    assert review["pull_number"] == 7
    assert review["commit_id"] == "head"
    assert review["event"] == "COMMENT"
    (comment,) = review["comments"]
    assert comment["side"] == "RIGHT" and comment["line"] == 11
    assert "Remove the later alternative." in comment["body"]
    assert "https://github.com/alice/sqlfluff/blob/head/" in comment["body"]
    assert "#L20" in comment["body"]
    assert "@untrusted" not in comment["body"]
