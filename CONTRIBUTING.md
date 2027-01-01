# SQLFluff - Contributing

:star2: **First** - thanks for being interested in improving SQLFluff! :smiley:

:star2: **Second** - please read and familiarise yourself with both the content
of this guide and also our [code of conduct](CODE_OF_CONDUCT.md).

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
We also have a [GitHub wiki](https://github.com/sqlfluff/sqlfluff/wiki) for
longer tutorials. We welcome
[contributions, suggestions or requests](https://github.com/sqlfluff/sqlfluff/issues/2104)
for the wiki.

:star2: **Fifth** - if you are so inclined - pull requests on the core codebase
are always welcome. Dialect additions are often a good entry point for new
contributors, and we have [a set of guides](https://github.com/sqlfluff/sqlfluff/wiki)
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

### Pull Request Titles

Pull request titles become the release notes, so they follow
[Conventional Commits](https://www.conventionalcommits.org/) and are checked by
CI:

```text
<type>(<scope>)!: <subject>
```

The scope is optional, as is the `!` which marks a breaking change. The subject
can use any casing.

| Type       | Use for                                                   |
| ---------- | --------------------------------------------------------- |
| `feat`     | New dialect, rule, option or behaviour                    |
| `fix`      | Unsupported syntax, wrong parse, lint or fix, or a crash  |
| `perf`     | Speed or memory improvements                              |
| `refactor` | Code changes which don't change behaviour                 |
| `docs`     | Documentation only                                        |
| `test`     | Tests and fixtures only                                   |
| `ci`       | Workflows and CI                                          |
| `build`    | Packaging and dependencies                                |
| `chore`    | Other maintenance                                         |
| `revert`   | Reverting an earlier pull request                         |

The scope says what the change affects. Separate several scopes with commas.

- **Dialects** are always written as a scope, spelled as you would pass them to
  `--dialect`: `tsql` and `postgres`, not `T-SQL` or `postgresql`. Use `fix`
  for parsing changes, including syntax which wasn't supported before, as we
  treat missing syntax as a bug. Use `feat` for adding a new dialect.
- **Rules** use the rule code (for example `LT02`), or `rules` for changes
  across many rules.
- **Components** are one of `parser`, `lexer`, `linter`, `reflow`,
  `templater`, `dbt`, `dbt2`, `sqlmesh`, `config`, `cli`, `api`, `rust`,
  `deps` or `deps-dev`.

For example:

- `fix(tsql): parse OPENDATASOURCE in FROM clauses`
- `feat(cli): add an option to filter the output by rule`
- `fix(mysql,mariadb): allow FOR UPDATE after ORDER BY and LIMIT`
- `fix(AL05,ST04): don't let an inline comment swallow the code after it`
- `perf(parser): speed up segment construction`
- `docs: explain how to configure layout spacing`

The full list of allowed values is in
[`semantic-pull-requests.yml`](.github/workflows/semantic-pull-requests.yml).
If you add a new dialect or a new rule group (code prefix), add it to that list
too.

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

## Nerdy Details

### Developing and Running SQLFluff Locally

#### Requirements

The simplest way to set up a development environment is to use [`tox`](https://tox.wiki/en/latest/installation.html).

**IMPORTANT:** Python 3.10 is the minimum version we support. Feel free
to test on anything between `python3.10` and `python3.14`.

#### Creating a virtual environment

A virtual environment can then be created and activated. For the
various versions currently available you can check the `tox.ini` file.
The numbers correspond to the dbt core version; dbt180 will install
dbt 1.8.0.

To build and activate the virtual environment:
```shell
tox -e dbt180 --devenv .venv
source .venv/bin/activate
```
(The `dbt180` environment is a good default choice.
However any version can be installed by replacing `dbt180` with
`py`, `py310` through `py314`, `dbt170` through `dbt1100`, etc.
`py` defaults to the python version that was used to install tox.
To be able to run all tests including the dbt templater,
choose one of the dbt environments.)

Windows users should call `.venv\Scripts\activate` rather than `source .venv/bin/activate`.
They may also want to substitute `winpy` for `py` in the commands above.

This virtual environment will already have the package installed in editable
mode for you, as well as `requirements_dev.txt` and `plugins/sqlfluff-plugin-example`.
Additionally if a dbt virtual environment was specified, you will also have
`dbt-core`, `dbt-postgres`, and `plugins/sqlfluff-templater-dbt` available.
A different dbt plugin can be selected by changing the appropriate file under `constraints`
for the desired package and version.

#### Developing in Docker

To build a simple interactive Docker container, run the following commands:
```shell
make build
make shell
```
This container installs all Python dependencies, and mounts the project directory into
the container. It installs SQLFluff in editable mode. The nuts and bolts are in
place such that git should work seamlessly inside the container. It'll also install
the dbt templater plugin.

### Wiki

We have a [GitHub wiki](https://github.com/sqlfluff/sqlfluff/wiki) with some
more long form tutorials for contributors, particularly those new to SQLFluff
or contributing to open source. We welcome
[contributions, suggestions or requests](https://github.com/sqlfluff/sqlfluff/issues/2104)
for the wiki.

### Developing plugins

If you're working on plugins (like the dbt templater), you'll also need to install
those plugins too in an editable mode. This works the same way as the main project
but you'll need to do each one explicitly. e.g.

```shell
pip install -e plugins/sqlfluff-templater-dbt/.
```

> NOTE: For packages intended to be installed like this, the source code must be directly
> within a subdirectory with the name of the package and not in a subdirectory such as
> src. This is due to a restriction in the implementation of setup.py in editable mode.

### Testing

To test locally, SQLFluff uses `tox` (check the [requirements](#requirements)!).
The test suite can be run via:

```shell
tox
```

This will build and test for several Python versions, and also lint the project.
Practically on a day-to-day basis, you might only want to lint and test for one
Python version, so you can always specify a particular environment. For example,
if you are developing in Python 3.10 you might call...

```shell
tox -e generate-fixture-yml,py310,linting,mypy
```

...or if you also want to see the coverage reporting...

```shell
tox -e generate-fixture-yml,cov-init,py310,cov-report,linting,mypy
```

> NB: The `cov-init` task clears the previous test results, the `py310` environment
> generates the results for tests in that Python version and the `cov-report`
> environment reports those results out to you (excluding dbt).

`tox` accepts `posargs` to allow you to refine your test run, which is much
faster while working on an issue, before running full tests at the end.
For example, you can run specific tests by making use of the `-k` option in `pytest`:

```
tox -e py310 -- -k AL02 test
```

Alternatively, you can also run tests from a specific directory or file only:
```
tox -e py310 -- test/cli
tox -e py310 -- test/cli/commands_test.py
```

You can also manually test your updated code against a SQL file via:
```shell
sqlfluff parse test.sql
```
(ensure your virtual environment is activated first).

#### Performance benchmarks

The [benchmarks](./benchmarks) folder holds performance benchmarks for the
main pipeline (templating, lexing, parsing, linting and
fixing). [CodSpeed](https://codspeed.io) runs them on every pull request and
reports any performance change on it. To run them locally:
```
tox -e codspeed
tox -e build-rs,codspeed-rust  # Rust-backed pipeline
```
See [benchmarks/README.md](./benchmarks/README.md) for details.

#### How to use and understand the test suite

When developing for SQLFluff, you may not need (or wish) to run the whole test
suite, depending on what you are working on. Here are a couple of scenarios
for development, and which parts of the test suite you may find most useful.

1. For dialect improvements (i.e. changes to anything in [src/sqlfluff/dialects](./src/sqlfluff/dialects))
   you should not need to continuously run the full core test suite. Running
   either `tox -e generate-fixture-yml` (if using tox), or setting up a python
   virtualenv and running `test/generate_parse_fixture_yml.py` directly will
   usually be sufficient. Both of these options accept arguments to restrict
   runs to specific dialects to further improve iteration speed. e.g.
   - `tox -e generate-fixture-yml -- -d mysql` will run just the mysql tests.
   - `python test/generate_parse_fixture_yml.py -d mysql` will do the same.
   As you make changes to a dialect, you will also need to regenerate the Rust
   dialects to keep them in sync. To do this, run `tox -e generate-rs` (if using
   tox), or, with sqlfluff installed in a virtual environment, run
   `utils/rustify.py build` to resync the languages. The generated Rust files
   won't be checked in to source control so this is only required if working
   with the Rust process itself.
2. Developing for the dbt templater should only require running the dbt test
   suite (see below).
3. Developing rules and rule plugins there are a couple of scenarios.
   - When developing a new rule or working with a more isolated rule, you
     should only need to run the tests for that rule. These are usually what
     are called the _yaml tests_. This refers to a body of example sql
     statements and potential fixes defined in a large set of yaml files
     found in [test/fixtures/rules/std_rule_cases](./test/fixtures/rules/std_rule_cases).
     The easiest way to run these is by calling that part of the suite
     directly and filtering to just that rule. For example:
     - `tox -e py310 -- test/rules/yaml_test_cases_test.py -k AL01`
     - `pytest test/rules/yaml_test_cases_test.py -k AL01`
   - When developing on some more complicated rules, or ones known to
     have interactions with other rules, there are a set of rule fixing
     tests which apply a set combination of those rules. These are best
     run via the `autofix` tests. For example:
     - `tox -e py310 -- test/rules/std_fix_auto_test.py`
     - `pytest test/rules/std_fix_auto_test.py`
     - Potentially even the full rules suite `tox -e py310 -- test/rules`
   - A small number of core rules are also used in making sure that inner
     parts of SQLFluff are also functioning. This isn't great isolation
     but does mean that occasionally you may find side effects of your
     changes in the wider test suite. These can usually be caught by
     running the full `tox -e py310` suite as a final check (or using the
     test suite on GitHub when posting your PR).
4. When developing the internals of SQLFluff (i.e. anything not
   already mentioned above), the test suite typically mirrors the structure
   of the internal submodules of sqlfluff:
   - When working with the CLI, the `sqlfluff.cli` module has a test suite
     called via `tox -e py310 -- test/cli`.
   - When working with the templaters (i.e. `sqlfluff.core.templaters`), the
     corresponding test suite is found via `tox -e py310 -- test/core/templaters`.
   - To generate a Jinja test fixture's expected YAML, run
     `python test/generate_jinja_fixture_yml.py test/fixtures/templater/jinja_a/jinja.sql`.
     The command uses the fixture's configuration and writes a `.yml` file next
     to the SQL file. Review its parse tree before committing it. Match the
     options to the case in `test__templater_full`: the default is code only,
     `--include-whitespace` keeps non-code segments, and `--include-meta` also
     keeps placeholders, indents and dedents.
   - This rough guidance and may however not apply for all of the internals.
     For example, changes to the internals of the parsing module (`sqlfluff.core.parser`)
     are very likely to have knock-on implications across the rest of the test
     suite and it may be necessary to run the whole thing. In these
     situations however you can usually work slowly outward, for example:
     1. If your change is to the `AnyOf()` grammar, first running `tox -e py310 -- test/core/parser/grammar_test.py` would be wise.
     2. ...followed by `tox -e py310 -- test/core/parser` once the above is passing.
     3. ...and then `tox -e py310 -- test/core`.
     4. ...and finally the full suite `tox -e py310`.

#### dbt templater tests

The dbt templater tests require a locally running Postgres instance. See the
required connection parameters in `plugins/sqlfluff-templater-dbt/test/fixtures/dbt/profiles.yml`.
We recommend using https://postgresapp.com/.

To run the dbt-related tests you will have to explicitly include these tests:

```shell
tox -e cov-init,dbt019-py310,cov-report-dbt -- plugins/sqlfluff-templater-dbt
```

For more information on adding and running test cases see the [Parser Test README](test/fixtures/dialects/README.md) and the [Rules Test README](test/fixtures/rules/std_rule_cases/README.md).

#### Running dbt templater tests in Docker

The development Docker container has the dbt templater plugin installed,
so you can run the tests inside the container. Inside the container, run:
```
pytest -v plugins/sqlfluff-templater-dbt/test/
```

### Pre-Commit Config

For development convenience we also provide a `.pre-commit-config.yaml` file
to allow the user to install a selection of pre-commit hooks by running (check
the [requirements](#requirements) before running this):

```
tox -e pre-commit -- install
```

These hooks can help the user identify and fix potential linting/typing
violations prior to committing their code and therefore reduce having to deal
with these sort of issues during code review.

### Documentation Website

Documentation is built using VitePress, with reference pages generated from the
source code. See the [documentation README](./docsv/README.md) for build and
test instructions.

### Building Package

New versions of SQLFluff will be published to PyPI automatically via
[GitHub Actions](.github/workflows/publish-sqlfluff-release-to-pypi.yaml)
whenever a new release is published to GitHub.

#### Release checklist

Project admins run this checklist. Maintainers can review the release pull
request and help prepare release notes. The admin running the release is
responsible for staging it, publishing it, and checking the uploads.

The [release page](https://github.com/sqlfluff/sqlfluff/releases) shows
maintainers all merges since last release. Once we have a long enough list,
we should prepare a release.

The admin running the release creates the release PR via the
["Create release pull request" GitHub Action](https://github.com/sqlfluff/sqlfluff/actions/workflows/create-release-pull-request.yaml). Once this is done, it's a good idea to
put a short post on the #contributing channel on slack so that people know
there will be a release soon.

As further PRs are merged, we may need to rerun the release script again
(or alternatively just manually updating the branch). This can only be rerun
locally (the GitHub Action will exit error if the branch already exists to
prevent overwriting it).

Check out the release branch created by the GitHub Action locally and run
the script. It will preserve any `Highlights` you have added and update the
other sections with new contributions. It can be run as follows (you will
need a [GitHub Personal Access Token](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/creating-a-personal-access-token) with read & write permissions on the "Content"
scope, and read permissions on the "Metadata" scope. The reason we need
both read & write access on the "Content" scope is that only tokens with
write access can see _draft_ releases, which is what we need access to).
Set the token as `SQLFLUFF_GITHUB_TOKEN` in the environment before running
these commands.

```shell
make shell
make release 3.4.2 # Change to your release number
```

When all planned changes have been merged and the release PR is up to date,
the admin running the release should write a short commentary in
`CHANGELOG.md`, describing any features
of note, and also celebrating new contributors. Check out old releases
for inspiration!

Once the release PR has been reviewed and merged, the admin running the
release follows these steps to publish it.

1. Edit the draft release on GitHub. Copy across the summary from the
   `CHANGELOG.md`
2. Update the title of the release to include the current date.
3. Check that the tag matches the release version and targets the intended
   commit on `main`, including the merged release PR. Select the option to
   create the tag on release.
4. If this is an alpha release, make sure to set the "this is a pre-release"
   option on the release. Otherwise leave it blank.
5. When you're ready, click "Publish Release" and that will set off the automated
   processes to publish the release to PyPI and Docker Hub.
6. Check that the publishing workflows succeeded and that the expected
   version is available on PyPI and Docker Hub.
7. Post in #general on Slack to let the community know the release is out.

Then you're done!
