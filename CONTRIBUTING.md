# SQLFluff - Contributing

:star2: **First** - thanks for being interested in improving SQLFluff! :smiley:

:star2: **Second** - please read and familiarise yourself with both the content
+of this guide and also our [code of conduct](CODE_OF_CONDUCT.md). More information to get started on contributing to SQLFluff (e.g. setting up dev environment, codebase architecture) can be found in the [contributing section](https://docs.sqlfluff.com/en/latest/contributing/setting-up-development-environment.html).

:star2: **Third** - the best way to get started contributing, is to use the
tool in anger and then to submit bugs and features through GitHub.
In particular, in helping to develop the parser, examples of queries
that do not parse as expected are especially helpful.

:star2: **Fourth** - making sure that our documentation is up-to-date and useful
for new users is really important. If you are a new user, you are in precisely
the best position to do this. Familiarise yourself with the tool (as per step
2 above) and familiarise yourself with the current documentation (live version
at [docs.sqlfluff.com](https://docs.sqlfluff.com) and the source can be found
in the [docsv](./docsv/) folder of the repo). Pull requests are always welcome
with documentation improvements. Keep in mind that there are linting checks in
place for good formatting so keep an eye on the tests whenever submitting a PR.
:star2: **Fifth** - if you are so inclined - pull requests on the core codebase
are always welcome. Dialect additions are often a good entry point for new
contributors, and we have [a dialect contribution guide](https://docs.sqlfluff.com/en/stable/contributing/dialect.html)
to help you through your first contribution. Bear in mind that all the tests
should pass, and test coverage should not decrease unduly as part of the
changes which you make. You may find it useful to familiarise yourself with the
[architectural principles here](https://docs.sqlfluff.com/en/stable/perma/architecture.html)
and with the [current documentation here](https://docs.sqlfluff.com).

## How The Community Works

SQLFluff is maintained by a community of volunteers, which means we have a
few processes in place to allow everyone to contribute at a level that suits
them and at a time that suits them. These are not meant to be a way of restricting
development, but a way of allowing the community to agree what to focus on
and then effectively direct its focus toward that. Anyone can pipe up in these
discussions, and the more we hear from users the more we can build a tool
that is useful for the community.

- Large features for consideration will be organised into _Major Releases_.
  These will usually include significant changes in functionality or backwards-incompatible
  changes. As some of these features may require significant
  coordination, discussion or development work, there is a process for each
  major release to work out what features will fit into that release.
  - Each major release will have its own GitHub issue. For example, the link
    to the issue for [0.6.0 is here](https://github.com/sqlfluff/sqlfluff/issues/922).
  - Features or issues are organised into a _shortlist_. During the initial
    discussion for the release, each feature is vetted for enough clarity
    that someone in the community can pick it up. Issues, where we cannot
    reach clarity, will be pushed to the next release. Getting this clarity
    is important before development work progresses so that we know that
    larger changes are a) in line with the aims of the project and b) are
    effectively pre-approved changes so that there are not any surprises
    when it comes to merging.
  - Once we reach the deadline for closing the roadmap for a release the
    focus on development work should be on those features.
- Small features and bug fixes (assuming no backward compatibility issues)
  do not need to go through the same process and vetting and can be picked
  up and merged at any time.

### Maintainers

SQLFluff's volunteer maintainers share responsibility for responding to issues,
reviewing pull requests, and keeping development moving.

| Project role | GitHub access | Responsibilities |
| --- | --- | --- |
| Contributors | Public repository access | Report issues, propose changes, and take part in reviews and project discussions. |
| Maintainers | **Maintain** through `sqlfluff-maintainers` | Triage issues, approve pull requests, and queue eligible changes for merge once the required reviews and checks pass. |
| Project admins | **Admin** through `sqlfluff-admins` | Manage repository access and rules, review changes to files listed in [CODEOWNERS](.github/CODEOWNERS), and stage and publish official releases. |

Sharing routine review and merge work keeps contributions moving. Giving
admins responsibility for CI, release tooling, and publishing provides
additional oversight for changes that affect security and resilience of the project.

Contributors are eligible to be onboarded as Maintainers after a period of sustained
high quality contributions to the project, combined with a demonstrated understanding
of the project and its architecture.

Project Administrators are largely a _governance_ function and as such are chosen
from long tenured Maintainers primarily on the basis of their judgement and ability
to blend both the technical, security and human governance aspects of the project.

## Pull Request Acceptance Principles

The following principles describe what maintainers will normally review,
accept, and merge.

- Pull requests are merged only after review and explicit approval from a
  maintainer.
- Before merging a breaking change or a substantial architectural change,
  involve other maintainers or project admins, especially if the change is
  outside the agreed release plan.
- Maintainers will normally only review pull requests once the automated checks
  have passed. That includes both the CI test suite and the automated code
  review (currently `cubic`), which comments on the pull request shortly after
  it is opened and after each push. If your contribution requires changes to CI
  to be handled correctly, call this out clearly in the pull request description.
- Pull requests containing dialect updates will normally be accepted directly
  when they include appropriate YAML test cases and the implemented syntax
  matches (or moves SQLFluff closer to) the published syntax of that dialect.
- Pull requests proposing new rules should be broadly applicable: they should
  work across dialects and across all instances of the identified pattern.
  Narrow rules for isolated organizational preferences will not normally be
  accepted in core. For those cases, please use the plugin architecture.
- Pull requests making architectural changes to the linter or parser should
  include context for why the change is necessary or beneficial and what
  trade-offs were considered. Architectural changes that do not pass the full
  test suite (including dbt templater tests) will not generally be reviewed.
- Contributions that become stale (for example, where the author is no longer
  responsive) may be closed by the maintainer team. See *Responding to
  Automated Review* below for the normal reminder and closure timeline.

### Responding to Automated Review

The automated reviewer is a first pass, not a gatekeeper of taste: it catches
missing tests, unhandled branches and obvious mistakes so that maintainer time
goes on design and dialect correctness. Its comments are also where most pull
requests stall, so please treat them as part of getting the pull request ready
for review rather than something to leave for the maintainer.

For each comment the reviewer leaves:

- If it is right, fix it and resolve the thread.
- If it is wrong, or not worth doing, reply briefly saying why and resolve the
  thread. A one-line reply is fine. You do not need to agree with the reviewer,
  but a maintainer needs to be able to see that you considered it.
- If you are not sure, reply with the question and leave the thread open. A
  maintainer will pick it up when they review.

A thread that is still open with no reply from you tells the maintainers that
the pull request is not ready. It will be treated as waiting on you and will not
be reviewed until the thread is addressed. Pushing new commits does not count as
a response: the reviewer's comment may become *outdated* when the lines it
points at change, but the thread stays open until someone resolves it, and the
maintainers cannot tell an addressed comment from an ignored one.

If a pull request has had no response from the author for two weeks, a
maintainer will normally leave a reminder. If there is still no response two
weeks after that, the pull request will be closed as stale. You are welcome to
reopen it, or open a fresh one, whenever you have time to pick it up again. A
closed pull request is not a judgement on the contribution, only on whether
anyone is currently working on it.

### AI-Assisted Contributions

AI-assisted contributions are welcome when they meet the same quality,
correctness, and maintainability bar as any other contribution. Please read
our [AI Contribution Policy](AI_POLICY.md) before contributing.

- The contributor remains responsible for the final pull request, including
  correctness, tests, and maintainability.
- If AI tools were used in a material way, disclose this in the pull request,
  including what was AI-assisted and what was manually validated.
- Submissions should be reviewable and intentional. Large, low-context, or
  bulk-generated changes without clear rationale and tests may be declined.
- Generated content must comply with project licensing expectations and must
  not include copied proprietary code or sensitive information.
- AI assistance does not bypass the normal review and testing requirements in
  this guide.
