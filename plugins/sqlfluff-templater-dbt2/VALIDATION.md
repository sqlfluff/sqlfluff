# Reference implementation validation

## Published nightly

CI pins the standalone dbt nightly `2.1.0.dev20261202` on Windows x86-64 and
runs the plugin suite with `SQLFLUFF_DBT2_INTEGRATION=1`. With Python 3.13, all
142 plugin tests passed locally, including the six live tests. The live LT02
test saves the expected nested-loop indentation fix, recompiles, and verifies a
second fix makes no edits.

## Public Parquet integration

On Linux x86-64 and Python 3.12, validated against the upstream producer from
[`dbt-labs/dbt`](https://github.com/dbt-labs/dbt) `main`
([`ef88177667`](https://github.com/dbt-labs/dbt/commit/ef88177667f151d3085184d8c25b4e797f0f7030))
both as an installed `dbt-core` ABI3 wheel and as an external `dbt` CLI
discovered via `PATH` with no `dbt`/`dbt-core` wheel in the SQLFluff Python
environment.

- All 137 plugin tests passed in both modes, including five live producer integrations.
- The templater enables `DBT_ENGINE_EXPERIMENTAL_WRITE_RENDER_TRACE=1` and passes `--generate-info-schema`.
- Runtime discovery resolves `runtime_path`, active-environment `dbt` or `dbt-core` v2 wheels, and standalone `dbt` v2 binaries on `PATH`.
- The new artifact contract test inspects actual
  `target/info_schema/v1/dbt.render_traces.parquet` files before the
  loader removes its temporary target. It checks signed 64-bit protocol,
  ingestion and source_start offset fields; nested ordered events; and invocation identity.
  Loaded source, rendered SQL and event order match the producer rows exactly.
- Live source fixes, recompilation/idempotence, CLI persistence, disabled models
  and parallel workers run cleanly in both modes.
- Repository-wide pre-commit checks passed.

These earlier runs verified the producer/consumer contract. The published-nightly
tests also cover the [nested-loop LT02 fix cycle](https://github.com/dataders/sqlfluff-dbt2-indent-repro).

## Historical JSON producer validation

Validated on Windows x86-64, Python 3.13.5, against the Python ABI3 wheel built
from dbt PR [#16870](https://github.com/dbt-labs/dbt/pull/16870), revision
`3116b949886d85aae646cc1479e7f703b88865d1` (including recursive-loop, include and super fixes,
and the subsequent CodeScene refactor).

## Checks

- Passed 101 ordinary consumer tests, four live integration tests and seven
  legacy-plugin version-selection tests (112 tests total).
- Passed the repository's complete pre-commit checks, including formatting,
  linting, type checking, spelling and YAML checks.
- Built the source distribution and a `py3-none-any` wheel. The wheel contains
  only the Python plugin and metadata, with no native runtime or renderer.
- Recorded 21 real runtime artifacts with `scripts/record_traces.py`.
  Only paths and invocation IDs are normalized for portability; event data,
  source and rendered output come directly from the upstream exporter.
- Python regression tests consume those artifacts without importing or running
  dbt. They check source coordinates, literal fixing, generated output,
  identical branches, loops, captures, macros, Unicode/CRLF, whitespace and noqa.
- Runtime invocation tests check the upstream feature flag, fresh target paths,
  CLI vars and manifest/source identity, and reject stale or ambiguous traces.
- Progress tests check compilation headers before runtime startup, one pair per
  batch, failure reporting, individual-file fallback and silent API calls.
  Real CLI tests exercise human, quiet and JSON output on success and failure;
  debug logging exposes captured dbt output and per-file trace reuse.
- Version-selection tests check both templaters' guidance and lazy import
  behavior, including dbt v2 prereleases and legacy Python dbt.
- The opt-in live tests compile the DuckDB fixture using the actual upstream
  build, check a pre-injection trace with an ephemeral dependency, fix source,
  recompile idempotently and persist a source fix through the real SQLFluff CLI.
  A two-model pass, including elif, uses one real compile with two lint workers.
  A disabled model produces a skip warning without a templater error.
  Fixes also preserve the source's final newline when dbt strips it from a
  wholly literal model's rendered output.
  The review regression pass checks fourteen models with raw whitespace control,
  nested named blocks, empty/nonempty for/else and filtered loops using two
  workers, preserving tags, stripped whitespace and unexecuted source. It also
  checks nested break/continue, top-level returns and named-block returns.
  Generated output with no editable source origin is mapped conservatively, so
  it cannot become an insertion in the original source; surrounding proven
  literal spans remain fixable. Recursive direct/transformed output and empty
  child calls, including for/else, also preserve balanced layout and safe source
  fixes using explicit empty-loop closing events.

The debug runtime needed `RUST_LOG=debug` and `DBT_LOG_LEVEL=debug` in the test
environment. Those are inherited by child processes, not forced by the plugin.

## Limits

The published nightly exposes an experimental trace API. Validation covers
DuckDB fixtures on the tested standalone build. Live warehouse introspection,
other adapters and product-specific factories need separate validation.
The reference implementation deliberately rejects unsaved source and
unmappable inputs; snapshot rewriting, branch exploration and
broader compatibility coverage remains follow-up work.
