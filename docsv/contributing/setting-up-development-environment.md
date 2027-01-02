# Setting up development environment

## Developing and Running SQLFluff Locally

### Requirements

The simplest way to set up a development environment is to use [`tox`](https://tox.wiki/en/latest/installation.html).

**IMPORTANT:** Python 3.10 is the minimum version we support. Feel free
to test on anything between `python3.10` and `python3.14`.

### Creating a virtual environment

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

### Developing in Docker

To build a simple interactive Docker container, run the following commands:
```shell
make build
make start
make shell
```
This container installs all Python dependencies, and mounts the project directory into
the container. It installs SQLFluff in editable mode. The nuts and bolts are in
place such that git should work seamlessly inside the container. It'll also install
the dbt templater plugin.

## Developing plugins

If you're working on plugins (like the dbt templater), you'll also need to install
those plugins too in an editable mode. This works the same way as the main project
but you'll need to do each one explicitly. e.g.

```shell
pip install -e plugins/sqlfluff-templater-dbt/.
```

> NOTE: For packages intended to be installed like this, the source code must be directly
> within a subdirectory with the name of the package and not in a subdirectory such as
> src. This is due to a restriction in the implementation of setup.py in editable mode.

## Testing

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

### Performance benchmarks

The [benchmarks](https://github.com/sqlfluff/sqlfluff/tree/main/benchmarks) folder holds performance benchmarks for the
main pipeline (templating, lexing, parsing, linting and
fixing). [CodSpeed](https://codspeed.io) runs them on every pull request and
reports any performance change on it. To run them locally:
```
tox -e codspeed
tox -e build-rs,codspeed-rust  # Rust-backed pipeline
```
See [benchmarks/README.md](https://github.com/sqlfluff/sqlfluff/blob/main/benchmarks/README.md) for details.

### How to use and understand the test suite

When developing for SQLFluff, you may not need (or wish) to run the whole test
suite, depending on what you are working on. Here are a couple of scenarios
for development, and which parts of the test suite you may find most useful.

1. For dialect improvements (i.e. changes to anything in [src/sqlfluff/dialects](https://github.com/sqlfluff/sqlfluff/tree/main/src/sqlfluff/dialects))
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
     found in [test/fixtures/rules/std_rule_cases](https://github.com/sqlfluff/sqlfluff/tree/main/test/fixtures/rules/std_rule_cases).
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

### dbt templater tests

The dbt templater tests require a locally running Postgres instance. See the
required connection parameters in `plugins/sqlfluff-templater-dbt/test/fixtures/dbt/profiles_yml/profiles.yml`.
We recommend using https://postgresapp.com/.

To run the dbt-related tests you will have to explicitly include these tests:

```shell
tox -e cov-init,dbt180,cov-report-dbt -- plugins/sqlfluff-templater-dbt
```

For more information on adding and running test cases see the [Parser Test README](https://github.com/sqlfluff/sqlfluff/blob/main/test/fixtures/dialects/README.md) and the [Rules Test README](https://github.com/sqlfluff/sqlfluff/blob/main/test/fixtures/rules/std_rule_cases/README.md).

### Running dbt templater tests in Docker

The development Docker container has the dbt templater plugin installed,
so you can run the tests inside the container. Inside the container, run:
```
pytest -v plugins/sqlfluff-templater-dbt/test/
```

## Pre-Commit Config

For development convenience we also provide a `.pre-commit-config.yaml` file
to allow the user to install a selection of pre-commit hooks by running (check
the [requirements](#requirements) before running this):

```
tox -e pre-commit -- install
```

These hooks can help the user identify and fix potential linting/typing
violations prior to committing their code and therefore reduce having to deal
with these sort of issues during code review.

## Documentation Website

Documentation is built using VitePress, with reference pages generated from the
source code. See the [documentation README](https://github.com/sqlfluff/sqlfluff/blob/main/docsv/README.md) for build and
test instructions.

## Building Package

New versions of SQLFluff will be published to PyPI automatically via
[GitHub Actions](https://github.com/sqlfluff/sqlfluff/blob/main/.github/workflows/publish-sqlfluff-release-to-pypi.yaml)
whenever a new release is published to GitHub.

### Release checklist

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
