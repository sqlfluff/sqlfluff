# Performance benchmarks

These benchmarks measure the stages of the SQLFluff pipeline that run for
every file a user lints or fixes. [CodSpeed](https://codspeed.io) runs them
on every pull request (see `.github/workflows/codspeed.yml`) and reports any
performance change on the pull request. Results and history are at
https://app.codspeed.io/sqlfluff/sqlfluff.

| Benchmark | What it measures |
| --- | --- |
| `test_template_jinja` | Rendering a dbt-style Jinja model |
| `test_lex[...]` | Lexing a file (ansi, tsql) |
| `test_parse[...]` | Parsing lexed tokens (ansi, bigquery, postgres, snowflake, tsql) |
| `test_lint_rules` | Running every default rule on a parsed tree |
| `test_lint_string[...]` | The full lint pipeline on a plain and a Jinja file |
| `test_fix_string` | The full fix pipeline, up to the fixed SQL |
| `test_ipc_roundtrip_linted_file[...]` | Stripping, pickling, and unpickling a `LintedFile` across the worker IPC boundary (`lint` and `fix`) |
| `test_ipc_roundtrip_worker_config` | Pickling and unpickling the root `FluffConfig` sent once to each worker |

The pure-Python suite (`sqlfluff_bench_test.py`) pins the Python parser
(`use_rust_parser = False`) and runs in CI without `sqlfluffrs` installed.
Locally, note that `Lexer` automatically uses `sqlfluffrs` whenever the
extension is installed in the environment, regardless of `use_rust_parser`.
The Rust suite (`sqlfluff_rust_bench_test.py`) runs the same lex, parse, lint,
and fix benchmarks with `sqlfluffrs` (`PyRsLexer` and `RustParser` /
`use_rust_parser = True`), parametrizing lint and fix across both Python rules
(`py_rules`) and Rust-native rules (`rust_rules`, `use_rust_rules = True`).
It is skipped automatically if the compiled `sqlfluffrs` extension is not
installed.

## Running locally

Pure-Python benchmarks:

```shell
tox -e codspeed
```

Rust-backed benchmarks (after building the wheel into `dist/`):

```shell
tox -e build-rs,codspeed-rust
```

Or, in an environment with `sqlfluff` (and optionally `sqlfluffrs`) installed:

```shell
pip install pytest-codspeed
pytest benchmarks --codspeed
```

Locally this gives rough wall-clock timings. In CI, CodSpeed measures them in
CPU simulation, which counts instructions and gives stable results. To get the
same measurement locally, install the [CodSpeed CLI](https://codspeed.io/docs/cli)
and run:

```shell
codspeed run -m simulation -- pytest benchmarks --codspeed
```

## Adding a benchmark

Add a test that uses the `benchmark` fixture to `sqlfluff_bench_test.py`.
Put inputs in `fixtures/` rather than reusing files from `test/fixtures`, so
that editing a test case does not change what a benchmark measures. Keep each
benchmark to a single stage where possible, and keep the setup (reading
files, building configs) outside the measured function.
